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
worker's rules into its context, with the real names. At its end it saves the worker's
last message, records what git shows of its worktree, and, once, sends a worker back
that would leave work uncommitted there.

A worker's run ends in one of two ways. In the desktop app the worker hands its report back
with the tool `SubagentHandback`, and that call ends the run: the hook runs before it, as a
PreToolUse hook, where it can still send the worker back. From the command line the worker
simply stops, and the hook runs as a SubagentStop hook. In the app SubagentStop comes after
the hand-back, when nothing can be asked of the worker any more.

It never stands in the way for a reason of its own: whatever goes wrong inside it is
written to standard error, and the worker goes on.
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
                  "- You work in a worktree of your own. Your first command, as a call of its own: "
                  "`git switch -c %s %s`." % (record["branch"], record["from"]),
                  "- Commit your work on that branch before you end. Push nothing.",
                  "- Your last message is your whole report: what you did, the branch and its last commit, and "
                  "every call that was refused to you."]
    else:
        lines += ["- You work in your session's folder, where you read, search and check. You change no file of "
                  "the project there, only what lies under `.scratch/`.",
                  "- Your last message is your whole report: what you found, and every call that was refused to you."]
    lines += ["- A refused call is not got around, and it is sent again in three cases only: one of the `git` commands "
              "`merge`, `pull`, `switch`, `checkout`, `restore`, `reset`, `push`, `branch` or `worktree` that you had joined "
              "with another command, sent again as a call of its own; a read that a permission rule took for a change, "
              "done with the Read tool, `grep` or `sed -n`; and one more try where Claude Code's automatic permission "
              "mode says the call may be sent once more. Say every other refused call in your report.",
              "- You start no worker, and you report to nobody but your session."]
    return "\n".join(lines)


def at_start(hook_input, root, marker):
    with teamlib.one_start_at_a_time(root):  # two workers that start at once take two branches and two places
        recorded(hook_input, root, marker)


def recorded(hook_input, root, marker):
    agent = hook_input["agent_id"]
    record = teamlib.read_worker(root, agent)
    if record is None:
        session_folder = marker.get("folder") or str(root)
        own = os.path.realpath(str(root)) != os.path.realpath(session_folder)
        record = {"agent": agent, "kind": hook_input.get("agent_type"), "session": hook_input.get("session_id"),
                  "role": marker.get("role"), "task": marker.get("task"), "folder": session_folder,
                  "worktree": str(root) if own else None, "branch": None, "from": None, "runs": 0}
        if own:
            taken = [other.get("branch") for other in teamlib.workers_of(session_folder) if other.get("branch")]
            record["branch"], record["from"] = teamlib.worker_branch(session_folder, record["role"], record["task"], taken)
            # The worktree Claude Code made starts from the default branch. The worker's work starts from its task.
            record["on_branch"] = teamlib.git_ok(root, "switch", "-q", "-c", record["branch"], record["from"])
            record["start"] = teamlib.git(root, "rev-parse", "HEAD", check=False)
    record["runs"] = int(record.get("runs") or 0) + 1
    record["started"] = record.get("started") or int(time.time())
    record["ended"] = None
    teamlib.write_worker(root, record)
    if record.get("worktree") and record["runs"] == 1:
        for passed in teamlib.starts_passed(record["folder"], record["task"])[:1]:
            passed.unlink(missing_ok=True)  # the start that the worker guard passed is this worker now
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": rules(record)}}))


def state_of(record):
    """What git shows of a worker's own worktree: its branch, its last commit and what is uncommitted."""
    tree = record["worktree"]
    if not os.path.isdir(tree):
        return {"gone": True}
    unsaved = [line for line in teamlib.git(tree, "status", "--porcelain", check=False).split("\n") if line]
    return {"branch": teamlib.git(tree, "symbolic-ref", "--quiet", "--short", "HEAD", check=False),
            "head": teamlib.git(tree, "rev-parse", "HEAD", check=False), "unsaved": unsaved}


