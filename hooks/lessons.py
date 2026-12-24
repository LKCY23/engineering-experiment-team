#!/usr/bin/env python3
"""Lessons hook of the Engineering Experiment Team.

It puts a role's lessons into the context: for a session after compaction and when
it resumes, and for a worker at its start (docs/learning.md, Section 9). The lessons
are read from the default branch, and nothing is printed when learning is off.

It never refuses anything, and it never stops a session: whatever goes wrong, it
prints nothing and exits with 0.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team lessons] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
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

import slots  # noqa: E402
import teamlib  # noqa: E402

NO_ROLE = ("[Engineering Experiment Team] This session has set no team role. That is right for the author's own "
           "sessions. A session that works as a role of the team runs "
           "`%s set <role> <task id>` before anything else.")


def for_a_worker(hook_input, root, pmap):
    role = teamlib.bare(hook_input.get("agent_type"))
    if role not in teamlib.ROLES:
        return
    text = teamlib.lessons_in_effect(root, pmap, role)
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": text}}))


def for_a_session(hook_input, root, pmap):
    role, task = teamlib.role_of(root, hook_input)
    if role is None:
        if slots.started_as(hook_input):
            return  # it is no session of the author's, and `mode_line.py` says what it does first
        print(NO_ROLE % teamlib.call_of("role", root))
        return
    print("[Engineering Experiment Team] You work in this session as the %s%s. The skill `%steam-protocol` holds "
          "the procedure." % (role, ", on the task " + task if task and task != "records" else "",
                             teamlib.PLUGIN + ":" if teamlib.as_plugin() else ""))
    text = teamlib.lessons_in_effect(root, pmap, role)
    if text:
        print()
        print(text)


def main():
    hook_input = teamlib.read_hook_input()
    root = slots.project_of(hook_input)
    if root is None or slots.ordinary(root, hook_input):
        return  # one word at its start is enough for a session that has the plugin and no role (`mode_line.py`)
    pmap = teamlib.ProjectMap.load(root)
    if hook_input.get("hook_event_name") == "SubagentStart":
        for_a_worker(hook_input, root, pmap)
    else:
        for_a_session(hook_input, root, pmap)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - this hook informs; it must never stand in the way
        sys.stderr.write("[team lessons] no lessons were printed: %s: %s\n" % (type(error).__name__, error))
    sys.exit(0)
