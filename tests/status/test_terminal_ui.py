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
import authorlib  # noqa: E402
import installed  # noqa: E402
import slots  # noqa: E402
from status.server import terminal_ui, web  # noqa: E402
from status.server.broker import ApprovalBroker  # noqa: E402
from status.server.bus_store import BusAuthError  # noqa: E402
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
    assert tmux.split_pane("%1", "right", "/tmp/wt", "python -m status.server tui-pane f.json") == "%42"
    assert calls[-1][:8] == ["tmux", "split-window", "-d", "-P", "-F", "#{pane_id}", "-h", "-t"]

    ghostty = terminal_ui.GhosttySplitter(runner=fake_run, env={})
    assert ghostty.current_pane_id() == "pane-uuid-99"
    assert ghostty.split_pane("term-1", "down", "/tmp/my wt", "python -m status.server tui-pane f.json") == "pane-uuid-99"
    assert calls[-1][0] == "osascript" and calls[-1][-2] == "down"
    assert calls[-1][-1] == "cd '/tmp/my wt' && clear && python -m status.server tui-pane f.json"

    iterm = terminal_ui.ITermSplitter(runner=fake_run, env={"ITERM_SESSION_ID": "w0t0p0:ITERM-UUID-1"})
    assert iterm.current_pane_id() == "ITERM-UUID-1"
    assert iterm.split_pane("ITERM-UUID-1", "right", "/tmp/my wt", "python -m status.server tui-pane f.json") == "pane-uuid-99"
    assert calls[-1][0] == "osascript" and calls[-1][-2] == "right"
    assert calls[-1][-1] == "cd '/tmp/my wt' && clear && python -m status.server tui-pane f.json"

    # send_text works cleanly across all three backends
    assert tmux.send_text("%42", "hello tmux") is True
    assert ghostty.send_text("pane-uuid-99", "hello ghostty") is True
    assert iterm.send_text("pane-uuid-99", "hello iterm") is True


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


def test_broker_deduplicates_simultaneous_sdk_and_bridge_permission_for_same_tool_call(tmp_path):
    import asyncio

    root = tmp_path / "proj"
    root.mkdir()
    broker = ApprovalBroker()
    bridge_result = {}

    def run_bridge():
        bridge_result["res"] = broker.wait_bridge_approval({
            "project": "p1",
            "root": str(root),
            "session_id": "sess-1",
            "role": "coordinator",
            "event_name": "PermissionRequest",
            "tool_name": "Bash",
            "tool_input": {"command": "eet bus spawn --role developer"},
            "tool_use_id": "",
            "timeout": 10,
        })

    async def run_both():
        sdk_task = asyncio.create_task(
            broker.await_sdk_approval(
                "p1", root, "sess-1", "coordinator", None,
                "Bash", {"command": "eet bus spawn --role developer"},
                tool_use_id="toolu_abc", operation_id="msg_123", timeout=10,
            )
        )
        await asyncio.sleep(0.05)
        t = threading.Thread(target=run_bridge, daemon=True)
        t.start()
        await asyncio.sleep(0.08)

        pending = broker.pending_for_project(root)
        assert len(pending) == 1, "expected 1 deduplicated approval, got %r" % (pending,)
        broker.resolve("p1", pending[0]["id"], "allow_session")
        sdk_res = await asyncio.wait_for(sdk_task, timeout=5)
        t.join(timeout=5)
        return sdk_res

    sdk_res = asyncio.run(run_both())
    assert sdk_res.behavior == "allow"
    assert bridge_result["res"]["decision"] == "allow_session"


