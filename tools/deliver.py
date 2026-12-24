#!/usr/bin/env python3
"""The Coordinator's command that brings a pull request of the team to the default branch (docs/task-workflow.md, Section 13.4).

    deliver.py <pull request> --head <commit>     checks it, merges it at exactly this commit, and compares what landed
    deliver.py --audit                            looks for tasks that were merged without a delivery

It is run as a call of its own, as `python3 .claude/team/deliver.py 14 --head <the whole commit>`: the command guard reads
the number and the commit in it and gives this session one ticket for them, which is taken here before anything else.

Exit codes: 0 delivered, or nothing uncertified; 3 a check has not finished, so run it again then; 2 refused, and nothing was
merged; 4 merged, and uncertified: tell the author; 1 a wrong call.
"""
from __future__ import annotations

import os
import re
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team deliver] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
                     % (sys.version_info[0], sys.version_info[1], sys.executable))
    sys.exit(2)

# A deployed file compiles nothing into the project: Python would leave `__pycache__/` beside
# `teamlib.py`, an untracked file inside the team's own folder.
sys.dont_write_bytecode = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import authorlib  # noqa: E402
import delivery  # noqa: E402
import teamlib  # noqa: E402

DELIVERED, WRONG_CALL, REFUSED, PENDING, UNCERTIFIED = 0, 1, 2, 3, 4


def audit(root):
    found = delivery.audit(root)
    if not found:
        print("Every task that was merged was delivered by the team, or accepted by the author.")
        return DELIVERED
    print("Merged without a delivery that can be certified:")
    for task, entry in sorted(found.items()):
        print("- %s, %s at %s: %s. The author accepts it with `%s`" % (
            task, "PR %d" % entry["pr"] if entry["pr"] else "pushed", entry["commit"][:7], entry["problem"], authorlib.to_accept(task, entry)))
    print("Put each on the author's list. Tasks that name one as an input wait until then.")
    return UNCERTIFIED


def main(arguments):
    root = teamlib.project_root(os.getcwd())
    if root is None:
        sys.stderr.write("this folder is not inside a project of the team: no team/project.json above it\n")
        return REFUSED
    try:
        if arguments == ["--audit"]:
            return audit(root)
        if len(arguments) != 3 or not arguments[0].isdigit() or arguments[1] != "--head" or not re.fullmatch(r"[0-9a-f]{40}", arguments[2]):
            sys.stderr.write("usage: deliver.py <pull request> --head <the whole commit, 40 characters>, or deliver.py --audit\n")
            return WRONG_CALL
        outcome = delivery.deliver_with_ticket(root, int(arguments[0]), arguments[2])
    except delivery.Pending as why:
        sys.stderr.write("Not delivered yet: %s. Nothing was merged. Wait for it with `gh pr checks %s --watch`, then run this again\n"
                         % (why, arguments[0]))
        return PENDING
    except (teamlib.TeamError, teamlib.Refusal) as why:
        sys.stderr.write("NOT delivered: %s. Nothing was merged\n" % str(why).rstrip("."))
        return REFUSED
    print(outcome.line() + ".")
    return DELIVERED if outcome.certified else UNCERTIFIED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
