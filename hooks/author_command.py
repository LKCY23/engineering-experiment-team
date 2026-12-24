#!/usr/bin/env python3
"""Carries out what the author types: a hook that runs when a person types a slash command of the team.

Claude Code calls it before the session sees the command, and only for a command that a person typed: not for a skill
that Claude loads, and not for a command inside a message (docs/commands-and-modes.md, Section 2; docs/dependencies.md).
It acts, keeps the line as typed in the
author's record, and tells the session what to show.

Where it cannot act it says so and changes nothing. Exit code 2 stops the command.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team author command] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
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

import json  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

import authorlib  # noqa: E402
import installed  # noqa: E402
import slots  # noqa: E402
import teamlib  # noqa: E402
from teamlib import Refusal  # noqa: E402


class Typed:
    """One command: what was typed, in which session, and what the project is."""

    def __init__(self, hook_input, root):
        self.name = teamlib.bare(hook_input.get("command_name"))
        self.words = " ".join((hook_input.get("command_args") or "").split())
        self.session = hook_input.get("session_id", "")
        self.permission_mode = hook_input.get("permission_mode") or ""
        self.root = root
        self.pmap = teamlib.ProjectMap.load(root)
        # The author's own command runs in every session, also where the session's marker cannot be read.
        marker = teamlib.read_marker(root, self.session) or {}
        self.role, self.task = marker.get("role"), marker.get("task")

    @property
    def line(self):
        return ("/" + self.name + " " + self.words).strip()


def run(typed, *args, timeout=60):
    try:
        done = subprocess.run(list(args), cwd=str(typed.root), capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refusal("%s could not be run (%s). Nothing was changed" % (args[0], error))
    return done


def gh(typed, *args):
    done = run(typed, "gh", *args)
    if done.returncode != 0:
        raise Refusal("GitHub could not be asked (gh %s: %s). Nothing was changed"
                      % (" ".join(args[:3]), done.stderr.strip() or "exit code %d" % done.returncode))
    return done.stdout


# ---------------------------------------------------------------------------
# what is shown


def newest(typed, key):
    """A record as the Coordinator has it: on the branch `records`, or on the default branch where that is further."""
    path = typed.pmap.path(key)
    for ref in (typed.pmap.remote + "/records", "records", typed.pmap.default_ref()):
        text = teamlib.show(typed.root, ref, path)
        if text is not None:
            return text
    return ""


def author_list(typed):
    rows = teamlib.author_list(newest(typed, "board"))
    if rows is None:
        return ["The board has no list for the author yet."]
    if not rows:
        return ["Nothing waits for the author."]
    return ["Waiting for the author:"] + [
        "- %s, since %s: %s. Blocks: %s. Settle it with: %s" % tuple(
            row.get(name, "?") for name in ("No.", "Since", "What", "Blocks", "Settle it with")) for row in rows]


def roles_now(typed):
    """The sessions that set a role, newest first, one line for each role."""
    found = {}
    place = teamlib.marker_dir(typed.root)
    for path in place.glob("*.json") if place.is_dir() else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("role") and data.get("set", 0) >= found.get(data["role"], {}).get("set", 0):
            found[data["role"]] = data
    return ["Roles that were set: " + (", ".join("%s (%s, %s)" % (role, data.get("task"), authorlib.stamp(data.get("set")))
                                                 for role, data in sorted(found.items())) or "none")]


# ---------------------------------------------------------------------------
# /team-mode


def stay_awake(seconds=None):
    return authorlib.stay_awake(seconds)


def may_sleep(pid):
    authorlib.may_sleep(pid)


FETCH_WAIT = 20  # seconds: GitHub out of reach must not keep the author's return waiting


def since_then(typed, since, began=None, until=None, upto=None):
    """What happened in autopilot: the merges, what the Coordinator decided in the author's place, and what the author's
    record says was typed, but for the command that began it. GitHub out of reach leaves what this computer last saw.
    `until` ends the time, and `upto` the record of commands by its number of lines: the command that ended autopilot is
    written after it, maybe in the same second."""
    lines = []
    try:
        fetched = run(typed, "git", "fetch", "-q", typed.pmap.remote, timeout=FETCH_WAIT).returncode == 0
    except Refusal:
        fetched = False
    if not fetched:
        lines.append("GitHub could not be reached: the merges are those this computer last saw.")
    bounds = ["--since=@%d" % (int(since) + 1)] + (["--until=@%d" % int(until)] if until else [])
    log = run(typed, "git", "log", "--format=%s", *bounds, typed.pmap.default_ref()).stdout
    merged = [title for title in log.splitlines() if title]
    lines += ["Merged: " + (str(len(merged)) if merged else "nothing")] + ["- " + title for title in merged[:30]]
    made = [one for one in authorlib.decisions(typed.root, since) if not until or (one.get("t") or 0) <= until]
    lines.append("Decided in the author's place, to confirm or override one by one: " + ("" if made else "nothing"))
    lines += ["- %s, %s (%s): %s" % (one.get("entry"), one.get("rule"), authorlib.RULES.get(one.get("rule"), "?"),
                                     one.get("sentence")) for one in made]
    kept = [one for one in authorlib.commands(typed.root)[:upto] if (one.get("t") or 0) >= since and one.get("typed") != began]
    if kept:  # nobody should have typed in autopilot: what stands here is the author's to recognise
        lines.append("Typed in the author's name in autopilot: %d" % len(kept))
        lines += ["- %s: `%s`" % (authorlib.stamp(one.get("t")), one.get("typed")) for one in kept[:30]]
    return lines


def team_mode(typed):
    old = authorlib.raw_mode(typed.root)
    mode = authorlib.mode(typed.root)
    first, _, rest = typed.words.partition(" ")
    if not typed.words:
        return ["The mode: %s." % mode.line()] + roles_now(typed) + author_list(typed), False
    if first in ("allow-reserved", "clear-reserved"):
        classes = [part.strip(",") for part in rest.split() if part.strip(",")]
        try:
            updated = authorlib.allow_reserved(typed.root, classes) if first == "allow-reserved" else authorlib.clear_reserved(typed.root, classes)
        except ValueError as error:
            raise Refusal("%s. Nothing was changed" % error)
        if updated:
            return ["Standing reserved merge permission in manual mode: %s (excluding `records` plan changes, R1, R4, and sealed paths)."
                    % ", ".join(updated), "The mode: %s." % authorlib.mode(typed.root).line()], False
        return ["Standing reserved merge permission in manual mode is cleared.", "The mode: %s." % authorlib.mode(typed.root).line()], False
    if first == "release":
        try:
            return authorlib.release_slots(typed.root, rest), False
        except (ValueError, slots.SlotError) as error:
            raise Refusal("%s. Nothing was changed" % error)
    if first == "manual" and not rest:
        if old.get("mode") != "autopilot":
            may_sleep(old.get("awake"))  # a record that is not read any more may still keep the computer awake
            last = old.get("last") or {}
            if not last:
                return ["The mode is manual. It was manual before as well."] + author_list(typed), False
            # Typed again: the report of the last autopilot, which the record keeps, is shown again.
            head = ["The mode is manual, as it was. The last autopilot began on %s and ended on %s:"
                    % (authorlib.stamp(last.get("since")), authorlib.stamp(old.get("since")))]
            return head + since_then(typed, last.get("since", 0), last.get("typed"), old.get("since"), last.get("upto")) \
                + author_list(typed), False
        # The report first: the mode changes only once it is made, and the record keeps what it was made from.
        now = int(time.time())
        head = ["The mode is manual again; autopilot began on %s." % authorlib.stamp(old.get("since"))]
        if mode.ended:
            head.append("Its end had come on %s." % authorlib.stamp(old.get("end")))
        upto = len(authorlib.commands(typed.root))
        report = since_then(typed, old.get("since", 0), old.get("typed"), now, upto)
        may_sleep(old.get("awake"))
        last = dict({key: old[key] for key in ("since", "typed", "end") if key in old}, upto=upto)
        saved = {"mode": "manual", "since": now, "last": last}
        if mode.allowed_reserved:
            saved["allowed_reserved"] = mode.allowed_reserved
        authorlib.set_mode(typed.root, saved)
        return head + report + author_list(typed) + (
            ["You are the Coordinator: stop the hourly check, log the return, and take the author through the decisions one "
             "by one (`reference/autopilot.md` of the skill `team-coordinate`)."] if typed.role == "coordinator" else []), True
    if first != "autopilot":
        raise Refusal("`/team-mode` takes nothing, `manual`, or `autopilot` with an end or a limit in your words after it, "
                      "or `allow-reserved <class...>` / `clear-reserved`, or `release <coordinator | role task | all>`. Nothing was changed")
    if typed.pmap.default_ref() is None:
        raise Refusal("the project has no default branch to read. Nothing was changed")
    try:
        plain = authorlib.plain_end(rest)
    except ValueError as error:
        raise Refusal("%s. Nothing was changed" % error)
    if plain is None and typed.role != "coordinator":
        raise Refusal("these words need the Coordinator to read them: type them in its session. Here a plain end works: "
                      "`8h`, `until 08:00`, `stage 3`, or nothing. Nothing was changed")
    may_sleep(old.get("awake"))
    # Typed again in autopilot, the command changes the end. What was decided since the hand-over stays to be confirmed.
    since = old.get("since") if mode.autopilot else None
    data = {"mode": "autopilot", "since": since or int(time.time()), "typed": typed.line, "words": rest, "session": typed.session,
            "awake": stay_awake(plain["end"] - time.time() if plain and plain.get("end") else None)}
    if mode.allowed_reserved:
        data["allowed_reserved"] = mode.allowed_reserved
    if plain is None:
        data["unread"] = True
    else:
        data.update(plain)
    authorlib.set_mode(typed.root, data)
    lines = ["The mode: %s." % authorlib.mode(typed.root).line()]
    if typed.permission_mode not in ("auto", "bypassPermissions"):
        lines.append("This session is in the permission mode \"%s\". What it would ask the author is refused in "
                     "autopilot; the automatic mode asks less." % typed.permission_mode)
    if typed.role == "coordinator":
        lines.append("You are the Coordinator: go on in this turn with `reference/autopilot.md` of the skill `team-coordinate`%s."
                     % (", beginning with the author's words" if plain is None else ""))
    else:
        lines += roles_now(typed)
        lines.append("The sessions of the roles that are missing are started by the Coordinator, in a turn the author "
                     "begins there: say so where a role is missing.")
    return lines, typed.role == "coordinator"


# ---------------------------------------------------------------------------
# /team-approve

_ITEM = re.compile(r"(?:PR\s*#?|#)(\d+)|(G-\d+)|\b(S\d+-T\d+)\b", re.I)


def items_of(words):
    """The items that words name exactly, or None where they hold more than items."""
    found = [("PR", int(match.group(1))) if match.group(1) else ("G", match.group(2).upper()) if match.group(2) else ("task", match.group(3).upper())
             for match in _ITEM.finditer(words)]
    left = re.sub(r"[\s,;]+|\band\b", "", _ITEM.sub("", words), flags=re.I)
    return found if found and not left else None


def pull_request(typed, number):
    data = json.loads(gh(typed, "pr", "view", str(number), "--json",
                         "number,title,state,isDraft,headRefOid,headRefName,files,statusCheckRollup"))
    names = [item.get("path", "") for item in data.get("files") or []]
    reserved = teamlib.ProjectMap.at(typed.root, typed.pmap.default_ref())
    classes = sorted({group for name in names for group in reserved.reserved_classes(name)})
    results = authorlib.check_states(data.get("statusCheckRollup") or [])
    green = all(results.get(name) == "SUCCESS" for name in reserved.delivery_checks)
    return data, names, classes, green


def accept_as_it_landed(typed, what):
    """The author's word for a task that was merged past the team: from now on other work may rest on it."""
    import delivery
    name = "PR %d" % what if isinstance(what, int) else what
    try:
        entry = delivery.accept_as_it_landed(typed.root, what)
    except teamlib.TeamError as why:
        raise Refusal("what landed as %s could not be looked at: %s. Nothing was changed" % (name, why))
    if entry is None:
        return "%s: nothing that has landed under this name waits for the author" % name
    return "%s, which landed at %s, is accepted as it landed (%s). The Coordinator logs this with the reason, and tasks that rest on " \
           "it may go on" % (", ".join(entry["tasks"]), entry["commit"][:7], entry["problem"])


