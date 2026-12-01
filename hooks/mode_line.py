#!/usr/bin/env python3
"""Mode hook of the Engineering Experiment Team: tells a role's session, at each turn, what mode the project is in.

It prints nothing while the author is here, except once after the author has come back, and what the author typed
elsewhere that the Coordinator still has to enter. It refuses nothing, and whatever goes wrong, it prints nothing.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team mode line] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
                     % (sys.version_info[0], sys.version_info[1], sys.executable))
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

import authorlib  # noqa: E402
import teamlib  # noqa: E402


def to_enter(root, pmap):
    """What the author typed that is not in the delegations file of `records` yet."""
    path = pmap.path("delegations")
    text = teamlib.show(root, pmap.remote + "/records", path) or teamlib.show(root, pmap.default_ref(), path) or ""
    entries, found = teamlib.delegations(text), []
    for number, entry in entries.items():
        if entry["fields"].get("Status", "").startswith("proposed") and \
                authorlib.approved(root, teamlib.delegation_text(number, entry)):
            found.append("%s is approved: set its status to `in force`" % number)
    wanted = authorlib.workers(root)
    if wanted is not None and not any(
            entry["title"] == teamlib.WORKER_DELEGATION and entry["fields"].get("Status", "").startswith("in force")
            and entry["fields"].get("Limit", "").strip() == str(wanted) for entry in entries.values()):
        found.append("the author set the limit of writing workers to %d: write its entry" % wanted)
    return found


def main():
    hook_input = teamlib.read_hook_input()
    root = teamlib.project_root(hook_input.get("cwd") or os.getcwd())
    if root is None:
        return
    role, _ = teamlib.role_of(root, hook_input)
    if not role:
        return
    mode, session = authorlib.mode(root), hook_input.get("session_id", "")
    lines = []
    if mode.away:
        lines.append("[Engineering Experiment Team] The mode: %s. Ask the author nothing; what is theirs goes on their list, "
                     "through the Coordinator." % mode.line())
    elif authorlib.was_told_away(root, session):
        lines.append("[Engineering Experiment Team] The author is here again. Questions go to them as before, through the "
                     "Coordinator.")
    authorlib.tell(root, session, mode.away)
    if role == "coordinator":
        lines += ["[Engineering Experiment Team] To enter: " + line for line in to_enter(root, teamlib.ProjectMap.load(root))]
    if lines:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "\n".join(lines)}},
                         ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - this hook informs; it must never stand in the way
        sys.stderr.write("[team mode line] nothing was printed: %s: %s\n" % (type(error).__name__, error))
    sys.exit(0)
