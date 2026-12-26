"""What the author typed, kept for the guards: the mode, the approvals, and what the Coordinator decided in autopilot.

The records lie in the git folder that all worktrees share, in `team-author`, and only the team's hooks write them
(docs/commands-and-modes.md, Sections 2 and 6). A record that is missing or cannot be read means the strict case: the
mode is manual, and nothing is approved.
"""
from __future__ import annotations

import contextlib
import datetime
import functools
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import time

import teamlib
from teamlib import AUTHOR_FOLDER, TASK_ID, common_dir

# What the Coordinator decides in autopilot, and what each rule is.
RULES = {
    "A2": "the task list of a stage",
    "A3": "a pull request on a reserved path",
    "A4": "the plan: what it leaves open, or a change of it",
    "A5": "held-out data that may have reached the work through a text that was not sealed",
    "A6": "the close of a stage, and the start of the next",
}
NEVER_AUTOPILOT = ("R1", "R4")  # the team's own rules, and what touches held-out data: hard limits, in every mode
RESERVED_CLASSES = ("R1", "R2", "R3", "R4", "R5", "R6")
READING_WAIT = 3600  # how long a shown reading of an approval in free words can be confirmed


def folder(root):
    return common_dir(root) / AUTHOR_FOLDER


def _read(root, name):
    try:
        data = json.loads((folder(root) / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(root, name, data):
    place = folder(root)
    place.mkdir(parents=True, exist_ok=True)
    teamlib.write_whole(place / name, json.dumps(data, ensure_ascii=False, indent=1))


def changing(root):
    """Held around what reads a file of the author's record, changes it and writes it back: a hook, the page and a delivery
    may do so at one moment."""
    return teamlib.locked(folder(root) / "record.lock")


def _append(root, name, entry):
    place = folder(root)
    place.mkdir(parents=True, exist_ok=True)
    with open(place / name, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(dict(entry, t=int(time.time())), ensure_ascii=False) + "\n")


def _lines(root, name):
    try:
        text = (folder(root) / name).read_text(encoding="utf-8")
    except OSError:
        return []
    found = []
    for line in text.splitlines():
        try:
            found.append(json.loads(line))
        except ValueError:
            continue
    return found


def typed(root, session, command, result, via=None):
    """Keep one command as the author typed it, and what came of it."""
    entry = {"session": session, "typed": command, "result": result}
    if via:
        entry["via"] = via
    _append(root, "commands.jsonl", entry)


def commands(root, since=0):
    """The commands that the record holds as typed since then, refused ones too."""
    return [one for one in _lines(root, "commands.jsonl") if one.get("t", 0) >= since]


# ---------------------------------------------------------------------------
# the mode


class Mode:
    """The mode of the project as the record says it, read anew at each use."""

    def __init__(self, data, now=None):
        now = time.time() if now is None else now
        self._raw = data if isinstance(data, dict) else {}
        self.data = self._raw if self._raw.get("mode") == "autopilot" else {}
        self.ended = bool(self.data) and bool(self.data.get("end")) and now >= self.data["end"]
        if self.ended:
            self.data = {}

    @property
    def autopilot(self):
        return bool(self.data)

    @property
    def unread(self):
        """The author's words on the end that the Coordinator has not read into a fixed form yet."""
        return bool(self.data.get("unread"))

    @property
    def allowed_reserved(self):
        """Reserved classes the author allowed the Coordinator to merge in manual mode (never R1 or R4)."""
        raw = self._raw.get("allowed_reserved")
        if not isinstance(raw, list):
            return []
        return sorted({name for name in raw if name in RESERVED_CLASSES and name not in NEVER_AUTOPILOT})

    def rule(self, name, pmap):
        """Why a rule of autopilot does not hold now, or None where it does."""
        if not self.autopilot:
            return "the mode is manual"
        if self.unread:
            return "the author's words on the end of autopilot are not read into a fixed form yet"
        if name in self.data.get("off", []):
            return "the author switched %s off for this time" % name
        if name in autopilot_of(pmap).get("off", []):
            return "the project map switches %s off" % name
        return None

    def bars(self, task):
        """Why a task may not be taken up while this mode lasts, or None."""
        match = TASK_ID.fullmatch(task or "")
        if not self.autopilot or not match:
            return None
        last = self.data.get("last_stage")
        if last is not None and int(match.group(1)) > last:
            return "the author's autopilot ends with stage %d" % last
        for barred in self.data.get("barred", []):
            if task == barred or barred == "stage " + match.group(1):
                return "the author barred %s for this autopilot" % barred
        return None

    def line(self):
        if not self.autopilot:
            if self.allowed_reserved:
                return "manual; reserved merges allowed: " + ", ".join(self.allowed_reserved)
            return "manual"
        parts = ["autopilot since " + stamp(self.data.get("since"))]
        if self.unread:
            parts.append("the author's words are not read into a fixed form yet: \"%s\"" % self.data.get("words", ""))
        if self.data.get("end"):
            parts.append("until " + stamp(self.data["end"]))
        if self.data.get("last_stage") is not None:
            parts.append("to the close of stage %d" % self.data["last_stage"])
        if self.data.get("barred"):
            parts.append("not started: " + ", ".join(self.data["barred"]))
        if self.data.get("off"):
            parts.append("switched off: " + ", ".join(self.data["off"]))
        if self.data.get("watched"):
            parts.append("watched by the Coordinator alone: \"%s\"" % self.data["watched"])
        return "; ".join(parts)


def stamp(seconds):
    return datetime.datetime.fromtimestamp(seconds).strftime("%d %b %H:%M").lstrip("0") if seconds else "?"


def mode(root, now=None):
    return Mode(_read(root, "mode.json"), now)


def raw_mode(root):
    return _read(root, "mode.json")


def set_mode(root, data):
    _write(root, "mode.json", data)


def autopilot_of(pmap):
    """The map's field `autopilot`, or the default: every rule holds, and no further path waits."""
    data = pmap.data.get("autopilot")
    return data if isinstance(data, dict) else {}


def stay_awake(seconds=None):
    """Keep a Mac from sleeping while the team is in autopilot; the process that does, or None."""
    program = shutil.which("caffeinate")
    if not program:
        return None
    limit = max(1, int(seconds)) if seconds is not None else None
    return subprocess.Popen([program, "-i"] + (["-t", str(limit)] if limit else []), stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True).pid


def may_sleep(pid):
    if not pid:
        return
    try:
        name = subprocess.run(["ps", "-p", str(pid), "-o", "comm="], capture_output=True, text=True).stdout
        if "caffeinate" in name:  # the number may be another program's by now
            os.kill(int(pid), signal.SIGTERM)
    except (OSError, ValueError):
        pass


def refresh_awake(root, end=None):
    """Stop any prior caffeinate process recorded in mode.json and start one matching `end`."""
    may_sleep(raw_mode(root).get("awake"))
    return stay_awake(max(1, int(end - time.time())) if end is not None else None)


def allow_reserved(root, classes):
    """Add reserved classes the Coordinator may merge in manual mode; refuses R1, R4 and unknown names."""
    picked = []
    for name in classes:
        upper = name.upper()
        if upper not in RESERVED_CLASSES:
            raise ValueError("%r is no reserved class. Classes are %s" % (name, ", ".join(RESERVED_CLASSES)))
        if upper in NEVER_AUTOPILOT:
            raise ValueError("%s waits for the author in every mode and cannot be allowed" % upper)
        picked.append(upper)
    if not picked:
        raise ValueError("name at least one reserved class, such as R2")
    data = dict(raw_mode(root))
    updated = sorted(set(mode(root).allowed_reserved) | set(picked))
    data["allowed_reserved"] = updated
    set_mode(root, data)
    return updated


def clear_reserved(root, classes=None):
    """Revoke standing reserved merge permission for named classes, or for all classes when none are named."""
    data = dict(raw_mode(root))
    current = set(mode(root).allowed_reserved)
    if not classes:
        data.pop("allowed_reserved", None)
        set_mode(root, data)
        return []
    for name in classes:
        upper = name.upper()
        if upper not in RESERVED_CLASSES:
            raise ValueError("%r is no reserved class. Classes are %s" % (name, ", ".join(RESERVED_CLASSES)))
        current.discard(upper)
    updated = sorted(current)
    if updated:
        data["allowed_reserved"] = updated
    else:
        data.pop("allowed_reserved", None)
    set_mode(root, data)
    return updated


def release_words(words):
    """What the words after `/team-mode release` name: ("all", None) or (role, task). ValueError where they name nothing."""
    parts = [teamlib.bare(word) for word in words.split()]
    if parts == ["all"]:
        return "all", None
    if parts == ["coordinator"]:
        return "coordinator", "records"
    if len(parts) == 2 and parts[0] in teamlib.ROLES and TASK_ID.fullmatch(parts[1]):
        return parts[0], parts[1]
    raise ValueError("`/team-mode release` takes `coordinator`, a role and its task such as `developer S1-T3`, or `all`")


def release_slots(root, words):
    """The author frees a role, or every role, whoever holds it. Returns lines for the author."""
    import slots  # here and not above: it reads this file itself
    role, task = release_words(words)
    if role != "all":
        freed = slots.release(root, role, task, "the author freed it")
        return ["Freed: %s%s. The session %s changes nothing for the team any more, and a fresh session can set the role."
                % ("the " + role, "" if role == "coordinator" else " on " + task, str(freed.get("session_id"))[:8])]
    freed, kept = slots.reset(root, "the author freed every role")
    if kept is not None:
        return ["The record of who holds which role could not be read. It is kept as %s, and a new one is begun." % kept.name,
                "Every session of the team is to be started fresh: none that set its role before now is let in again."]
    return ["Freed: %s. These sessions change nothing for the team any more, and fresh ones can set the roles."
            % (", ".join("%s on %s" % (one.get("role"), one.get("task")) for one in freed) or "nothing, since no role was held")]


def stage_pending(root, kind, session, payload):
    """Hold a validated role.py command until role.py itself runs (two-phase commit against host refusals)."""
    _write(root, "pending-%s.json" % kind, {"session": session, "payload": payload, "t": time.time()})


def read_pending(root, kind, within=120):
    data = _read(root, "pending-%s.json" % kind)
    if not data or time.time() - data.get("t", 0) > within:
        return None
    return data


def clear_pending(root, kind):
    (folder(root) / ("pending-%s.json" % kind)).unlink(missing_ok=True)


_LEAD = re.compile(r"^(?:(?:keep\s+)?(?:work(?:ing)?|run(?:ning)?|go(?:ing)?|continu(?:e|ing))\s+)+", re.I)
_ZH_LEAD = re.compile(r"^(?:(?:继续)?(?:工作|运行|跑)\s*)+")
_CLOCK = re.compile(r"(?:until|till)?\s*(\d{4}-\d\d-\d\d)?[ T]?(\d{1,2}):(\d\d)", re.I)
_ZH_CLOCK = re.compile(r"(?:到|至)?\s*(\d{4}-\d\d-\d\d)?[ T]?(\d{1,2})[:：](\d\d)")
_FOR = re.compile(r"(?:for\s+)?(\d+)\s*(h|hours?|m|min|minutes?|d|days?)", re.I)
_ZH_FOR = re.compile(r"(\d+)\s*(?:个\s*)?(小时|分钟|天)")
_STAGE = re.compile(r"(?:until\s+|through\s+)?stage\s+(\d+)(?:\s+is\s+done)?", re.I)
_ZH_STAGE = re.compile(r"(?:到|至)?\s*第?\s*(\d+)\s*阶段(?:结束|完成)?")


def plain_end(words, now=None):
    """The end that a plain form means, as fields of the mode; None where the words need a reader."""
    now = time.time() if now is None else now
    text = " ".join(words.split()).strip(" .。")
    if not text:
        return {}
    stripped = _ZH_LEAD.sub("", _LEAD.sub("", text)).strip()
    if not stripped:
        return None
    match = _FOR.fullmatch(stripped)
    if match:
        unit = {"h": 3600, "m": 60, "d": 86400}[match.group(2)[0].lower()]
        return {"end": now + int(match.group(1)) * unit}
    match = _ZH_FOR.fullmatch(stripped)
    if match:
        unit = {"小时": 3600, "分钟": 60, "天": 86400}[match.group(2)]
        return {"end": now + int(match.group(1)) * unit}
    match = _STAGE.fullmatch(stripped) or _ZH_STAGE.fullmatch(stripped)
    if match:
        return {"last_stage": int(match.group(1))}
    match = _CLOCK.fullmatch(stripped) or _ZH_CLOCK.fullmatch(stripped)
    if match:
        return {"end": clock(match, now)}
    return None


def clock(match, now):
    day = datetime.datetime.fromtimestamp(now)
    hour, minute = int(match.group(2)), int(match.group(3))
    if hour > 23 or minute > 59:
        raise ValueError("%s is no time of day" % match.group(0).strip())
    if match.group(1):
        then = datetime.datetime.strptime(match.group(1), "%Y-%m-%d").replace(hour=hour, minute=minute)
    else:
        then = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if then.timestamp() <= now:
            then += datetime.timedelta(days=1)
    if then.timestamp() <= now:
        raise ValueError("%s is past" % match.group(0).strip())
    return then.timestamp()


def reading(arguments, now=None):
    """The fixed form of the author's words, from the arguments of `eet role mode-reading`:
    `--end "2026-12-02 08:00"`, `--stage 3`, `--bar S4-T1`, `--bar "stage 4"`, `--off A4`, `--watch "..."`."""
    now = time.time() if now is None else now
    found, index = {}, 0
    while index < len(arguments):
        name, value = arguments[index], arguments[index + 1] if index + 1 < len(arguments) else None
        if name not in ("--end", "--stage", "--bar", "--off", "--watch") or value is None:
            raise ValueError("`mode-reading` takes --end \"2026-12-02 08:00\", --stage 3, --bar S4-T1 or \"stage 4\", "
                             "--off A4, --watch \"...\", and nothing else")
        if name == "--end":
            match = _CLOCK.fullmatch(value.strip())
            if not match:
                raise ValueError("%r is no time, such as \"2026-12-02 08:00\"" % value)
            found["end"] = clock(match, now)
        elif name == "--stage":
            if not value.isdigit():
                raise ValueError("%r is no number of a stage" % value)
            found["last_stage"] = int(value)
        elif name == "--bar":
            if not TASK_ID.fullmatch(value) and not re.fullmatch(r"stage \d+", value):
                raise ValueError("%r is no task id and no stage" % value)
            found.setdefault("barred", []).append(value)
        elif name == "--off":
            if value not in RULES:
                raise ValueError("%r is none of the rules %s" % (value, ", ".join(RULES)))
            found.setdefault("off", []).append(value)
        else:
            found["watched"] = value
        index += 2
    return found


# ---------------------------------------------------------------------------
# approvals


def _sum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def approve_delegation(root, number, text):
    with changing(root):
        data = _read(root, "approvals.json")
        data.setdefault("delegations", {})[number] = _sum(text)
        _write(root, "approvals.json", data)


def approve_pull(root, number, head):
    """The author's word for a pull request at one commit. A later commit is another matter, and has no word."""
    with changing(root):
        data = _read(root, "approvals.json")
        data.setdefault("pulls", {})[str(int(number))] = {"head": head, "t": int(time.time())}
        _write(root, "approvals.json", data)


def approved_pull(root, number, head):
    entry = (_read(root, "approvals.json").get("pulls") or {}).get(str(int(number))) or {}
    return bool(head) and entry.get("head") == head


def approved_pulls(root):
    """{number: head} of what the author approved and what is not merged yet, as far as this computer knows."""
    found = _read(root, "approvals.json").get("pulls") or {}
    return {int(number): entry.get("head", "") for number, entry in found.items() if number.isdigit() and isinstance(entry, dict)}


def drop_pull(root, number, head=None):
    """Take the author's word for a pull request back: whatever it was for, or only where it was for the commit `head`."""
    with changing(root):
        data = _read(root, "approvals.json")
        entry = (data.get("pulls") or {}).get(str(int(number)))
        if entry is not None and (head is None or entry.get("head") == head):
            del data["pulls"][str(int(number))]
            _write(root, "approvals.json", data)


LANDED = "delivered.json"  # what became of the team's merges (tools/delivery.py writes it)


def landed(root):
    """What is known of the merges so far: {commit: entry}, and up to which commit the default branch was looked at.

    `unknown` says that nothing can be read from it about what is not there: the file is damaged, or it was, and the
    default branch was not looked at since."""
    try:
        data = json.loads((folder(root) / LANDED).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"commits": {}, "upto": "", "accepted": {}}
    except (OSError, ValueError):
        data = None
    if isinstance(data, dict) and isinstance(data.get("commits"), dict) and isinstance(data.get("accepted", {}), dict) \
            and all(isinstance(entry, dict) for entry in data["commits"].values()):
        return data
    return {"commits": {}, "upto": "", "accepted": {}, "damaged": True, "unknown": True}


UNKNOWN = ("the record of what landed (%s) could not be read, so nobody knows what is certified. "
           "`eet deliver --audit` reads it again from the default branch" % LANDED)


def uncertified(root):
    """{task: entry with its commit} of the merged tasks that are neither certified nor accepted by the author."""
    data = landed(root)
    accepted = data.get("accepted") or {}
    return {task: dict(entry, task=task, commit=commit) for commit, entry in data["commits"].items()
            if entry.get("kind") == "task" and entry.get("problem") and commit not in accepted for task in entry.get("tasks") or []}


def holds(root, tasks):
    """Why work that rests on these tasks waits: one line for each of them that is not certified."""
    if tasks and landed(root).get("unknown"):
        return [UNKNOWN]
    known = uncertified(root)
    return ["%s (%s; the author accepts it with `%s`)" % (task, known[task]["problem"], to_accept(task, known[task])) for task in tasks if task in known]


def not_logged(root):
    """{commit: entry} of what the author accepted as it landed, and the decision log is not known to name yet."""
    return {commit: entry for commit, entry in (landed(root).get("accepted") or {}).items() if not entry.get("logged")}


def keep_logged(root, commits):
    with changing(root):
        data = landed(root)
        known = [commit for commit in commits if commit in (data.get("accepted") or {})]
        if known and not data.get("damaged"):
            for commit in known:
                data["accepted"][commit]["logged"] = True
            _write(root, LANDED, data)


def to_accept(task, entry):
    """What the author types to take a task as it landed: by its pull request, or by its id where none brought it."""
    return "/team-approve PR %d" % entry["pr"] if entry.get("pr") else "/team-approve " + task


def set_workers(root, number, typed):
    """The limit of writing workers, as the author typed it: it holds from the next start (`teamlib.worker_limit`)."""
    _write(root, teamlib.LIMIT_FILE, {"limit": number, "since": int(time.time()), "typed": typed})


def approved(root, text):
    """Whether the author approved this text of a delegation."""
    return _sum(text) in (_read(root, "approvals.json").get("delegations") or {}).values()


def keep_reading(root, session, items, shown=()):
    """The reading of an approval in free words, shown to the author, who confirms it with `/team-approve yes`."""
    _write(root, "reading.json", {"session": session, "items": items, "shown": list(shown), "t": int(time.time())})


def shown_reading(root, within):
    """What a reading that was kept a moment ago shows to the author, or None."""
    data = _read(root, "reading.json")
    return data.get("shown") if time.time() - data.get("t", 0) <= within else None


def take_reading(root, session, now=None):
    data = _read(root, "reading.json")
    (folder(root) / "reading.json").unlink(missing_ok=True)
    now = time.time() if now is None else now
    if data.get("session") != session or now - data.get("t", 0) > READING_WAIT:
        return None
    return data.get("items")


def drop_reading(root):
    (folder(root) / "reading.json").unlink(missing_ok=True)


def keep_words(root, session, words):
    _write(root, "words.json", {"session": session, "words": words, "t": int(time.time())})


def words_waiting(root, session):
    data = _read(root, "words.json")
    return data.get("words") if data.get("session") == session and time.time() - data.get("t", 0) < READING_WAIT else None


# ---------------------------------------------------------------------------
# what was decided in the author's place, for the author's review


def decided(root, rule, entry, sentence, session):
    _append(root, "decided.jsonl", {"rule": rule, "entry": entry, "sentence": sentence, "session": session})


def decisions(root, since=0):
    """What was decided since then, each once, with the last sentence said about it."""
    found = {}
    for one in _lines(root, "decided.jsonl"):
        if one.get("t", 0) >= since:
            found[(one.get("rule"), one.get("entry"))] = one
    return list(found.values())


def was_decided(root, rule, entry):
    return any((one.get("rule"), one.get("entry")) == (rule, entry) for one in _lines(root, "decided.jsonl"))


LOOK_AGAIN = 12 * 3600  # how long a look at the newest release is good for: no session waits for GitHub


def keep_newest(root, tag):
    _write(root, "latest.json", {"tag": tag, "t": time.time()})


def newest(root):
    """(the newest release that was seen, whether it is time to look again)."""
    data = _read(root, "latest.json")
    return data.get("tag"), time.time() - (data.get("t") or 0) > LOOK_AGAIN


def kept(root):
    """Whether this computer holds the author's record at all."""
    return folder(root).is_dir()


# ---------------------------------------------------------------------------
# which sessions were told that the team is in autopilot


def was_told_autopilot(root, session):
    return session in _read(root, "told.json").get("autopilot", [])


def tell(root, session, autopilot):
    if not session or was_told_autopilot(root, session) == autopilot:
        return
    with changing(root):
        known = [name for name in _read(root, "told.json").get("autopilot", []) if name != session]
        _write(root, "told.json", {"autopilot": known + [session] if autopilot else known})


# ---------------------------------------------------------------------------
# shared pull-request, delegation and mode control actions (1.0 control plane)

FETCH_WAIT = 20


def _run_cmd(root, args, run=subprocess.run, timeout=60):
    try:
        return run(list(args), cwd=str(root), capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as error:
        raise teamlib.TeamError("%s could not be run (%s)" % (args[0], error))


def _gh(root, *args, run=subprocess.run, timeout=60):
    done = _run_cmd(root, ["gh", *args], run=run, timeout=timeout)
    if done.returncode != 0:
        raise teamlib.TeamError("GitHub could not be asked (gh %s: %s)"
                                % (" ".join(args[:3]), (done.stderr or "").strip() or "exit code %d" % done.returncode))
    return done.stdout


ACTIVE_CODES = ("IN_PROGRESS", "QUEUED", "REQUESTED", "WAITING")
UNFINISHED_CODES = ACTIVE_CODES + ("PENDING", "EXPECTED")


def _moment(value):
    """A time of GitHub's as it can be compared. What has not happened yet is year 1 in its answer, and not nothing."""
    text = str(value or "")
    return "" if text.startswith("0001-") else text


def check_states(rollup):
    """{name: code} of GitHub's statusCheckRollup. The run of a check that began last decides, whatever an older one said;
    and while any run of it has not finished, the check has not."""
    grouped = {}
    for index, item in enumerate(rollup or []):
        name = item.get("name") or item.get("context") or ""
        if not name:
            continue
        status = (item.get("status") or "").upper()
        code = status if status and status != "COMPLETED" else (item.get("conclusion") or item.get("state") or status).upper()
        ended = _moment(item.get("completedAt"))
        grouped.setdefault(name, []).append((_moment(item.get("startedAt")) or ended, ended, index, code))
    found = {}
    for name, runs in grouped.items():
        runs.sort()
        unfinished = [run for run in runs if run[3] in UNFINISHED_CODES]
        found[name] = (unfinished or runs)[-1][3]
    return found


_SHA = re.compile(r"[0-9a-f]{40}")


def check_triad(rollup, names=teamlib.DELIVERY_CHECKS):
    """The checks that a delivery waits for, as the page shows them. One that GitHub does not show is pending."""
    raw = check_states(rollup)

    def map_state(code):
        if code in ("SUCCESS", "NEUTRAL", "SKIPPED"):
            return "passing"
        if code in ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED"):
            return "failing"
        return "running" if code in ACTIVE_CODES else "pending"

    return [{"name": name, "state": map_state(raw.get(name, ""))} for name in names]


def bring(root, pmap, heads):
    """What open pull requests are judged by, from the remote: the tip of the default branch as it is there now, and the commits of
    the pull requests, {number: commit}. Only objects come that are not on this computer; no ref is written. Returns the tip, or None
    where it did not come. A pull request whose commit did not come stays unread, and whoever asks for it is told so."""
    def remote(*words):
        return subprocess.run(["git", "-C", str(root), *words], capture_output=True, text=True, timeout=60, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))

    def here(commit):
        return bool(_SHA.fullmatch(commit or "")) and teamlib.git_ok(root, "cat-file", "-e", commit + "^{commit}")
    branch = "refs/heads/" + pmap.default_branch
    try:
        tip = next((line.split("\t")[0] for line in remote("ls-remote", pmap.remote, branch).stdout.splitlines() if line.endswith("\t" + branch)), None)
        refs = ["refs/pull/%d/head" % int(number) for number, head in sorted(heads.items()) if _SHA.fullmatch(head or "") and not here(head)]
        if tip and not here(tip):
            refs.append(branch)
        if refs:
            remote("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--no-auto-maintenance", "--no-recurse-submodules", "--refmap=",
                   pmap.remote, *refs)
    except (OSError, subprocess.SubprocessError):
        return None
    return tip if here(tip) else None


class _NotHere(Exception):
    pass


@functools.lru_cache(maxsize=512)
def _changed_between(root, base, head):
    """Of two whole commits, so what is read once stays true. One that is not here is asked for again the next time."""
    done = subprocess.run(["git", "-C", root, "-c", "core.quotePath=false", "diff", "--no-renames", "--numstat", "-z", "%s...%s" % (base, head)],
                          capture_output=True, encoding="utf-8", errors="surrogateescape")
    if done.returncode != 0:
        raise _NotHere
    records = [record.split("\t", 2) for record in done.stdout.split("\0") if record]
    return tuple((path, int(adds) if adds.isdigit() else 0, int(dels) if dels.isdigit() else 0) for adds, dels, path in records)


def changed_files(root, base, head):
    """What a pull request changes against the default branch, a renamed file under both its names: [(path, lines added, lines
    taken away)]. None where one of the two is not on this computer. `base` is the default branch as the remote has it (`bring`):
    against an older one, a file that came since and that the pull request takes away again is no change. GitHub's own list names a
    renamed file by its new name alone, and at most 100 files."""
    base = teamlib.git(root, "rev-parse", "--verify", "--quiet", base + "^{commit}", check=False).strip() if base else ""
    if not (_SHA.fullmatch(base) and _SHA.fullmatch(head or "")):
        return None
    try:
        return list(_changed_between(str(root), base, head))
    except _NotHere:
        return None


def only_the_author_merges(root, pmap, branch, files, before, after):
    """What of a pull request is the author's to merge beside the reserved paths, in every mode: [(what it is, one line)]. The
    delivery refuses by it, and the page shows by it. `before` and `after` give the text of a file on the default branch and at
    the pull request's commit; `pmap` is the map of the default branch."""
    found = [("sealed", name) for name in files if teamlib.matches_any(name, pmap.sealed)]
    paths = pmap.data.get("paths") or {}
    if paths.get("delegations") in files:
        found += [("delegations", line) for line in teamlib.delegation_edits(
            before(paths["delegations"]) or "", after(paths["delegations"]) or "", lambda text: approved(root, text))]
    lessons = str(paths.get("lessons") or "").rstrip("/")
    for name in files if lessons else ():
        if name.startswith(lessons + "/") and name.endswith(".md"):
            found += [("lesson", "%s: %s" % (name, line)) for line in teamlib.standing_lesson_edits(before(name) or "", after(name) or "")]
    if branch == "records":
        found += [("note", name) for name in files if teamlib.is_stage_note(pmap, name)]
    return found


def inspect_pr(root, number, run=subprocess.run):
    """Read one pull request's metadata, changed files, reserved classes (R1-R6), checks and comments."""
    fields = "number,title,state,isDraft,headRefOid,headRefName,url,body,files,comments,statusCheckRollup"
    data = json.loads(_gh(root, "pr", "view", str(number), "--json", fields, run=run))
    pmap = teamlib.ProjectMap.load(root)
    head = (data.get("headRefOid") or "").strip()
    base = bring(root, pmap, {number: head})
    try:
        reserved_map = teamlib.ProjectMap.at(root, base or pmap.default_ref())
    except teamlib.TeamError:
        reserved_map = pmap
    changed = changed_files(root, base, head)
    raw_files = (data.get("files") or []) if changed is None else [
        {"path": path, "additions": added, "deletions": gone} for path, added, gone in changed]
    files = []
    classes = set()
    for item in raw_files:
        path = item.get("path", "")
        matched = reserved_map.reserved_classes(path)
        classes.update(matched)
        files.append({
            "path": path,
            "additions": int(item.get("additions") or 0),
            "deletions": int(item.get("deletions") or 0),
            "reserved": matched[0] if matched else None,
            "reserved_classes": matched,
        })
    comments = []
    for entry in data.get("comments") or []:
        author = entry.get("author") or {}
        comments.append({
            "author": author.get("login") or "author",
            "created_at": entry.get("createdAt") or "",
            "body": entry.get("body") or "",
        })
    state = (data.get("state") or "").upper()
    return {
        "number": int(data.get("number") or number),
        "title": data.get("title") or "",
        "branch": data.get("headRefName") or "",
        "head_oid": data.get("headRefOid") or "",
        "url": data.get("url") or "",
        "state": state,
        "draft": bool(data.get("isDraft")),
        "merged": state == "MERGED",
        "closed": state == "CLOSED",
        "body": data.get("body") or "",
        "files": files,
        "reserved_classes": sorted(classes),
        "judged": changed is not None,  # False: only what GitHub's list says is known, and a reserved file may be missing in it
        "checks": check_triad(data.get("statusCheckRollup") or [], reserved_map.delivery_checks),
        "comments": comments,
    }


def diff_pr(root, number, max_bytes=131072, run=subprocess.run):
    """Fetch a pull request's unified diff, bounded cleanly to `max_bytes` UTF-8 bytes."""
    raw = _gh(root, "pr", "diff", str(number), run=run)
    encoded = raw.encode("utf-8")
    if len(encoded) <= max_bytes:
        return {"diff": raw, "truncated": False}
    trimmed = encoded[:max_bytes].decode("utf-8", "ignore") + "\n... [diff truncated]"
    return {"diff": trimmed, "truncated": True}


def merge_pr(root, number, expected_oid, confirm_reserved=False, actor="dashboard", session="", run=subprocess.run):
    """Approve and squash-merge a pull request pinned to `expected_oid`, enforcing reserved-path confirmation."""
    detail = inspect_pr(root, number, run=run)
    if detail["state"] != "OPEN" or detail["draft"]:
        why = "a draft" if detail["draft"] else detail["state"].lower()
        raise ValueError("pr_not_open: PR %d is %s and cannot be merged" % (number, why))
    if not expected_oid or detail["head_oid"] != expected_oid:
        raise ValueError("head_oid_mismatch: PR %d is at %s, expected %s"
                         % (number, detail["head_oid"][:12], str(expected_oid)[:12]))
    reserved = detail["reserved_classes"]
    if reserved and not confirm_reserved:
        raise ValueError("confirm_reserved_required: PR %d touches reserved classes (%s)" % (number, ", ".join(reserved)))
    if not detail["judged"] and not confirm_reserved:
        raise ValueError("confirm_reserved_required: the commits of PR %d could not be fetched, so it may touch reserved paths that GitHub's "
                         "list does not name" % number)
    import delivery  # here and not above: it reads this file itself
    try:
        said, outcome = delivery.deliver_for_the_author(root, number, expected_oid, session=session, run=run)
    except teamlib.TeamError as error:
        typed(root, session, "merge PR %d @ %s" % (number, expected_oid[:7]), "refused: " + str(error)[:300], via=actor)
        raise ValueError("not_delivered: PR %d was not merged: %s" % (number, error)) from error
    new_state = "MERGED" if outcome is not None else "OPEN"
    summary = "PR %d at %s (%s): %s" % (number, expected_oid[:7], ", ".join(reserved) or "no reserved path", said)
    typed(root, session, "merge PR %d @ %s" % (number, expected_oid[:7]), summary, via=actor)
    return {"number": number, "head_oid": expected_oid, "state": new_state, "merged": new_state == "MERGED",
            "certified": outcome.certified if outcome is not None else None, "reserved_classes": reserved, "summary": summary}


def comment_pr(root, number, body="", close=False, actor="dashboard", session="", run=subprocess.run):
    """Post a comment on a pull request and/or close it, writing the action to `commands.jsonl`."""
    text = (body or "").strip()
    if not text and not close:
        raise ValueError("comment body or close=True is required")
    if text:
        _gh(root, "pr", "comment", str(number), "--body", text, run=run)
    if close:
        _gh(root, "pr", "close", str(number), run=run)
    action = "close PR %d" % number if close and not text else (
        "comment and close PR %d" % number if close else "comment on PR %d" % number)
    typed(root, session, action, "ok", via=actor)
    return {"number": number, "commented": bool(text), "closed": bool(close)}


def approve_delegation_item(root, gid, actor="dashboard", session="", run=subprocess.run):
    """Approve a proposed delegation `G-<n>` pinned to its SHA-256 text on `records` or the default branch."""
    key = str(gid or "").strip().upper()
    pmap = teamlib.ProjectMap.load(root)
    try:
        _run_cmd(root, ["git", "fetch", "-q", pmap.remote], run=run, timeout=FETCH_WAIT)
    except teamlib.TeamError:
        pass
    path = pmap.path("delegations")
    found = None
    for ref in (pmap.remote + "/records", "records", pmap.default_ref()):
        entry = teamlib.delegations(teamlib.show(root, ref, path) or "").get(key)
        if entry is not None:
            found = (teamlib.delegation_text(key, entry), entry["fields"].get("Status", ""))
            break
    if found is None:
        raise ValueError("%s is not in the delegations file on `records` or the default branch" % key)
    text, status = found
    if not status.startswith("proposed"):
        raise ValueError("%s is %s already" % (key, status))
    approve_delegation(root, key, text)
    title = text.split("\n", 1)[0].lstrip("# ").strip()
    typed(root, session, "approve %s" % key, "approved: " + title, via=actor)
    return {"gid": key, "status": "approved", "title": title}


def autopilot_report(root, since, began=None, until=None, upto=None, run=subprocess.run):
    """Build the structured report of merges, Coordinator decisions and commands during an autopilot span."""
    pmap = teamlib.ProjectMap.load(root)
    fetched = False
    try:
        fetched = _run_cmd(root, ["git", "fetch", "-q", pmap.remote], run=run, timeout=FETCH_WAIT).returncode == 0
    except teamlib.TeamError:
        fetched = False
    bounds = ["--since=@%d" % (int(since) + 1)] + (["--until=@%d" % int(until)] if until else [])
    log_done = _run_cmd(root, ["git", "log", "--format=%s", *bounds, pmap.default_ref()], run=run)
    merged = [line for line in (log_done.stdout or "").splitlines() if line][:30]
    made = [one for one in decisions(root, since) if not until or (one.get("t") or 0) <= until]
    decided_lines = ["%s (%s): %s" % (one.get("entry"), one.get("rule"), one.get("sentence")) for one in made]
    kept = [one for one in commands(root)[:upto] if (one.get("t") or 0) >= since and one.get("typed") != began]
    typed_lines = ["%s: %s" % (stamp(one.get("t")), one.get("typed")) for one in kept[:30]]
    return {"fetched": fetched, "merged": merged, "decided": decided_lines, "typed": typed_lines}


def switch_mode(root, target_mode, end_words="", allowed_reserved=None, actor="dashboard", session="", run=subprocess.run):
    """Switch project mode between `manual` and `autopilot` and/or set standing manual `allowed_reserved` classes."""
    target = str(target_mode or "").strip().lower()
    if target not in ("manual", "autopilot"):
        raise ValueError("mode must be `manual` or `autopilot`")
    if allowed_reserved is not None:
        if not isinstance(allowed_reserved, list):
            raise ValueError("allowed_reserved must be a list of reserved classes")
        cleaned = []
        for item in allowed_reserved:
            upper = str(item).upper()
            if upper not in RESERVED_CLASSES:
                raise ValueError("%r is no reserved class. Classes are %s" % (item, ", ".join(RESERVED_CLASSES)))
            if upper in NEVER_AUTOPILOT:
                raise ValueError("%s waits for the author in every mode and cannot be allowed" % upper)
            if upper not in cleaned:
                cleaned.append(upper)
        cleaned.sort()
        data = dict(raw_mode(root))
        if cleaned:
            data["allowed_reserved"] = cleaned
        else:
            data.pop("allowed_reserved", None)
        set_mode(root, data)
        typed(root, session, "allow-reserved " + (" ".join(cleaned) or "none"), "ok", via=actor)

    old = raw_mode(root)
    cur = mode(root)
    report = None
    if target == "manual":
        if old.get("mode") == "autopilot":
            now = int(time.time())
            upto = len(commands(root))
            report = autopilot_report(root, old.get("since", 0), old.get("typed"), now, upto, run=run)
            may_sleep(old.get("awake"))
            last = dict({k: old[k] for k in ("since", "typed", "end") if k in old}, upto=upto)
            saved = {"mode": "manual", "since": now, "last": last, "last_report": report}
            if cur.allowed_reserved:
                saved["allowed_reserved"] = cur.allowed_reserved
            set_mode(root, saved)
            typed(root, session, "/team-mode manual", "manual", via=actor)
        else:
            may_sleep(old.get("awake"))
            report = old.get("last_report")
    else:
        plain = plain_end(end_words or "")
        if plain is None:
            raise ValueError("dashboard autopilot requires a plain end such as `8h`, `until 08:00`, `stage 3`, or empty")
        since = old.get("since") if cur.autopilot else None
        awake_pid = refresh_awake(root, plain.get("end"))
        saved = {"mode": "autopilot", "since": since or int(time.time()),
                 "typed": ("/team-mode autopilot " + (end_words or "")).strip(),
                 "words": (end_words or "").strip(), "session": session, "awake": awake_pid}
        if cur.allowed_reserved:
            saved["allowed_reserved"] = cur.allowed_reserved
        saved.update(plain)
        set_mode(root, saved)
        typed(root, session, saved["typed"], mode(root).line(), via=actor)

    final = mode(root)
    return {
        "mode": "autopilot" if final.autopilot else "manual",
        "autopilot": final.autopilot,
        "allowed_reserved": final.allowed_reserved,
        "end": final.data.get("end"),
        "stage": final.data.get("last_stage"),
        "report": report,
    }


def change_worker_limit(root, limit, actor="dashboard", session=""):
    """Update the writing-worker parallel limit with audit logging."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0 or limit > 12:
        raise ValueError("limit must be an integer between 0 and 12")
    cmd = "/team-worker-parallel %d" % limit
    set_workers(root, limit, cmd)
    typed(root, session, cmd, "limit=%d" % limit, via=actor)
    return {"limit": limit}
