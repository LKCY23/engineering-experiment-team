"""From the lines the status recorder wrote to what each session is doing now (docs/status.md, Section 4)."""
from __future__ import annotations

import json
from pathlib import Path

EVENTS = "events.jsonl"
LAST = "last"
STALE_AFTER = 15 * 60          # seconds without a sign from a session that was working
TRIM_ABOVE = 1024 * 1024       # the events file is trimmed when it passes this size
KEPT_AFTER_TRIM = 2000         # lines

# The kinds of notification that mean "the session waits for the author".
ASKS = {"permission_prompt": "A permission", "agent_needs_input": "Your answer", "elicitation_dialog": "Your answer"}


def read_events(folder):
    """The recorder's lines, oldest first. A line that cannot be read is left out."""
    path = Path(folder) / EVENTS
    try:
        raw = path.read_text(encoding="utf-8")
    except (FileNotFoundError, OSError):
        return []
    found = []
    for line in raw.splitlines():
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("session") and data.get("event") and isinstance(data.get("at"), (int, float)):
            found.append(data)
    found.sort(key=lambda data: data["at"])
    if len(raw) > TRIM_ABOVE:
        trim(path, found)
    return found


def trim(path, events):
    """Keep the newest lines, and the first line of every session so that its start is not lost."""
    kept = {id(event) for event in events[-KEPT_AFTER_TRIM:]}
    first = {}
    for event in events:
        first.setdefault(event["session"], event)
    lines = [event for event in events if id(event) in kept or first[event["session"]] is event]
    temporary = path.with_suffix(".trim")
    temporary.write_text("".join(json.dumps(event, ensure_ascii=False) + "\n" for event in lines), encoding="utf-8")
    temporary.replace(path)


def new_session(session_id, at):
    return {"id": session_id, "state": "idle", "since": at, "seen": at, "title": None, "waiting_for": None,
            "text": "", "said_at": None, "workers": {}, "background": 0, "cwd": None}


def sessions(events, now):
    """Each session's state, read off its events in order: working, waiting, idle, failed, ended or stale."""
    found = {}
    for event in events:
        session = found.setdefault(event["session"], new_session(event["session"], event["at"]))
        name, at = event["event"], event["at"]
        session["seen"] = at
        session["cwd"] = event.get("cwd") or session["cwd"]

        def to(state, waiting_for=None):
            if session["state"] != state:
                session["since"] = at
            session["state"], session["waiting_for"] = state, waiting_for

        if name == "SubagentStart" and event.get("agent"):
            session["workers"][event["agent"]] = {"id": event["agent"], "kind": event.get("agent_type") or "", "since": at}
        elif name == "SubagentStop":
            session["workers"].pop(event.get("agent"), None)  # an end without a start is a helper of Claude Code's own
        elif event.get("agent"):
            # An event from inside a worker shows that the session lives, and says nothing of the session's own turn:
            # only a permission that the worker asks for, and its being given, change what the session shows.
            if name == "PermissionRequest":
                to("waiting", "A permission for its worker: " + str(event.get("tool_name") or "a tool"))
            elif name == "PostToolBatch" and session["state"] == "waiting":
                to("working")
        elif name == "SessionStart":
            to("idle")
            session["workers"] = {}
        elif name == "UserPromptSubmit":
            session["title"] = event.get("session_title") or session["title"]
            to("working")
        elif name == "PostToolBatch":
            to("working")
        elif name == "PermissionRequest":
            to("waiting", "A permission: " + str(event.get("tool_name") or "a tool"))
        elif name == "Notification":
            kind = event.get("notification_type")
            if kind in ASKS and session["state"] != "waiting":
                to("waiting", ASKS[kind])
        elif name == "Stop":
            session["text"], session["said_at"], session["background"] = event.get("text") or "", at, int(event.get("background") or 0)
            to("idle")
        elif name == "StopFailure":
            to("failed")
        elif name == "SessionEnd":
            to("ended")
            session["workers"] = {}
    for session in found.values():
        if session["state"] == "idle" and session["workers"]:
            session["state"] = "working"  # its turn ended, and a worker of its still runs: the role is at work
        if session["state"] == "working" and now - session["seen"] > STALE_AFTER:
            session["state"] = "stale"
    return found


def last_message(folder, session_id):
    """The whole newest last message of a session, as the recorder kept it."""
    import re
    path = Path(folder) / LAST / (re.sub(r"[^A-Za-z0-9_.-]", "_", session_id) + ".txt")
    try:
        return path.read_text(encoding="utf-8")
    except (FileNotFoundError, OSError):
        return ""


def happenings(events):
    """What is worth a line in the activity list, newest first: (time, session, kind, words)."""
    found = []
    for event in events:
        name, words, kind = event["event"], None, "said"
        if event.get("agent") and name != "SubagentStart":
            continue
        if name == "SessionStart":
            words, kind = ("took its session up again" if event.get("source") == "resume" else "started its session"), "started"
        elif name == "PermissionRequest":
            words, kind = "asked for a permission: " + str(event.get("tool_name") or "a tool"), "asked"
        elif name == "Notification" and event.get("notification_type") in ("agent_needs_input", "elicitation_dialog"):
            words, kind = "asked you a question", "asked"
        elif name == "Stop" and event.get("text"):
            words = "said: " + event["text"]
        elif name == "StopFailure":
            words, kind = "stopped on an error", "asked"
        elif name == "SubagentStart" and event.get("agent_type"):
            words, kind = "started a worker", "worker"
        elif name == "SessionEnd":
            words, kind = "ended its session", "started"
        if words:
            found.append({"at": event["at"], "session": event["session"], "kind": kind, "text": words})
    return found[::-1]
