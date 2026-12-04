"""What the author typed, kept for the guards: the mode, the approvals, and what the Coordinator decided in autopilot.

The records lie in the git folder that all worktrees share, in `team-author`, and only the team's hooks write them
(docs/commands-and-modes.md, Sections 2 and 6). A record that is missing or cannot be read means the strict case: the
mode is manual, and nothing is approved.
"""
from __future__ import annotations

import datetime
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
    partial = place / (name + ".partial")
    partial.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(partial, place / name)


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


def typed(root, session, command, result):
    """Keep one command as the author typed it, and what came of it."""
    _append(root, "commands.jsonl", {"session": session, "typed": command, "result": result})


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
    """The fixed form of the author's words, from the arguments of `role.py mode-reading`:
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
    data = _read(root, "approvals.json")
    data.setdefault("delegations", {})[number] = _sum(text)
    _write(root, "approvals.json", data)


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
    known = [name for name in _read(root, "told.json").get("autopilot", []) if name != session]
    _write(root, "told.json", {"autopilot": known + [session] if autopilot else known})
