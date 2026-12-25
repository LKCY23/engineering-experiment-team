"""Who holds each role on each task: one session at a time, on both hosts (docs/session-bus.md, Section 3.2).

A role marker is what a session says it is; a slot is what the team lets it be. The slots are in `registry.json`, in the
git folder that all worktrees share, beside the signaling bus that began the file. The hooks of a Desktop session and the
status server write the same file from different processes, so every change is made under a lock of the operating system
(`locked`). Reading takes no lock: the file is replaced whole.

A slot is `starting`, `active` or `released`. Four rules hold on both hosts:

- one session holds a role on a task, and nobody takes a slot from a session that holds it. One that ended gives way to a
  session that goes on in its worktree; the Coordinator's alone does not: only the author frees it;
- one session works in a worktree: two that hold a slot never share one, whatever their roles and tasks are;
- a session that was released never holds a slot again, under any role: another has its work by then;
- a registry that cannot be read is not an empty one: nothing is allowed and nothing is written until the author resets it.

The lock is never held while a session starts. Whoever starts one reserves the slot, lets go of the lock, starts the
session and then confirms it, because the new session's own hook takes the lock to claim the slot.

It uses only Python's standard library. `check.py`, `teamlib.py` and `authorlib.py` do not import it at load: CI runs them
from a folder that holds those three files alone.
"""
from __future__ import annotations

import contextlib
import json
import os
import secrets
import time

import teamlib

REGISTRY = "registry.json"
LOCK = "registry.lock"
STARTING, ACTIVE, RELEASED = "starting", "active", "released"
LIVE = (STARTING, ACTIVE)
RESERVATION_WAIT = 300.0  # seconds after which a reservation whose starter is gone holds nothing


class SlotError(teamlib.TeamError):
    """Why a slot is not given, in words for the session that asked."""


class Damaged(SlotError):
    """The registry cannot be read. It is never taken for an empty one."""


class Taken(SlotError):
    """Another session holds this role on this task."""


class Gone(SlotError):
    """This session was released, and does not come back."""


# ---------------------------------------------------------------------------
# the file and its lock


def place(folder):
    return teamlib.bus_folder(folder) / REGISTRY


def empty():
    return {"slots": {}, "released": {}, "spawn_history": [], "crash_streaks": {}, "circuit_open": None, "stale_alerts": {}}


def load(folder):
    """The registry, or a new one where there is no file yet. `Damaged` where there is one that cannot be read."""
    path = place(folder)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return empty()
    except (OSError, ValueError) as error:
        raise Damaged(_damaged(path, type(error).__name__)) from None
    if not isinstance(data, dict):
        raise Damaged(_damaged(path, "it is no list of fields"))
    registry = dict(empty(), **data)
    if not isinstance(registry["slots"], dict) or not isinstance(registry["released"], dict) \
            or not all(isinstance(record, dict) for record in registry["slots"].values()):
        raise Damaged(_damaged(path, "its slots cannot be read"))
    for record in registry["slots"].values():
        if record.get("status") == "retired":  # the word of releases before 0.25.0
            record["status"] = RELEASED
            if record.get("session_id"):
                registry["released"].setdefault(record["session_id"], _farewell(record, record.get("retire_reason") or "retired",
                                                                                record.get("retired_at") or 0))
    return registry


def _damaged(path, why):
    return ("the record of who holds which role, %s, cannot be read (%s), and it is not taken for an empty one: no session does "
            "anything for the team until the author types `/team-mode release all` and starts fresh sessions" % (path.name, why))


@contextlib.contextmanager
def locked(folder, wait=teamlib.LOCK_WAIT):
    """Hold the registry's lock against every other process and thread. The same thread may take it again inside."""
    with contextlib.ExitStack() as held:
        try:
            held.enter_context(teamlib.locked(teamlib.bus_folder(folder) / LOCK, wait))
        except teamlib.Busy:
            raise SlotError("the record of who holds which role is locked by another process for more than %d seconds. "
                            "Nothing was changed; try again" % wait) from None
        yield


