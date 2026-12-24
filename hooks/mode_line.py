#!/usr/bin/env python3
"""Mode hook of the Engineering Experiment Team: tells a session what it should know at the start of a turn.

A role's session: the mode while the team is in autopilot, and once that it is manual again; that it began under an older
release than the project holds now. The Coordinator: what the author typed elsewhere and is still to be entered. A session
in which a command of the team stands inside a message, where Claude Code runs none: that it did not run. At the start of
the Coordinator's session, or of one without a role: that a newer release exists. It refuses nothing, and whatever goes
wrong, it prints nothing.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team mode line] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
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
import re  # noqa: E402
import subprocess  # noqa: E402

import authorlib  # noqa: E402
import slots  # noqa: E402
import teamlib  # noqa: E402


def to_enter(root, pmap):
    """What the author typed that is not in the delegations file of `records` yet."""
    path = pmap.path("delegations")
    text = teamlib.show(root, pmap.remote + "/records", path) or teamlib.show(root, pmap.default_ref(), path) or ""
    entries, found = teamlib.delegations(text), []
    for number, entry in entries.items():
        if entry["fields"].get("Status", "").startswith("proposed") and \
                authorlib.approved(root, teamlib.delegation_text(number, entry)):
            found.append("%s is approved: set its status to `in force`" % number)
    return found


def to_log(root, pmap):
    """What the author accepted as it landed, wherever they typed it, until an entry of the decision log names the commit."""
    waiting = authorlib.not_logged(root)
    if not waiting:
        return []
    path = pmap.path("decision_log")
    kept = "\n".join(teamlib.show(root, ref, path) or "" for ref in (pmap.remote + "/records", pmap.default_ref()))
    here = teamlib.project_root(root) / path
    now = here.read_text(encoding="utf-8", errors="replace") if here.is_file() else ""
    authorlib.keep_logged(root, [commit for commit in waiting if commit[:7] in kept])
    return ["the author accepted %s as it landed at %s%s: log that decision with its reason, and name %s in the entry"
            % (", ".join(entry.get("tasks") or []), commit[:7], " (PR %d)" % entry["pr"] if entry.get("pr") else "", commit[:7])
            for commit, entry in sorted(waiting.items(), key=lambda one: one[1].get("t", 0)) if commit[:7] not in kept + now]


def not_certified(root):
    """The tasks that were merged past a delivery, or landed as something else: the author's to accept."""
    unknown = [authorlib.UNKNOWN] if authorlib.landed(root).get("unknown") else []
    return unknown + ["%s: %s. It belongs on the author's list, who accepts it with `%s`; tasks that name it as an input wait"
            % (task, entry["problem"], authorlib.to_accept(task, entry)) for task, entry in sorted(authorlib.uncertified(root).items())]


def to_deliver(root):
    """What the author approved and this computer has not seen merged: the Coordinator delivers it."""
    return ["PR %d is approved by the author at %s: once its checks have passed, `%s %d --head %s`"
            % (number, head[:7], teamlib.call_of("deliver", root), number, head) for number, head in sorted(authorlib.approved_pulls(root).items())]


HEAD = "[Engineering Experiment Team] "
INSIDE = re.compile(r"(?<![\w/`~.-])/((?:eet:)?team-(?:mode|approve|update|worker-parallel|dashboard|deploy|coordinate))\b")


def number(text):
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(text or ""))
    return tuple(int(part) for part in match.groups()) if match else None


