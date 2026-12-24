"""Offline tests for `hooks/status_bridge.py` (docs/status.md, Section 3.2)."""
from __future__ import annotations

import json
import sys
import threading
import time

import fixtures
import spec

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402
import teamlib  # noqa: E402
from status.server import build, web  # noqa: E402
from status.server.broker import ApprovalBroker  # noqa: E402


def _setup_bridge_server(project, tmp_path, monkeypatch):
    status_home = tmp_path / "status_home"
    monkeypatch.setenv(web.HOME, str(status_home))
    web.Projects().add(project.root)
    page = tmp_path / "page"
    page.mkdir()
    (page / "index.html").write_text("<!doctype html>", encoding="utf-8")
    broker = ApprovalBroker()
    server = web.serve(port=0, token="secret", ask_github=False, page=page, reach="local", broker=broker)
    port = server.server_address[1]
    (status_home / "server.json").write_text(json.dumps({"pid": 1, "port": port, "reach": "local"}), encoding="utf-8")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, broker, status_home


def test_bridge_exits_silently_when_off_in_autopilot_no_server_or_plain_recap(project, tmp_path, monkeypatch):
    status_home = tmp_path / "status_home"
    monkeypatch.setenv(web.HOME, str(status_home))
    fixtures.hold(project.root, "s1", "developer", "S1-T2")

    # 1. Status tool off (no team-status dir) -> immediate exit 0
    done = project.hook("status_bridge.py", {"hook_event_name": "PermissionRequest", "session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "ls"}})
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")

    # 2. Turned on, but no server.json -> immediate exit 0
    build.status_folder(project.root).mkdir(exist_ok=True)
    done = project.hook("status_bridge.py", {"hook_event_name": "PermissionRequest", "session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "ls"}})
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")

    # 3. Autopilot mode -> immediate exit 0 even with a live server
    server, broker, _ = _setup_bridge_server(project, tmp_path, monkeypatch)
    try:
        authorlib.set_mode(project.root, {"mode": "autopilot", "since": int(time.time())})
        done = project.hook("status_bridge.py", {"hook_event_name": "PermissionRequest", "session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "ls"}})
        assert (done.returncode, done.stdout, done.stderr) == (0, "", "")

        # 4. Manual mode + closing wrap_up WITHOUT `ask` -> immediate exit 0
        authorlib.set_mode(project.root, {"mode": "manual", "since": int(time.time())})
        done = project.hook("status_bridge.py", {
            "hook_event_name": "PreToolUse", "session_id": "s1",
            "tool_name": "mcp__ccd_turn__wrap_up", "tool_input": {"recap": "All done."},
        })
        assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
        assert broker.pending_for_project(project.root) == []
    finally:
        broker.close()
        server.shutdown()
        server.server_close()


def test_bridge_forwards_permission_ask_user_question_and_wrap_up_end_to_end(project, tmp_path, monkeypatch):
    fixtures.hold(project.root, "s1", "developer", "S1-T2")
    server, broker, _ = _setup_bridge_server(project, tmp_path, monkeypatch)
    try:
        def resolve_next(decision, answers=None, message=""):
            def worker():
                for _ in range(100):
                    pending = broker.pending_for_project(project.root)
                    if pending:
                        broker.resolve("p1", pending[0]["id"], decision, answers=answers, message=message)
                        return
                    time.sleep(0.02)
            t = threading.Thread(target=worker)
            t.start()
            return t

        # 1. PermissionRequest allow
        t = resolve_next("allow")
        done = project.hook("status_bridge.py", {
            "hook_event_name": "PermissionRequest", "session_id": "s1",
            "tool_name": "Bash", "tool_input": {"command": "pytest -q"},
        })
        t.join(timeout=5)
        assert done.returncode == 0
        out = json.loads(done.stdout)
        assert out["hookSpecificOutput"]["decision"]["behavior"] == "allow"

        # 2. AskUserQuestion updatedInput
        q_input = {"questions": [{"header": "Seed", "question": "Use 5 seeds?", "multiSelect": False, "options": [{"label": "Yes", "description": ""}]}]}
        t = resolve_next("allow", answers={"Use 5 seeds?": "Yes"})
        done = project.hook("status_bridge.py", {
            "hook_event_name": "PreToolUse", "session_id": "s1",
            "tool_name": "AskUserQuestion", "tool_input": q_input,
        })
        t.join(timeout=5)
        assert done.returncode == 0
        out = json.loads(done.stdout)
        assert out["hookSpecificOutput"]["permissionDecision"] == "allow"
        assert out["hookSpecificOutput"]["updatedInput"]["answers"] == {"Use 5 seeds?": "Yes"}

        # 3. Desktop mcp__ccd_turn__wrap_up delivers exit(2) + [Author via Dashboard] on stderr
        t = resolve_next("allow", answers={"answer": "Run stage 2 next"})
        done = project.hook("status_bridge.py", {
            "hook_event_name": "PreToolUse", "session_id": "s1",
            "tool_name": "mcp__ccd_turn__wrap_up", "tool_input": {"recap": "Stage 1 done.", "ask": "What next?"},
        })
        t.join(timeout=5)
        assert done.returncode == 2
        assert "[Author via Dashboard]" in done.stderr and "Run stage 2 next" in done.stderr

        # 4. fallback_local exits 0 silently
        t = resolve_next("fallback_local")
        done = project.hook("status_bridge.py", {
            "hook_event_name": "PermissionRequest", "session_id": "s1",
            "tool_name": "Bash", "tool_input": {"command": "rm -rf build"},
        })
        t.join(timeout=5)
        assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
    finally:
        broker.close()
        server.shutdown()
        server.server_close()
