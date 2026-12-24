#!/usr/bin/env python3
"""Says which role a session works as, and keeps what only a session of one role may say.

    role.py set <role> <task id>                           the session's role
    role.py holders                                       who holds which role now, for the Coordinator above all
    role.py release <role> <task id> "<why>"               a role that its session gave up: the Coordinator frees it
    role.py decided <rule> <entry> "<sentence>"            what the Coordinator decides in autopilot
    role.py mode-reading [--end ..] [--stage ..] [--bar ..] [--off ..] [--watch ..]
                                                           the author's words on autopilot, read by the Coordinator
    role.py approval-reading PR 14 G-1                     the author's words after /team-approve, read in that session

The role belongs to the session, not to the folder. The command guard sees these
commands before they run and records them under the session's id; this script
confirms that it did, and after `set` prints the role's lessons (docs/task-workflow.md,
Section 3; docs/learning.md, Section 9; docs/commands-and-modes.md, Sections 4.5, 5 and 9.1).

Exit codes: 0 it is recorded; 2 it is not; 1 a wrong call.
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

import authorlib  # noqa: E402
import slots  # noqa: E402
import teamlib  # noqa: E402

FRESH_SECONDS = 120
NOT_RECORDED = ("It was NOT recorded. The command guard records this command when it sees it, and it did not: the team's "
                "hooks are not active in this session, or it refused the command.\n")


def recorded(arguments):
    """Commit and confirm what the command guard staged for one of the other commands."""
    root = teamlib.project_root(os.getcwd())
    if root is None:
        sys.stderr.write("this folder is not inside a project of the team: no team/project.json above it\n")
        return 2
    if arguments[0] == "decided":
        if len(arguments) != 4:
            sys.stderr.write(NOT_RECORDED)
            return 2
        pending = authorlib.read_pending(root, "decided", FRESH_SECONDS)
        if pending and (pending["payload"].get("rule"), pending["payload"].get("entry")) == tuple(arguments[1:3]):
            payload = pending["payload"]
            authorlib.decided(root, payload["rule"], payload["entry"], payload["sentence"], pending.get("session", ""))
            authorlib.clear_pending(root, "decided")
        elif not authorlib.was_decided(root, *arguments[1:3]):
            sys.stderr.write(NOT_RECORDED)
            return 2
        print("Recorded for the author's review: %s, %s (%s)" % (arguments[2], arguments[1], authorlib.RULES[arguments[1]]))
        return 0
    if arguments[0] == "release":
        pending = authorlib.read_pending(root, "release", FRESH_SECONDS)
        payload = (pending or {}).get("payload") or {}
        if len(arguments) != 4 or (payload.get("role"), payload.get("task"), payload.get("why")) != (
                teamlib.bare(arguments[1]), arguments[2], arguments[3]):
            sys.stderr.write(NOT_RECORDED)
            return 2
        authorlib.clear_pending(root, "release")
        try:
            freed = slots.release(root, payload["role"], payload["task"], payload["why"], held_by=payload.get("holder"))
        except slots.SlotError as error:
            sys.stderr.write("Nothing was freed: %s\n" % error)
            return 2
        print("Freed: the %s on %s. The session %s changes nothing for the team any more, and a fresh session can set the role"
              % (payload["role"], payload["task"], str(freed.get("session_id"))[:8]))
        return 0
    if arguments[0] == "mode-reading":
        pending = authorlib.read_pending(root, "mode-reading", FRESH_SECONDS)
        if pending and pending["payload"].get("arguments") == list(arguments[1:]):
            found = pending["payload"].get("found") or {}
            data = dict(authorlib.raw_mode(root), **found)
            data.pop("unread", None)
            if found.get("end"):
                data["awake"] = authorlib.refresh_awake(root, found["end"])
            authorlib.set_mode(root, data)
            authorlib.clear_pending(root, "mode-reading")
        mode = authorlib.mode(root)
        if not mode.autopilot or mode.unread:
            sys.stderr.write(NOT_RECORDED)
            return 2
        print("The author's words are read as: %s. Show the author this line. Typing the command again corrects it." % mode.line())
        return 0
    pending = authorlib.read_pending(root, "approval-reading", FRESH_SECONDS)
    if pending and pending["payload"].get("arguments") == list(arguments[1:]):
        payload = pending["payload"]
        authorlib.keep_reading(root, pending.get("session", ""), payload.get("items", []), payload.get("shown", ()))
        authorlib.clear_pending(root, "approval-reading")
    shown = authorlib.shown_reading(root, FRESH_SECONDS)
    if not shown:
        sys.stderr.write(NOT_RECORDED)
        return 2
    print("Read as:\n" + "\n".join("- " + line for line in shown)
          + "\n`/team-approve yes`, typed by the author in this session, approves exactly these.")
    return 0


def holders():
    """Who holds which role. A session that was started as a role is one only once it stands here: that shows that the team's
    hooks run in it, and that it got the slot."""
    root = teamlib.project_root(os.getcwd())
    if root is None:
        sys.stderr.write("this folder is not inside a project of the team: no team/project.json above it\n")
        return 2
    try:
        found = slots.live(slots.load(root))
    except teamlib.TeamError as error:
        sys.stderr.write(str(error) + "\n")
        return 2
    for slot in sorted(found, key=lambda slot: (slot.get("role") != "coordinator", str(slot.get("task")), str(slot.get("role")))):
        state = "is being started" if not slot.get("session_id") else "its session has ended" if slot.get("ended") else "holds it"
        print("%-14s %-9s %s%s" % (slot.get("role"), slot.get("task"), state, ", in %s" % slot["worktree"] if slot.get("worktree") else ""))
    if not found:
        print("Nobody holds a role now.")
    return 0


def main(arguments):
    if list(arguments) == ["holders"]:
        return holders()
    if arguments[:1] and arguments[0] in ("release", "decided", "mode-reading", "approval-reading"):
        return recorded(arguments)
    if len(arguments) != 3 or arguments[0] != "set":
        sys.stderr.write("usage: role.py set <role> <task id>\n")
        return 1
    role, task = teamlib.bare(arguments[1]), arguments[2]
    if role not in teamlib.ROLES:
        sys.stderr.write("%r is not a role of the team. The roles are: %s\n" % (role, ", ".join(teamlib.ROLES)))
        return 1
    root = teamlib.project_root(os.getcwd())
    if root is None:
        sys.stderr.write("this folder is not inside a project of the team: no team/project.json above it\n")
        return 2
    try:
        pmap = teamlib.ProjectMap.load(root)
        marker = teamlib.marker_just_set(root, role, task, FRESH_SECONDS)
    except teamlib.TeamError as error:
        sys.stderr.write(str(error) + "\n")
        return 2
    if marker is None:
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
    if teamlib.as_plugin():
        print("Your role file: %s. Read it before you start, unless it is in your context already." % (teamlib.OWN.parent / "agents" / (role + ".md")))
    lessons = teamlib.lessons_in_effect(root, pmap, role)
    print()
    print(lessons if lessons else "No lessons in effect for this role.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