def merge(typed, number):
    """The author's word is for this pull request at the commit it has now. It is delivered at once where that is possible, and
    otherwise once its checks have passed, by the Coordinator; a further commit ends it."""
    import delivery
    data, names, classes, _ = pull_request(typed, number)
    if data.get("state") == "MERGED":
        return accept_as_it_landed(typed, number)
    if data.get("state") != "OPEN" or data.get("isDraft"):
        return "PR %d is %s: not merged" % (number, "a draft" if data.get("isDraft") else data.get("state", "?").lower())
    commit = data.get("headRefOid", "")
    what = "PR %d \"%s\" at %s (%s; %s): " % (
        number, data.get("title"), commit[:7], ", ".join(classes) or "no reserved path",
        ", ".join(names[:4]) + (" and %d more" % (len(names) - 4) if len(names) > 4 else ""))
    try:
        said, _ = delivery.deliver_for_the_author(typed.root, number, commit, session=typed.session)
    except teamlib.TeamError as why:
        return what + "NOT merged: %s" % why
    return what + said


def delegation_text(typed, number):
    run(typed, "git", "fetch", "-q", typed.pmap.remote)
    path = typed.pmap.path("delegations")
    for ref in (typed.pmap.remote + "/records", typed.pmap.default_ref()):
        entry = teamlib.delegations(teamlib.show(typed.root, ref, path) or "").get(number)
        if entry is not None:
            return teamlib.delegation_text(number, entry), entry["fields"].get("Status", "")
    raise Refusal("%s is not in the delegations file, on `records` or on the default branch. Nothing was approved" % number)


