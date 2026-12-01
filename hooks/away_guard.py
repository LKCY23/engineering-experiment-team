#!/usr/bin/env python3
"""Away guard of the Engineering Experiment Team: no session of a role waits for an author who is away.

It runs before a question to the author and when Claude Code asks for a permission. While the author is away it refuses
both in a role's session, so that the session puts the matter on the author's list and goes on with other work
(docs/commands-and-modes.md, Section 6). While the Coordinator is still to read the author's words on the end of the
mode, the author is there, and it may ask.

It reads Claude Code's hook input on standard input.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team away guard] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
                     % (sys.version_info[0], sys.version_info[1], sys.executable))
    sys.exit(2)

# A deployed file compiles nothing into the project: Python would leave `__pycache__/` beside
# `teamlib.py`, an untracked file inside the team's own folder.
sys.dont_write_bytecode = True

_HERE = os.path.dirname(os.path.abspath(__file__))
for _folder in (os.path.join(_HERE, os.pardir, os.pardir, "team"), os.path.join(_HERE, os.pardir, "tools")):
    if os.path.isfile(os.path.join(_folder, "teamlib.py")):
        sys.path.insert(0, os.path.abspath(_folder))
        break

import json  # noqa: E402

import authorlib  # noqa: E402
import teamlib  # noqa: E402
from teamlib import Refusal  # noqa: E402

SAID = ("the author is away and answers nothing now. Put it on the author's list, through the Coordinator, with what it "
        "blocks, and go on with work that does not need it")


def decide(hook_input):
    root = teamlib.project_root(hook_input.get("cwd") or os.getcwd())
    if root is None:
        return
    role, _ = teamlib.role_of(root, hook_input)
    mode = authorlib.mode(root)
    if not role or not mode.away:
        return
    if hook_input.get("hook_event_name") == "PermissionRequest":
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {
            "behavior": "deny", "message": "[team away guard] " + SAID + ". The call is not sent again in another form"}}}))
        return
    if mode.unread and role == "coordinator":
        return
    raise Refusal(SAID)


if __name__ == "__main__":
    sys.exit(teamlib.run_guard(decide, "away guard"))
