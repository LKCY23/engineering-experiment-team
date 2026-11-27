#!/usr/bin/env python3
"""Command guard of the Engineering Experiment Team: a hook that runs before every shell command.

It records a session's role when the session runs `role.py set`, and refuses the
commands that the task workflow reserves (docs/task-workflow.md, Sections 3, 10
and 13.4; docs/maintenance.md, Section 3.5).

It reads Claude Code's hook input on standard input. To refuse, it writes the
reason to standard error and exits with code 2; to allow, it exits with 0.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team command guard] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
                     % (sys.version_info[0], sys.version_info[1], sys.executable))
    sys.exit(2)

_HERE = os.path.dirname(os.path.abspath(__file__))
for _folder in (os.path.join(_HERE, os.pardir, os.pardir, "team"), os.path.join(_HERE, os.pardir, "tools")):
    if os.path.isfile(os.path.join(_folder, "teamlib.py")):
        sys.path.insert(0, os.path.abspath(_folder))
        break

import re  # noqa: E402
import shlex  # noqa: E402

import teamlib  # noqa: E402
from teamlib import Refusal  # noqa: E402

_OPERATORS = {";", "&&", "||", "|", "&", "|&", "(", ")", ";;"}
_WRAPPERS = {"sudo", "command", "env", "time", "nohup", "exec", "builtin"}
_ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", re.S)


def simple_commands(command):
    """The simple commands of a shell line, each as (words, assignments), in order.

    A shell line is split at `;`, `&&`, `||`, `|` and line breaks. Words that set a
    variable in front of a command are returned apart. A `bash -c "..."` is read through.
    """
    try:
        lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        tokens = re.split(r"\s+", re.sub(r"(\|\||&&|;|\|)", r" \1 ", command))
    found = []
    current = []
    for token in tokens + [";"]:
        if token in _OPERATORS:
            if current:
                found.extend(_unwrap(current))
            current = []
        elif token:
            current.append(token)
    return found


def _unwrap(words):
    assignments = []
    while words:
        match = _ASSIGNMENT.match(words[0])
        if match:
            assignments.append((match.group(1), match.group(2)))
            words = words[1:]
        elif words[0] in _WRAPPERS:
            words = words[1:]
        else:
            break
    if not words:
        return [([], assignments)]
    if words[0] == "export":
        for word in words[1:]:
            match = _ASSIGNMENT.match(word)
            if match:
                assignments.append((match.group(1), match.group(2)))
        return [(words, assignments)]
    if os.path.basename(words[0]) in ("bash", "sh", "zsh") and "-c" in words[1:]:
        inner = words[words.index("-c") + 1:]
        if inner:
            return [([], assignments)] + simple_commands(inner[0])
    return [(words, assignments)]


class Call:
    """One shell command that the guard judges: who runs it, where, and what it knows of the project."""

    def __init__(self, hook_input, root, pmap, folder):
        self.input = hook_input
        self.root = root
        self.pmap = pmap
        self.folder = folder
        self.role, self.task = teamlib.role_of(root, hook_input)
        self.session = hook_input.get("session_id", "")
        self.actions = []


# ---------------------------------------------------------------------------
# role.py set: the session's role is recorded here, under the session's id


def role_set_arguments(words):
    """The words after `role.py set`, or None if the command is not that."""
    for index, word in enumerate(words[:-1]):
        if os.path.basename(word) == "role.py" and words[index + 1] == "set":
            return words[index + 2:]
    return None


def check_role_set(call, arguments):
    if len(arguments) != 2:
        raise Refusal("`role.py set` takes a role and a task id: role.py set <role> <task id>")
    role, task = arguments
    if role not in teamlib.ROLES:
        raise Refusal("%r is not a role of the team. The roles are: %s" % (role, ", ".join(teamlib.ROLES)))
    if call.input.get("agent_id"):
        raise Refusal("a subagent is recognised by its type and sets no role; only a session sets one")
    if not call.session:
        raise Refusal("the hook input names no session, so the role cannot be recorded")
    marker = teamlib.read_marker(call.root, call.session)
    if marker and marker.get("role") != role:
        raise Refusal("this session is the %s. One session holds one role; a second role needs its own session"
                      % marker.get("role"))
    if role == "coordinator":
        if task != "records":
            raise Refusal("the Coordinator has no task: run `role.py set coordinator records`")
    elif task == "records":
        raise Refusal("only the Coordinator sets `records` in a task's place")
    elif not teamlib.TASK_ID.fullmatch(task):
        raise Refusal("%r is not a task id. A task id has the form S<stage>-T<number>, such as S1-T3" % task)
    elif not teamlib.task_on_board(call.folder, call.pmap, task):
        raise Refusal("the task %s is not on the board, on the default branch or on the branch `records`. "
                      "A role is set only for a task the Coordinator has listed" % task)
    call.actions.append(lambda: teamlib.write_marker(call.root, call.session, role, task))


# ---------------------------------------------------------------------------


def check(call, words, assignments):
    arguments = role_set_arguments(words)
    if arguments is not None:
        check_role_set(call, arguments)


def decide(hook_input):
    command = (hook_input.get("tool_input") or {}).get("command") or ""
    folder = hook_input.get("cwd") or os.getcwd()
    root = teamlib.project_root(folder)
    if root is None:
        return  # not a project of the team
    pmap = teamlib.ProjectMap.load(root)
    call = Call(hook_input, root, pmap, folder)
    for words, assignments in simple_commands(command):
        if words and words[0] == "cd" and len(words) == 2:
            call.folder = os.path.normpath(os.path.join(call.folder, os.path.expanduser(words[1])))
            continue
        check(call, words, assignments)
    for action in call.actions:
        action()


if __name__ == "__main__":
    sys.exit(teamlib.run_guard(decide, "command guard"))