def test_cli_help_hides_internal_and_retired_surfaces_and_headless_flag_works(project, tmp_path, monkeypatch, capsys):
    from status.server import __main__ as cli_main

    # 1. Top-level --help omits retired `attach` and internal `tui-pane`/`tui-relay`
    with pytest.raises(SystemExit) as exc_top:
        cli_main.main(["--help"])
    assert exc_top.value.code == 0
    top_help = capsys.readouterr().out
    assert "cli-start" in top_help and "cli-stop" in top_help
    for hidden in ("attach", "tui-pane", "tui-relay", "cli-bg"):
        assert hidden not in top_help

    # 2. `cli-start --help` exposes `--headless`, `--detach`, `--split`, `--no-split`, and hides legacy options
    with pytest.raises(SystemExit) as exc_sub:
        cli_main.main(["cli-start", "--help"])
    assert exc_sub.value.code == 0
    sub_help = capsys.readouterr().out
    for expected in ("--headless", "--detach", "--split", "--no-split"):
        assert expected in sub_help
    for hidden in ("--attach", "--driver", "cli-bg"):
        assert hidden not in sub_help

    # 3. Retired `attach` subcommand is rejected cleanly
    with pytest.raises(SystemExit) as exc_att:
        cli_main.main(["attach"])
    assert exc_att.value.code == 2
    capsys.readouterr()

    # 4. `cli-start --headless` acquires `driver == "headless"` over loopback and returns 0 without exec_claude_tui
    status_home = tmp_path / "team-status-home"
    status_home.mkdir()
    monkeypatch.setenv("TEAM_STATUS_HOME", str(status_home))
    monkeypatch.setenv("TEAM_CLAUDE_HOME", str(tmp_path / "claude-home"))

    web.Projects(status_home).add(project.root)
    broker = ApprovalBroker()
    runtime = SDKRuntime(broker=broker, client_factory=lambda opts: None)
    page_dir = tmp_path / "page"
    page_dir.mkdir()
    (page_dir / "index.html").write_text("<!doctype html>\n", encoding="utf-8")
    server = web.serve(port=0, token="headless-tok", ask_github=False, page=page_dir, reach="local", broker=broker, runtime=runtime)
    port = server.server_address[1]
    (status_home / "token").write_text("headless-tok\n", encoding="utf-8")
    (status_home / "server.json").write_text(json.dumps({"pid": os.getpid(), "port": port, "reach": "local"}), encoding="utf-8")
    threading.Thread(target=server.serve_forever, daemon=True).start()

    exec_called = []
    monkeypatch.setattr(terminal_ui, "exec_claude_tui", lambda *a, **kw: exec_called.append((a, kw)) or 0)
    monkeypatch.setattr(cli_main.background, "running", lambda: {"pid": os.getpid(), "port": port, "reach": "local",
                                                               "version": cli_main.background.version()})
    try:
        rc = cli_main.main(["cli-start", str(project.root), "--headless", "--port", str(port)])
        out = capsys.readouterr().out
        assert rc == 0
        assert "(mode: headless)" in out
        assert exec_called == []
        assert runtime.bus.get_host(project.root)["driver"] == "headless"
    finally:
        server.shutdown()
        server.server_close()
        runtime.close()


def test_build_claude_tui_argv_switches_between_session_id_and_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("TEAM_CLAUDE_HOME", str(tmp_path / "claude-home"))
    root = tmp_path / "proj"
    root.mkdir()

    fresh = terminal_ui.build_claude_tui_argv(
        "/usr/local/bin/claude", root, "sess-fresh-1", "developer", "developer · S1-T1",
        prompt="Build S1-T1", permission_mode="auto",
    )
    assert fresh == [
        "/usr/local/bin/claude", "--session-id", "sess-fresh-1", "--agent", "developer",
        "-n", "developer · S1-T1", "--permission-mode", "auto", "Build S1-T1",
    ]

    # Once a non-empty native transcript exists for the session, switch to `--resume`
    tfile = tmp_path / "claude-home" / "projects" / "demo-proj" / "sess-fresh-1.jsonl"
    tfile.parent.mkdir(parents=True, exist_ok=True)
    tfile.write_text('{"type":"user","message":{"role":"user","content":"hi"}}\n', encoding="utf-8")

    resumed = terminal_ui.build_claude_tui_argv(
        "/usr/local/bin/claude", root, "sess-fresh-1", "developer", "developer · S1-T1",
        prompt="Continue S1-T1", permission_mode="default",
    )
    assert resumed == ["/usr/local/bin/claude", "--resume", "sess-fresh-1", "Continue S1-T1"]


