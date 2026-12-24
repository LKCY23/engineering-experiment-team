#!/usr/bin/env python3
"""Worker guard of the Engineering Experiment Team: a hook that runs before a worker is started.

A role's session starts workers of its own kind only, a worker starts none, and a
worker that writes is started only where the task's brief allows it, within the limit
that the author sets (docs/DESIGN.md, Section 5.7). A worker of another role's kind would follow another
role's file inside this session, and the work of two roles would be done by one.

Nor does a role's session make a teammate of Claude Code's own agent teams: a teammate is another whole session, which has no
role, no brief and no slot, and which nobody reviews.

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

import slots  # noqa: E402
import teamlib  # noqa: E402
from teamlib import Refusal  # noqa: E402


def makes_a_teammate(hook_input):
    """Whether a call belongs to Claude Code's own agent teams. The command line turns them off for the team's sessions; the app
    has no setting that wins over the author's own, and there a worker with a name would be a teammate."""
    tool, tool_input = hook_input.get("tool_name") or "", hook_input.get("tool_input") or {}
    if tool.startswith("Team") or tool_input.get("team_name"):
        return True
    on = str(os.environ.get("CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS") or "0").strip().lower() not in ("0", "false", "no", "off")
    return bool(on and tool_input.get("name"))


def decide(hook_input):
    root = slots.project_of(hook_input)
    if root is None:
        return  # not a project of the team
    if slots.ordinary(root, hook_input):
        return  # its workers are its own
    role, task = teamlib.role_of(root, hook_input)
    if role and hook_input.get("agent_id"):
        raise Refusal("a worker starts no workers. Say in your report what is still to be done; your role's "
                      "session decides whether it starts another worker")
    started = slots.started_as(hook_input)
    problem = slots.standing(root, hook_input.get("session_id", ""), started)
    if role is None and problem and (started or makes_a_teammate(hook_input)):
        raise Refusal(problem)  # of a session that has set no role yet, a worker's own calls would look like an ordinary session's
    if role and makes_a_teammate(hook_input):
        raise Refusal("this would use Claude Code's own agent teams, and no role does. A teammate has no role, no brief and no slot. For "
                      "wide reading start a worker of your own kind, without `name` and `team_name`; work for another role goes through "
                      "the Coordinator")
    tool_input = hook_input.get("tool_input") or {}
    writes, kind = tool_input.get("isolation") == "worktree", tool_input.get("subagent_type")
    if writes or teamlib.bare(kind) in teamlib.ROLES:  # a worker that only reads is open to a session that may only read
        if problem:
            raise Refusal(problem)
    why = teamlib.not_its_kind(role, kind)
    if why:
        raise Refusal("this would start " + why)
    if role and writes:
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
    running = [record for record in teamlib.workers_of(root)
               if record.get("worktree") and record.get("task") == task and not record.get("ended")]
    if len(running) >= allowed:
        raise Refusal("the brief of %s allows %d writing worker%s, and %d %s not ended (`%s "
                      "--workers` lists them). Wait for one to end, or do the piece in your session"
                      % (task, allowed, "" if allowed == 1 else "s", len(running), "is" if len(running) == 1 else "are", teamlib.call_of("check", root)))


if __name__ == "__main__":
    sys.exit(teamlib.run_guard(decide, "worker guard"))
