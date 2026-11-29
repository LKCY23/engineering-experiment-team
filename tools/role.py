#!/usr/bin/env python3
"""Says which role a session works as: `role.py set <role> <task id>`.

The role belongs to the session, not to the folder. The command guard sees this
command before it runs and records the role under the session's id; this script
confirms that it did, and prints the role's lessons (docs/task-workflow.md,
Section 3; docs/learning.md, Section 9).

Exit codes: 0 the role is set; 2 it is not; 1 a wrong call.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team role] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
                     % (sys.version_info[0], sys.version_info[1], sys.executable))
    sys.exit(2)

# A deployed file compiles nothing into the project: Python would leave `__pycache__/` beside
# `teamlib.py`, an untracked file inside the team's own folder.
sys.dont_write_bytecode = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import time  # noqa: E402

import teamlib  # noqa: E402

FRESH_SECONDS = 120


def main(arguments):
    if len(arguments) != 3 or arguments[0] != "set":
        sys.stderr.write("usage: role.py set <role> <task id>\n")
        return 1
    _, role, task = arguments
    if role not in teamlib.ROLES:
        sys.stderr.write("%r is not a role of the team. The roles are: %s\n" % (role, ", ".join(teamlib.ROLES)))
        return 1
    root = teamlib.project_root(os.getcwd())
    if root is None:
        sys.stderr.write("this folder is not inside a project of the team: no team/project.json above it\n")
        return 2
    try:
        pmap = teamlib.ProjectMap.load(root)
        marker = teamlib.last_marker(root)
    except teamlib.TeamError as error:
        sys.stderr.write(str(error) + "\n")
        return 2
    recorded = (marker is not None and marker.get("role") == role and marker.get("task") == task
                and time.time() - marker.get("set", 0) <= FRESH_SECONDS)
    if not recorded:
        sys.stderr.write(
            "The role was NOT set. The command guard records a role when it sees this command, and it did not: "
            "the team's hooks are not active in this session, or it refused the command. "
            "Without a role the guards treat this session as one outside the team.\n")
        return 2
    # The guard that saw this command may be the main folder's older copy, which does not compare the two.
    unlike = teamlib.unlike_the_main_folder(root)
    if unlike:
        sys.stderr.write("Do no work as %s: %s.\n" % (role, unlike))
        return 2
    print("Role set: %s · task %s" % (role, task))
    lessons = teamlib.lessons_in_effect(root, pmap, role)
    print()
    print(lessons if lessons else "No lessons in effect for this role.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