def test_broker_allow_session_applies_to_subsequent_bridge_calls_and_tui_driver_falls_back(project):
    from status.server.bus_store import BusStore

    broker = ApprovalBroker()
    out1 = {}

    def first_bridge():
        out1["res"] = broker.wait_bridge_approval({
            "project": "p1", "root": str(project.root), "session_id": "sess-allow-1",
            "role": "coordinator", "event_name": "PermissionRequest",
            "tool_name": "Bash", "tool_input": {"command": "echo 1"}, "timeout": 10,
        })

    t = threading.Thread(target=first_bridge, daemon=True)
    t.start()
    import time as _time
    deadline = _time.monotonic() + 3.0
    pending = []
    while _time.monotonic() < deadline and not pending:
        pending = broker.pending_for_project(project.root)
        _time.sleep(0.02)
    assert len(pending) == 1
    broker.resolve("p1", pending[0]["id"], "allow_session")
    t.join(timeout=3.0)
    assert out1["res"]["decision"] == "allow_session"

    # Second bridge call for same (root, session_id, Bash) auto-allows immediately without blocking
    out2 = broker.wait_bridge_approval({
        "project": "p1", "root": str(project.root), "session_id": "sess-allow-1",
        "role": "coordinator", "event_name": "PermissionRequest",
        "tool_name": "Bash", "tool_input": {"command": "echo 2"}, "timeout": 10,
    })
    assert out2["decision"] == "allow"

    # When host driver is `tui`, bridge returns `fallback_local` immediately so native CLI TUI prompts locally
    BusStore().acquire_cli_host(project.root, driver="tui", split_backend="iterm", coord_pane_id="COORD-1")
    out3 = broker.wait_bridge_approval({
        "project": "p1", "root": str(project.root), "session_id": "sess-tui-1",
        "role": "coordinator", "event_name": "PermissionRequest",
        "tool_name": "Write", "tool_input": {"file_path": "a.py"}, "timeout": 10,
    })
    assert out3["decision"] == "fallback_local"


