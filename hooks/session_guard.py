#!/usr/bin/env python3
"""Session guard of the Engineering Experiment Team: no session types for the author.

It runs before a tool that sends text to another session, starts one, schedules a prompt, or types on the computer. It
refuses a text with a line that begins with a command of the team, in every session of the project: such a line must
come from a person (docs/commands-and-modes.md, Section 6). In a role's session it also refuses the tools that act
where no guard of the team reads what is done: the app's terminal, and the control of other programs; and with the team's
plugin a start of a session that would have neither the plugin nor its guards. A session that was the
team's and is so no more, or whose record is damaged, uses none of these tools.

It reads Claude Code's hook input on standard input. To refuse, it writes the reason to standard error and exits with
code 2; to allow, it exits with 0.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team session guard] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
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

OUTSIDE = ("mcp__terminal__run_in_terminal", "mcp__terminal__open_terminal_tab", "mcp__computer-use__")
DESKTOP_SESSION_TOOLS = (
    "SendMessage",
    "SendToProject",
    "mcp__ccd_session__start_session",
    "mcp__ccd_session__hand_off_to_session",
    "mcp__ccd_session_mgmt__send_message",
)


def texts(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for inner in value.values():
            yield from texts(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from texts(inner)


def starts_without_the_plugin(tool, tool_input):
    """Why a session that is started in the app would not have the plugin, or None. The app hands the environment of this session on
    to one in this project, also in a new worktree. A folder that is named makes it a session of another place, which has none, and
    the app refuses a call that names an environment beside it."""
    if not teamlib.as_plugin() or tool != "mcp__ccd_session__start_session" or tool_input.get("cwd") in (None, ""):
        return None
    return ("a session that is started with `cwd` does not get the environment of this one, so it would have neither the team's plugin nor "
            "its guards, and the app takes no environment beside `cwd`. Start it without `cwd` and with `use_worktree: true`. For a worktree that "
            "is there already, start it without `cwd` and with `use_worktree: false`: it begins with `cd <worktree> && eet role set <role> <task>`, and "
            "puts `cd <worktree> &&` before every later shell command as well")


def decide(hook_input):
    root = slots.project_of(hook_input)
    if root is None and not teamlib.as_plugin():
        return
    tool = hook_input.get("tool_name") or ""
    if any(teamlib.begins_with_a_command(text) for text in texts(hook_input.get("tool_input") or {})):
        raise Refusal("this text has a line that begins with a command of the team, and only a person types those. Where you "
                      "only mean to name the command, put it inside a sentence")
    if root is None or slots.ordinary(root, hook_input):
        return  # that rule alone holds every session that has the plugin, wherever it stands
    if teamlib.bus_host_mode(root) == "cli" and tool in DESKTOP_SESSION_TOOLS:
        raise Refusal("%s is a Desktop session tool and is disabled while this project runs in `cli` host mode. "
                      "Use `%s` instead" % (tool, teamlib.call_of("bus", root)))
    if tool.endswith(("read_terminal", "list_terminal_tabs")):
        return  # reading is open to every session
    problem = slots.standing(root, hook_input.get("session_id", ""), slots.started_as(hook_input))
    if problem:
        raise Refusal(problem)
    role, _ = teamlib.role_of(root, hook_input)
    why = starts_without_the_plugin(tool, hook_input.get("tool_input") or {}) if role else None
    if why:
        raise Refusal(why)
    if tool.startswith(OUTSIDE):
        if role:
            raise Refusal("%s acts where no guard of the team reads what is done, so no role uses it. Use Bash; a need that it "
                          "does not meet goes to the Coordinator" % tool)


if __name__ == "__main__":
    sys.exit(teamlib.run_guard(decide, "session guard"))
