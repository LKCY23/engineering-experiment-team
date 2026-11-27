#!/usr/bin/env python3
"""The check tool of the Engineering Experiment Team: `team check`.

    check.py                                 the checks of the whole project
    check.py --task <id>                     the eight checks of one task
    check.py --task <id> --pr-body           print the body of the task's pull request
    check.py --ci                            the team-check job of CI
    check.py --leave [--lessons-sent]        the leave check before a worktree is closed
    check.py --launch <task id>              find and confirm the commit a run is launched at
    check.py --reserved-merges <stage>       the stage's merges that touched a reserved path
    check.py --lessons <role>                print the lessons in effect for a role
    check.py --learning-report [--stage N]   the measures of learning
    check.py --request <id> --issue-body     print the issue part of an approved request

Exit codes: 0 everything passes; 2 a check fails; 1 a wrong call.
A failed check is named by its number in the design (docs/DESIGN.md, Section 11.3).
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team check] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
                     % (sys.version_info[0], sys.version_info[1], sys.executable))
    sys.exit(2)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import argparse  # noqa: E402

import teamlib  # noqa: E402


class Project:
    """The worktree the tool was started in, with its map."""

    def __init__(self, folder):
        root = teamlib.project_root(folder)
        if root is None:
            raise teamlib.TeamError("this folder is not inside a project of the team: no team/project.json above it")
        self.root = root
        self.pmap = teamlib.ProjectMap.load(root)


# ---------------------------------------------------------------------------
# --lessons


def command_lessons(project, role):
    if role not in teamlib.ROLES:
        sys.stderr.write("%r is not a role of the team. The roles are: %s\n" % (role, ", ".join(teamlib.ROLES)))
        return 1
    text = teamlib.lessons_in_effect(project.root, project.pmap, role)
    if text:
        sys.stdout.write(text)
    return 0


# ---------------------------------------------------------------------------


def parser():
    parse = argparse.ArgumentParser(prog="check.py", description="The check tool of the Engineering Experiment Team.",
                                    add_help=True)
    parse.add_argument("--lessons", metavar="ROLE")
    return parse


def main(arguments):
    options = parser().parse_args(arguments)
    try:
        project = Project(os.getcwd())
        if options.lessons:
            return command_lessons(project, options.lessons)
    except teamlib.TeamError as error:
        sys.stderr.write("[team check] " + str(error) + "\n")
        return 2
    sys.stderr.write("[team check] this command is not built yet\n")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