def test_tui_driver_spawns_splits_sends_when_ready_and_retires(project, tmp_path, monkeypatch):
    import time as _time
    from status.server import build as status_build

    status_home = tmp_path / "team-status-home"
    status_home.mkdir()
    monkeypatch.setenv("TEAM_STATUS_HOME", str(status_home))
    monkeypatch.setenv("TEAM_CLAUDE_HOME", str(tmp_path / "claude-home"))
    (status_build.status_folder(project.root)).mkdir(parents=True, exist_ok=True)

    events = []

    class FakeTUISplitter:
        def __init__(self, backend, tmux_socket=None):
            self.backend = backend
            self.tmux_socket = tmux_socket

        def split_pane(self, target_id, direction, cwd, cmd_str):
            pid = "pane-%d" % (len([e for e in events if e[0] == "split"]) + 1)
            events.append(("split", target_id, direction, cwd, cmd_str, pid))
            return pid

        def send_text(self, target_id, text):
            events.append(("send", target_id, text))
            return True

        def close_pane(self, target_id):
            events.append(("close", target_id))

    runtime = SDKRuntime(
        watchdog_poll_s=3600,  # this test asks for each delivery itself: the watchdog, every two seconds, may be faster
        broker=ApprovalBroker(),
        splitter_factory=lambda backend, tmux_socket=None: FakeTUISplitter(backend, tmux_socket=tmux_socket),
    )
    try:
        started = runtime.start_cli_host(
            "p1", project.root, port=8765, driver="tui", prompt="Start stage 1",
            split_backend="iterm", coord_pane_id="COORD-PANE", client_path="/opt/homebrew/bin:/usr/bin",
        )
        assert started["ok"] is True
        assert started["launch_prompt"] == "Start stage 1"
        assert started["message"] is None
        assert started["coordinator"]["pane_id"] == "COORD-PANE"

        coord_sid = started["coordinator"]["session_id"]
        spawn_dev = runtime.handle_bus_command(
            "p1", project.root,
            {"role": "coordinator", "session": coord_sid, "task": "records"},
            ["spawn", "--role", "developer", "--task", "S1-T1", "--prompt", "Implement S1-T1"],
        )
        assert spawn_dev["slot"]["pane_id"] == "pane-1"
        assert spawn_dev["launch_prompt"] == "Implement S1-T1"
        assert spawn_dev["message"] is None
        assert events[-1][:3] == ("split", "COORD-PANE", "right")
        assert "tui-pane" in events[-1][4]

        spawn_rev = runtime.handle_bus_command(
            "p1", project.root,
            {"role": "coordinator", "session": coord_sid, "task": "records"},
            ["spawn", "--role", "reviewer", "--task", "S1-T1", "--prompt", "Await S1-T1"],
        )
        assert spawn_rev["slot"]["pane_id"] == "pane-2"
        assert events[-1][:3] == ("split", "pane-1", "down")

        # Before reviewer has booted (no transcript_path yet), bus send stays safely queued (does NOT inject!)
        rev_sid = spawn_rev["slot"]["session_id"]
        dev_sid = spawn_dev["slot"]["session_id"]
        sent = runtime.handle_bus_command(
            "p1", project.root,
            {"role": "developer", "session": dev_sid, "task": "S1-T1"},
            ["send", "--to", "reviewer", "--task", "S1-T1", "--message", "report-1.md\nready"],
        )
        assert sent["dispatched"] == []
        assert not [e for e in events if e[0] == "send"]

        # Simulate reviewer finishing Turn 1: write transcript_path in sessions/<sid>.json and Stop in events.jsonl
        sess_meta = status_build.status_folder(project.root) / "sessions" / (rev_sid + ".json")
        fake_jsonl = tmp_path / "rev.jsonl"
        fake_jsonl.write_text('{"type":"assistant"}\n', encoding="utf-8")
        os.utime(fake_jsonl, (_time.time() - 10, _time.time() - 10))
        sess_meta.write_text(json.dumps({"session_id": rev_sid, "transcript_path": str(fake_jsonl)}), encoding="utf-8")
        with open(status_build.status_folder(project.root) / "events.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": _time.time() - 5, "event": "Stop", "session": rev_sid}) + "\n")
        # Age slot created_at past 3s startup grace
        reg_path = status_build.teamlib.bus_folder(project.root) / "registry.json"
        reg_data = json.loads(reg_path.read_text(encoding="utf-8"))
        reg_data["slots"]["reviewer"]["created_at"] = _time.time() - 10
        reg_path.write_text(json.dumps(reg_data), encoding="utf-8")

        drain = runtime.drain_bus("p1", project.root)
        assert sent["message"]["id"] in drain["dispatched"]
        deadline = _time.monotonic() + 5.0
        while _time.monotonic() < deadline and not [e for e in events if e[0] == "send"]:
            _time.sleep(0.05)
        send_ev = [e for e in events if e[0] == "send"]
        assert len(send_ev) == 1
        assert send_ev[0] == ("send", "pane-2", "[Bus from developer (S1-T1)] report-1.md ready")

        # Retiring developer closes pane-1 cleanly
        runtime.handle_bus_command(
            "p1", project.root,
            {"role": "coordinator", "session": coord_sid, "task": "records"},
            ["retire", "--slot", "developer", "--reason", "merged"],
        )
        assert ("close", "pane-1") in events
    finally:
        runtime.close()


def test_tui_relay_server_and_relay_splitter_enforce_bridge_auth():
    seen = []

    class FakeBackend:
        def split_pane(self, target_id, direction, cwd, cmd_str):
            seen.append(("split", target_id, direction, cwd, cmd_str))
            return "NEW-PANE-9"

        def send_text(self, target_id, text):
            seen.append(("send", target_id, text))
            return True

        def close_pane(self, target_id):
            seen.append(("close", target_id))

    srv = terminal_ui._make_tui_relay_server(
        port=0, bridge_key="relay-secret-123", splitter_factory=lambda b: FakeBackend() if b == "iterm" else None,
    )
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        good = terminal_ui.RelaySplitter("iterm", port, bridge_key="relay-secret-123")
        assert good.split_pane("P0", "right", "/tmp/wt", "python -m status.server tui-pane f.json") == "NEW-PANE-9"
        assert good.send_text("NEW-PANE-9", "[Bus] hi") is True
        good.close_pane("NEW-PANE-9")
        assert seen == [
            ("split", "P0", "right", "/tmp/wt", "python -m status.server tui-pane f.json"),
            ("send", "NEW-PANE-9", "[Bus] hi"),
            ("close", "NEW-PANE-9"),
        ]

        bad = terminal_ui.RelaySplitter("iterm", port, bridge_key="wrong-secret")
        with pytest.raises(RuntimeError, match="HTTP 403"):
            bad.send_text("NEW-PANE-9", "nope")
    finally:
        srv.shutdown()
        srv.server_close()


