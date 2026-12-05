"""Offline tests for `status/server/broker.py` (docs/status.md, Section 4.4)."""
from __future__ import annotations

import asyncio
import sys
import threading
import time

import pytest

import spec

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402
from status.server.broker import ApprovalBroker, PermissionResultAllow, PermissionResultDeny  # noqa: E402


def test_sdk_permission_allow_deny_allow_session_and_oversize_input(project):
    broker = ApprovalBroker()

    # >100 KB input is rejected without waiting
    huge_res = asyncio.run(broker.await_sdk_approval(
        "p1", project.root, "s1", "developer", "S1-T2", "Bash", {"command": "x" * (110 * 1024)},
    ))
    assert isinstance(huge_res, PermissionResultDeny) and "100 KB" in huge_res.message

    # allow_tools short-circuits permissions
    fast = asyncio.run(broker.await_sdk_approval(
        "p1", project.root, "s1", "developer", "S1-T2", "Bash", {"command": "pytest"}, allow_tools={"Bash"},
    ))
    assert isinstance(fast, PermissionResultAllow)

    # Async approval resolved from another thread
    allowed_tools = set()

    async def run_wait():
        return await broker.await_sdk_approval(
            "p1", project.root, "s1", "developer", "S1-T2", "Bash",
            {"command": "uv run pytest"}, tool_use_id="tu-1", operation_id="op-1",
        )

    def resolver():
        for _ in range(50):
            pending = broker.pending_for_project(project.root)
            if pending:
                broker.resolve(
                    "p1", pending[0]["id"], "allow_session",
                    session_allow_callback=lambda r, s, t: allowed_tools.add((s, t)),
                )
                return
            time.sleep(0.02)

    t = threading.Thread(target=resolver)
    t.start()
    result = asyncio.run(run_wait())
    t.join(timeout=5)
    assert isinstance(result, PermissionResultAllow)
    assert result.updated_input == {"command": "uv run pytest"}
    assert ("s1", "Bash") in allowed_tools
    assert authorlib.commands(project.root)[-1]["via"] == "dashboard"


def test_ask_user_question_validates_keys_and_returns_updated_input(project):
    broker = ApprovalBroker()
    q_input = {
        "questions": [{
            "header": "Seeds",
            "question": "How many seeds should S1-T2 run?",
            "multiSelect": False,
            "options": [{"label": "5 seeds", "description": "fast"}, {"label": "10 seeds", "description": "full"}],
        }]
    }
    out = {}

    def waiter():
        out["res"] = broker.wait_bridge_approval({
            "root": str(project.root), "project": "p1", "session_id": "s2", "role": "experimenter",
            "task": "S1-T2", "event_name": "PreToolUse", "tool_name": "AskUserQuestion",
            "tool_input": q_input, "tool_use_id": "tu-q1", "timeout": 5,
        })

    t = threading.Thread(target=waiter)
    t.start()
    pending = []
    for _ in range(50):
        pending = broker.pending_for_project(project.root)
        if pending:
            break
        time.sleep(0.02)
    assert len(pending) == 1
    aid = pending[0]["id"]

    with pytest.raises(ValueError, match="unknown question key"):
        broker.resolve("p1", aid, "allow", answers={"Wrong question?": "5 seeds"})

    broker.resolve("p1", aid, "allow", answers={"How many seeds should S1-T2 run?": "10 seeds"})
    t.join(timeout=5)
    assert out["res"]["decision"] == "allow"
    assert out["res"]["updated_input"]["answers"] == {"How many seeds should S1-T2 run?": "10 seeds"}

    # Re-resolving raises ValueError ("already resolved")
    with pytest.raises(ValueError, match="already resolved"):
        broker.resolve("p1", aid, "deny")


def test_wrap_up_answer_and_close_fallback_local(project):
    broker = ApprovalBroker()
    out = {}

    def waiter():
        out["res"] = broker.wait_bridge_approval({
            "root": str(project.root), "project": "p1", "session_id": "s3", "role": "coordinator",
            "event_name": "PreToolUse", "tool_name": "mcp__ccd_turn__wrap_up",
            "tool_input": {"recap": "Stage 1 ready.", "ask": "Approve stage 1?"}, "timeout": 5,
        })

    t = threading.Thread(target=waiter)
    t.start()
    for _ in range(50):
        pending = broker.pending_for_project(project.root)
        if pending:
            broker.resolve("p1", pending[0]["id"], "allow", answers={"answer": "Yes, proceed."})
            break
        time.sleep(0.02)
    t.join(timeout=5)
    assert out["res"] == {"decision": "wrap_up_answer", "answer": "Yes, proceed."}

    # Closing broker expires waiters to fallback_local cleanly
    out2 = {}

    def waiter2():
        out2["res"] = broker.wait_bridge_approval({
            "root": str(project.root), "project": "p1", "session_id": "s4", "role": "developer",
            "event_name": "PermissionRequest", "tool_name": "Bash", "tool_input": {"command": "ls"}, "timeout": 30,
        })

    t2 = threading.Thread(target=waiter2)
    t2.start()
    for _ in range(50):
        if broker.pending_for_project(project.root):
            broker.close()
            break
        time.sleep(0.02)
    t2.join(timeout=5)
    assert out2["res"]["decision"] == "fallback_local"
