#!/usr/bin/env python3
"""Write guard of the Engineering Experiment Team: a hook that runs before every edit of a file.

A role writes only the folders the project map gives it, the folders its brief
lists under `may_write`, and its own files in the task folder; and a file of the
project only in one of its own worktrees. Nobody edits a deployed file, the
project map, the lock, a role marker, a path the map guards, or a sealed path
(docs/DESIGN.md, Section 4.3; docs/task-workflow.md, Section 14; docs/learning.md,
Section 9; docs/protection.md, Section 5). This file is also the managed-file guard.

It reads Claude Code's hook input on standard input. To refuse, it writes the
reason to standard error and exits with code 2; to allow, it exits with 0.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team write guard] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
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

import re  # noqa: E402

import slots  # noqa: E402
import teamlib  # noqa: E402
from teamlib import Refusal  # noqa: E402

SCRATCH = ".scratch/"
OWNER_FILES = teamlib.OWNER_TASK_FILES
REVIEW_FILES = teamlib.REVIEW_TASK_FILES


def target_of(hook_input):
    """The file that the tool call would change."""
    tool_input = hook_input.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not path:
        raise Refusal("the tool call names no file, so the guard cannot judge it")
    if not os.path.isabs(path):
        path = os.path.join(hook_input.get("cwd") or os.getcwd(), path)
    return os.path.normpath(path)


def for_everyone(path, pmap):
    """The rules that hold for every session, with or without a role."""
    for folder in teamlib.RECORD_FOLDERS:
        if "/" + folder + "/" in "/" + path:
            raise Refusal("%s is kept by the team's hooks, and no session edits it. %s" % (path, {
                teamlib.MARKER_FOLDER: "It is a role marker: a role is set with `role.py set`",
                teamlib.AUTHOR_FOLDER: "It holds what the author typed",
                teamlib.STATUS_FOLDER: "It holds the status tool's session records",
                teamlib.BUS_FOLDER: "It holds the signaling bus records: use `%s`" % teamlib.call_of("bus", pmap.root)}[folder]))
    if teamlib.is_deployed(path):
        raise Refusal("%s is one of the team's deployed files. It is never edited in a project: a fault in it, "
                      "or an improvement, goes to the Coordinator as a request to the team" % path)
    if path == teamlib.MAP_FILE:
        raise Refusal("%s is the project map. Only the author changes it, outside a session" % path)
    if path == teamlib.LOCK_FILE:
        raise Refusal("%s is the deployment lock. Only the deployment script writes it" % path)
    if path in teamlib.SETTINGS_FILES:
        raise Refusal("%s holds Claude Code's settings for this project, the team's hooks among them. "
                      "Only the author changes it, outside a session" % path)
    if teamlib.matches_any(path, pmap.guarded):
        raise Refusal("%s is guarded by the project map: no session edits it" % path)
    if teamlib.matches_any(path, pmap.sealed):
        raise Refusal("%s is sealed by the project map. Held-out data is never touched before the author's word" % path)


def for_a_role(path, role, task_id, root, pmap):
    """Whether this role may write this path."""
    if path.startswith(SCRATCH):
        return
    if teamlib.matches_any(path, pmap.writes(role)):
        return
    if role == "coordinator" and teamlib.is_the_plan(pmap, path):
        return  # a change of the plan that was decided; its pull request is reserved
    if teamlib.new_in_archive(pmap, path, root):
        return  # a superseded file is copied to the archive by whoever supersedes it, and never changed after
    tasks = pmap.path("tasks").rstrip("/") + "/"
    if path.startswith(tasks):
        folder, _, name = path[len(tasks):].partition("/")
        if role == "coordinator":
            if REVIEW_FILES.fullmatch(name) or OWNER_FILES.fullmatch(name):
                raise Refusal("%s: in a task folder the Coordinator writes the note of a dropped task, `dropped.md`, and "
                              "none of the files that the owner or the Reviewer writes. A review counts only from the "
                              "Reviewer's session, and a report only from the owner's. The records of a dropped task are "
                              "brought to `records` as its branch has them, with `git checkout origin/<the task's branch> "
                              "-- <the task's folder>`" % path)
            if teamlib.is_task_record_path(pmap, None, path, role="coordinator"):
                return  # the note of a dropped task is the Coordinator's
            raise Refusal(
                "%s: a task folder holds only protocol records (`brief`, `inner`, `report`, `review`, `dropped.md`); "
                "project files and subfolders belong in project folders outside `%s`" % (path, tasks))
        if task_id and teamlib.is_task_record_path(pmap, task_id, path, role=role):
            return
        raise Refusal(
            "%s: in a task folder the owner writes the brief, the inner checks and the reports of its own task, "
            "and the Reviewer writes the reviews of the task it reviews (no other files or subfolders; project files "
            "belong in project folders listed under `may_write`). You are the %s%s"
            % (path, role, ", on the task " + task_id if task_id else ", with no task set"))
    if task_id and task_id != "records" and role != "reviewer":
        brief = teamlib.Task.in_worktree(root, pmap, task_id).brief()
        if brief.get("owner") == role and teamlib.matches_any(path, brief.get("may_write") or []):
            return
    allowed = pmap.writes(role)
    raise Refusal(
        "%s is outside what the %s may write. The project map gives this role: %s. A task's brief may add "
        "folders under `may_write`%s. If the work needs this file, tell the Coordinator"
        % (path, role, ", ".join(allowed) if allowed else "nothing",
           "" if task_id else "; this session has set no task"))


def for_a_worker(path, root, hook_input):
    """A worker changes files of the project only in a worktree of its own (docs/DESIGN.md, Section 5.7)."""
    session, own = teamlib.session_of(root, hook_input)
    if session is None:
        return
    target = os.path.realpath(str(root))
    if target == os.path.realpath(str(session)):
        if path.startswith(SCRATCH):
            return
        raise Refusal("%s: a worker changes no file of the project in its session's folder, only what lies under %s. "
                      "It reads, searches and checks there. A worker that writes is started with `isolation: \"worktree\"` "
                      "and works in a worktree of its own; say in your report what is to be changed" % (path, SCRATCH))
    if own and target == os.path.realpath(str(teamlib.worker_home(root, hook_input))):
        return
    raise Refusal("%s lies in another worktree, %s. A worker changes files only in the worktree it was started in, "
                  "and under %s of its session's folder; say in your report what is to be changed there" % (path, root, SCRATCH))


def decide(hook_input):
    target = target_of(hook_input)
    # A path that runs through a symbolic link is judged under the name that was written and
    # under the name of the file it leads to. Outside every project of the team there is nothing to judge.
    for root, path in teamlib.places(target):
        if slots.ordinary(root, hook_input):
            continue  # it has the plugin and no role: what it writes is its own matter
        pmap = teamlib.map_for(root, hook_input)
        for_everyone(path, pmap)
        teamlib.check_kind(root, hook_input)
        role, task_id = teamlib.role_of(root, hook_input)
        problem = slots.standing(root, hook_input.get("session_id", ""), slots.started_as(hook_input))
        if problem:
            raise Refusal("%s is not edited: %s" % (path, problem))
        if role is not None:
            for_a_worker(path, root, hook_input)
        if role is not None and not hook_input.get("agent_id"):
            there = teamlib.another_s_worktree(root, root, hook_input)
            if there:
                recorded_folder = (teamlib.read_marker(root, hook_input.get("session_id", "")) or {}).get("folder")
                recorded_hint = (" (your session's recorded worktree is %s)" % recorded_folder) if recorded_folder else ""
                raise Refusal("%s lies in %s, which is %s%s. A role edits project files only in its own worktree; reading there "
                              "is open. What has to change there goes to the Coordinator. Where it is your worktree, set your role in "
                              "it first: %s set <role> <task>"
                              % (path, there, "the main folder" if teamlib.is_main_folder(there) else "not your worktree",
                                 recorded_hint, teamlib.call_of("role", root)))
        if role is not None:  # a session outside the team is held only by the rules for everyone
            for_a_role(path, role, task_id, root, pmap)


if __name__ == "__main__":
    sys.exit(teamlib.run_guard(decide, "write guard"))
