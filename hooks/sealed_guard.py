#!/usr/bin/env python3
"""Sealed guard of the Engineering Experiment Team: a hook that runs before a file is read or searched,
and before every shell command.

No session reads or names a path that the project map lists under `sealed`, such as
held-out data (docs/DESIGN.md, Section 4.3; docs/decision-rights.md, hard limit 1).
The rule holds for everyone, with or without a role. Where the team is loaded as a plugin, a session that never had a
role is held by the project's own deny rules, and not by this hook.

It reads Claude Code's hook input on standard input. To refuse, it writes the
reason to standard error and exits with code 2; to allow, it exits with 0.

It is a seat belt, not a wall. A path is judged under the name that was written and
under the name of the file a symbolic link leads to, and a shell command by the
paths it names in plain words. A command can still reach a sealed file without
naming it: through a variable, a script, or a path it puts together. What holds is
that held-out data stays out of the checkout until the author opens it.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team sealed guard] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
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
import shlex  # noqa: E402

import slots  # noqa: E402
import teamlib  # noqa: E402
from teamlib import Refusal  # noqa: E402

WHY = "It is sealed by the project map: held-out data is not read or named before the author opens it."


def absolute(path, folder):
    path = os.path.expanduser(path)
    return os.path.normpath(path if os.path.isabs(path) else os.path.join(folder, path))


def is_sealed(path, sealed):
    """A path is sealed when it matches a sealed pattern, or is the folder that a pattern seals as a whole."""
    if teamlib.matches_any(path, sealed):
        return True
    for pattern in sealed:
        start = teamlib.literal_prefix(pattern)
        if path == start and pattern[len(start):].strip("/") in ("**", "*"):
            return True
    return False


_CALL = {}  # the hook input of the call in hand: for a worker, the sealed list is that of its session's folder


def sealed_of(root):
    if slots.ordinary(root, _CALL):
        return []
    return teamlib.map_for(root, _CALL).sealed


def check_read(tool_input, folder):
    path = tool_input.get("file_path")
    if not path:
        return
    target = absolute(path, folder)
    check_outside(target, folder)
    # Under the name that was written, and under the name of the file a symbolic link leads to.
    for root, relative in teamlib.places(target):
        sealed = sealed_of(root)
        if sealed and is_sealed(relative, sealed):
            raise Refusal("%s may not be read. %s" % (relative, WHY))


def outside_sealed(sealed):
    """The sealed places outside the project, as full paths: a pattern that begins with `~` or `/`."""
    found = []
    for pattern in sealed:
        if pattern.startswith(("~", "/")):
            start = os.path.normpath(os.path.expanduser(teamlib.literal_prefix(pattern)))
            found += [form for form in (start, os.path.realpath(start)) if form not in found]
    return found


def lies_in(path, places):
    forms = (os.path.normpath(path), os.path.realpath(path))
    return next((place for place in places if any(form == place or form.startswith(place + os.sep) for form in forms)), None)


def check_outside(path, folder):
    root = slots.project_of(dict(_CALL, cwd=folder))
    place = lies_in(path, outside_sealed(sealed_of(root))) if root else None
    if place:
        raise Refusal("%s may not be read: it lies in %s. %s" % (path, place, WHY))


def named_paths(command, folder):
    """The words of a command that name a file or folder that exists, as the shell would find it from the folder.

    For a word with a wildcard, the folder before the wildcard counts. A word that names nothing is left out:
    this is not a parser of the shell, only a look at the paths a command names in plain words.
    """
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    # A command may change folder before it names a path: `cd data && cat shortcut/day1.csv`.
    folders = [folder]
    for word, following in zip(words, words[1:]):
        if word in ("cd", "pushd") and not following.startswith("-"):
            folders.append(absolute(following.rstrip(";&|"), folders[-1]))
    found = []
    for word in words:
        for part in re.split(r"[=<>|;&(){}]+", word):
            wildcard = re.search(r"[*?\[]", part)
            if wildcard:
                part = os.path.dirname(part[:wildcard.start()])
            if not part or part.startswith("-"):
                continue
            for start in folders:
                path = absolute(part, start)
                if os.path.lexists(path) and path not in found:
                    found.append(path)
    return found


def check_command(command, folder):
    found = teamlib.places(folder)
    for root, inside in found:
        command_in(command, root, "" if inside == "." else inside)
    own = slots.project_of(_CALL)  # of a session that went to a folder outside
    if own and all(str(root) != str(own) for root, _ in found):
        command_in(command, own, "")
    # A path the command names may lead to a sealed one without naming it: through a symbolic link.
    for path in named_paths(os.path.expandvars(command), folder):
        check_outside(path, folder)
        for root, name in teamlib.places(path):
            sealed = sealed_of(root)
            if sealed and is_sealed(name, sealed):
                raise Refusal("the command names %s, which is or leads to %s. %s"
                              % (os.path.relpath(path, folder), name, WHY))


def command_in(command, root, inside):
    sealed = sealed_of(root)
    spelled = os.path.expandvars(command)
    for place in outside_sealed(sealed):
        if re.search(r"(?<![A-Za-z0-9_./-])" + re.escape(place) + r"(?![A-Za-z0-9_.-])", spelled):
            raise Refusal("the command names %s. %s" % (place, WHY))
    for pattern in sealed:
        start = teamlib.literal_prefix(pattern)
        if not start:
            continue
        # The start of the sealed path, as a whole name: not `data/testing` for `data/test`.
        if re.search(r"(?<![A-Za-z0-9_.-])" + re.escape(start) + r"(?![A-Za-z0-9_.-])", command):
            raise Refusal("the command names %s. %s" % (start, WHY))
        name = os.path.basename(start)
        parent = os.path.dirname(start)
        if parent and (inside == parent or inside.startswith(parent + "/")) and \
                re.search(r"(?<![A-Za-z0-9_./-])(\./)?" + re.escape(name) + r"(?![A-Za-z0-9_.-])", command):
            raise Refusal("the command names %s, from inside %s. %s" % (start, inside, WHY))


def decide(hook_input):
    tool_name = hook_input.get("tool_name")
    tool_input = hook_input.get("tool_input") or {}
    folder = hook_input.get("cwd") or os.getcwd()
    _CALL.clear()
    _CALL.update(hook_input)
    if tool_name in ("Read", "NotebookRead"):
        check_read(tool_input, folder)
    elif tool_name == "Bash":
        check_command(tool_input.get("command") or "", folder)


if __name__ == "__main__":
    sys.exit(teamlib.run_guard(decide, "sealed guard"))
