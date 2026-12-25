"""How the command line and the SDK start a session of the team where the project loads the team as a plugin (docs/plugin.md, Section 4).

A project that holds the team's files itself gives them to every session, and gets nothing from here.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import build

import installed  # noqa: E402 - `build` puts the tools on the path
import slots  # noqa: E402

teamlib = build.teamlib
TEAM = Path(__file__).resolve().parents[2]

# Of a session's settings the ones that `--settings` names win over the author's own. A plain variable does not: where the
# author's settings turn agent teams on, they would be on in a session of the team as well.
SETTINGS = {"env": {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "0", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}}

# What would load the plugin, or say that it is loaded, into whatever a launcher or the server starts, an ordinary session too.
NOT_HANDED_ON = ("CLAUDE_CODE_PLUGIN_DIRS", teamlib.PLUGIN_VARIABLE)


def keep_to_itself(environment=None):
    """Take out of an environment what is meant for one session alone."""
    environment = os.environ if environment is None else environment
    for name in NOT_HANDED_ON:
        environment.pop(name, None)


def folder_for(root):
    """The plugin's folder for the sessions of a project, or None where the project holds the team's files itself."""
    if teamlib.tracked_installation(root):
        return None
    if TEAM == installed.place().resolve():
        raise teamlib.TeamError("%s moves from release to release, so no session loads its plugin from there. Install the release beside "
                                "it, with %s, and start with the `team-status` of that folder" % (TEAM, TEAM / "tools/installed.py install"))
    return TEAM


def check_release(root):
    """A project's sessions are started with the release that it was put on, which must be this one."""
    if teamlib.tracked_installation(root):
        return
    wanted, here = installed.chosen(root), teamlib.loaded_version()
    if wanted and wanted != here:
        raise teamlib.TeamError("%s uses the release %s of the team, and this is %s. Run %s, or put the project on %s with `deploy.py switch`"
                                % (root, wanted, here, installed.version_folder(wanted) / ".venv/bin/team-status", here))
    if teamlib.record_format(root) != teamlib.RECORD_FORMAT:
        raise teamlib.TeamError("the records of %s have the form %s, and the release %s reads the form %d"
                                % (root, teamlib.record_format(root), here, teamlib.RECORD_FORMAT))
    folder_for(root)


def options_for(root, role):
    """What starts or resumes a session of a role, or {} where the project gives it all. Every start and every resume says it
    again: a session that is resumed without the plugin has the text of its role and none of the guards."""
    folder = folder_for(root)
    if folder is None:
        return {}
    return {"plugin_dir": str(folder), "agent": "%s:%s" % (teamlib.PLUGIN, teamlib.bare(role)) if role else None, "settings": json.dumps(SETTINGS)}


def options_of_session(root, session):
    """The same for a session that is there: by its marker, or by the slot that it holds or held, so that the guards still hold it
    where it was released or its marker is gone. {} for an ordinary session, which the page may write to as well.

    One that holds a slot goes on with the release that the project uses alone. A released one only reads, with any."""
    if slots.never_the_team_s(root, session):
        return {}
    try:
        registry = slots.load(root)
    except slots.Damaged:
        registry = slots.empty()  # its marker is there, and the guards say what is wrong
    held, marker = slots.of_session(registry, session), teamlib.marker_state(root, session)[1]
    if held:
        check_release(root)
    return options_for(root, (marker or held or registry["released"].get(session) or {}).get("role"))


def slot_to_resume(root, name):
    """The slot of a session that the author opens again in a terminal."""
    registry = slots.load(root)
    held = {slot["slot"]: slot for slot in slots.live(registry) if slot.get("session_id")}
    slot = held.get(name) or next((slot for slot in held.values() if slot.get("role") == name), None)
    if slot is None:
        raise teamlib.TeamError("nobody holds %r in %s. Held are: %s" % (name, root, ", ".join(sorted(held)) or "none"))
    if slot.get("host") == "desktop" or teamlib.bus_host_mode(root) != "cli":
        raise teamlib.TeamError("%s is a session of the desktop app: open it there" % slot["slot"])
    if not Path(slot.get("worktree") or "").is_dir():
        raise teamlib.TeamError("the worktree of %s, %s, is not there any more" % (slot["slot"], slot.get("worktree")))
    return slot