def approve(typed, kind, what):
    if kind == "PR":
        return merge(typed, what)
    if kind == "task":
        return accept_as_it_landed(typed, what)
    text, status = delegation_text(typed, what)
    if not status.startswith("proposed"):
        return "%s is %s already" % (what, status)
    authorlib.approve_delegation(typed.root, what, text)
    return "%s is approved as it stands: \"%s\". The Coordinator puts it in force with its next records pull request" % (
        what, text.split("\n", 1)[0].lstrip("# "))


def waiting_pull_requests(typed):
    numbers = []
    for row in teamlib.author_list(newest(typed, "board")) or []:
        for match in re.finditer(r"\bPR\s*#?(\d+)|pull request (\d+)", " ".join(row.values()), re.I):
            number = int(match.group(1) or match.group(2))
            if number not in numbers:
                numbers.append(number)
    return numbers


def team_approve(typed):
    words = typed.words
    if not words:
        authorlib.drop_reading(typed.root)
        return author_list(typed), False
    if words.lower() == "yes":
        items = authorlib.take_reading(typed.root, typed.session)
        if not items:
            raise Refusal("there is no reading to confirm in this session, or it is older than an hour. Nothing was approved")
        for item in items:
            if item["kind"] == "PR" and pull_request(typed, item["what"])[0].get("headRefOid") != item["at"]:
                raise Refusal("PR %d has changed since it was shown. Nothing was approved" % item["what"])
        return [approve(typed, item["kind"], item["what"]) for item in items], False
    authorlib.drop_reading(typed.root)
    if words.lower() == "all":
        lines = []
        for number in waiting_pull_requests(typed):
            data, _, classes, green = pull_request(typed, number)
            if "R1" in classes:
                lines.append("PR %d changes the team's own rules (R1): approve it by its number" % number)
            elif data.get("state") != "OPEN" or data.get("isDraft") or not green:
                lines.append("PR %d is left: %s" % (number, "a check is not green" if data.get("state") == "OPEN"
                                                    and not data.get("isDraft") else "it is not open, or a draft"))
            else:
                lines.append(merge(typed, number))
        return lines or ["No pull request is on the author's list."], False
    items = items_of(words)
    if items is not None:
        return [approve(typed, kind, what) for kind, what in items], False
    if re.fullmatch(r"[\d\s,]+", words):
        raise Refusal("a bare number is not taken: write `PR %s` for a pull request, or `G-%s` for a delegation. Nothing "
                      "was approved" % (words.split()[0].strip(","), words.split()[0].strip(",")))
    authorlib.keep_words(typed.root, typed.session, words)
    return ["Nothing is approved yet: the author's words \"%s\" need a reading." % words] + author_list(typed) + [
        "Read the words against this list and nothing else, and record the items with `%s "
        "approval-reading PR 14 G-1`, as a call of its own. Show the author the items as that command prints them, and say "
        "that `/team-approve yes` approves exactly these. Where the words set a condition, record nothing and tell the author "
        "that a condition is no approval." % teamlib.call_of("role", typed.root)], True