def test_release_cli_host_retires_slots_and_start_cli_host_heals_missing_worktrees(project, tmp_path, monkeypatch):
    import shutil
    from status.server import build as status_build

    status_home = tmp_path / "team-status-home"
    status_home.mkdir()
    monkeypatch.setenv("TEAM_STATUS_HOME", str(status_home))
    (status_build.status_folder(project.root)).mkdir(parents=True, exist_ok=True)

    class DummySplitter:
        def split_pane(self, target_id, direction, cwd, cmd_str):
            return "P-1"

        def send_text(self, target_id, text):
            return True

        def close_pane(self, target_id):
            pass

    runtime = SDKRuntime(
        broker=ApprovalBroker(),
        splitter_factory=lambda b, tmux_socket=None: DummySplitter(),
    )
    try:
        s1 = runtime.start_cli_host(
            "p1", project.root, port=8765, driver="tui",
            split_backend="ghostty", coord_pane_id="G-0",
        )
        wt1 = Path(s1["coordinator"]["worktree"])
        sid1 = s1["coordinator"]["session_id"]
        assert wt1.is_dir()

        # 1. `stop_cli_host` (`release_cli_host`) releases all active slots so next `cli-start` starts fresh
        runtime.stop_cli_host("p1", project.root)
        snap_after_stop = runtime.bus.status_snapshot(project.root)
        assert all(slot["status"] == "released" for slot in snap_after_stop["slots"])

        # 2. Even if someone manually removes `.claude/worktrees/coordinator-records` while active,
        # `start_cli_host` retires the missing-worktree slot and recreates the worktree cleanly
        s2 = runtime.start_cli_host(
            "p1", project.root, port=8765, driver="tui",
            split_backend="ghostty", coord_pane_id="G-1",
        )
        wt2 = Path(s2["coordinator"]["worktree"])
        sid2 = s2["coordinator"]["session_id"]
        assert sid2 != sid1 and wt2.is_dir()

        # The Coordinator does not rotate itself; the author frees its role, and `cli-start` begins a fresh one
        ticket = {"role": "coordinator", "session": sid2, "task": "records"}
        with pytest.raises(BusAuthError, match="only the author frees it"):
            runtime.handle_bus_command("p1", project.root, ticket, ["rotate", "--slot", "coordinator", "--reason", "compaction"])
        assert slots.standing(project.root, sid2) is None or "have not seen" in slots.standing(project.root, sid2)
        assert slots.of_session(slots.load(project.root), sid2)["status"] == "active"
        authorlib.release_slots(project.root, "coordinator")
        fresh = runtime.start_cli_host(
            "p1", project.root, port=8765, driver="tui",
            split_backend="ghostty", coord_pane_id="G-1",
        )["coordinator"]
        assert fresh["session_id"] != sid2 and fresh["status"] == "active"
        wt2, sid2 = Path(fresh["worktree"]), fresh["session_id"]

        subprocess.run(["git", "-C", str(project.root), "worktree", "remove", "--force", str(wt2)], check=True)
        shutil.rmtree(wt2, ignore_errors=True)
        assert not wt2.exists()

        s3 = runtime.start_cli_host(
            "p1", project.root, port=8765, driver="tui",
            split_backend="ghostty", coord_pane_id="G-2",
        )
        wt3 = Path(s3["coordinator"]["worktree"])
        assert wt3.is_dir()
        assert s3["coordinator"]["session_id"] != sid2
    finally:
        runtime.close()


def test_the_relay_goes_on_when_the_terminal_is_interrupted(monkeypatch, tmp_path):
    """Ctrl-C in the terminal reaches every process of its group, and the relay serves the ones that stay."""
    import signal

    class Server:
        server_address = ("127.0.0.1", 1)

        def __getattr__(self, name):
            return lambda *args, **kwargs: None
    monkeypatch.setattr(terminal_ui, "_make_tui_relay_server", lambda port=0: Server())
    before = signal.getsignal(signal.SIGINT)
    try:
        terminal_ui.serve_tui_relay(2 ** 22 + 1, ready_file=str(tmp_path / "ready.json"))
        assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, before)