def save(folder, registry):
    path = place(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    teamlib.write_whole(path, json.dumps(registry, ensure_ascii=False, indent=2) + "\n")


@contextlib.contextmanager
def change(folder):
    """Read, change and write the registry under its lock. Nothing is written where the block raises."""
    with locked(folder):
        registry = load(folder)
        yield registry
        save(folder, registry)


# ---------------------------------------------------------------------------
# reading a registry


def is_live(record, now=None):
    """Whether a slot is held: by a session, or by a start that is still under way."""
    if record.get("status") == STARTING and not record.get("session_id"):
        return (time.time() if now is None else now) - float(record.get("created_at") or 0) <= RESERVATION_WAIT
    return record.get("status") in LIVE


def live(registry, now=None):
    return [record for record in registry["slots"].values() if is_live(record, now)]


def of_session(registry, session):
    """The slot that a session holds, or None."""
    return next((record for record in registry["slots"].values()
                 if session and record.get("session_id") == session and record.get("status") in LIVE), None)


def holder(registry, role, task, now=None):
    """The slot in which this role is held on this task, or None."""
    return next((record for record in live(registry, now) if record.get("role") == role and record.get("task") == task), None)


def _same_place(one, other):
    """Whether two paths are one folder, however they are written: through a link, or in other letters where the disk does not
    tell them apart."""
    if not one or not other:
        return False
    try:
        return os.path.samefile(str(one), str(other))
    except OSError:
        return os.path.realpath(str(one)) == os.path.realpath(str(other))


def _written_out(worktree):
    """A worktree's path as the registry holds it: in full, since other processes that read it stand in other folders."""
    if not str(worktree or "").strip():
        raise SlotError("the session's worktree is not known, so it takes no role")
    return os.path.abspath(str(worktree))


def in_worktree(registry, worktree, now=None):
    """The slots that are held in this worktree. More than one stands there only in a record of an earlier release."""
    return [record for record in live(registry, now) if _same_place(record.get("worktree"), worktree)]


def free_name(registry, role):
    """A name for a slot that nobody named: the role, or the role with a number where that is held."""
    number, name = 1, role
    while name in registry["slots"] and is_live(registry["slots"][name]):
        number += 1
        name = "%s-%d" % (role, number)
    return name


def _what(role, task):
    return "the Coordinator" if role == "coordinator" else "the %s on %s" % (role, task)


def _stamp(seconds):
    return time.strftime("%d %b %H:%M", time.localtime(float(seconds))) if seconds else "an unknown time"


# ---------------------------------------------------------------------------
# changing a registry, inside `change`


def _farewell(record, reason, now):
    return {"slot": record.get("slot"), "role": record.get("role"), "task": record.get("task"), "at": round(float(now), 3),
            "reason": str(reason)}


def let_go(registry, record, reason, now=None):
    """Release a slot. Its session is remembered, so that it does not come back."""
    now = time.time() if now is None else now
    if record.get("session_id"):
        registry["released"][record["session_id"]] = _farewell(record, reason, now)
    record.update(status=RELEASED, released_at=round(float(now), 3), release_reason=str(reason), updated_at=round(float(now), 3))
    record.pop("token", None)


def reserve(registry, name, role, task, now=None, **fields):
    """Hold a slot for a session that does not exist yet. The caller lets go of the lock, starts it, and confirms."""
    now = time.time() if now is None else now
    record = dict({"slot": name, "role": role, "task": task, "session_id": None, "worktree": "", "title": "", "turns": 0,
                   "host": "cli"}, **fields)
    record.update(status=STARTING, token=secrets.token_hex(8), created_at=round(float(now), 3), updated_at=round(float(now), 3))
    registry["slots"][name] = record
    return record["token"]


def _reserved(registry, name, token):
    record = registry["slots"].get(name)
    return record if record is not None and token and record.get("token") == token else None


def confirm(folder, name, token, session, worktree, now=None):
    """The session that a slot was reserved for has started."""
    now, worktree = time.time() if now is None else now, _written_out(worktree)
    with change(folder) as registry:
        record = _reserved(registry, name, token)
        if record is None or record.get("session_id") not in (None, session):
            raise Gone("the slot %s was given up while its session started: the session is not in use" % name)
        _refuse_a_shared_worktree(registry, worktree, [record], now)
        record.update(status=ACTIVE, session_id=session, worktree=worktree, updated_at=round(float(now), 3))
        record.pop("token", None)
        return dict(record)


def abandon(folder, name, token, reason, now=None):
    """The start failed: the slot is free again, and nobody holds it."""
    with change(folder) as registry:
        record = _reserved(registry, name, token)
        if record is not None:
            let_go(registry, record, reason, now)


# ---------------------------------------------------------------------------
# what a session's own hook does


def _how_to_free(role, task, folder):
    if role == "coordinator":
        return "Only the author frees the Coordinator's role, after `/clear` as well, by typing `/team-mode release coordinator`"
    return "If that session is gone, the Coordinator frees the role: %s release %s %s \"why\"" % (teamlib.call_of("role", folder), role, task)


def _refuse_a_shared_worktree(registry, worktree, apart, now=None):
    """Raise where a slot other than those `apart` is held in this worktree, also one whose session has ended: it may be opened again."""
    for there in in_worktree(registry, worktree, now):
        if not any(there is record for record in apart):
            raise Taken("the worktree %s is the workplace of %s (%s, since %s), and two sessions never work in one. Change nothing here, and "
                        "tell the Coordinator: this role needs a worktree of its own. The app starts a session in the folder of the one "
                        "that started it where it was not asked for a worktree, or could not make one because the project's main folder is "
                        "not trusted in the app. %s" % (
                            worktree, _what(there.get("role"), there.get("task")), str(there.get("session_id"))[:8], _stamp(there.get("created_at")),
                            _how_to_free(there.get("role"), there.get("task"), worktree)))


def _why_not(registry, session, role, task, worktree, set_at=None, slot=None, now=None):
    """(the slot that this claim ends, or None); raises where the slot is not this session's to take."""
    gone = registry["released"].get(session)
    if gone:
        raise Gone("this session was released as %s on %s (%s), and a released session does not come back. Start a fresh session "
                   "for new work" % (_what(gone.get("role"), gone.get("task")), _stamp(gone.get("at")), gone.get("reason")))
    if set_at is not None and set_at < float(registry.get("not_before") or 0):
        raise Gone("the author released every session on %s, this one with them. Start a fresh session for new work"
                   % _stamp(registry["not_before"]))
    mine = of_session(registry, session)
    if mine is not None and mine.get("role") != role:
        raise Taken("this session is %s. One session holds one role" % _what(mine.get("role"), mine.get("task")))
    if mine is not None and not _same_place(mine.get("worktree"), worktree):
        raise Taken("this session is %s in the worktree %s, and stays there, for another task as well. %s is for a session of its own" % (
            _what(role, mine.get("task")), mine.get("worktree"), worktree))
    other, ended = holder(registry, role, task, now), None
    if other is not None and other is not mine:
        if other.get("status") == STARTING and not other.get("session_id"):
            if not slot or slot != other.get("slot"):  # else the server reserved it for this very session
                raise Taken("a session is being started as %s at this moment" % _what(role, task))
        elif mine is None and not slot and other.get("ended") and role != "coordinator" and _same_place(other.get("worktree"), worktree):
            ended = other  # its session has ended, and this one, which holds nothing yet, goes on in its worktree, as after `/clear`
        else:
            raise Taken("another session is %s already (%s, since %s), and two never do the same work. %s" % (
                _what(role, task), str(other.get("session_id"))[:8], _stamp(other.get("created_at")), _how_to_free(role, task, worktree)))
    _refuse_a_shared_worktree(registry, worktree, [mine, other], now)
    return ended


def check_claim(folder, session, role, task, worktree, set_at=None, slot=None, now=None):
    """Raise where `claim` would, and change nothing."""
    _why_not(load(folder), session, role, task, _written_out(worktree), set_at, slot, now)


def claim(folder, session, role, task, worktree, set_at=None, slot=None, now=None):
    """Make a session the holder of a role on a task. A holder may take up another task, in the worktree it is in."""
    now, worktree = time.time() if now is None else now, _written_out(worktree)
    with change(folder) as registry:
        ended = _why_not(registry, session, role, task, worktree, set_at, slot, now)
        if ended is not None:
            let_go(registry, ended, "its session ended, and another goes on in its worktree", now)
        record = of_session(registry, session)
        if record is None:
            reserved = registry["slots"].get(slot) if slot else None
            if reserved is not None and reserved.get("status") == STARTING and not reserved.get("session_id"):
                record = reserved  # its starter still confirms it
            else:
                name = ended["slot"] if ended is not None else free_name(registry, role)
                record = {"slot": name, "title": "", "turns": 0, "created_at": round(float(now), 3), "status": ACTIVE,
                          "host": teamlib.bus_host_mode(folder)}
                registry["slots"][name] = record
        record.update(role=role, task=task, session_id=session, worktree=worktree, updated_at=round(float(now), 3))
        record.pop("ended", None)
        return dict(record)


def note_end(folder, session, now=None):
    """A session has ended: it still holds its slot, and a session that goes on in its worktree may take it over, unless it is
    the Coordinator's."""
    if of_session(load(folder), session) is None:
        return
    with change(folder) as registry:
        record = of_session(registry, session)
        if record is not None:
            record["ended"] = round(float(time.time() if now is None else now), 3)


def note_return(folder, session):
    """A session that had ended was opened again before another took its place."""
    record = of_session(load(folder), session)
    if record is None or not record.get("ended"):
        return
    with change(folder) as registry:
        record = of_session(registry, session)
        if record is not None:
            record.pop("ended", None)


def never_the_team_s(folder, session):
    """Whether a session has no marker and no slot, and never had a slot. A registry that cannot be read says nothing against
    a session without a marker: the author's own work goes on while the team's stands still."""
    if teamlib.marker_state(folder, session)[0] != "missing":
        return False
    try:
        registry = load(folder)
    except Damaged:
        return True
    return of_session(registry, session) is None and session not in registry["released"]


def begun_in():
    """The project in which Claude Code started the session of this hook, or None. A shell's `cd` does not move it."""
    folder = os.environ.get("CLAUDE_PROJECT_DIR")
    return teamlib.project_root(folder) if folder else None


def project_of(hook_input):
    """The project whose rules a call is judged by, or None where it concerns none of the team's.

    It is the one that the session stands in, in whichever worktree. A session does not leave its rules behind with a `cd` to a
    folder outside, nor to another project, whatever lies there: where the project it was started in holds it, that one counts.
    A project holds a session that has or had a role there or was started as one, and where it has the team's files itself every
    session. Of its own project the worktree counts that its marker names.
    """
    here, own, session = teamlib.project_root(hook_input.get("cwd") or os.getcwd()), begun_in(), hook_input.get("session_id") or ""
    if own is None or here is not None and (str(here) == str(own) or teamlib.same_repository(here, own)):
        return here
    try:
        held = not teamlib.as_plugin() or started_as(hook_input) or not never_the_team_s(own, session)
        if here is not None and not held:
            return here
        folder = (teamlib.read_marker(own, session) or {}).get("folder")
    except teamlib.TeamError:
        return here  # the folder it was started in is in no repository
    return folder and os.path.isdir(folder) and teamlib.project_root(folder) or own


def started_as(hook_input):
    """The role that a session was started as with the plugin's own `--agent eet:<role>`, or None. An agent of the author's that is
    called `developer` as well is none of the team's, and in a worker's call the kind is the worker's and not the session's."""
    kind = str(hook_input.get("agent_type") or "")
    if not teamlib.as_plugin() or hook_input.get("agent_id") or not kind.startswith(teamlib.PLUGIN + ":"):
        return None
    return teamlib.bare(kind) if teamlib.bare(kind) in teamlib.ROLES else None


def ordinary(root, hook_input):
    """Whether a call comes from a session that has the team's plugin and nothing else of the team, so that no guard holds it.

    It is asked of the project that the call concerns, of the one that the session stands in, and of the one it was started in:
    a role goes on being one wherever it reaches. A session that was started as a role is none, also before it has set it. A
    project that holds the team's files itself has its guards in every session, as before.
    """
    if not teamlib.as_plugin() or started_as(hook_input):
        return False
    here = teamlib.project_root(hook_input.get("cwd") or os.getcwd())
    return all(never_the_team_s(place, hook_input.get("session_id") or "") for place in {str(place) for place in (root, here, begun_in()) if place})


def standing(folder, session, started=None):
    """Why a session does nothing for the team at this moment, or None where nothing stands against it.

    A session that is none of the team's has no marker and no slot, and nothing is asked of it. One that has or had
    either is let through only where both are there, whole, and say the same. `started` is the role that it was started as
    (`started_as`): until it has set that role, it reads and changes nothing.
    """
    state, marker = teamlib.marker_state(folder, session)
    if state == "damaged":
        return teamlib.DAMAGED
    try:
        registry = load(folder)
    except Damaged as why:
        return str(why) if marker or started else None
    record, gone = of_session(registry, session), registry["released"].get(session)
    if marker is None:
        known = record or gone
        return ("this session was %s, and its role marker is missing, so the team does nothing for it. Start a fresh session"
                % _what(known.get("role"), known.get("task"))) if known else started and (teamlib.beside_the_files(folder) or (
                    "this session was started as the %s and holds no role yet, so it may read, and changes nothing. Run `eet role set %s %s` "
                    "before anything else" % (started, started, "records" if started == "coordinator" else "<task id>")))
    why = teamlib.marker_problem(folder, session)
    if why:
        return why
    if gone:
        return ("this session was released as %s on %s (%s). Another session may have its work, so it changes nothing any more: "
                "it may read, and say what it knows" % (_what(gone.get("role"), gone.get("task")), _stamp(gone.get("at")), gone.get("reason")))
    if record is None or (record.get("role"), record.get("task")) != (marker["role"], marker["task"]):
        return ("this session says it is %s, and the team's record does not show it as the holder. Set the role again: "
                "%s set %s %s" % (_what(marker["role"], marker["task"]), teamlib.call_of("role", folder), marker["role"], marker["task"]))
    return None


# ---------------------------------------------------------------------------
# releasing


def release(folder, role, task, reason, now=None, held_by=None):
    """Free a role on a task, whoever holds it, or only where `held_by` still does. Who may ask is the caller's to judge."""
    with change(folder) as registry:
        record = holder(registry, role, task, now)
        if record is None:
            raise SlotError("nobody holds %s now" % _what(role, task))
        if held_by is not None and record.get("session_id") != held_by:
            raise SlotError("another session holds %s by now" % _what(role, task))
        let_go(registry, record, reason, now)
        return dict(record)


def release_all(folder, reason, now=None):
    """Free every slot, as a change of the host does. Returns what was freed."""
    with change(folder) as registry:
        freed = live(registry, now)
        for record in freed:
            let_go(registry, record, reason, now)
        return [dict(record) for record in freed]


def reset(folder, reason, now=None):
    """The author's way out: free everything. A registry that cannot be read is kept beside a new one, and since it no
    longer tells which sessions were released, no session whose role was set before this moment holds a slot again."""
    now = time.time() if now is None else now
    with locked(folder):
        try:
            return release_all(folder, reason, now), None
        except Damaged:
            kept = place(folder).with_name("registry.damaged-%d.json" % int(now))
            os.replace(place(folder), kept)
            save(folder, dict(empty(), not_before=round(float(now), 3)))
            return [], kept