# ---------------------------------------------------------------------------
# /team-worker-parallel


def team_worker_parallel(typed):
    if not typed.words:
        limit, since = teamlib.worker_limit(typed.root)
        return ["The limit of writing workers that one task may use at once for parallel pieces: %d (%s). Nothing is "
                "changed." % (limit, "set by the author on " + authorlib.stamp(since) if since else "the team's own")], False
    if not typed.words.isdigit():
        raise Refusal("`/team-worker-parallel` takes one whole number. Nothing was changed")
    authorlib.set_workers(typed.root, int(typed.words), typed.line)
    return ["The author set the limit of writing workers to %d. It holds from the next start of a writing worker; "
            "workers that already run go on. A build that rule E1 raised keeps its one writing worker whatever the limit. "
            "This session changes nothing." % int(typed.words)], False


# ---------------------------------------------------------------------------
# /team-dashboard and /team-update: both use the installed copy; a hook may, a session's shell may not

REACHES = ("local", "lan", "public")


def copy_of(typed, tag=None):
    """The installed copy of the team at a release, by default the newest, with its page; and what to tell the author."""
    repository = typed.pmap.data.get("team_repository", "")
    try:
        tag = tag or installed.newest(repository)
        if teamlib.as_plugin():  # beside the others: the one that this session runs with stays what it is
            here, said = installed.install(repository, tag)
            return here, tag, said
        here = installed.bring(repository, tag)
        said = []
        why = installed.page(here, repository, tag)
        if why:
            said.append(why[0].upper() + why[1:])
        for name in installed.links(here):
            said.append("Your command /%s now comes from the installed copy, %s." % (name, here))
    except installed.Missing as why:
        raise Refusal("the team's release could not be fetched: %s. Nothing was changed in the project" % why)
    return here, tag, said


