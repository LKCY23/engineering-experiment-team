"""Offline unit tests for `status.server.terminal_ui`, `/api/internal/cli-host` status, and `team-status` links."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import types
import urllib.request
from pathlib import Path

import pytest

import spec

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
import installed  # noqa: E402
from status.server import terminal_ui, web  # noqa: E402
from status.server.broker import ApprovalBroker  # noqa: E402
from status.server.sdk_runtime import SDKRuntime  # noqa: E402


def test_detect_split_backend_priority_and_explicit_modes():
    assert terminal_ui.detect_split_backend("none", env={"TMUX": "/tmp/tmux-1"}) is None
    assert terminal_ui.detect_split_backend("off", env={"TERM_PROGRAM": "ghostty"}) is None
    assert terminal_ui.detect_split_backend("auto", env={"TMUX": "/tmp/tmux-1", "TERM_PROGRAM": "iTerm.app"}) == "tmux"
    assert terminal_ui.detect_split_backend("auto", env={"TERM_PROGRAM": "ghostty"}) == "ghostty"
    assert terminal_ui.detect_split_backend("auto", env={"GHOSTTY_RESOURCES_DIR": "/Applications/Ghostty.app/..."}) == "ghostty"
    assert terminal_ui.detect_split_backend("auto", env={"TERM_PROGRAM": "iTerm.app"}) == "iterm"
    assert terminal_ui.detect_split_backend("auto", env={"ITERM_SESSION_ID": "w0t0p0:ABC-123"}) == "iterm"
    assert terminal_ui.detect_split_backend("auto", env={"TERM_PROGRAM": "Apple_Terminal"}) is None
    assert terminal_ui.detect_split_backend("ghostty", env={}) == "ghostty"
    with pytest.raises(ValueError):
        terminal_ui.detect_split_backend("unsupported")


def test_tmux_ghostty_and_iterm_splitters_generate_verified_commands():
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[0] == "tmux":
            return types.SimpleNamespace(returncode=0, stdout="%42\n", stderr="")
        return types.SimpleNamespace(returncode=0, stdout="pane-uuid-99\n", stderr="")

    tmux = terminal_ui.TmuxSplitter(runner=fake_run, env={"TMUX_PANE": "%1"})
    assert tmux.current_pane_id() == "%1"
    assert tmux.split_pane("%1", "right", "/tmp/wt", "python -m status.server attach") == "%42"
    assert calls[-1][:8] == ["tmux", "split-window", "-d", "-P", "-F", "#{pane_id}", "-h", "-t"]

    ghostty = terminal_ui.GhosttySplitter(runner=fake_run, env={})
    assert ghostty.current_pane_id() == "pane-uuid-99"
    assert ghostty.split_pane("term-1", "down", "/tmp/my wt", "python -m status.server attach") == "pane-uuid-99"
    assert calls[-1][0] == "osascript" and calls[-1][-3] == "down" and calls[-1][-1].startswith("shell:")

    iterm = terminal_ui.ITermSplitter(runner=fake_run, env={"ITERM_SESSION_ID": "w0t0p0:ITERM-UUID-1"})
    assert iterm.current_pane_id() == "ITERM-UUID-1"
    assert iterm.split_pane("ITERM-UUID-1", "right", "/tmp/my wt", "python -m status.server attach") == "pane-uuid-99"
    assert calls[-1][0] == "osascript" and calls[-1][-2] == "right"
    assert "cd '/tmp/my wt' && exec python -m status.server attach" == calls[-1][-1]


def test_pane_orchestrator_splits_right_then_down_dedupes_and_handles_retire():
    class FakeSplitter:
        def __init__(self):
            self.calls = []
            self.counter = 0

        def current_pane_id(self):
            return "coord-pane"

        def split_pane(self, target_id, direction, cwd, cmd_str):
            self.counter += 1
            pid = "worker-pane-%d" % self.counter
            self.calls.append((target_id, direction, cwd, cmd_str, pid))
            return pid

    splitter = FakeSplitter()
    orch = terminal_ui.PaneOrchestrator(
        splitter, "/tmp/demo-proj", port=8765, python_executable="/opt/venv/bin/python", env={},
    )

    # First sync: coordinator ignored; developer splits right from coordinator; reviewer splits down from developer
    opened1 = orch.sync_slots([
        {"slot": "coordinator", "status": "active", "worktree": "/tmp/demo-proj/.claude/worktrees/coord"},
        {"slot": "developer", "status": "active", "worktree": "/tmp/demo-proj/.claude/worktrees/dev"},
        {"slot": "reviewer", "status": "active", "worktree": "/tmp/demo-proj/.claude/worktrees/rev"},
    ])
    assert opened1 == [("developer", "worker-pane-1"), ("reviewer", "worker-pane-2")]
    assert splitter.calls[0][:2] == ("coord-pane", "right")
    assert splitter.calls[1][:2] == ("worker-pane-1", "down")
    assert "--slot developer --no-split --port 8765" in splitter.calls[0][3]

    # Second sync with same active slots opens nothing new
    assert orch.sync_slots([
        {"slot": "developer", "status": "active", "worktree": "/tmp/demo-proj/.claude/worktrees/dev"},
        {"slot": "reviewer", "status": "active", "worktree": "/tmp/demo-proj/.claude/worktrees/rev"},
    ]) == []

    # Retiring reviewer frees its tracking so a later respawn opens a fresh pane
    assert orch.sync_slots([
        {"slot": "developer", "status": "active", "worktree": "/tmp/demo-proj/.claude/worktrees/dev"},
        {"slot": "reviewer", "status": "retired", "worktree": "/tmp/demo-proj/.claude/worktrees/rev"},
    ]) == []
    opened3 = orch.sync_slots([
        {"slot": "developer", "status": "active", "worktree": "/tmp/demo-proj/.claude/worktrees/dev"},
        {"slot": "reviewer", "status": "active", "worktree": "/tmp/demo-proj/.claude/worktrees/rev2"},
    ])
    assert opened3 == [("reviewer", "worker-pane-3")]
    assert splitter.calls[2][:2] == ("worker-pane-1", "down")


def test_format_approval_box_permission_and_question():
    perm_box = terminal_ui.format_approval_box(
        {"tool_name": "Bash", "asks": {"what": "permission", "tool": "Bash", "command": "python3 .claude/team/bus.py spawn"}},
        color=False,
    )
    assert "PERMISSION REQUIRED: Bash" in perm_box
    assert "bus.py spawn" in perm_box
    assert "[y] Allow once" in perm_box

    q_box = terminal_ui.format_approval_box(
        {
            "tool_name": "AskUserQuestion",
            "asks": {
                "what": "answer",
                "tool": "AskUserQuestion",
                "questions": [{"question": "Run pilot?", "options": [{"label": "Yes", "description": "fast"}]}],
            },
        },
        color=False,
    )
    assert "QUESTION (AskUserQuestion)" in q_box
    assert "[1] Yes — fast" in q_box


def test_cli_host_status_endpoint_returns_label_and_bus_snapshot(project, tmp_path, monkeypatch):
    status_home = tmp_path / "team-status-home"
    status_home.mkdir()
    monkeypatch.setenv("TEAM_STATUS_HOME", str(status_home))

    web.Projects(status_home).add(project.root)
    broker = ApprovalBroker()
    runtime = SDKRuntime(broker=broker)
    page_dir = tmp_path / "page"
    page_dir.mkdir()
    (page_dir / "index.html").write_text("<!doctype html>\n", encoding="utf-8")

    server = web.serve(port=0, token="secret-tok", ask_github=False, page=page_dir, reach="local", broker=broker, runtime=runtime)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/internal/cli-host" % port,
            data=json.dumps({"action": "status", "root": str(project.root)}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Team-Bridge": web.bridge_secret()},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        assert data["ok"] is True
        assert data["project_label"] == "p1"
        assert data["bus"]["host_mode"] == "desktop"
        assert data["bus"]["slots"] == []
    finally:
        server.shutdown()
        server.server_close()
        runtime.close()


def test_installed_links_creates_team_status_symlink_without_overwriting_foreign_files(tmp_path, monkeypatch):
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.delenv("TEAM_INSTALLED", raising=False)

    fake_install = tmp_path / "installed-team"
    (fake_install / "author" / "skills" / "team-dashboard").mkdir(parents=True)
    (fake_install / "author" / "skills" / "team-deploy").mkdir(parents=True)
    cli_bin = fake_install / ".venv" / "bin" / "team-status"
    cli_bin.parent.mkdir(parents=True)
    cli_bin.write_text("#!/bin/sh\n", encoding="utf-8")

    done = installed.links(fake_install)
    assert "team-status" in done
    link = fake_home / ".local" / "bin" / "team-status"
    assert link.is_symlink() and os.readlink(link) == str(cli_bin)

    # Idempotent on second call
    assert "team-status" not in installed.links(fake_install)

    # Foreign regular file is never overwritten
    link.unlink()
    link.write_text("custom user script\n", encoding="utf-8")
    assert "team-status" not in installed.links(fake_install)
    assert not link.is_symlink() and link.read_text(encoding="utf-8") == "custom user script\n"
