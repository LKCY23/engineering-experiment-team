#!/usr/bin/env python3
"""Worker guard of the Engineering Experiment Team: a hook that runs before a worker is started.

A role's session starts workers of its own kind only, and a worker starts none
(docs/DESIGN.md, Section 5.7). A worker of another role's kind would follow another
role's file inside this session, and the work of two roles would be done by one.

The guards give such a worker no rights of that role in any case: they judge every
call by the role its session set. This hook refuses the start, so that the session
reads why at once.

It reads Claude Code's hook input on standard input. To refuse, it writes the
reason to standard error and exits with code 2; to allow, it exits with 0.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team worker guard] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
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

import teamlib  # noqa: E402
from teamlib import Refusal  # noqa: E402


def decide(hook_input):
    root = teamlib.project_root(hook_input.get("cwd") or os.getcwd())
    if root is None:
        return  # not a project of the team
    role, _ = teamlib.role_of(root, hook_input)
    if role and hook_input.get("agent_id"):
        raise Refusal("a worker starts no workers. Say in your report what is still to be done; your role's "
                      "session decides whether it starts another worker")
    kind = (hook_input.get("tool_input") or {}).get("subagent_type")
    why = teamlib.not_its_kind(role, kind)
    if why:
        raise Refusal("this would start " + why)


if __name__ == "__main__":
    sys.exit(teamlib.run_guard(decide, "worker guard"))
