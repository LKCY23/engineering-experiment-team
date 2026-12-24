#!/usr/bin/env python3
"""Worker life of the Engineering Experiment Team: a hook that runs when a worker starts, when it hands its
report back, and when it ends.

A worker is a subagent that a role's session starts for a piece of its own task
(docs/DESIGN.md, Section 5.7). A session has a role marker, a role file and a leave
check; this hook gives a worker the same three things at the two moments the team
can see it.

At its start it records the worker: which session, role and task, and its worktree if
Claude Code made it one. It puts such a worktree on the worker's branch, cut from the
task's branch, so that the worker's first step already stands on it, and it puts the
worker's rules into its context, with the real names. At its end it keeps the worker's
report and records what git shows of its worktree: its branch, its last commit and what
is uncommitted. What a worker left is for its session to settle, which `check.py --workers`
shows it how to do; nothing is refused at a worker's end.

A worker's run ends in one of two ways. In the desktop app the worker hands its report back
with the tool `SubagentHandback`, and that call ends the run: the hook runs before it, as a
PreToolUse hook, and reads the report from the call. From the command line the worker simply
stops, and the hook runs as a SubagentStop hook, with the last message. In the app the last
message is empty by then (docs/dependencies.md, entry 66).

It never stands in the way: whatever goes wrong inside it is written to standard error,
and the worker goes on.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team worker life] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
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
import time  # noqa: E402

import teamlib  # noqa: E402

AGENT_BRANCH = "worktree-agent-"  # the branch Claude Code gives the worktree it makes for a subagent


def rules(record):
    """What a worker is told at its start: its own rules, and none that are meant for a session."""
    lines = ["[Engineering Experiment Team] You are a worker of the %s, on %s, started by its session."
             % (record["role"], "the records" if record["task"] == "records" else "task " + str(record["task"])),
             "- You have that session's role and task. Do not run `role.py`: a worker sets no role."]
    if record.get("worktree"):
        lines += ["- You work in a worktree of your own, on the branch `%s`, cut from `%s`. It is ready: make no "
                  "other branch." % (record["branch"], record["from"]) if record.get("on_branch") else
                  "- You work in a worktree of your own. Your first command: `git switch -c %s %s`." % (record["branch"], record["from"]),
                  "- Commit your work on that branch before you end. Push nothing.",
                  "- Your last message is your whole report: what you did, the branch and its last commit, and "
                  "every call that was refused to you."]
    else:
        lines += ["- You work in your session's folder, where you read, search and check. You change no file of "
                  "the project there, only what lies under `.scratch/`.",
                  "- Your last message is your whole report: what you found, and every call that was refused to you."]
    lines += ["- A refused call is not got around. It is sent again in one case only: once, where Claude Code's automatic "
              "permission mode says the call may be sent once more. Say every other refused call in your report.",
              "- You start no worker, and you report to nobody but your session."]
    return "\n".join(lines)


def at_start(hook_input, root, marker):
    agent = hook_input["agent_id"]
    record = teamlib.read_worker(root, agent)
    if record is None:
        session_folder = marker.get("folder") or str(root)
        own = os.path.realpath(str(root)) != os.path.realpath(session_folder)
        record = {"agent": agent, "kind": teamlib.bare(hook_input.get("agent_type")), "session": hook_input.get("session_id"),
                  "role": marker.get("role"), "task": marker.get("task"), "folder": session_folder,
                  "worktree": str(root) if own else None, "branch": None, "from": None, "runs": 0}
        if own:
            taken = [other.get("branch") for other in teamlib.workers_of(session_folder) if other.get("branch")]
            # The worktree Claude Code made starts from the default branch. The worker's work starts from its task.
            # Two workers that start at the same moment may pick the same number: the second takes the next one.
            for _ in range(5):
                record["branch"], record["from"] = teamlib.worker_branch(session_folder, record["role"], record["task"], taken)
                record["on_branch"] = teamlib.git_ok(root, "switch", "-q", "-c", record["branch"], record["from"])
                if record["on_branch"]:
                    break
                taken.append(record["branch"])
            record["start"] = teamlib.git(root, "rev-parse", "HEAD", check=False)
    record["runs"] = int(record.get("runs") or 0) + 1
    record["started"] = record.get("started") or int(time.time())
    record["ended"] = None
    teamlib.write_worker(root, record)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": rules(record)}}))


def state_of(record):
    """What git shows of a worker's own worktree: its branch, its last commit and what is uncommitted."""
    tree = record["worktree"]
    if not os.path.isdir(tree):
        return {"gone": True}
    unsaved = [line for line in teamlib.git(tree, "status", "--porcelain", check=False).split("\n") if line]
    return {"branch": teamlib.git(tree, "symbolic-ref", "--quiet", "--short", "HEAD", check=False),
            "head": teamlib.git(tree, "rev-parse", "HEAD", check=False), "unsaved": unsaved}


def keep(root, record, said, what):
    if said:
        with open(teamlib.worker_report(root, record["agent"]), "a", encoding="utf-8") as report:
            report.write("--- run %d, %s, %s ---\n%s\n\n" % (record.get("runs") or 1, what, time.strftime("%Y-%m-%d %H:%M:%S"), said))


def closing(hook_input, root, said, what):
    """The end of a run: keep what the worker said, and what git shows of its own worktree."""
    record = teamlib.read_worker(root, hook_input["agent_id"])
    if record is None or record.get("ended"):
        return  # no record; or this run was closed at its hand-back, and what comes after it changes nothing
    keep(root, record, said, what)
    if record.get("worktree"):
        record["state"] = state_of(record)
    record["ended"] = int(time.time())
    teamlib.write_worker(root, record)


def at_hand_back(hook_input, root):
    """In the desktop app: before the call that delivers the worker's report and ends its run."""
    said = (hook_input.get("tool_input") or {}).get("message")
    closing(hook_input, root, said if isinstance(said, str) else json.dumps(said), "the report handed back")


def at_end(hook_input, root):
    closing(hook_input, root, hook_input.get("last_assistant_message"), "the last message")


def main():
    hook_input = teamlib.read_hook_input()
    if not hook_input.get("agent_id"):
        return
    root = teamlib.project_root(hook_input.get("cwd") or os.getcwd())
    if root is None:
        return  # not a project of the team
    marker = teamlib.read_marker(root, hook_input.get("session_id", ""))
    if not marker or teamlib.not_its_kind(marker.get("role"), hook_input.get("agent_type")):
        return  # a session outside the team; or a worker that the guards refuse in any case
    if hook_input.get("hook_event_name") == "SubagentStart":
        at_start(hook_input, root, marker)
    elif hook_input.get("hook_event_name") == "SubagentStop":
        at_end(hook_input, root)
    elif hook_input.get("hook_event_name") == "PreToolUse" and hook_input.get("tool_name") == "SubagentHandback":
        at_hand_back(hook_input, root)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - this hook records and informs; it must never stand in the way
        sys.stderr.write("[team worker life] nothing was recorded: %s: %s\n" % (type(error).__name__, error))
    sys.exit(0)
