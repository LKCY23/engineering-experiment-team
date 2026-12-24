#!/usr/bin/env python3
"""Status recorder of the Engineering Experiment Team: a hook that writes down what a session is doing.

The status tool shows the author, on one page, what each role's session does right now:
working, waiting for the author, idle or ended (docs/status.md). This hook is where that
comes from. At a few events of a session it appends one line to a file in the project's
git folder, which every worktree of the project shares, and it keeps the session's newest
last message beside it.

It is off until the author turns the status tool on for the project: it writes only where
the folder `team-status` exists. It decides nothing and nothing reads it to decide: it never
refuses, never waits and uses no network, and whatever goes wrong it exits with 0.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.exit(0)

# A deployed file compiles nothing into the project: Python would leave `__pycache__/` beside
# `teamlib.py`, an untracked file inside the team's own folder.
sys.dont_write_bytecode = True

_HERE = os.path.dirname(os.path.abspath(__file__))
for _folder in (os.path.join(_HERE, os.pardir, os.pardir, "team"), os.path.join(_HERE, os.pardir, "tools")):
    if os.path.isfile(os.path.join(_folder, "teamlib.py")):
        sys.path.insert(0, os.path.abspath(_folder))
        break

import json  # noqa: E402
import re  # noqa: E402
import time  # noqa: E402

FOLDER = "team-status"   # in the git folder that all worktrees share, beside the role markers
EVENTS = "events.jsonl"
LAST = "last"            # last/<session id>.txt: the newest last message of a session, whole
SESSIONS = "sessions"    # sessions/<session id>.json: native transcript_path and cwd index (1.0)
LINE_LIMIT = 3500        # one append below the size that the system writes in one piece, so lines never mix
LAST_LIMIT = 64 * 1024   # a last message is cut here

# What is kept of each event, beside its time, its name, the session and the worker.
KEPT = {
    "SessionStart": ("source",),
    "UserPromptSubmit": ("session_title",),
    "PostToolBatch": (),
    "PermissionRequest": ("tool_name",),
    "Notification": ("notification_type", "message"),
    "Stop": (),
    "StopFailure": (),
    "SubagentStart": (),
    "SubagentStop": (),
    "SessionEnd": ("reason",),
}


def first_line(text, limit=200):
    for line in str(text).split("\n"):
        line = line.strip()
        if line:
            return line[:limit]
    return ""


def record(hook_input, folder):
    """Write one event of a session into the status folder of its project."""
    import teamlib
    event = hook_input.get("hook_event_name")
    session = str(hook_input.get("session_id") or "")
    if event not in KEPT or not session:
        return
    line = {"at": round(time.time(), 3), "event": event, "session": session, "cwd": hook_input.get("cwd")}
    if hook_input.get("agent_id"):
        line["agent"] = hook_input["agent_id"]
        line["agent_type"] = teamlib.bare(hook_input.get("agent_type"))
    for key in KEPT[event]:
        if hook_input.get(key) not in (None, ""):
            line[key] = str(hook_input[key])[:300]
    if hook_input.get("transcript_path"):
        sessions_dir = folder / SESSIONS
        sessions_dir.mkdir(exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session)
        meta = {
            "session_id": session,
            "transcript_path": str(hook_input["transcript_path"]),
            "cwd": hook_input.get("cwd"),
            "updated_at": round(time.time(), 3),
        }
        partial = sessions_dir / (safe + ".json.partial")
        partial.write_text(json.dumps(meta, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(partial, sessions_dir / (safe + ".json"))
    if event == "Stop":
        said = str(hook_input.get("last_assistant_message") or "")
        line["text"] = first_line(said)
        line["background"] = len(hook_input.get("background_tasks") or [])
        if said:
            last = folder / LAST
            last.mkdir(exist_ok=True)
            cut = said.encode("utf-8")[:LAST_LIMIT].decode("utf-8", "ignore")
            (last / (re.sub(r"[^A-Za-z0-9_.-]", "_", session) + ".txt")).write_text(cut, encoding="utf-8")
    text = json.dumps(line, ensure_ascii=False)
    if len(text.encode("utf-8")) > LINE_LIMIT:
        line.pop("message", None)
        line["text"] = line.get("text", "")[:80]
        text = json.dumps(line, ensure_ascii=False)
    with open(folder / EVENTS, "a", encoding="utf-8") as out:
        out.write(text + "\n")


def main():
    import teamlib
    hook_input = teamlib.read_hook_input()
    root = teamlib.project_root(hook_input.get("cwd") or os.getcwd())
    if root is None:
        return  # not a project of the team
    if hook_input.get("hook_event_name") == "SessionEnd" and not hook_input.get("agent_id"):
        try:
            import slots
            slots.note_end(root, str(hook_input.get("session_id") or ""))
        except Exception:  # noqa: BLE001, S110 - the slot is then freed by hand, and the event is recorded all the same
            pass
    if teamlib.as_plugin():
        import slots
        if slots.ordinary(root, hook_input):
            return  # it is none of the team's: what it does is on no page
    folder = teamlib.common_dir(root) / FOLDER
    if not folder.is_dir():
        return  # the author has not turned the status tool on for this project
    record(hook_input, folder)


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - a recorder that fails must never be felt by a session
        pass
    sys.exit(0)