def look_again(root, repository):
    """Ask GitHub for the newest release, beside the session, for the next time."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository or ""):
        return
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "--look", str(root), repository], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def look(root, repository):
    done = subprocess.run(["gh", "api", "repos/%s/releases/latest" % repository, "--jq", ".tag_name"], capture_output=True,
                          text=True, timeout=60)
    if done.returncode == 0 and number(done.stdout.strip()):
        authorlib.keep_newest(root, done.stdout.strip())


def newer_release(root, pmap):
    """One line on a newer release than the one that the main folder holds, or None."""
    tag, again = authorlib.newest(root)
    if again:
        look_again(root, pmap.data.get("team_repository"))
    has = teamlib.team_version(teamlib.main_folder(root))
    if number(tag) and number(has) and number(tag) > number(has):
        return "%s of the team is available, and this project has %s. The author updates it by typing /team-update, in any " \
               "session of this project." % (tag.lstrip("v"), has)
    return None


def begun_under_another(root, hook_input):
    """One line for a role's session whose role texts changed in a newer release than it began under, or None."""
    marker = teamlib.read_marker(root, hook_input.get("session_id", "")) or {}
    main = teamlib.main_folder(root)
    has = teamlib.team_version(main)
    if has == "none" or not marker or marker.get("team") == has:
        return None
    role = marker.get("role") or ""
    now_texts = teamlib.session_texts_digest(main, role)
    began_texts = marker.get("texts") or teamlib.historical_texts_digest(main, marker.get("team") or "", role)
    if now_texts and began_texts and now_texts == began_texts:
        return None
    return "This session began under %s of the team, and the project holds %s now. Its guards are the new ones, and the texts it " \
           "has read are the old ones. Finish the step you are at; then tell the author that this session is to be started " \
           "fresh (/clear, %sand the role again)." % (marker.get("team") or "an older release", has,
                                                      "`/team-mode release coordinator`, " if role == "coordinator" else "")


def command_inside(prompt):
    """One line on a command of the team that stands inside a message of the author's, where it does not run, or None."""
    text = (prompt or "").lstrip()
    if text.startswith(("/", "<", "Another Claude session", "[")):
        return None  # a command that runs, a message of another session, or a notice
    match = INSIDE.search(text)
    if not match:
        return None
    return "The message holds /%s, and not at its start: Claude Code ran nothing. If the author meant it as a command, tell " \
           "them to type it alone, as a message of its own, and do not act as if it had run." % match.group(1)


def without_a_role(hook_input, root):
    """The one word that a session gets which has the plugin and no role: once, as it begins. Nothing else is said to it, and
    nothing holds it."""
    if hook_input.get("hook_event_name") != "SessionStart" or hook_input.get("source") not in (None, "startup", "clear"):
        return
    kind = teamlib.bare(hook_input.get("agent_type"))
    twice = root and teamlib.beside_the_files(root)
    if twice:
        text = shown = twice[0].upper() + twice[1:] + "."
    elif root is None:
        text = shown = ("The team's plugin is loaded here, and this folder is no project of the team, so it does nothing. A project is set up "
                        "with `deploy.py setup` (docs/plugin.md of the team).")
    elif kind in teamlib.ROLES:
        text, shown = "This session was started as the %s and holds no role yet. Run `eet role set %s <task id>` before anything else." % (kind, kind), None
    else:
        shown = ("The team's plugin is loaded in this session, which has no role: nothing restricts it, and nothing that it does is reviewed or "
                 "delivered by the team. For ordinary work open the project from its plain folder.")
        text = shown + " If you were started as a role of the team, run `eet role set <role> <task id>` before anything else. Otherwise tell " \
                       "the author this once, in one line, and go on."
    answer = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": HEAD + text}}
    if shown:
        answer["systemMessage"] = shown
    print(json.dumps(answer, ensure_ascii=False))