def to_put_right(record, state):
    """What a worker is sent back for, once: work that would be left where no check of its session looks."""
    found = []
    if state.get("unsaved"):
        found.append("Your worktree holds uncommitted files:\n" + "\n".join("  " + line for line in state["unsaved"][:20]))
    worked = bool(state.get("unsaved")) or state.get("head") != record.get("start")
    if worked and state.get("branch") != record.get("branch"):
        where = "on the branch `%s`" % state["branch"] if state.get("branch") else "on no branch"
        if teamlib.git_ok(record["worktree"], "rev-parse", "--verify", "--quiet", "refs/heads/" + record["branch"]):
            # The branch is there, as the team makes it at a worker's start: `git switch -c` would fail on it.
            if state.get("branch"):
                found.append("Your work is %s, and your session looks for it on `%s`, which exists. Commit your work "
                             "where you are. Then run, each as a call of its own: `git switch %s`, and `git merge %s`, "
                             "which brings the commits you made over"
                             % (where, record["branch"], record["branch"], state["branch"]))
            else:
                # On no branch, a commit has only its id for a name, and the id of the last one is not known before
                # the worker has committed: the commit that this hook sees is the one from before it.
                found.append("Your work is %s, and your session looks for it on `%s`, which exists. Commit your work "
                             "where you are. Then run, each as a call of its own: `git rev-parse HEAD`, which prints "
                             "the id of your last commit; `git switch %s`; and `git merge <that id>`, which brings "
                             "the commits you made over. Take the id after your last commit and before the switch"
                             % (where, record["branch"], record["branch"]))
        else:
            found.append("Your work is %s, and your session looks for it on `%s`. Run, as a call of its own: "
                         "`git switch -c %s`" % (where, record["branch"], record["branch"]))
    if not found:
        return None
    return ("[Engineering Experiment Team] Before you end:\n" + "\n".join(found) + "\nYour work is to end committed "
            "on `%s` (`git add` and `git commit`, each as a call of its own). Then give your whole report again, with "
            "the branch and its last commit. If you cannot, say in your report what is left uncommitted and why."
            % record["branch"])


class SentBack(Exception):
    """Raised to refuse a worker's hand-back once, with what it is to put right first."""


def keep(root, record, said, what):
    if said:
        with open(teamlib.worker_report(root, record["agent"]), "a", encoding="utf-8") as report:
            report.write("--- run %d, %s, %s ---\n%s\n\n" % (record.get("runs") or 1, what, time.strftime("%Y-%m-%d %H:%M:%S"), said))


def closing(hook_input, root, said, what, may_send_back):
    """The end of a run: keep what the worker said and what git shows, and say what it is sent back for, if anything."""
    record = teamlib.read_worker(root, hook_input["agent_id"])
    if record is None:
        return None
    if record.get("ended"):
        return None  # this run was closed at its hand-back; what comes after it changes nothing
    keep(root, record, said, what)
    reason = None
    if record.get("worktree"):
        record["state"] = state_of(record)
        sent_back = record.get("sent_back") == record.get("runs")  # once for each run, whatever else says so
        if not record["state"].get("gone") and may_send_back and not sent_back:
            reason = to_put_right(record, record["state"])
            if reason:
                record["sent_back"] = record.get("runs")
    if reason is None:
        record["ended"] = int(time.time())
    teamlib.write_worker(root, record)
    return reason


def at_hand_back(hook_input, root):
    """In the desktop app: before the call that delivers the worker's report and ends its run."""
    said = (hook_input.get("tool_input") or {}).get("message")
    reason = closing(hook_input, root, said if isinstance(said, str) else json.dumps(said), "the report handed back", True)
    if reason:
        raise SentBack(reason)


def at_end(hook_input, root):
    reason = closing(hook_input, root, hook_input.get("last_assistant_message"), "the last message",
                     not hook_input.get("stop_hook_active"))
    if reason:
        print(json.dumps({"decision": "block", "reason": reason}))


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
    except SentBack as back:
        sys.stderr.write("[team worker life] " + str(back) + "\n")
        sys.exit(2)  # the one refusal of this hook: once for each run, and the worker may hand back again
    except Exception as error:  # noqa: BLE001 - this hook records and informs; it must never stand in the way
        sys.stderr.write("[team worker life] nothing was recorded: %s: %s\n" % (type(error).__name__, error))
    sys.exit(0)
