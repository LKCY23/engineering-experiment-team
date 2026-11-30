#!/usr/bin/env python3
"""Worker guard of the Engineering Experiment Team: a hook that runs before a worker is started.

A role's session starts workers of its own kind only, a worker starts none, and a
worker that writes is started only where the task's brief allows it (docs/DESIGN.md,
Section 5.7). A worker of another role's kind would follow another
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
    role, task = teamlib.role_of(root, hook_input)
    if role and hook_input.get("agent_id"):
        raise Refusal("a worker starts no workers. Say in your report what is still to be done; your role's "
                      "session decides whether it starts another worker")
    tool_input = hook_input.get("tool_input") or {}
    why = teamlib.not_its_kind(role, tool_input.get("subagent_type"))
    if why:
        raise Refusal("this would start " + why)
    if role and tool_input.get("isolation") == "worktree":
        a_writing_worker(root, hook_input, role, task)


def a_writing_worker(root, hook_input, role, task):
    """The scheduling rule: work runs in parallel only where the task's brief turns it on (docs/DESIGN.md, Section 5.7)."""
    pmap = teamlib.ProjectMap.load(root)
    allowed, why = teamlib.writers_allowed(root, pmap, role, task)
    if not allowed:
        raise Refusal("a worker in a worktree of its own is a writing worker, and %s. Do the piece in your session. "
                      "If the task needs parallel pieces, tell the Coordinator: it is turned on in the brief, under "
                      "`workers`. A worker that only reads or checks is started without `isolation`" % why)
    # A file that git does not track yet is work as well. The folder of workers' worktrees is none, ignored or not.
    changed = [line for line in teamlib.git(root, "status", "--porcelain", check=False).split("\n")
               if line and not line[3:].startswith(".claude/worktrees/")]
    if changed:
        raise Refusal("this worktree holds uncommitted changes, which a worker in a worktree of its own would not "
                      "see: it starts from your branch's last commit. Commit your work first, new files as well:\n"
                      + "\n".join("  " + line for line in changed[:10]))
    with teamlib.one_start_at_a_time(root):
        running = [record for record in teamlib.workers_of(root)
                   if record.get("worktree") and record.get("task") == task and not record.get("ended")]
        starting = teamlib.starts_passed(root, task)
        count = len(running) + len(starting)
        if count >= allowed:
            raise Refusal("the brief of %s allows %d writing worker%s, and %d %s not ended%s (`python3 .claude/team/check.py "
                          "--workers` lists them). Wait for one to end, or do the piece in your session"
                          % (task, allowed, "" if allowed == 1 else "s", count, "is" if count == 1 else "are",
                             ", %d of them just being started" % len(starting) if starting else ""))
        teamlib.pass_start(root, task)


if __name__ == "__main__":
    sys.exit(teamlib.run_guard(decide, "worker guard"))