def main():
    hook_input = teamlib.read_hook_input()
    root = teamlib.project_root(hook_input.get("cwd") or os.getcwd())
    if hook_input.get("agent_id"):
        return
    if teamlib.as_plugin() and (root is None or slots.ordinary(root, hook_input)):
        without_a_role(hook_input, root)
        return
    if root is None:
        return
    event = hook_input.get("hook_event_name") or "UserPromptSubmit"
    session = hook_input.get("session_id", "")
    teamlib.stamp_marker(root, session)
    problem = slots.standing(root, session)
    if problem is None:
        slots.note_return(root, session)
    if problem:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": HEAD + problem}}, ensure_ascii=False))
        return
    role, _ = teamlib.role_of(root, hook_input)
    pmap = teamlib.ProjectMap.load(root)
    lines, shown = [], None
    if event == "SessionStart":
        shown = newer_release(root, pmap) if role in (None, "coordinator") else None
        if shown:
            lines.append(shown + " Say this to the author in one line, once.")
    else:
        lines += [line for line in [command_inside(hook_input.get("prompt"))] if line]
        if role:
            lines += role_lines(root, hook_input, role, pmap)
    if lines:
        answer = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": "\n".join(HEAD + line for line in lines)}}
        if shown:
            answer["systemMessage"] = shown
        print(json.dumps(answer, ensure_ascii=False))


def role_lines(root, hook_input, role, pmap):
    mode, session, lines = authorlib.mode(root), hook_input.get("session_id", ""), []
    if mode.autopilot:
        lines.append("The mode: %s. Ask the author nothing. %s" % (mode.line(), (
            "You decide in the author's place and log each decision for their review (`reference/autopilot.md` of the skill "
            "`team-coordinate`). Only a hard limit waits." if role == "coordinator" else
            "What needs a decision goes to the Coordinator, who decides.")))
    elif authorlib.was_told_autopilot(root, session):
        lines.append("The mode is manual again. Questions go to the author as before, through the Coordinator.")
    if role == "coordinator" and not mode.autopilot and mode.allowed_reserved:
        lines.append("Standing reserved merge word in manual mode: %s (excluding `records` plan changes, R1, R4, and sealed paths)."
                     % ", ".join(mode.allowed_reserved))
    authorlib.tell(root, session, mode.autopilot)
    if teamlib.bus_host_mode(root) == "cli":
        if role == "coordinator":
            lines.append(
                "Transport: cli (`" + teamlib.call_of("bus", root) + "`). Commands: "
                "`bus.py spawn --role <role> --task <S#-T#> [--slot <name>] --prompt \"...\"`; "
                "`bus.py send --to <role_or_slot> [--task <id>] --message \"...\"`; "
                "`bus.py rotate --slot <name> [--task <id>] --reason <compaction|failed|stale> [--prompt \"...\"]`; "
                "`bus.py retire --slot <name> --reason \"...\"`; `bus.py status`."
            )
        else:
            lines.append("Transport: cli (`{0}`). Send hand-overs and messages with "
                         "`{0} send --to <role_or_slot> [--task <id>] --message \"...\"`.".format(teamlib.call_of("bus", root)))
    lines += [line for line in [begun_under_another(root, hook_input)] if line]
    marker = teamlib.read_marker(root, session) or {}
    recorded_folder = marker.get("folder") or ""
    cwd_now = hook_input.get("cwd") or os.getcwd()
    if (recorded_folder and os.path.isdir(recorded_folder)
            and not teamlib.is_main_folder(recorded_folder)
            and teamlib.is_main_folder(cwd_now)):
        lines.append("Your working directory moved to the project's main folder while your %s worktree is %s: "
                     "switch back to your worktree before editing or committing." % (role, recorded_folder))
    if role == "coordinator":
        lines += ["To enter: " + line for line in to_enter(root, pmap)]
        lines += ["To log: " + line for line in to_log(root, pmap)]
        lines += ["To deliver: " + line for line in to_deliver(root)]
        lines += ["Uncertified: " + line for line in not_certified(root)]
    return lines


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["--look"]:
            look(*sys.argv[2:4])
        else:
            main()
    except Exception as error:  # noqa: BLE001 - this hook informs; it must never stand in the way
        sys.stderr.write("[team mode line] nothing was printed: %s: %s\n" % (type(error).__name__, error))
    sys.exit(0)
