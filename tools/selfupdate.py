#!/usr/bin/env python3
"""Puts a project on a release of the team, on the author's one command, `/team-update`.

    selfupdate.py --project <folder> --to <tag> [--show]

It runs from the release that it puts the project on, which `tools/installed.py` has installed beside the others, and it is started
by the hook of the project that the author typed the command in. A project holds none of the team's files, so nothing of it changes:
its link is moved to the release (`installed.switch`), only while nobody holds a role in it.

Exit codes: 0 done, or nothing to do; 3 it needs the author; 2 it could not be done. Nothing is changed on 2 and 3.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEAM = HERE.parent
sys.dont_write_bytecode = True  # a release is not changed once it is there
sys.path.insert(0, str(HERE))
import installed  # noqa: E402
import teamlib  # noqa: E402

NEEDS_THE_AUTHOR, NOT_DONE = 3, 2


class Stop(Exception):
    def __init__(self, text, code=NOT_DONE):
        super().__init__(text)
        self.code = code


def number(text):
    return tuple(int(part) for part in text.lstrip("v").split("."))


def changes(has, tag):
    """The changelog's entries between the release that the project uses and this one, newest first."""
    found = []
    for part in re.split(r"(?m)^(?=## )", (TEAM / "CHANGELOG.md").read_text(encoding="utf-8")):
        match = re.match(r"## (\d+\.\d+\.\d+)", part)
        if match and number(has) < number(match.group(1)) <= number(tag):
            found.append(part.strip())
    return "\n\n".join(found)


def update(folder, tag, show):
    try:
        main = teamlib.main_folder(folder)
        has = installed.chosen(main)
        if has and number(tag) == number(has):
            return "The project uses %s, which is the newest release." % has
        if has and number(tag) < number(has):
            raise Stop("the project uses %s, which is newer than %s. `deploy.py switch` puts it on an older one" % (has, tag))
        notes = changes(has, tag) if has else ""
        if show:
            return "The project uses %s; %s is there. What it brings:\n\n%s" % (has or "no release yet", tag, notes)
        lines = [installed.switch(main, tag), "Nothing in the project changed. Sessions of the team that are started from now on have the new "
                 "release. In a terminal `team-status cli-start` starts them; in the app the project's team environment does."]
    except installed.Missing as why:
        raise Stop(str(why), NEEDS_THE_AUTHOR)
    except teamlib.TeamError as why:
        raise Stop(str(why))
    lines += ["Your command %s now comes from this release." % name for name in installed.links(TEAM)]
    lines += ["Your command /%s led to an old release, and is taken away." % name for name in installed.without_the_old_commands()]
    return "\n".join(lines + (["What it brings:", "", notes] if notes else []))


def main(argv=None):
    parse = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parse.add_argument("--project", required=True)
    parse.add_argument("--to", required=True)
    parse.add_argument("--show", action="store_true", help="say what the update would bring, and change nothing")
    args = parse.parse_args(argv)
    try:
        print(update(args.project, "v" + args.to.lstrip("v"), args.show))
        return 0
    except Stop as why:
        print(str(why))
        return why.code


if __name__ == "__main__":
    sys.exit(main())