# ---------------------------------------------------------------------------
# /team-update


def team_update(typed):
    words = typed.words.split()
    wanted = [word if word.startswith("v") else "v" + word for word in words if re.fullmatch(r"v?\d+\.\d+\.\d+", word)]
    others = [word for word in words if not re.fullmatch(r"v?\d+\.\d+\.\d+", word)]
    if len(wanted) > 1 or any(word not in ("show", "migrate") for word in others):
        raise Refusal("`/team-update` takes nothing, `show`, `migrate`, or a release such as v1.2.3. Nothing was changed")
    here, tag, said = copy_of(typed, wanted[0] if wanted else None)
    authorlib.keep_newest(typed.root, tag) if not wanted else None
    args = [sys.executable, os.path.join(str(here), "tools", "selfupdate.py"), "--project", str(teamlib.main_folder(typed.root)),
            "--to", tag] + ["--" + word for word in others]
    try:
        done = subprocess.run(args, cwd=str(here), capture_output=True, text=True, timeout=540)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refusal("the update could not be run (%s)" % error)
    lines = [line for line in (done.stdout + done.stderr).splitlines() if line.strip()]
    if done.returncode == 3:
        return ["The update needs the author; nothing has %s." % ("changed for this project, and the release is installed beside the others"
                if teamlib.as_plugin() else "reached the project")] + lines + said, False
    if done.returncode != 0:
        raise Refusal("the update was not done, and nothing has reached the project: " + "\n".join(lines))
    return lines + said, False


def page(top, *args):
    python = str(installed.ensure_venv(top))
    try:
        done = subprocess.run([python, "-m", "status.server"] + list(args), cwd=top, capture_output=True, text=True,
                              timeout=90)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refusal("the page's program could not be run (%s)" % error)
    return done.returncode, [line for line in (done.stdout + done.stderr).splitlines() if line.strip()]


def build_page(top):
    """Build the page where it is missing or older than its sources; what to tell the author, if anything."""
    ui = os.path.join(top, "status", "ui")
    built = os.path.join(ui, "dist", "index.html")
    sources = [os.path.join(ui, name) for name in ("index.html", "package.json", "pnpm-lock.yaml")]
    for folder, _, names in os.walk(os.path.join(ui, "src")):
        sources += [os.path.join(folder, name) for name in names]
    newest_source = max([os.path.getmtime(name) for name in sources if os.path.isfile(name)] or [0])
    if os.path.isfile(os.path.join(ui, "dist", ".release")) and os.path.isfile(built):
        return []  # the page that came with the release
    if os.path.isfile(built) and os.path.getmtime(built) >= newest_source:
        return []
    program = shutil.which("pnpm")
    failed = "pnpm is not installed"
    for args in (["install", "--frozen-lockfile"], ["build"]) if program else ():
        try:
            done = subprocess.run([program, "--dir", ui] + args, capture_output=True, text=True, timeout=240)
            failed = "" if done.returncode == 0 else ((done.stdout + done.stderr).strip().splitlines() or ["?"])[-1]
        except (OSError, subprocess.TimeoutExpired) as error:
            failed = str(error)
        if failed:
            break
    if not failed:
        return ["The page was built."]
    if os.path.isfile(built):
        return ["The page is older than its sources, and could not be built again (%s). It is started as it is." % failed]
    raise Refusal("the page is not built, and could not be built (%s). In %s: `pnpm --dir status/ui install "
                  "--frozen-lockfile`, then `pnpm --dir status/ui build`. Nothing was changed" % (failed, top))


