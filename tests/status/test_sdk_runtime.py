"""Offline tests for `status/server/sdk_runtime.py` using an injected `FakeSDKClient` (docs/status.md, Section 4.3)."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

import pytest

import spec

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402
from status.server.broker import ApprovalBroker  # noqa: E402
from status.server.sdk_runtime import SDKRuntime, SDKUnavailableError, _find_claude_cli  # noqa: E402


class FakeSDKClient:
    """Deterministic offline substitute for `claude_agent_sdk.ClaudeSDKClient`."""

    def __init__(self, options, delay=0.05, emit_permission=False):
        self.options = options
        self.delay = delay
        self.emit_permission = emit_permission
        self.connected = False
        self.disconnected = False
        self.interrupted = False
        self.prompts = []

    async def connect(self):
        self.connected = True

    async def disconnect(self):
        self.disconnected = True

    async def interrupt(self):
        self.interrupted = True

    async def query(self, prompt):
        self.prompts.append(prompt)

    async def receive_response(self):
        prompt = self.prompts[-1]
        if self.emit_permission and self.options.get("can_use_tool"):
            decision = await self.options["can_use_tool"]("Bash", {"command": "pytest -q"}, None)
            yield {"type": "text_delta", "text": "decision=%s" % getattr(decision, "behavior", "unknown")}
            return
        yield {"type": "thinking_delta", "thinking": "Thinking about: " + prompt}
        await asyncio.sleep(self.delay)
        if self.interrupted:
            return
        yield {"type": "text_delta", "text": "Reply: " + prompt}
        yield {"type": "result", "is_error": False}


def _wait_until(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.03)
    return False


def test_macbook_forbid_guard_blocks_default_live_client(project):
    runtime = SDKRuntime(broker=ApprovalBroker())
    try:
        with pytest.raises(SDKUnavailableError, match="sdk_unavailable"):
            runtime.send_message("p1", project.root, "s1", "hello", "op-forbid")
    finally:
        runtime.close()


def test_send_idempotency_queue_edit_cancel_slash_bypass_and_interrupt(project, tmp_path, monkeypatch):
    monkeypatch.setenv("TEAM_CLAUDE_HOME", str(tmp_path / "claude_home"))
    clients = []

    def factory(opts):
        client = FakeSDKClient(opts, delay=0.2)
        clients.append(client)
        return client

    broker = ApprovalBroker()
    runtime = SDKRuntime(broker=broker, client_factory=factory, busy_window_ms=5000, drain_poll_s=0.05)
    try:
        wt = project.worktree("dev-s1", "s1/t2-dev")
        teamlib.write_marker(wt, "s1", "developer", "S1-T2")

        # Slash command bypasses SDK completely
        slash = runtime.send_message("p1", project.root, "s1", "/team-worker-parallel 4", "op-slash")
        assert slash["status"] == "executed_command" and "4" in slash["text"]
        assert clients == []

        # Start a normal turn + verify idempotency on duplicate operation_id
        r1 = runtime.send_message("p1", project.root, "s1", "First turn", "op-1")
        assert r1["status"] == "started"
        r1_dup = runtime.send_message("p1", project.root, "s1", "First turn", "op-1")
        assert r1_dup["duplicate"] is True

        # While running, second and third messages are queued; edit one and cancel the other
        r2 = runtime.send_message("p1", project.root, "s1", "Second draft", "op-2")
        r3 = runtime.send_message("p1", project.root, "s1", "Drop me", "op-3")
        assert r2["status"] == "queued" and r3["status"] == "queued"
        runtime.edit_queue("p1", "s1", "op-2", "Second edited")
        runtime.cancel_queue("p1", "s1", "op-3")

        assert _wait_until(lambda: len(clients) == 1 and clients[0].prompts == ["First turn", "Second edited"], timeout=5.0)
        assert _wait_until(lambda: runtime.get_events("p1", "s1")["state"] == "idle", timeout=5.0)

        ev = runtime.get_events("p1", "s1", after=0)
        texts = [e.get("text") for e in ev["events"] if e["type"] == "text_delta"]
        assert "Reply: First turn" in texts and "Reply: Second edited" in texts

        # Interrupt an active turn
        runtime.send_message("p1", project.root, "s1", "Long turn", "op-4")
        res_int = runtime.interrupt("p1", "s1")
        assert res_int == {"status": "interrupted"}
        assert clients[0].interrupted is True and clients[0].disconnected is True
    finally:
        runtime.close()


def test_external_busy_jsonl_queues_then_drains_when_quiet(project, tmp_path, monkeypatch):
    claude_home = tmp_path / "claude_home"
    monkeypatch.setenv("TEAM_CLAUDE_HOME", str(claude_home))
    jsonl = claude_home / "projects" / "slug" / "s-ext.jsonl"
    jsonl.parent.mkdir(parents=True, exist_ok=True)
    jsonl.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "working on desktop"}}) + "\n", encoding="utf-8")

    clients = []
    runtime = SDKRuntime(broker=ApprovalBroker(), client_factory=lambda o: clients.append(FakeSDKClient(o, delay=0.02)) or clients[-1],
                         busy_window_ms=5000, drain_poll_s=0.05)
    try:
        wt = project.worktree("exp-s1", "s1/t3-exp")
        teamlib.write_marker(wt, "s-ext", "experimenter", "S1-T3")
        res = runtime.send_message("p1", project.root, "s-ext", "Follow up after desktop", "op-ext")
        assert res["status"] == "queued" and len(clients) == 0

        # Age the .jsonl mtime past the 5s busy window so the drainer picks it up
        old = time.time() - 10.0
        os.utime(jsonl, (old, old))
        assert _wait_until(lambda: len(clients) == 1 and clients[0].prompts == ["Follow up after desktop"], timeout=5.0)
    finally:
        runtime.close()


def test_start_session_enforces_linked_worktree_never_main_folder(project):
    seen_opts = []

    def factory(opts):
        seen_opts.append(opts)
        return FakeSDKClient(opts, delay=0.02)

    runtime = SDKRuntime(broker=ApprovalBroker(), client_factory=factory)
    try:
        # Explicitly passing main folder as worktree MUST be refused
        with pytest.raises(ValueError, match="linked worktree"):
            runtime.start_session("p1", project.root, "developer", "S1-T4", "Begin", "op-bad-wt", worktree=str(project.root))

        started = runtime.start_session("p1", project.root, "developer", "S1-T4", "Start implementing S1-T4", "op-start")
        import uuid
        assert uuid.UUID(started["session_id"]).version == 4
        wt = Path(started["worktree"])
        assert wt.is_dir() and not teamlib.is_main_folder(wt)
        assert ".claude/worktrees/developer-s1-t4" in str(wt)
        assert _wait_until(lambda: len(seen_opts) == 1, timeout=5.0)
        assert seen_opts[0]["agent"] == "eet:developer" and seen_opts[0]["cwd"] == str(wt)
        assert seen_opts[0]["session_id"] == started["session_id"] and seen_opts[0]["resume"] is None
        assert runtime.reap_idle(now=time.time() + 1000) in (0, 1)
    finally:
        runtime.close()


def test_a_start_in_another_session_s_worktree_starts_nothing_and_leaves_nothing(project):
    """The bus says so as a conflict and frees the slot that it had reserved; the page gets the reason. Neither leaves a marker."""
    import slots
    from status.server.bus_store import BusConflictError
    clients = []
    runtime = SDKRuntime(broker=ApprovalBroker(), client_factory=lambda o: clients.append(o) or FakeSDKClient(o, delay=0.02))
    try:
        tree = project.worktree("taken", "s1/t3-work")
        runtime.bus.acquire_cli_host(project.root)
        slots.claim(project.root, "session-N", "coordinator", "records", tree)

        def start(role, task, title=None, slot_name=None):
            return runtime.start_session("p1", project.root, role, task=task, title=title, slot_name=slot_name, worktree=str(tree))
        with pytest.raises(BusConflictError, match="two sessions never work in one"):
            runtime.bus.spawn_slot(project.root, "coordinator", "developer", "S1-T4", start)
        with pytest.raises(ValueError, match="two sessions never work in one"):
            runtime.start_session("p1", project.root, "developer", "S1-T4", "Begin", "op-page", worktree=str(tree))
        assert [record["session_id"] for record in slots.live(slots.load(project.root))] == ["session-N"]
        assert not list(teamlib.marker_dir(project.root).glob("*.json")) and clients == []
    finally:
        runtime.close()


def test_a_start_whose_marker_is_not_written_holds_no_slot(project, monkeypatch):
    import slots
    runtime = SDKRuntime(broker=ApprovalBroker(), client_factory=lambda o: FakeSDKClient(o, delay=0.02))

    def fails(*_, **__):
        raise OSError("the disk is full")
    monkeypatch.setattr(teamlib, "write_marker", fails)
    try:
        with pytest.raises(OSError):
            runtime.start_session("p1", project.root, "developer", "S1-T4", "Begin", "op-full")
        assert slots.live(slots.load(project.root)) == []
    finally:
        runtime.close()


def test_find_claude_cli_discovers_nvm_and_desktop_fallbacks(tmp_path, monkeypatch):
    import status.server.sdk_runtime as sr

    monkeypatch.setattr(sr.shutil, "which", lambda _: None)
    assert _find_claude_cli(home=tmp_path, system_bins=()) is None

    desktop_cli = tmp_path / "Library/Application Support/Claude/claude-code/2.1.335/abc/claude.app/Contents/MacOS/claude"
    desktop_cli.parent.mkdir(parents=True)
    desktop_cli.write_text("#!/bin/sh\n", encoding="utf-8")
    desktop_cli.chmod(0o755)
    assert _find_claude_cli(home=tmp_path, system_bins=()) == str(desktop_cli)

    nvm_old = tmp_path / ".nvm/versions/node/v18.20.0/bin/claude"
    nvm_new = tmp_path / ".nvm/versions/node/v22.19.0/bin/claude"
    for p in (nvm_old, nvm_new):
        p.parent.mkdir(parents=True)
        p.write_text("#!/bin/sh\n", encoding="utf-8")
        p.chmod(0o755)
    assert _find_claude_cli(home=tmp_path, system_bins=()) == str(nvm_new)


def test_sdk_runtime_resolves_auto_permission_mode_for_autopilot_and_desktop_sessions(project, tmp_path, monkeypatch):
    import authorlib

    desk_dir = tmp_path / "desk"
    desk_dir.mkdir()
    monkeypatch.setenv("TEAM_DESKTOP_SESSIONS_DIR", str(desk_dir))
    monkeypatch.setenv("TEAM_CLAUDE_HOME", str(tmp_path / "claude_home"))
    seen_opts = []

    def factory(opts):
        seen_opts.append(opts)
        return FakeSDKClient(opts, delay=0.02)

    runtime = SDKRuntime(broker=ApprovalBroker(), client_factory=factory)
    try:
        runtime.send_message("p1", project.root, "s-manual", "hi", "op-m1")
        assert _wait_until(lambda: len(seen_opts) == 1, timeout=5.0)
        assert seen_opts[-1]["permission_mode"] == "default"

        (desk_dir / "local_1.json").write_text(
            json.dumps({"cliSessionId": "s-desk-auto", "permissionMode": "auto"}),
            encoding="utf-8",
        )
        runtime.send_message("p1", project.root, "s-desk-auto", "hi", "op-m2")
        assert _wait_until(lambda: len(seen_opts) == 2, timeout=5.0)
        assert seen_opts[-1]["permission_mode"] == "auto"

        authorlib.set_mode(project.root, {"mode": "autopilot", "since": time.time() - 60})
        runtime.send_message("p1", project.root, "s-autopilot", "hi", "op-m3")
        assert _wait_until(lambda: len(seen_opts) == 3, timeout=5.0)
        assert seen_opts[-1]["permission_mode"] == "auto"
    finally:
        runtime.close()
