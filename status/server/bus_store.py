"""Persistent dual-host lock, logical slot registry, mailbox state machine, and anti-stall watchdog (docs/session-bus.md)."""
from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import authorlib  # noqa: E402
import slots  # noqa: E402
import teamlib  # noqa: E402

from . import build, events as live_events  # noqa: E402

DEFAULT_MAX_ACTIVE_SESSIONS = 6
DEFAULT_MAX_PER_ROLE = 2
SPAWN_RATE_WINDOW_S = 600.0
SPAWN_RATE_LIMIT = 6
RAPID_CRASH_WINDOW_S = 60.0
RAPID_CRASH_LIMIT = 2
MAX_DELIVERY_RETRIES = 2
RETRY_BACKOFF_S = (5.0, 20.0)
ROTATE_HINT_TURNS = 25
MAX_KEPT_HISTORY = 500
VALID_DRIVERS = ("tui", "headless")
SLOT_NAME_RE = re.compile(r"[a-z][a-z0-9-]{0,31}")


def normalize_driver(driver):
    """Map canonical or legacy driver names onto `tui` or `headless`."""
    d = str(driver or "headless").strip().lower()
    return "headless" if d == "sdk" else d


class BusError(ValueError):
    status_code = 400


class BusAuthError(BusError):
    status_code = 403


class BusRoutingError(BusError):
    status_code = 404


class BusConflictError(BusError):
    status_code = 409


class BusCapError(BusError):
    status_code = 429


class BusCircuitOpenError(BusError):
    status_code = 429


def _empty_mailbox():
    return {"messages": []}


