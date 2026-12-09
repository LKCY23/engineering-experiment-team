#!/usr/bin/env python3
"""Fallback approval & question bridge of the status tool (docs/status.md, Section 3.2).

Registered after `autopilot_guard.py` on `PermissionRequest` and `PreToolUse`
(`AskUserQuestion|mcp__ccd_turn__wrap_up`). In `manual` mode, when the status tool is turned on
for the project and a local status server runs on `127.0.0.1`, it forwards desktop-started
permission requests and questions to `/api/internal/wait` and blocks up to 540 seconds.

In `autopilot`, when the status tool is off, when no server answers, or on timeout / `fallback_local`,
it exits `0` immediately with empty stdout so nothing delays ordinary work and Claude Code falls
back to its native local prompt. Python 3.12 standard library only.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.exit(0)

# A deployed file compiles nothing into the project.
sys.dont_write_bytecode = True

_HERE = os.path.dirname(os.path.abspath(__file__))
for _folder in (os.path.join(_HERE, os.pardir, os.pardir, "team"), os.path.join(_HERE, os.pardir, "tools")):
    if os.path.isfile(os.path.join(_folder, "teamlib.py")):
        sys.path.insert(0, os.path.abspath(_folder))
        break

import json  # noqa: E402
import urllib.error  # noqa: E402
import urllib.request  # noqa: E402
from pathlib import Path  # noqa: E402

import authorlib  # noqa: E402
import teamlib  # noqa: E402

WAIT_TIMEOUT = 540  # seconds to wait for a dashboard decision before falling back to the native prompt


def _status_home():
    return Path(os.environ.get("TEAM_STATUS_HOME") or "~/.claude/team-status").expanduser()


def _server_endpoint():
    home = _status_home()
    try:
        info = json.loads((home / "server.json").read_text(encoding="utf-8"))
        port = int(info["port"])
        secret = (home / "bridge.secret").read_text(encoding="utf-8").strip()
    except (OSError, ValueError, KeyError, TypeError):
        return None, None
    return (port, secret) if port > 0 and secret else (None, None)


def bridge(hook_input):
    """Forward one desktop-started permission or question to the local status server, or return 0 silently."""
    event = hook_input.get("hook_event_name") or ""
    if event not in ("PermissionRequest", "PreToolUse"):
        return 0
    root = teamlib.project_root(hook_input.get("cwd") or os.getcwd())
    if root is None:
        return 0
    if os.environ.get("TEAM_CLI_TUI") == "1" or teamlib.bus_host(root).get("driver") == "tui":
        return 0
    if not (teamlib.common_dir(root) / teamlib.STATUS_FOLDER).is_dir():
        return 0
    role, task = teamlib.role_of(root, hook_input)
    if not role:
        return 0
    mode = authorlib.mode(root)
    if mode.autopilot:
        # `autopilot_guard.py` handles autopilot; the only exception is an unread end-words question in the Coordinator.
        if event == "PermissionRequest" or not (mode.unread and role == "coordinator"):
            return 0
    tool_name = str(hook_input.get("tool_name") or "")
    tool_input = hook_input.get("tool_input") if isinstance(hook_input.get("tool_input"), dict) else {}
    if event == "PreToolUse" and tool_name == "mcp__ccd_turn__wrap_up" and not tool_input.get("ask"):
        return 0  # closing recap box without a question never blocks

    port, secret = _server_endpoint()
    if not port or not secret:
        return 0

    try:
        pmap = teamlib.ProjectMap.load(root)
        label = pmap.data.get("project_label") or Path(teamlib.main_folder(root)).name
    except Exception:  # noqa: BLE001
        label = Path(root).name

    payload = {
        "root": str(teamlib.main_folder(root)),
        "project": label,
        "session_id": str(hook_input.get("session_id") or ""),
        "role": role,
        "task": None if task == "records" else task,
        "event_name": event,
        "tool_name": tool_name,
        "tool_input": tool_input,
        "tool_use_id": str(hook_input.get("tool_use_id") or ""),
        "timeout": WAIT_TIMEOUT,
    }
    req = urllib.request.Request(
        "http://127.0.0.1:%d/api/internal/wait" % port,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Team-Bridge": secret},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=WAIT_TIMEOUT + 5) as resp:
            answer = json.loads(resp.read().decode("utf-8"))
    except (OSError, urllib.error.URLError, ValueError):
        return 0

    if not isinstance(answer, dict):
        return 0
    decision = answer.get("decision")
    if not decision or decision == "fallback_local":
        return 0

    if event == "PermissionRequest":
        if decision in ("allow", "allow_session"):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PermissionRequest",
                "decision": {"behavior": "allow"},
            }}, ensure_ascii=False))
            return 0
        if decision == "deny":
            msg = answer.get("message") or "Denied by the author on the dashboard."
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PermissionRequest",
                "decision": {"behavior": "deny", "message": msg},
            }}, ensure_ascii=False))
            return 0
        return 0

    # PreToolUse (AskUserQuestion or mcp__ccd_turn__wrap_up)
    if tool_name == "mcp__ccd_turn__wrap_up" and decision == "wrap_up_answer":
        reply = str(answer.get("answer") or "").strip()
        if reply:
            sys.stderr.write("[Author via Dashboard] The author answered your question: %s. Proceed accordingly.\n" % reply)
            return 2
        return 0

    if decision in ("allow", "allow_session", "answered") and isinstance(answer.get("updated_input"), dict):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "allow",
            "updatedInput": answer["updated_input"],
        }}, ensure_ascii=False))
        return 0
    if decision == "deny":
        msg = answer.get("message") or "Denied by the author on the dashboard."
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": msg,
        }}, ensure_ascii=False))
        return 0
    return 0


def main():
    hook_input = teamlib.read_hook_input()
    return bridge(hook_input)


if __name__ == "__main__":
    try:
        code = main()
    except Exception:  # noqa: BLE001 - a bridge failure must silently fall back to the local prompt
        code = 0
    sys.exit(code)