def team_dashboard(typed):
    # The plugin's own folder, behind the link that the session may have been given: the page and the sessions are of one release.
    top = os.path.realpath(teamlib.OWN.parent) if teamlib.as_plugin() else str(installed.place())
    said = []
    if not os.path.isfile(os.path.join(top, "status", "server", "background.py")):
        here, _, said = copy_of(typed)
        top = str(here)
    project = str(teamlib.main_folder(typed.root))
    words = typed.words
    given = re.sub(r"""["']""", "", words)
    for name in (project, str(typed.root)):
        given = given.replace(" ".join(name.split()), "")
    left = given.split()
    public_origin = None
    allow_lan_writes = False
    positional = []
    idx = 0
    while idx < len(left):
        token = left[idx]
        if token == "--allow-lan-writes":
            allow_lan_writes = True
            idx += 1
        elif token == "--public-origin" and idx + 1 < len(left):
            public_origin = left[idx + 1]
            idx += 2
        elif token.startswith("--public-origin="):
            public_origin = token.split("=", 1)[1]
            idx += 1
        else:
            positional.append(token)
            idx += 1
    if any(word not in REACHES + ("stop", "forget") for word in positional) or len(positional) > 1:
        raise Refusal("inside a project, `/team-dashboard` takes nothing, `local`, `lan`, `public`, `stop` or `forget` "
                      "(plus optional `--public-origin <https://...>` and `--allow-lan-writes`). "
                      "Another project is connected from its own sessions. Nothing was changed")
    order = positional[0] if positional else ""
    if order == "stop":
        return page(top, "stop")[1], False
    if order == "forget":
        return page(top, "forget", project)[1] + ["The recording goes on until the author removes the folder `team-status` "
                                                  "in the project's git folder."], False
    built = build_page(top)
    code, lines = page(top, "add", project)
    if code != 0:
        raise Refusal("the project was not connected: " + " ".join(lines))
    lines = said + built + lines
    start_args = []
    if order:
        start_args += ["--reach", order]
    if public_origin:
        start_args += ["--public-origin", public_origin]
    if allow_lan_writes:
        start_args.append("--allow-lan-writes")
    code, more = page(top, "start", *start_args)
    if not public_origin:
        more = [line for line in more if not line.lstrip().startswith("Over HTTPS:")]
    lines += more
    if code != 0:
        raise Refusal("the page was not started: " + " ".join(more))
    return lines + ["The part after `k=` is a secret: who has it and reaches this computer reads the page. A session is "
                    "recorded from its start: one that ran before the project was connected appears after it is started "
                    "again. The page goes on until the computer restarts."], False


COMMANDS = {"team-mode": team_mode, "team-approve": team_approve, "team-worker-parallel": team_worker_parallel,
            "team-dashboard": team_dashboard, "team-update": team_update}


def decide(hook_input):
    if hook_input.get("hook_event_name") != "UserPromptExpansion" or hook_input.get("expansion_type") != "slash_command":
        return
    act = COMMANDS.get(teamlib.bare(hook_input.get("command_name")))
    root = teamlib.project_root(hook_input.get("cwd") or os.getcwd())
    if act is None or root is None:
        return
    if hook_input.get("agent_id"):
        raise Refusal("a worker types no command of the author's")
    beside = teamlib.beside_the_files(root)
    if beside:
        if ":" not in str(hook_input.get("command_name")):
            return  # the project's own copy carries it out, and once is enough
        raise Refusal("nothing was done: " + beside)
    typed = Typed(hook_input, root)
    try:
        lines, goes_on = act(typed)
    except Refusal as refusal:
        authorlib.typed(root, typed.session, typed.line, "refused: " + str(refusal)[:300])
        raise
    # The page's address holds a secret, which the record does not keep.
    authorlib.typed(root, typed.session, typed.line, re.sub(r"k=\S+", "k=...", lines[0] if lines else "")[:300])
    told = ["[Engineering Experiment Team] The author typed `%s`. It has been carried out; this is what came of it:" % typed.line]
    told += lines
    told.append("Show the author these lines, without adding to them%s." % (
        ", and go on as they say" if goes_on else ". Then go on with what this session was doing, if anything"))
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptExpansion",
                                             "additionalContext": "\n".join(told)[:9500]}}, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(teamlib.run_guard(decide, "author command"))