class BusStore:
    """Thread-safe file-backed signaling bus and lifecycle ledger stored in `<git-common-dir>/team-bus/`."""

    def __init__(self, rotate_hint_turns=ROTATE_HINT_TURNS):
        self._lock = threading.RLock()
        self.rotate_hint_turns = int(rotate_hint_turns)

    def _folder(self, root):
        folder = teamlib.bus_folder(root)
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def _read_json(self, root, name, default_factory):
        path = teamlib.bus_folder(root) / name
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, teamlib.TeamError):
            return default_factory()
        return data if isinstance(data, dict) else default_factory()

    def _write_json(self, root, name, data):
        folder = self._folder(root)
        target = folder / name
        partial = folder / (name + ".partial." + secrets.token_hex(4))
        partial.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(partial, target)

    def _append_mailbox_log(self, root, event_name, msg, extra=None):
        folder = self._folder(root)
        entry = {
            "at": round(time.time(), 3),
            "event": event_name,
            "id": msg.get("id"),
            "to_slot": msg.get("to_slot"),
            "to_session": msg.get("to_session"),
            "state": msg.get("state"),
            "retries": msg.get("retries", 0),
        }
        if msg.get("error"):
            entry["error"] = msg["error"]
        if extra:
            entry.update(extra)
        with open(folder / "mailbox.jsonl", "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    @contextlib.contextmanager
    def _held(self, root):
        """Hold the bus against this process's threads and against the hooks of every session, which write the same
        registry. Never while a session starts: its own hook waits for this lock."""
        with self._lock:
            try:
                with slots.locked(root):
                    yield
            except slots.SlotError as error:
                raise BusConflictError(str(error)) from error

    def _load_registry(self, root):
        try:
            return slots.load(root)
        except slots.Damaged as error:
            raise BusConflictError(str(error)) from error

    def registry(self, root):
        """The registry as it is now, for reading alone."""
        with self._lock:
            return self._load_registry(root)

    def _save_registry(self, root, reg):
        slots.save(root, reg)

    def _load_mailbox(self, root):
        box = self._read_json(root, "mailbox.json", _empty_mailbox)
        if not isinstance(box.get("messages"), list):
            box["messages"] = []
        return box

    def _save_mailbox(self, root, box):
        msgs = box.get("messages") or []
        terminal = [m for m in msgs if m.get("state") in ("delivered", "escalated")]
        live = [m for m in msgs if m.get("state") not in ("delivered", "escalated")]
        if len(terminal) > MAX_KEPT_HISTORY:
            keep = set(m["id"] for m in terminal[-MAX_KEPT_HISTORY:])
            msgs = [m for m in msgs if m.get("state") not in ("delivered", "escalated") or m.get("id") in keep]
        box["messages"] = msgs
        self._write_json(root, "mailbox.json", box)

    # ------------------------------------------------------------------
    # Active-host mutual-exclusion lock (`host.json`)

    def get_host(self, root):
        with self._lock:
            data = dict(teamlib.bus_host(root))
            if data.get("driver") == "sdk":
                data["driver"] = "headless"
            return data

    def is_cli_active(self, root):
        with self._lock:
            return teamlib.bus_host_mode(root) == "cli"

    def acquire_cli_host(
        self,
        root,
        port=8765,
        pid=None,
        driver="headless",
        max_active_sessions=DEFAULT_MAX_ACTIVE_SESSIONS,
        max_per_role=DEFAULT_MAX_PER_ROLE,
        switch_host=False,
        now=None,
        split_backend=None,
        coord_pane_id=None,
        tmux_socket=None,
        client_path=None,
        anthropic_base_url=None,
        tui_relay_port=None,
    ):
        ts = float(time.time() if now is None else now)
        driver = normalize_driver(driver)
        if driver not in VALID_DRIVERS:
            raise BusError("unknown driver %r; expected one of %s" % (driver, ", ".join(VALID_DRIVERS)))
        if int(max_active_sessions) < 2:
            raise BusError("max_active_sessions must be at least 2")
        if int(max_per_role) < 1:
            raise BusError("max_per_role must be at least 1")

        main = teamlib.main_folder(root).resolve()
        with self._held(main):
            reg = self._load_registry(main)
            known_cli_ids = {s.get("session_id") for s in reg["slots"].values()
                             if s.get("session_id") and s.get("host") != "desktop"}
            status_dir = build.status_folder(main)
            if not switch_host and status_dir.is_dir():
                active_events = live_events.sessions(live_events.read_events(status_dir), ts)
                busy_desktop = [
                    sid for sid, rec in active_events.items()
                    if sid not in known_cli_ids and rec.get("state") in ("working", "waiting")
                ]
                if busy_desktop:
                    raise BusConflictError(
                        "desktop_sessions_active: %d Desktop session(s) are currently working or waiting (%s); "
                        "stop them first or pass switch_host=True"
                        % (len(busy_desktop), ", ".join(busy_desktop[:3]))
                    )
            host_data = {
                "host_mode": "cli",
                "active": True,
                "version": teamlib.loaded_version(),
                "project_root": str(main),
                "server_port": int(port),
                "server_pid": int(os.getpid() if pid is None else pid),
                "driver": driver,
                "max_active_sessions": int(max_active_sessions),
                "max_per_role": int(max_per_role),
                "started_at": round(ts, 3),
                "split_backend": str(split_backend).strip() if split_backend else None,
                "coord_pane_id": str(coord_pane_id).strip() if coord_pane_id else None,
                "tmux_socket": str(tmux_socket).strip() if tmux_socket else None,
                "client_path": str(client_path) if client_path else None,
                "tui_relay_port": int(tui_relay_port) if tui_relay_port else None,
            }
            if anthropic_base_url:
                host_data["anthropic_base_url"] = str(anthropic_base_url).strip()
            if teamlib.bus_host_mode(main) != "cli":
                for rec in slots.live(reg, ts):
                    slots.let_go(reg, rec, "the project went over to the command line", ts)
                self._save_registry(main, reg)
            self._write_json(main, "host.json", host_data)
            coord_rec = reg["slots"].get("coordinator")
            if coord_pane_id and coord_rec and coord_rec.get("status") == "active":
                coord_rec["pane_id"] = str(coord_pane_id).strip()
                if split_backend:
                    coord_rec["pane_backend"] = str(split_backend).strip()
                coord_rec["updated_at"] = round(ts, 3)
                self._save_registry(main, reg)
            return host_data

    def release_cli_host(self, root, now=None):
        ts = float(time.time() if now is None else now)
        main = teamlib.main_folder(root).resolve()
        with self._held(main):
            data = self.get_host(main)
            was_cli = teamlib.bus_host_mode(main) == "cli"
            data.update({"host_mode": "desktop", "active": False, "stopped_at": round(ts, 3)})
            self._write_json(main, "host.json", data)
            try:
                if was_cli:  # stopped twice, it takes nothing from the sessions of the app
                    slots.release_all(main, "cli-stop", ts)
            except slots.Damaged:
                pass  # nobody holds anything by a registry that cannot be read, and only the author resets it
            return data

    def retire_missing_worktrees(self, root, now=None):
        """Release any active registry slot whose linked worktree directory no longer exists on disk."""
        ts = float(time.time() if now is None else now)
        main = teamlib.main_folder(root).resolve()
        retired = []
        with self._held(main):
            reg = self._load_registry(main)
            for sname, rec in reg["slots"].items():
                if rec.get("status") != "active":
                    continue
                wt = str(rec.get("worktree") or "").strip()
                if not wt or not Path(wt).is_dir():
                    slots.let_go(reg, rec, "worktree-missing", ts)
                    retired.append(sname)
            if retired:
                self._save_registry(main, reg)
        return retired

    def reset_circuit(self, root, now=None):
        ts = float(time.time() if now is None else now)
        main = teamlib.main_folder(root).resolve()
        with self._held(main):
            reg = self._load_registry(main)
            reg["circuit_open"] = None
            reg["crash_streaks"] = {}
            reg["spawn_history"] = []
            self._save_registry(main, reg)
            authorlib.typed(main, "author", "bus reset-circuit", "circuit cleared at %.0f" % ts, via="author")
            return {"circuit_open": None}

    # ------------------------------------------------------------------
    # Logical addressing and slot registration

    def register_slot(self, root, slot_name, role, session_id, task, worktree, title=None, now=None):
        """Register an active slot directly (used for Coordinator bootstrap or runtime wiring)."""
        ts = float(time.time() if now is None else now)
        role_name = str(role or "").strip().lower()
        if role_name not in teamlib.ROLES:
            raise BusError("unknown role %r" % role)
        sname = str(slot_name or role_name).strip().lower()
        if not SLOT_NAME_RE.fullmatch(sname):
            raise BusError("invalid slot name %r" % sname)
        main = teamlib.main_folder(root).resolve()
        with self._held(main):
            reg = self._load_registry(main)
            rec = {
                "slot": sname,
                "host": teamlib.bus_host_mode(main),
                "role": role_name,
                "session_id": str(session_id),
                "task": str(task or ("records" if role_name == "coordinator" else "")),
                "worktree": str(worktree),
                "title": str(title or ("%s · %s" % (sname, task or "records"))),
                "status": "active",
                "turns": 0,
                "created_at": round(ts, 3),
                "updated_at": round(ts, 3),
            }
            reg["slots"][sname] = rec
            reg["crash_streaks"].pop(sname, None)
            self._save_registry(main, reg)
            return dict(rec)

    def update_slot_pane(self, root, slot_name, pane_id, pane_backend=None, now=None):
        """Record or update the live terminal pane identifier for a registered bus slot."""
        sname = str(slot_name or "").strip().lower()
        pid = str(pane_id or "").strip()
        if not sname or not pid:
            return None
        ts = float(time.time() if now is None else now)
        main = teamlib.main_folder(root).resolve()
        with self._held(main):
            reg = self._load_registry(main)
            rec = reg["slots"].get(sname)
            if not rec:
                return None
            rec["pane_id"] = pid
            if pane_backend:
                rec["pane_backend"] = str(pane_backend).strip()
            rec["updated_at"] = round(ts, 3)
            self._save_registry(main, reg)
            return dict(rec)

    def resolve_target(self, root, to, task=None, caller_task=None):
        target = str(to or "").strip().lower()
        if not target:
            raise BusRoutingError("target `--to` is required")
        main = teamlib.main_folder(root).resolve()
        with self._lock:
            reg = self._load_registry(main)
            known = reg["slots"]
            eff_task = str(task or "").strip() or (
                str(caller_task).strip() if caller_task and str(caller_task).strip() != "records" else ""
            )

            # 1. Explicit non-role slot name (e.g. `developer-2`, `reviewer-2`)
            if target not in teamlib.ROLES:
                exact = known.get(target)
                if exact and exact.get("status") == "active":
                    return dict(exact)
                raise BusRoutingError("no active slot named %r" % target)

            # 2. Role target (`coordinator`, `developer`, `reviewer`, ...)
            active_for_role = [
                dict(s) for s in known.values()
                if s.get("status") == "active" and s.get("role") == target
            ]
            if not active_for_role:
                raise BusRoutingError(
                    "no active session slot for role %r; ask the Coordinator to spawn it first" % target
                )
            if eff_task:
                by_task = [s for s in active_for_role if s.get("task") == eff_task]
                if len(by_task) == 1:
                    return by_task[0]
                if len(by_task) > 1:
                    names = ", ".join(sorted(s["slot"] for s in by_task))
                    raise BusRoutingError("ambiguous target role %r for task %s (%s); pass explicit --to <slot>" % (target, eff_task, names))
            if len(active_for_role) == 1:
                return active_for_role[0]
            primary = known.get(target)
            if primary and primary.get("status") == "active" and not eff_task:
                return dict(primary)
            names = ", ".join(sorted(s["slot"] for s in active_for_role))
            raise BusRoutingError(
                "ambiguous target role %r (%s); pass --task <task_id> or explicit --to <slot>" % (target, names)
            )

    def slot_titles(self, root):
        """Read-only `{session_id: title}` map from `registry.json` for visualization normalization."""
        with self._lock:
            try:
                reg = self._load_registry(root)
            except BusConflictError:
                return {}  # a title is no reason to show nothing
            found = {}
            for slot in reg["slots"].values():
                sid = slot.get("session_id")
                title = (slot.get("title") or "").strip()
                if sid and title:
                    found[str(sid)] = title
            return found

    # ------------------------------------------------------------------
    # Fission caps, circuit breaker, and lifecycle operations

    def _require_coordinator(self, caller_role, via_author=False):
        if via_author:
            return
        if str(caller_role or "").strip().lower() != "coordinator":
            raise BusAuthError("only the Coordinator session may spawn, rotate, or retire role sessions")

    def _check_circuit_and_rate(self, main, reg, ts):
        if reg.get("circuit_open"):
            reason = reg["circuit_open"].get("reason") or "open"
            raise BusCircuitOpenError(
                "spawn circuit breaker is open (%s); author intervention required to reset" % reason
            )
        recent = [float(t) for t in reg.get("spawn_history") or [] if ts - float(t) <= SPAWN_RATE_WINDOW_S]
        reg["spawn_history"] = recent
        if len(recent) >= SPAWN_RATE_LIMIT:
            reg["circuit_open"] = {"reason": "spawn_rate_exceeded", "at": round(ts, 3), "count": len(recent)}
            self._save_registry(main, reg)
            raise BusCircuitOpenError(
                "spawn circuit breaker tripped: %d spawns in %.0fs (limit %d)"
                % (len(recent), SPAWN_RATE_WINDOW_S, SPAWN_RATE_LIMIT)
            )

    def _start_reserved(self, main, sname, token, start_fn, role_name, task_name, title, ts):
        """Start the session that a slot is reserved for, with no lock held, and confirm it. A start that fails frees the slot."""
        try:
            started = start_fn(role_name, task_name, title=title, slot_name=sname)
            return slots.confirm(main, sname, token, str(started["session_id"]), str(started["worktree"]), ts)
        except slots.SlotError as error:
            slots.abandon(main, sname, token, "start-failed", ts)
            raise BusConflictError(str(error)) from error
        except BaseException:
            slots.abandon(main, sname, token, "start-failed", ts)
            raise

    def spawn_slot(
        self,
        root,
        caller_role,
        role,
        task,
        start_fn,
        slot=None,
        prompt="",
        caller_session="",
        via="coordinator-bus",
        via_author=False,
        now=None,
        enqueue_prompt=True,
    ):
        ts = float(time.time() if now is None else now)
        self._require_coordinator(caller_role, via_author=via_author)
        role_name = str(role or "").strip().lower()
        if role_name not in teamlib.ROLES:
            raise BusError("unknown role %r; expected one of %s" % (role, ", ".join(teamlib.ROLES)))
        sname = str(slot or role_name).strip().lower()
        if not SLOT_NAME_RE.fullmatch(sname):
            raise BusError("invalid slot name %r" % sname)
        task_name = "records" if role_name == "coordinator" else str(task or "").strip()
        if role_name != "coordinator" and not task_name:
            raise BusError("`spawn` for role %r requires `--task <task_id>`" % role_name)

        main = teamlib.main_folder(root).resolve()
        with self._held(main):
            host = self.get_host(main)
            max_active = int(host.get("max_active_sessions") or DEFAULT_MAX_ACTIVE_SESSIONS)
            max_per_role = int(host.get("max_per_role") or DEFAULT_MAX_PER_ROLE)
            reg = self._load_registry(main)
            self._check_circuit_and_rate(main, reg, ts)

            existing = reg["slots"].get(sname)
            if existing and slots.is_live(existing, ts):
                raise BusConflictError("slot %r is already active; use `rotate` to replace it or pick a secondary --slot" % sname)

            active_slots = slots.live(reg, ts)
            if len(active_slots) >= max_active:
                raise BusCapError(
                    "max_active_sessions reached (%d/%d); retire an idle slot before spawning another"
                    % (len(active_slots), max_active)
                )
            active_for_role = [s for s in active_slots if s.get("role") == role_name]
            role_cap = 1 if role_name == "coordinator" else max_per_role
            if len(active_for_role) >= role_cap:
                raise BusCapError(
                    "max_per_role reached for %s (%d/%d)" % (role_name, len(active_for_role), role_cap)
                )
            if role_name != "coordinator" and any(s.get("task") == task_name for s in active_for_role):
                raise BusConflictError(
                    "role %s already has an active slot assigned to task %s" % (role_name, task_name)
                )

            title = "%s · %s" % (sname, task_name)
            token = slots.reserve(reg, sname, role_name, task_name, ts, title=title)
            reg["spawn_history"].append(round(ts, 3))
            reg["crash_streaks"].pop(sname, None)
            self._save_registry(main, reg)

        rec = self._start_reserved(main, sname, token, start_fn, role_name, task_name, title, ts)
        sid, wt = rec["session_id"], rec["worktree"]
        with self._held(main):
            authorlib.typed(
                main, str(caller_session or "coordinator"),
                "bus spawn %s --slot %s --task %s" % (role_name, sname, task_name),
                "session=%s worktree=%s" % (sid, wt),
                via=via,
            )

            queued_msg = None
            prompt_text = str(prompt or "").strip()
            if prompt_text and enqueue_prompt:
                queued_msg = self.enqueue_signal(
                    main, from_slot="coordinator", from_role="coordinator",
                    to=sname, message=prompt_text, task=task_name, now=ts,
                )
            out = {"slot": dict(rec), "message": queued_msg}
            if not enqueue_prompt:
                out["launch_prompt"] = prompt_text
            return out

    def rotate_slot(
        self,
        root,
        caller_role,
        slot,
        task,
        reason,
        start_fn,
        close_fn=None,
        prompt="",
        caller_session="",
        via="coordinator-bus",
        via_author=False,
        now=None,
        enqueue_prompt=True,
    ):
        ts = float(time.time() if now is None else now)
        self._require_coordinator(caller_role, via_author=via_author)
        sname = str(slot or "").strip().lower()
        reason_text = str(reason or "").strip()
        if not sname:
            raise BusError("`rotate` requires `--slot <name>`")
        if not reason_text:
            raise BusError("`rotate` requires `--reason <compaction|failed|stale>`")

        main = teamlib.main_folder(root).resolve()
        with self._held(main):
            reg = self._load_registry(main)
            old = reg["slots"].get(sname)
            if "coordinator" in (sname, (old or {}).get("role")) and not via_author:
                raise BusAuthError("the Coordinator slot cannot be rotated by an agent call: only the author frees it, by typing "
                                   "`/team-mode release coordinator`")
            self._check_circuit_and_rate(main, reg, ts)
            if not old or old.get("status") != "active":
                raise BusRoutingError("no active slot named %r to rotate" % sname)
            role_name = old["role"]
            old_sid = str(old["session_id"])
            task_name = "records" if role_name == "coordinator" else (str(task or "").strip() or old.get("task") or "")
            if role_name != "coordinator" and not task_name:
                raise BusError("`rotate` requires `--task <task_id>`")
            other = slots.holder(reg, role_name, task_name, ts)
            if other is not None and other is not old:
                raise BusConflictError("role %s already has an active slot assigned to task %s" % (role_name, task_name))

            # The old session is out before the new one is there: whatever fails from here on, never two hold the slot.
            slots.let_go(reg, old, "rotated: " + reason_text, ts)
            title = "%s · %s" % (sname, task_name)
            token = slots.reserve(reg, sname, role_name, task_name, ts, title=title,
                                  previous_session_id=old_sid, rotated_reason=reason_text)
            reg["spawn_history"].append(round(ts, 3))
            reg["crash_streaks"].pop(sname, None)
            self._save_registry(main, reg)

        if close_fn is not None:
            try:
                close_fn(old_sid)
            except Exception:  # noqa: BLE001
                pass
        rec = self._start_reserved(main, sname, token, start_fn, role_name, task_name, title, ts)
        new_sid = rec["session_id"]
        with self._held(main):
            # Rebind queued / retry_wait messages for this slot to the new session_id
            box = self._load_mailbox(main)
            rebound = 0
            for msg in box["messages"]:
                if msg.get("to_slot") == sname and msg.get("state") in ("queued", "retry_wait"):
                    msg["to_session"] = new_sid
                    msg["state"] = "queued"
                    msg["next_attempt_at"] = round(ts, 3)
                    msg["updated_at"] = round(ts, 3)
                    rebound += 1
                    self._append_mailbox_log(main, "rebound", msg, extra={"previous_session": old_sid})
            if rebound:
                self._save_mailbox(main, box)

            authorlib.typed(
                main, str(caller_session or "coordinator"),
                "bus rotate --slot %s --task %s --reason %s" % (sname, task_name, reason_text),
                "old=%s new=%s rebound=%d" % (old_sid, new_sid, rebound),
                via=via,
            )

            queued_msg = None
            prompt_text = str(prompt or "").strip()
            if prompt_text and enqueue_prompt:
                queued_msg = self.enqueue_signal(
                    main, from_slot="coordinator", from_role="coordinator",
                    to=sname, message=prompt_text, task=task_name, now=ts,
                )
            out = {"slot": dict(rec), "previous_session_id": old_sid, "rebound": rebound, "message": queued_msg}
            if not enqueue_prompt:
                out["launch_prompt"] = prompt_text
            return out

    def retire_slot(
        self,
        root,
        caller_role,
        slot,
        reason,
        close_fn=None,
        caller_session="",
        via="coordinator-bus",
        via_author=False,
        now=None,
    ):
        ts = float(time.time() if now is None else now)
        self._require_coordinator(caller_role, via_author=via_author)
        sname = str(slot or "").strip().lower()
        reason_text = str(reason or "").strip()
        if not sname:
            raise BusError("`retire` requires `--slot <name>`")
        if not reason_text:
            raise BusError("`retire` requires `--reason <reason>`")
        if sname == "coordinator" and not via_author:
            raise BusAuthError("the Coordinator slot cannot be retired by an agent call")

        main = teamlib.main_folder(root).resolve()
        with self._held(main):
            reg = self._load_registry(main)
            rec = reg["slots"].get(sname)
            if not rec or rec.get("status") != "active":
                raise BusRoutingError("no active slot named %r to retire" % sname)
            if rec.get("role") == "coordinator" and not via_author:
                raise BusAuthError("the Coordinator slot cannot be retired by an agent call")
            sid = rec["session_id"]
            slots.let_go(reg, rec, reason_text, ts)
            self._save_registry(main, reg)
            authorlib.typed(
                main, str(caller_session or "coordinator"),
                "bus retire --slot %s --reason %s" % (sname, reason_text),
                "session=%s retired" % sid,
                via=via,
            )
            out = {"slot": dict(rec)}
        if close_fn is not None:
            try:
                close_fn(sid)
            except Exception:  # noqa: BLE001
                pass
        return out

    # ------------------------------------------------------------------
    # Persistent mailbox state machine & anti-stall watchdog

    def enqueue_signal(self, root, from_slot, from_role, to, message, task=None, caller_task=None, now=None):
        ts = float(time.time() if now is None else now)
        body = str(message or "").strip()
        if not body:
            raise BusError("signal `--message` cannot be empty")
        main = teamlib.main_folder(root).resolve()
        with self._held(main):
            target = self.resolve_target(main, to, task=task, caller_task=caller_task)
            box = self._load_mailbox(main)
            msg = {
                "id": "msg_" + secrets.token_hex(6),
                "from_slot": str(from_slot or from_role or "unknown"),
                "from_role": str(from_role or ""),
                "to_slot": target["slot"],
                "to_session": target["session_id"],
                "task": str(task or target.get("task") or ""),
                "message": body,
                "state": "queued",
                "retries": 0,
                "next_attempt_at": round(ts, 3),
                "created_at": round(ts, 3),
                "updated_at": round(ts, 3),
                "error": None,
            }
            box["messages"].append(msg)
            self._save_mailbox(main, box)
            self._append_mailbox_log(main, "queued", msg, extra={"from_role": msg["from_role"]})
            return dict(msg)

    def claim_deliverable(self, root, is_busy_fn, now=None):
        """Claim at most one eligible queued/retry_wait message per idle active target slot."""
        ts = float(time.time() if now is None else now)
        main = teamlib.main_folder(root).resolve()
        claimed = []
        with self._held(main):
            reg = self._load_registry(main)
            box = self._load_mailbox(main)
            delivering_sessions = {
                m.get("to_session") for m in box["messages"] if m.get("state") == "delivering"
            }
            changed = False
            for msg in box["messages"]:
                st = msg.get("state")
                if st not in ("queued", "retry_wait"):
                    continue
                if st == "retry_wait" and ts < float(msg.get("next_attempt_at") or 0):
                    continue
                slot = reg["slots"].get(msg.get("to_slot"))
                if not slot or slot.get("status") != "active":
                    continue
                sid = slot["session_id"]
                if sid in delivering_sessions:
                    continue
                if is_busy_fn(dict(slot)):
                    continue
                msg["to_session"] = sid
                msg["state"] = "delivering"
                msg["updated_at"] = round(ts, 3)
                delivering_sessions.add(sid)
                changed = True
                self._append_mailbox_log(main, "delivering", msg)
                claimed.append((dict(slot), dict(msg)))
            if changed:
                self._save_mailbox(main, box)
        return claimed

    def complete_delivery(self, root, msg_id, ok=True, error=None, now=None):
        ts = float(time.time() if now is None else now)
        main = teamlib.main_folder(root).resolve()
        with self._held(main):
            reg = self._load_registry(main)
            box = self._load_mailbox(main)
            target_msg = None
            for msg in box["messages"]:
                if msg.get("id") == msg_id:
                    target_msg = msg
                    break
            if target_msg is None:
                return None

            slot_name = target_msg.get("to_slot")
            slot = reg["slots"].get(slot_name)
            if ok:
                target_msg["state"] = "delivered"
                target_msg["error"] = None
                target_msg["updated_at"] = round(ts, 3)
                if slot is not None:
                    slot["turns"] = int(slot.get("turns") or 0) + 1
                    slot["updated_at"] = round(ts, 3)
                reg["crash_streaks"].pop(slot_name, None)
                self._save_registry(main, reg)
                self._save_mailbox(main, box)
                self._append_mailbox_log(main, "delivered", target_msg)
                return dict(target_msg)

            err_text = str(error or "turn failed")
            target_msg["error"] = err_text
            target_msg["updated_at"] = round(ts, 3)

            if slot is not None:
                streak = int(reg["crash_streaks"].get(slot_name) or 0) + 1
                reg["crash_streaks"][slot_name] = streak
                created = float(slot.get("created_at") or 0)
                if streak >= RAPID_CRASH_LIMIT and (ts - created) <= RAPID_CRASH_WINDOW_S:
                    reg["circuit_open"] = {
                        "reason": "rapid_consecutive_crashes",
                        "slot": slot_name,
                        "at": round(ts, 3),
                        "error": err_text[:200],
                    }

            retries = int(target_msg.get("retries") or 0)
            if retries < MAX_DELIVERY_RETRIES:
                backoff = RETRY_BACKOFF_S[min(retries, len(RETRY_BACKOFF_S) - 1)]
                target_msg["retries"] = retries + 1
                target_msg["state"] = "retry_wait"
                target_msg["next_attempt_at"] = round(ts + backoff, 3)
                self._save_registry(main, reg)
                self._save_mailbox(main, box)
                self._append_mailbox_log(main, "retry_wait", target_msg, extra={"backoff_s": backoff})
                return dict(target_msg)

            target_msg["state"] = "dead_letter"
            self._append_mailbox_log(main, "dead_letter", target_msg)

            coord = reg["slots"].get("coordinator")
            if slot_name != "coordinator" and coord and coord.get("status") == "active":
                esc = {
                    "id": "msg_" + secrets.token_hex(6),
                    "from_slot": "bus-watchdog",
                    "from_role": "bus-watchdog",
                    "to_slot": "coordinator",
                    "to_session": coord["session_id"],
                    "task": target_msg.get("task") or "records",
                    "message": (
                        "[Bus Escalation] Delivery %s to slot %s failed after %d retries (%s). "
                        "Inspect the slot and rotate or recover it."
                        % (target_msg["id"], slot_name, MAX_DELIVERY_RETRIES, err_text[:200])
                    ),
                    "state": "queued",
                    "retries": 0,
                    "next_attempt_at": round(ts, 3),
                    "created_at": round(ts, 3),
                    "updated_at": round(ts, 3),
                    "error": None,
                }
                box["messages"].append(esc)
                target_msg["state"] = "escalated"
                target_msg["escalated_msg_id"] = esc["id"]
                self._append_mailbox_log(main, "escalated", target_msg, extra={"escalation_id": esc["id"]})
                self._append_mailbox_log(main, "queued", esc, extra={"from_role": "bus-watchdog"})

            self._save_registry(main, reg)
            self._save_mailbox(main, box)
            return dict(target_msg)

    def tick_watchdog(self, root, is_busy_fn, dispatch_fn, now=None):
        """Drain deliverable queued/retry messages and detect stale active non-coordinator slots."""
        ts = float(time.time() if now is None else now)
        main = teamlib.main_folder(root).resolve()
        stale_notified = []

        # 1. Stale slot detection (`working` with no heartbeat for > STALE_AFTER)
        with self._held(main):
            reg = self._load_registry(main)
            coord = reg["slots"].get("coordinator")
            status_dir = build.status_folder(main)
            if coord and coord.get("status") == "active" and status_dir.is_dir():
                ev_sessions = live_events.sessions(live_events.read_events(status_dir), ts)
                reg_changed = False
                for sname, slot in list(reg["slots"].items()):
                    if slot.get("status") != "active" or sname == "coordinator":
                        continue
                    sid = slot.get("session_id")
                    ev = ev_sessions.get(sid)
                    if not ev or ev.get("state") != "stale":
                        continue
                    seen_key = "%s:%s" % (sid, ev.get("seen"))
                    if reg["stale_alerts"].get(sname) == seen_key:
                        continue
                    reg["stale_alerts"][sname] = seen_key
                    reg_changed = True
                    self._save_registry(main, reg)
                    alert = self.enqueue_signal(
                        main,
                        from_slot="bus-watchdog",
                        from_role="bus-watchdog",
                        to="coordinator",
                        task=slot.get("task") or "records",
                        message=(
                            "[Bus Watchdog] Slot %s (task %s, session %s) is stale (no heartbeat for >15m). "
                            "Check its worktree and rotate if stuck."
                            % (sname, slot.get("task") or "?", sid)
                        ),
                        now=ts,
                    )
                    stale_notified.append({"slot": sname, "message_id": alert["id"]})
                if reg_changed:
                    self._save_registry(main, reg)

        # 2. Claim and dispatch deliverable messages
        claimed = self.claim_deliverable(main, is_busy_fn, now=ts)
        dispatched = []
        for slot, msg in claimed:
            try:
                dispatch_fn(slot, msg)
                dispatched.append(msg["id"])
            except Exception as error:  # noqa: BLE001
                self.complete_delivery(main, msg["id"], ok=False, error=str(error), now=ts)
        return {"dispatched": dispatched, "stale_notified": stale_notified}

    # ------------------------------------------------------------------
    # Read-only status & visualization helpers

    def queued_count_for_session(self, root, session_id):
        if not session_id:
            return 0
        with self._lock:
            box = self._load_mailbox(root)
            return sum(
                1 for m in box["messages"]
                if m.get("to_session") == session_id and m.get("state") in ("queued", "retry_wait")
            )

    def waiting_alerts(self, root):
        """Return `/status.json`-compatible `waiting` items for open circuit breaker or unescalated dead letters."""
        found = []
        with self._lock:
            try:
                reg = self._load_registry(root)
            except BusConflictError as error:
                reg = {}
                found.append({
                    "id": "bus-registry-damaged", "kind": "decide", "title": str(error), "where": "Signaling bus (team-bus)",
                    "occasion": None, "asks": None, "session": None, "at": None, "pr": None, "url": None, "task": None,
                    "role": "coordinator",
                })
            breaker = reg.get("circuit_open")
            if isinstance(breaker, dict):
                found.append({
                    "id": "bus-circuit-open",
                    "kind": "decide",
                    "title": "CLI bus spawn circuit breaker is open (%s)" % (breaker.get("reason") or "tripped"),
                    "where": "Signaling bus (team-bus)",
                    "occasion": None,
                    "asks": None,
                    "session": None,
                    "at": build.iso(breaker.get("at")),
                    "pr": None,
                    "url": None,
                    "task": None,
                    "role": "coordinator",
                })
            box = self._load_mailbox(root)
            for msg in box["messages"]:
                if msg.get("state") != "dead_letter":
                    continue
                found.append({
                    "id": "bus-dead-" + str(msg.get("id") or ""),
                    "kind": "decide",
                    "title": "Bus message %s to %s failed after retries: %s"
                    % (msg.get("id"), msg.get("to_slot"), (msg.get("error") or "error")[:100]),
                    "where": "Signaling bus (%s)" % (msg.get("to_slot") or "slot"),
                    "occasion": None,
                    "asks": None,
                    "session": msg.get("to_slot"),
                    "session_id": msg.get("to_session"),
                    "at": build.iso(msg.get("updated_at")),
                    "pr": None,
                    "url": None,
                    "task": msg.get("task") or None,
                    "role": msg.get("to_slot") if msg.get("to_slot") in teamlib.ROLES else None,
                })
        return found

    def status_snapshot(self, root, now=None):
        ts = float(time.time() if now is None else now)
        main = teamlib.main_folder(root).resolve()
        with self._lock:
            host = self.get_host(main)
            reg = self._load_registry(main)
            box = self._load_mailbox(main)
            shown = []
            for sname in sorted(reg["slots"]):
                item = dict(reg["slots"][sname])
                item["needs_rotation"] = (
                    item.get("status") == "active" and int(item.get("turns") or 0) >= self.rotate_hint_turns
                )
                item["queued"] = sum(
                    1 for m in box["messages"]
                    if m.get("to_slot") == sname and m.get("state") in ("queued", "retry_wait")
                )
                item["delivering"] = sum(
                    1 for m in box["messages"]
                    if m.get("to_slot") == sname and m.get("state") == "delivering"
                )
                shown.append(item)
            pending = [
                {
                    "id": m["id"], "from_slot": m["from_slot"], "to_slot": m["to_slot"],
                    "task": m.get("task"), "state": m["state"], "retries": m.get("retries", 0),
                    "next_attempt_at": m.get("next_attempt_at"),
                }
                for m in box["messages"]
                if m.get("state") in ("queued", "delivering", "retry_wait")
            ]
            dead_letters = [
                {
                    "id": m["id"], "to_slot": m["to_slot"], "task": m.get("task"),
                    "state": m["state"], "error": m.get("error"),
                }
                for m in box["messages"]
                if m.get("state") in ("dead_letter", "escalated")
            ]
            return {
                "host_mode": teamlib.bus_host_mode(main),
                "host": host,
                "circuit_open": reg.get("circuit_open"),
                "slots": shown,
                "pending_messages": pending,
                "dead_letters": dead_letters[-20:],
                "at": round(ts, 3),
            }
