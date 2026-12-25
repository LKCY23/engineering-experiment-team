"""Unified Agent SDK runtime with per-session slots, 5s external busy guard, message queue and linked-worktree creation (docs/status.md, Section 4.3)."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import uuid
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import authorlib  # noqa: E402
import slots  # noqa: E402
import teamlib  # noqa: E402

from . import actions, build, events as live_events, native_sessions, team_plugin  # noqa: E402
from .bus_store import BusAuthError, BusError, BusStore  # noqa: E402

try:
    import claude_agent_sdk  # type: ignore[import-not-found]
except ImportError:
    claude_agent_sdk = None


class SDKUnavailableError(RuntimeError):
    """Raised when `claude-agent-sdk` or local `claude` CLI is unavailable or forbidden."""
    status_code = 503


class RuntimeConflictError(ValueError):
    status_code = 409


@dataclass
class QueuedPrompt:
    id: str
    text: str
    created_at: float = field(default_factory=time.time)

    def to_dict(self):
        return {"id": self.id, "text": self.text, "created_at": build.iso(self.created_at)}


class SessionSlot:
    """Runtime state for one native Claude Code session."""

    def __init__(self, project, root, session_id, cwd, role=None, task=None):
        self.project = project
        self.root = str(Path(root).resolve())
        self.session_id = session_id
        self.cwd = str(Path(cwd).resolve())
        self.role = role
        self.task = task
        self.allow_tools: set[str] = set()
        self.live_events: deque[dict] = deque(maxlen=500)
        self.seq = 0
        self.queue: list[QueuedPrompt] = []
        self.running = False
        self.active_op_id: str | None = None
        self.active_client = None
        self.last_sdk_write_ms = 0.0
        self.last_used_at = time.time()
        self.drain_task: asyncio.Task | None = None
        self.started_fresh = False

    def append_event(self, kind, **payload):
        self.seq += 1
        event = {"seq": self.seq, "type": kind, "at": build.iso(time.time()), **payload}
        self.live_events.append(event)
        self.last_used_at = time.time()
        return event

    def queue_snapshot(self):
        return [item.to_dict() for item in self.queue]


def _version_sort_key(path: Path) -> tuple:
    parts = [int(x) if x.isdigit() else x for x in re.split(r"([0-9]+)", str(path))]
    return tuple((0, x) if isinstance(x, int) else (1, x) for x in parts)


def _find_claude_cli(
    home: Path | None = None,
    system_bins: tuple[Path, ...] = (Path("/opt/homebrew/bin/claude"), Path("/usr/local/bin/claude")),
) -> str | None:
    """Locate the `claude` executable on PATH or standard non-login install locations."""
    found = shutil.which("claude")
    if found:
        return found
    base = home if home is not None else Path.home()
    candidates: list[Path] = [base / ".local" / "bin" / "claude", *system_bins]
    nvm_dir = base / ".nvm" / "versions" / "node"
    if nvm_dir.is_dir():
        candidates.extend(sorted(nvm_dir.glob("*/bin/claude"), key=_version_sort_key, reverse=True))
    desktop_dir = base / "Library" / "Application Support" / "Claude" / "claude-code"
    if desktop_dir.is_dir():
        candidates.extend(
            sorted(desktop_dir.glob("*/*/claude.app/Contents/MacOS/claude"), key=_version_sort_key, reverse=True)
        )
    for cand in candidates:
        try:
            if cand.is_file() and os.access(cand, os.X_OK):
                return str(cand)
        except OSError:
            continue
    return None


def _default_client_factory(options):
    if os.environ.get("TEAM_FORBID_LIVE_CLAUDE") == "1":
        raise SDKUnavailableError("sdk_unavailable: live claude CLI execution is forbidden on this machine")
    if claude_agent_sdk is None:
        raise SDKUnavailableError("sdk_unavailable: claude-agent-sdk is not installed")
    cli = _find_claude_cli()
    if not cli:
        raise SDKUnavailableError("sdk_unavailable: local claude executable not found on PATH")
    cli_dir = str(Path(cli).parent)
    cur_path = os.environ.get("PATH") or ""
    env = {"PATH": f"{cli_dir}:{cur_path}" if cur_path else cli_dir} if cli_dir not in cur_path.split(os.pathsep) else {}
    team_plugin.keep_to_itself()  # the SDK hands on the whole environment of this process, to an ordinary session as well
    sdk_opts = claude_agent_sdk.ClaudeAgentOptions(
        cli_path=cli,
        cwd=options["cwd"],
        resume=options.get("resume"),
        session_id=options.get("session_id"),
        system_prompt={"type": "preset", "preset": "claude_code"},
        setting_sources=["user", "project", "local"],
        permission_mode=options.get("permission_mode") or "default",
        include_partial_messages=True,
        can_use_tool=options.get("can_use_tool"),
        env=env,
        extra_args={"agent": options["agent"]} if options.get("agent") else {},
        plugins=[{"type": "local", "path": options["plugin_dir"]}] if options.get("plugin_dir") else [],
        settings=options.get("settings"),
    )
    return claude_agent_sdk.ClaudeSDKClient(options=sdk_opts)


def _extract_stream_events(message, saw_text=False, saw_thinking=False):
    """Normalise an SDK message (real SDK dataclass or test dict) into `(kind, payload)` pairs."""
    if isinstance(message, dict):
        mtype = message.get("type")
        if mtype in ("text_delta", "thinking_delta", "tool_use", "tool_result", "assistant", "result", "error"):
            return [(mtype, {k: v for k, v in message.items() if k != "type"})]
        return []

    cls = type(message).__name__
    if cls == "StreamEvent":
        raw = getattr(message, "event", None) or {}
        if isinstance(raw, dict) and raw.get("type") == "content_block_delta":
            delta = raw.get("delta") or {}
            if delta.get("type") == "text_delta":
                return [("text_delta", {"text": delta.get("text") or ""})]
            if delta.get("type") == "thinking_delta":
                return [("thinking_delta", {"thinking": delta.get("thinking") or ""})]
        return []
    if cls == "AssistantMessage":
        out = []
        for block in getattr(message, "content", None) or []:
            bcls = type(block).__name__
            if bcls == "ThinkingBlock" and not saw_thinking:
                out.append(("thinking_delta", {"thinking": getattr(block, "thinking", "")}))
            elif bcls == "TextBlock" and not saw_text:
                out.append(("text_delta", {"text": getattr(block, "text", "")}))
            elif bcls == "ToolUseBlock":
                out.append(("tool_use", {
                    "id": getattr(block, "id", ""),
                    "name": getattr(block, "name", ""),
                    "input": getattr(block, "input", {}),
                }))
        return out
    if cls == "ResultMessage":
        sid = getattr(message, "session_id", None)
        return [("result", {"session_id": sid, "is_error": bool(getattr(message, "is_error", False))})]
    return []


class SessionDriver:
    """Pluggable execution driver behind `SDKRuntime` (docs/session-bus.md, Section 5.1)."""

    name = "base"

    async def start_turn(self, slot, text, op_id, agent=None, can_use_tool=None):  # pragma: no cover
        raise NotImplementedError

    async def interrupt(self, slot):  # pragma: no cover
        raise NotImplementedError

    def is_running(self, slot):
        return bool(slot.running)

    async def close(self, slot):  # pragma: no cover
        raise NotImplementedError


class SDKSessionDriver(SessionDriver):
    """Primary default driver using `claude-agent-sdk` (`ClaudeSDKClient`, `--output-format stream-json`)."""

    name = "sdk"

    def __init__(self, runtime):
        self.runtime = runtime

    async def start_turn(self, slot, text, op_id, agent=None, can_use_tool=None):
        client = slot.active_client
        saw_text = False
        saw_thinking = False
        saw_error = None
        if client is None:
            # A new conversation is one that this runtime began and that has had no turn. An agent alone makes none: a session of
            # the plugin is given its role, its plugin and its settings again each time that it is resumed.
            is_new = slot.started_fresh
            loads = team_plugin.options_of_session(slot.root, slot.session_id)
            options = {
                "cwd": slot.cwd,
                "resume": None if is_new else slot.session_id,
                "session_id": slot.session_id if is_new else None,
                "agent": loads.get("agent") or agent,
                "plugin_dir": loads.get("plugin_dir"),
                "settings": loads.get("settings"),
                "permission_mode": self.runtime._resolve_permission_mode(slot.root, slot.session_id),
                "can_use_tool": can_use_tool,
            }
            client = self.runtime._make_client(options)
            await client.connect()
            slot.active_client = client
            slot.started_fresh = False
        await client.query(text)
        async for message in client.receive_response():
            slot.last_sdk_write_ms = time.time() * 1000.0
            for kind, payload in _extract_stream_events(message, saw_text=saw_text, saw_thinking=saw_thinking):
                if kind == "text_delta":
                    saw_text = True
                elif kind == "thinking_delta":
                    saw_thinking = True
                elif kind == "result" and payload.get("is_error"):
                    saw_error = payload.get("message") or "session turn returned is_error=true"
                elif kind == "error":
                    saw_error = payload.get("message") or "session stream error"
                with self.runtime._lock:
                    slot.append_event(kind, **payload)
        return saw_error is None, saw_error

    async def interrupt(self, slot):
        client = slot.active_client
        slot.active_client = None
        if client is not None:
            try:
                await client.interrupt()
            except Exception:  # noqa: BLE001
                pass
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass

    async def close(self, slot):
        client = slot.active_client
        slot.active_client = None
        if client is not None:
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass


class TUISessionDriver(SessionDriver):
    """Interactive multi-pane driver injecting bus messages into live native `claude` CLI TUI panes."""

    name = "tui"

    def __init__(self, runtime):
        self.runtime = runtime

    def _resolve_pane(self, root, session_id):
        host = self.runtime.bus.get_host(root)
        snap = self.runtime.bus.status_snapshot(root)
        reg_slot = next((s for s in snap.get("slots") or [] if s.get("session_id") == session_id), None)
        backend = (reg_slot or {}).get("pane_backend") or host.get("split_backend")
        pane_id = (reg_slot or {}).get("pane_id")
        if not pane_id and (reg_slot or {}).get("slot") == "coordinator":
            pane_id = host.get("coord_pane_id")
        return host, reg_slot, backend, pane_id

    async def start_turn(self, slot, text, op_id, agent=None, can_use_tool=None):
        host, _reg_slot, backend, pane_id = self._resolve_pane(slot.root, slot.session_id)
        if not backend or not pane_id:
            return False, "missing TUI terminal pane for session %s" % slot.session_id
        splitter = self.runtime._make_splitter(
            backend, tmux_socket=host.get("tmux_socket"), relay_port=host.get("tui_relay_port"),
        )
        if splitter is None:
            return False, "unsupported TUI split backend %r" % backend
        single_line = " ".join(part.strip() for part in str(text or "").splitlines() if part.strip())
        if not single_line:
            return False, "empty bus prompt"
        try:
            await asyncio.to_thread(splitter.send_text, pane_id, single_line)
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)[:300]

        # Wait briefly (up to 2.5s) for UserPromptSubmit / working state so consecutive queued
        # signals for the same slot never double-inject before Turn N starts.
        status_dir = build.status_folder(slot.root)
        for _ in range(10):
            await asyncio.sleep(0.25)
            if status_dir.is_dir():
                rec = live_events.sessions(live_events.read_events(status_dir), time.time()).get(slot.session_id)
                if rec and rec.get("state") in ("working", "waiting"):
                    break
        return True, None

    async def interrupt(self, slot):
        host, reg_slot, backend, pane_id = self._resolve_pane(slot.root, slot.session_id)
        if not backend or not pane_id or not reg_slot or reg_slot.get("slot") == "coordinator":
            return
        splitter = self.runtime._make_splitter(
            backend, tmux_socket=host.get("tmux_socket"), relay_port=host.get("tui_relay_port"),
        )
        if splitter is not None:
            try:
                await asyncio.to_thread(splitter.close_pane, pane_id)
            except Exception:  # noqa: BLE001
                pass

    async def close(self, slot):
        await self.interrupt(slot)


def parse_bus_argv(argv):
    """Parse `.claude/team/bus.py` CLI arguments shared by `tools/bus.py` and `status.server`."""
    parser = argparse.ArgumentParser(prog="bus.py", add_help=False)
    subs = parser.add_subparsers(dest="subcommand")

    p_send = subs.add_parser("send", add_help=False)
    p_send.add_argument("--to", required=True)
    p_send.add_argument("--task", default=None)
    p_send.add_argument("--message", required=True)

    p_status = subs.add_parser("status", add_help=False)
    p_status.add_argument("--json", action="store_true", dest="as_json")

    p_spawn = subs.add_parser("spawn", add_help=False)
    p_spawn.add_argument("--role", required=True)
    p_spawn.add_argument("--slot", default=None)
    p_spawn.add_argument("--task", default=None)
    p_spawn.add_argument("--prompt", default="")

    p_rotate = subs.add_parser("rotate", add_help=False)
    p_rotate.add_argument("--slot", required=True)
    p_rotate.add_argument("--task", default=None)
    p_rotate.add_argument("--reason", required=True)
    p_rotate.add_argument("--prompt", default="")

    p_retire = subs.add_parser("retire", add_help=False)
    p_retire.add_argument("--slot", required=True)
    p_retire.add_argument("--reason", required=True)

    try:
        ns, extra = parser.parse_known_args(list(argv))
    except SystemExit as exc:
        raise BusError("invalid bus.py arguments") from exc
    if extra or not ns.subcommand:
        raise BusError("invalid bus.py arguments: %s" % (" ".join(extra) if extra else "missing subcommand"))
    parsed = vars(ns)
    for name in ("role", "to"):
        if parsed.get(name):
            parsed[name] = teamlib.bare(parsed[name])
    return parsed


class SDKRuntime:
    """Dedicated asyncio event-loop thread driving native Claude Code turns via pluggable `SessionDriver`."""

    def __init__(
        self,
        broker=None,
        client_factory=None,
        busy_window_ms=5000,
        idle_timeout_s=600,
        drain_poll_s=0.25,
        bus=None,
        watchdog_poll_s=2.0,
        splitter_factory=None,
    ):
        self.broker = broker
        self._client_factory = client_factory
        self._splitter_factory = splitter_factory
        self.busy_window_ms = float(busy_window_ms)
        self.idle_timeout_s = float(idle_timeout_s)
        self.drain_poll_s = float(drain_poll_s)
        self.watchdog_poll_s = float(watchdog_poll_s)
        self.bus = bus if bus is not None else BusStore()
        headless_driver = SDKSessionDriver(self)
        self._drivers = {
            "tui": TUISessionDriver(self),
            "headless": headless_driver,
            "sdk": headless_driver,
        }
        self._lock = threading.Lock()
        self._slots: dict[tuple[str, str], SessionSlot] = {}
        self._watched_projects: dict[str, str] = {}
        self._ledger: OrderedDict[tuple[str, str], dict] = OrderedDict()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._watchdog_task: asyncio.Task | None = None
        self._closed = False

    def _ensure_loop(self):
        with self._lock:
            if self._loop is not None and self._loop.is_running():
                return self._loop
            ready = threading.Event()
            created = {}

            def runner():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                created["loop"] = loop
                ready.set()
                loop.run_forever()
                pending = asyncio.all_tasks(loop)
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                loop.close()

            self._thread = threading.Thread(target=runner, name="team-sdk-runtime", daemon=True)
            self._thread.start()
            ready.wait(timeout=5)
            self._loop = created["loop"]
            return self._loop

    def close(self):
        with self._lock:
            self._closed = True
            loop = self._loop
        if loop is not None and loop.is_running():
            fut = asyncio.run_coroutine_threadsafe(self._close_all_clients(), loop)
            try:
                fut.result(timeout=5)
            except Exception:  # noqa: BLE001
                pass
            loop.call_soon_threadsafe(loop.stop)
            if self._thread is not None:
                self._thread.join(timeout=5)

    async def _close_all_clients(self):
        with self._lock:
            slots = list(self._slots.values())
        for slot in slots:
            client = slot.active_client
            slot.active_client = None
            if client is not None:
                try:
                    await client.disconnect()
                except Exception:  # noqa: BLE001
                    pass

    def _key(self, root, session_id):
        return (str(Path(root).resolve()), str(session_id))

    def _resolve_slot_info(self, root, session_id):
        cwd = None
        role = None
        task = None
        for marker in build.markers_of(root):
            if marker.get("session") == session_id:
                role = marker.get("role")
                task = marker.get("task") if marker.get("task") != "records" else None
                cwd = marker.get("worktree") or marker.get("cwd")
                break
        meta = native_sessions.session_meta(root, session_id)
        if meta and not cwd and meta.get("cwd"):
            cwd = meta["cwd"]
        if not cwd:
            cwd = str(Path(root).resolve())
        return cwd, role, task

    def _get_or_create_slot(self, project, root, session_id, cwd=None, role=None, task=None):
        key = self._key(root, session_id)
        with self._lock:
            slot = self._slots.get(key)
            if slot is None:
                resolved_cwd, resolved_role, resolved_task = self._resolve_slot_info(root, session_id)
                slot = SessionSlot(
                    project, root, session_id,
                    cwd=cwd or resolved_cwd, role=role or resolved_role, task=task if task is not None else resolved_task,
                )
                self._slots[key] = slot
            return slot

    def _find_slot_by_project(self, project, session_id):
        with self._lock:
            for slot in self._slots.values():
                if slot.project == project and slot.session_id == session_id:
                    return slot
        return None

    def allow_tool_for_session(self, root, session_id, tool_name):
        key = self._key(root, session_id)
        with self._lock:
            slot = self._slots.get(key)
            if slot is not None:
                slot.allow_tools.add(tool_name)

    def last_sdk_write_ms(self, root, session_id):
        with self._lock:
            slot = self._slots.get(self._key(root, session_id))
            return slot.last_sdk_write_ms if slot is not None else 0.0

    def queued_count(self, root, session_id):
        with self._lock:
            slot = self._slots.get(self._key(root, session_id))
            return len(slot.queue) if slot is not None else 0

    def next_seq(self, project, session_id):
        slot = self._find_slot_by_project(project, session_id)
        return slot.seq if slot is not None else 0

    def get_events(self, project, session_id, after=0):
        slot = self._find_slot_by_project(project, session_id)
        if slot is None:
            return {"events": [], "next_seq": after, "state": "idle", "queue": []}
        with self._lock:
            items = [e for e in slot.live_events if e["seq"] > after]
            state = "working" if slot.running else "idle"
            return {"events": items, "next_seq": slot.seq, "state": state, "queue": slot.queue_snapshot()}

    def _is_externally_busy(self, slot):
        tpath = native_sessions.resolve_transcript_path(slot.root, slot.session_id)
        if tpath is not None and native_sessions.is_busy_externally(
            tpath, last_sdk_write_ms=slot.last_sdk_write_ms, busy_window_ms=self.busy_window_ms
        ):
            return True
        folder = build.status_folder(slot.root)
        if folder.is_dir():
            sessions = live_events.sessions(live_events.read_events(folder), time.time())
            rec = sessions.get(slot.session_id)
            if rec and rec["state"] == "working" and not slot.running:
                return True
        return False

    def _record_ledger(self, project, op_id, response):
        if not op_id:
            return
        key = (project, op_id)
        self._ledger[key] = response
        self._ledger.move_to_end(key)
        while len(self._ledger) > 1000:
            self._ledger.popitem(last=False)

    def _check_sdk_available(self):
        if self._client_factory is not None:
            return
        if os.environ.get("TEAM_FORBID_LIVE_CLAUDE") == "1":
            raise SDKUnavailableError("sdk_unavailable: live claude CLI execution is forbidden on this machine")
        if claude_agent_sdk is None or not _find_claude_cli():
            raise SDKUnavailableError("sdk_unavailable: claude-agent-sdk or claude CLI is unavailable")

    def _check_tui_available(self):
        if self._splitter_factory is not None:
            return
        if os.environ.get("TEAM_FORBID_LIVE_CLAUDE") == "1":
            raise SDKUnavailableError("sdk_unavailable: live claude CLI execution is forbidden on this machine")
        if not _find_claude_cli():
            raise SDKUnavailableError("sdk_unavailable: local claude CLI is unavailable")

    def _make_splitter(self, backend_name, tmux_socket=None, relay_port=None):
        if self._splitter_factory is not None:
            return self._splitter_factory(backend_name, tmux_socket=tmux_socket)
        from . import terminal_ui
        if relay_port and backend_name in ("iterm", "ghostty"):
            return terminal_ui.RelaySplitter(backend_name, int(relay_port))
        return terminal_ui.make_splitter(backend_name, tmux_socket=tmux_socket)

    def _resolve_permission_mode(self, root, session_id):
        desk = native_sessions.desktop_permission_mode(session_id)
        if desk:
            return desk
        try:
            if authorlib.mode(root).autopilot:
                return "auto"
        except Exception:  # noqa: BLE001
            pass
        return "default"

    def _make_client(self, options):
        factory = self._client_factory or _default_client_factory
        return factory(options)

    def send_message(self, project, root, session_id, text, operation_id="", queue_if_busy=True, status=None):
        """Send a prompt to a native session, route `/team-*` commands directly, or queue if busy."""
        body = str(text or "").strip()
        if not body:
            raise ValueError("message text cannot be empty")
        op_id = str(operation_id or ("op-" + secrets.token_hex(6)))

        with self._lock:
            cached = self._ledger.get((project, op_id))
            if cached is not None:
                return dict(cached, duplicate=True)

        team_plugin.options_of_session(root, session_id)  # said to whoever writes, and not in the middle of a turn: this release may not go on with it
        slot = self._get_or_create_slot(project, root, session_id)

        # Direct slash-command bypass
        if teamlib.bare(body).startswith("/team-"):
            res = actions.execute_slash_command(root, body, session=session_id, status=status)
            with self._lock:
                slot.append_event("user", text=body, operation_id=op_id)
                slot.append_event("text_delta", text=res["text"])
                slot.append_event("turn_done", operation_id=op_id)
                out = {"status": "executed_command", "operation_id": op_id, "text": res["text"], "queue": slot.queue_snapshot()}
                self._record_ledger(project, op_id, out)
                return out

        self._check_sdk_available()

        with self._lock:
            busy = slot.running or self._is_externally_busy(slot)
            if busy:
                if not queue_if_busy:
                    raise RuntimeConflictError("session is currently busy")
                slot.queue.append(QueuedPrompt(id=op_id, text=body))
                out = {"status": "queued", "operation_id": op_id, "queue": slot.queue_snapshot()}
                self._record_ledger(project, op_id, out)
                should_watch = slot.drain_task is None or slot.drain_task.done()
            else:
                slot.running = True
                slot.active_op_id = op_id
                slot.append_event("user", text=body, operation_id=op_id)
                out = {"status": "started", "operation_id": op_id, "queue": slot.queue_snapshot()}
                self._record_ledger(project, op_id, out)
                should_watch = False

        loop = self._ensure_loop()
        if busy:
            if should_watch:
                fut = asyncio.run_coroutine_threadsafe(self._schedule_drain(slot), loop)
                fut.result(timeout=5)
        else:
            asyncio.run_coroutine_threadsafe(self._run_turn(slot, body, op_id), loop)
        return out

    async def _schedule_drain(self, slot):
        with self._lock:
            if slot.drain_task is not None and not slot.drain_task.done():
                return
            slot.drain_task = asyncio.create_task(self._drain_loop(slot))

    async def _drain_loop(self, slot):
        while not self._closed:
            with self._lock:
                if not slot.queue:
                    return
                can_start = not slot.running and not self._is_externally_busy(slot)
                if can_start:
                    nxt = slot.queue.pop(0)
                    slot.running = True
                    slot.active_op_id = nxt.id
                    slot.append_event("user", text=nxt.text, operation_id=nxt.id)
                else:
                    nxt = None
            if nxt is not None:
                await self._run_turn(slot, nxt.text, nxt.id)
                continue
            await asyncio.sleep(self.drain_poll_s)

    async def _run_turn(self, slot, text, op_id, agent=None, on_done=None, driver_name="headless"):
        async def can_use_tool(tool_name, tool_input, context=None):
            if self.broker is None:
                from .broker import PermissionResultAllow
                return PermissionResultAllow(updated_input=tool_input)
            tool_use_id = getattr(context, "tool_use_id", "") if context is not None else ""
            return await self.broker.await_sdk_approval(
                slot.project, slot.root, slot.session_id, slot.role, slot.task,
                tool_name, tool_input, tool_use_id=tool_use_id, operation_id=op_id,
                allow_tools=slot.allow_tools,
            )

        driver = self._drivers.get(driver_name) or self._drivers["headless"]
        ok = False
        err_msg = None
        try:
            team_plugin.options_of_session(slot.root, slot.session_id)  # also of a turn from the queue or the bus, in a pane or an open client
            ok, err_msg = await driver.start_turn(slot, text, op_id, agent=agent, can_use_tool=can_use_tool)
        except Exception as error:  # noqa: BLE001
            ok = False
            err_msg = str(error)
            with self._lock:
                slot.append_event("error", message=err_msg, operation_id=op_id)
            try:
                await driver.close(slot)
            except Exception:  # noqa: BLE001
                pass
        finally:
            slot.last_sdk_write_ms = time.time() * 1000.0
            with self._lock:
                slot.running = False
                slot.active_op_id = None
                slot.append_event("turn_done", operation_id=op_id)
                has_more = bool(slot.queue)
            if on_done is not None:
                try:
                    on_done(ok, err_msg)
                except Exception:  # noqa: BLE001
                    pass
            if has_more and not self._closed:
                await self._schedule_drain(slot)

    def edit_queue(self, project, session_id, op_id, text):
        cleaned = str(text or "").strip()
        if not cleaned:
            raise ValueError("queued message text cannot be empty")
        slot = self._find_slot_by_project(project, session_id)
        if slot is None:
            raise KeyError(op_id)
        with self._lock:
            for item in slot.queue:
                if item.id == op_id:
                    item.text = cleaned
                    return {"id": op_id, "text": cleaned, "queue": slot.queue_snapshot()}
        raise KeyError(op_id)

    def cancel_queue(self, project, session_id, op_id):
        slot = self._find_slot_by_project(project, session_id)
        if slot is None:
            raise KeyError(op_id)
        with self._lock:
            before = len(slot.queue)
            slot.queue = [item for item in slot.queue if item.id != op_id]
            if len(slot.queue) == before:
                raise KeyError(op_id)
            return {"id": op_id, "cancelled": True, "queue": slot.queue_snapshot()}

    def interrupt(self, project, session_id):
        slot = self._find_slot_by_project(project, session_id)
        if slot is None:
            return {"status": "idle"}
        loop = self._ensure_loop()
        fut = asyncio.run_coroutine_threadsafe(self._do_interrupt(slot), loop)
        fut.result(timeout=10)
        return {"status": "interrupted"}

    async def _do_interrupt(self, slot):
        client = slot.active_client
        slot.active_client = None
        if client is not None:
            try:
                await client.interrupt()
            except Exception:  # noqa: BLE001
                pass
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            slot.running = False
            slot.active_op_id = None
            slot.append_event("interrupted")

    def reap_idle(self, now=None):
        """Close any `ClaudeSDKClient` inactive for longer than `idle_timeout_s`."""
        now = time.time() if now is None else now
        stale = []
        with self._lock:
            for slot in self._slots.values():
                if slot.active_client is not None and not slot.running and (now - slot.last_used_at) >= self.idle_timeout_s:
                    stale.append(slot)
        if not stale:
            return 0
        loop = self._ensure_loop()
        fut = asyncio.run_coroutine_threadsafe(self._disconnect_slots(stale), loop)
        fut.result(timeout=10)
        return len(stale)

    async def _disconnect_slots(self, slots):
        for slot in slots:
            client = slot.active_client
            slot.active_client = None
            if client is not None:
                try:
                    await client.disconnect()
                except Exception:  # noqa: BLE001
                    pass

    def _prepare_linked_worktree(self, root, role, task=None, requested_worktree=None, slot_name=None):
        """Enforce the linked-worktree rule: new role sessions NEVER run in the project's main folder."""
        main = teamlib.main_folder(root).resolve()
        pmap = teamlib.ProjectMap.load(main)

        if requested_worktree:
            target = Path(requested_worktree).expanduser().resolve()
            if target == main or teamlib.is_main_folder(target):
                raise ValueError("a role session must run in a linked worktree, never in the project's main folder")
            if not target.is_dir():
                raise ValueError("requested worktree %s does not exist" % target)
            diffs = teamlib.team_differences(target)
            if diffs:
                raise ValueError("worktree differs from main folder in team files: %s" % ", ".join(diffs[:3]))
            return target

        safe_slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", (task or "records").lower()).strip("-") or "records"
        prefix = re.sub(r"[^A-Za-z0-9_.-]+", "-", (slot_name or role).lower()).strip("-") or role
        wt_dir = main / ".claude" / "worktrees" / ("%s-%s" % (prefix, safe_slug))
        if wt_dir.is_dir():
            if teamlib.is_main_folder(wt_dir):
                raise ValueError("refused to use main folder as session worktree")
            diffs = teamlib.team_differences(wt_dir)
            if diffs:
                raise ValueError("worktree differs from main folder in team files: %s" % ", ".join(diffs[:3]))
            return wt_dir

        wt_dir.parent.mkdir(parents=True, exist_ok=True)
        base_ref = pmap.default_ref()
        if role == "coordinator":
            branch = "records"
            if teamlib.git_ok(main, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch):
                # If `records` is already checked out elsewhere, start detached from it
                try:
                    teamlib.git(main, "worktree", "add", str(wt_dir), branch)
                except teamlib.TeamError:
                    teamlib.git(main, "worktree", "add", "--detach", str(wt_dir), branch)
            else:
                teamlib.git(main, "worktree", "add", "-b", branch, str(wt_dir), base_ref)
        else:
            branch = "session/%s-%s" % (role, safe_slug)
            if teamlib.git_ok(main, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch):
                teamlib.git(main, "worktree", "add", "--detach", str(wt_dir), branch)
            else:
                teamlib.git(main, "worktree", "add", "-b", branch, str(wt_dir), base_ref)

        diffs = teamlib.team_differences(wt_dir)
        if diffs:
            raise ValueError("created worktree differs from main folder in team files: %s" % ", ".join(diffs[:3]))
        return wt_dir

    def start_session(
        self,
        project,
        root,
        role,
        task=None,
        prompt="",
        operation_id="",
        worktree=None,
        title=None,
        slot_name=None,
        via="dashboard",
        record_synthetic_start=True,
        driver="headless",
    ):
        """Start a new native role session in a verified linked worktree and record its role marker."""
        role_name = teamlib.bare(str(role or "").strip().lower())
        if role_name not in teamlib.ROLES:
            raise ValueError("unknown role %r; expected one of %s" % (role, ", ".join(teamlib.ROLES)))
        op_id = str(operation_id or ("start-" + secrets.token_hex(6)))
        with self._lock:
            cached = self._ledger.get((project, op_id))
            if cached is not None:
                return dict(cached, duplicate=True)

        if driver == "tui":
            self._check_tui_available()
        else:
            self._check_sdk_available()
        team_plugin.check_release(root)
        wt = self._prepare_linked_worktree(root, role_name, task=task, requested_worktree=worktree, slot_name=slot_name)
        session_id = str(uuid.uuid4())
        task_name = "records" if role_name == "coordinator" else (task or "records")
        # The slot comes first: a session that does not get one leaves no marker.
        if slot_name is not None:  # the bus reserved it, confirms it, and answers a `SlotError`; only now is it known where
            slots.check_claim(wt, session_id, role_name, task_name, wt, slot=slot_name)
        else:  # started from the page
            try:
                slots.claim(wt, session_id, role_name, task_name, wt)
            except slots.SlotError as error:
                raise ValueError(str(error)) from error
        try:
            teamlib.write_marker(wt, session_id, role_name, task_name, by="server", slot=slot_name)
        except BaseException:
            if slot_name is None:
                slots.release(wt, role_name, task_name, "its marker could not be written", held_by=session_id)
            raise

        session_title = str(title or ("%s · %s" % (slot_name or role_name, task_name)))
        status_dir = build.status_folder(root)
        status_dir.mkdir(exist_ok=True)
        sessions_dir = status_dir / "sessions"
        sessions_dir.mkdir(exist_ok=True)
        (sessions_dir / (native_sessions.safe_session_name(session_id) + ".json")).write_text(
            json.dumps({
                "session_id": session_id,
                "cwd": str(wt),
                "title": session_title,
                "updated_at": round(time.time(), 3),
            }) + "\n",
            encoding="utf-8",
        )
        if record_synthetic_start:
            with open(status_dir / "events.jsonl", "a", encoding="utf-8") as out:
                out.write(json.dumps({
                    "at": round(time.time(), 3), "event": "SessionStart", "session": session_id,
                    "cwd": str(wt), "source": via,
                }) + "\n")

        if claude_agent_sdk is not None and os.environ.get("TEAM_FORBID_LIVE_CLAUDE") != "1":
            rename_fn = getattr(claude_agent_sdk, "rename_session", None)
            if callable(rename_fn):
                try:
                    rename_fn(session_id, session_title, directory=str(wt))
                except Exception:  # noqa: BLE001
                    pass

        slot = self._get_or_create_slot(project, root, session_id, cwd=wt, role=role_name, task=None if task_name == "records" else task_name)
        slot.started_fresh = True
        authorlib.typed(Path(root), session_id, "start session %s (%s)" % (role_name, task_name), str(wt), via=via)

        prompt_text = str(prompt or "").strip()
        if prompt_text:
            with self._lock:
                slot.running = True
                slot.active_op_id = op_id
                slot.append_event("user", text=prompt_text, operation_id=op_id)
            loop = self._ensure_loop()
            asyncio.run_coroutine_threadsafe(self._run_turn(slot, prompt_text, op_id, agent=role_name), loop)

        res = {
            "session_id": session_id,
            "role": role_name,
            "task": None if task_name == "records" else task_name,
            "worktree": str(wt),
            "title": session_title,
            "operation_id": op_id,
            "status": "started" if prompt_text else "ready",
        }
        with self._lock:
            self._record_ledger(project, op_id, res)
        return res

    # ------------------------------------------------------------------
    # Signaling bus orchestration (`tools/bus.py` -> `/api/internal/bus`)

    def _ensure_bus_watchdog(self, project, root):
        main = str(teamlib.main_folder(root).resolve())
        with self._lock:
            self._watched_projects[main] = str(project)
            need_start = self._watchdog_task is None or self._watchdog_task.done()
        if need_start and not self._closed:
            loop = self._ensure_loop()
            asyncio.run_coroutine_threadsafe(self._start_watchdog_task(), loop)

    async def _start_watchdog_task(self):
        with self._lock:
            if self._watchdog_task is not None and not self._watchdog_task.done():
                return
            self._watchdog_task = asyncio.create_task(self._watchdog_loop())

    async def _watchdog_loop(self):
        while not self._closed:
            await asyncio.sleep(self.watchdog_poll_s)
            with self._lock:
                items = list(self._watched_projects.items())
            for root_str, project in items:
                if self._closed:
                    return
                try:
                    if self.bus.is_cli_active(root_str):
                        self.drain_bus(project, root_str)
                except Exception:  # noqa: BLE001
                    pass

    def _open_tui_worker_pane(self, main, host, slot_rec, launch_prompt=""):
        from . import terminal_ui

        backend = host.get("split_backend")
        coord_pane_id = host.get("coord_pane_id")
        if not backend or not coord_pane_id:
            raise BusError(
                "TUI mode requires iTerm2, Ghostty 1.3+, or tmux split backend to spawn worker panes (or use --headless)"
            )
        splitter = self._make_splitter(
            backend, tmux_socket=host.get("tmux_socket"), relay_port=host.get("tui_relay_port"),
        )
        if splitter is None:
            raise BusError("unsupported TUI split backend %r" % backend)

        sid = slot_rec["session_id"]
        sname = slot_rec["slot"]
        wt = slot_rec["worktree"]
        payload = {
            "root": str(main),
            "slot": sname,
            "session_id": sid,
            "role": slot_rec.get("role") or sname,
            "task": slot_rec.get("task") or "records",
            "title": slot_rec.get("title") or ("%s · %s" % (sname, slot_rec.get("task") or "records")),
            "worktree": wt,
            "prompt": str(launch_prompt or "").strip(),
            "permission_mode": self._resolve_permission_mode(main, sid),
            "client_path": host.get("client_path") or "",
            "split_backend": backend,
            "anthropic_base_url": host.get("anthropic_base_url") or os.environ.get("ANTHROPIC_BASE_URL") or "",
        }
        launch_file = terminal_ui.write_tui_launch_file(payload)
        cmd_str = terminal_ui.build_tui_pane_command(launch_file, python_executable=sys.executable)

        snap = self.bus.status_snapshot(main)
        existing_workers = [
            s for s in snap.get("slots") or []
            if s.get("status") == "active"
            and s.get("slot") not in ("coordinator", sname)
            and s.get("pane_id")
        ]
        existing_workers.sort(key=lambda s: float(s.get("created_at") or 0))
        pane_id = None
        if existing_workers:
            last_worker_pane = existing_workers[-1]["pane_id"]
            try:
                pane_id = splitter.split_pane(last_worker_pane, "down", wt, cmd_str)
            except Exception:  # noqa: BLE001
                pane_id = None
        if not pane_id:
            pane_id = splitter.split_pane(coord_pane_id, "right", wt, cmd_str)
        if pane_id:
            self.bus.update_slot_pane(main, sname, pane_id, pane_backend=backend)
        return pane_id

    def _close_tui_slot_pane(self, main, host, reg_slot):
        if not reg_slot or reg_slot.get("slot") == "coordinator":
            return
        pane_id = reg_slot.get("pane_id")
        backend = reg_slot.get("pane_backend") or host.get("split_backend")
        if not pane_id or not backend:
            return
        splitter = self._make_splitter(
            backend, tmux_socket=host.get("tmux_socket"), relay_port=host.get("tui_relay_port"),
        )
        if splitter is not None:
            try:
                splitter.close_pane(pane_id)
            except Exception:  # noqa: BLE001
                pass

    def _is_tui_slot_busy(self, root, slot, reg_slot):
        with self._lock:
            if slot.running:
                return True
        sid = reg_slot["session_id"]
        meta = native_sessions.session_meta(root, sid)
        tpath = native_sessions.resolve_transcript_path(root, sid)
        has_real_transcript = bool((meta and meta.get("transcript_path")) or (tpath is not None and tpath.is_file()))
        if not has_real_transcript:
            return True
        if (time.time() - float(reg_slot.get("created_at") or 0)) < 3.0:
            return True
        folder = build.status_folder(root)
        if folder.is_dir():
            ev_sessions = live_events.sessions(live_events.read_events(folder), time.time())
            rec = ev_sessions.get(sid)
            if rec and rec.get("state") in ("working", "waiting"):
                return True
        if tpath is not None and native_sessions.is_busy_externally(tpath, last_sdk_write_ms=0, busy_window_ms=1500):
            return True
        return False

    def _is_bus_slot_busy(self, project, root, reg_slot):
        sid = reg_slot["session_id"]
        slot = self._get_or_create_slot(
            project, root, sid,
            cwd=reg_slot.get("worktree"), role=reg_slot.get("role"),
            task=None if reg_slot.get("task") == "records" else reg_slot.get("task"),
        )
        if self.bus.get_host(root).get("driver") == "tui":
            return self._is_tui_slot_busy(root, slot, reg_slot)
        with self._lock:
            if slot.running:
                return True
            return self._is_externally_busy(slot)

    def _dispatch_bus_message(self, project, root, reg_slot, msg):
        host = self.bus.get_host(root)
        driver_name = host.get("driver") or "headless"
        if driver_name == "tui":
            self._check_tui_available()
        else:
            self._check_sdk_available()
        sid = reg_slot["session_id"]
        slot = self._get_or_create_slot(
            project, root, sid,
            cwd=reg_slot.get("worktree"), role=reg_slot.get("role"),
            task=None if reg_slot.get("task") == "records" else reg_slot.get("task"),
        )
        prompt = "[Bus from %s (%s)] %s" % (msg.get("from_role") or msg.get("from_slot"), msg.get("task") or "records", msg["message"])
        op_id = msg["id"]
        with self._lock:
            if slot.running:
                raise RuntimeConflictError("target slot %s became busy before dispatch" % reg_slot["slot"])
            slot.running = True
            slot.active_op_id = op_id
            slot.append_event("user", text=prompt, operation_id=op_id)

        def on_done(ok, err_msg):
            self.bus.complete_delivery(root, msg["id"], ok=ok, error=err_msg)
            if not self._closed:
                try:
                    self.drain_bus(project, root)
                except Exception:  # noqa: BLE001
                    pass

        loop = self._ensure_loop()
        agent = reg_slot.get("role") if slot.started_fresh else None
        asyncio.run_coroutine_threadsafe(
            self._run_turn(slot, prompt, op_id, agent=agent, on_done=on_done, driver_name=driver_name),
            loop,
        )

    def drain_bus(self, project, root, now=None):
        """Run one bus watchdog tick for `root`, dispatching any idle queued/retry messages."""
        return self.bus.tick_watchdog(
            root,
            is_busy_fn=lambda reg_slot: self._is_bus_slot_busy(project, root, reg_slot),
            dispatch_fn=lambda reg_slot, msg: self._dispatch_bus_message(project, root, reg_slot, msg),
            now=now,
        )

    def handle_bus_command(self, project, root, ticket, argv):
        """Execute a guard-verified `.claude/team/bus.py` command on `root`."""
        main = teamlib.main_folder(root).resolve()
        if not self.bus.is_cli_active(main):
            raise BusError("this project is not in `cli` host mode; acquire CLI host mode before using bus.py")
        if any(teamlib.begins_with_a_command(arg) for arg in (argv or ())):
            raise BusAuthError("a bus message holds a line beginning with `/team-`, and only a person types team commands")
        parsed = parse_bus_argv(argv)
        sub = parsed["subcommand"]
        caller_role = ticket.get("role") or ""
        caller_session = ticket.get("session") or ""
        caller_task = ticket.get("task") or ""
        held = slots.of_session(self.bus.registry(main), caller_session)
        if held is None or held.get("role") != caller_role:
            raise BusAuthError("this session does not hold the slot of the %s, so it sends nothing for it" % (caller_role or "role"))
        self._ensure_bus_watchdog(project, main)

        if sub == "status":
            return self.bus.status_snapshot(main)

        if sub == "send":
            msg = self.bus.enqueue_signal(
                main,
                from_slot=caller_role or caller_session,
                from_role=caller_role,
                to=parsed["to"],
                message=parsed["message"],
                task=parsed.get("task"),
                caller_task=caller_task,
            )
            drain = self.drain_bus(project, main)
            return {"ok": True, "message": msg, "dispatched": drain["dispatched"]}

        host = self.bus.get_host(main)
        driver_name = host.get("driver") or "headless"
        is_tui = (driver_name == "tui")

        def _start_fn(role_name, task_name, title=None, slot_name=None):
            return self.start_session(
                project, main, role_name, task=task_name, prompt="",
                title=title, slot_name=slot_name, via="coordinator-bus",
                record_synthetic_start=not is_tui, driver=driver_name,
            )

        def _close_fn(old_sid):
            self.interrupt(project, old_sid)

        if sub == "spawn":
            res = self.bus.spawn_slot(
                main, caller_role, parsed["role"], parsed.get("task"), _start_fn,
                slot=parsed.get("slot"), prompt=parsed.get("prompt") or "",
                caller_session=caller_session, via="coordinator-bus",
                enqueue_prompt=not is_tui,
            )
            if is_tui:
                pane_id = self._open_tui_worker_pane(main, host, res["slot"], res.get("launch_prompt") or "")
                res["slot"]["pane_id"] = pane_id
                return {"ok": True, **res, "dispatched": []}
            drain = self.drain_bus(project, main) if res.get("message") else {"dispatched": []}
            return {"ok": True, **res, "dispatched": drain["dispatched"]}

        if sub == "rotate":
            old_reg = None
            if is_tui:
                snap = self.bus.status_snapshot(main)
                old_reg = next((s for s in snap.get("slots") or [] if s.get("slot") == str(parsed["slot"]).strip().lower()), None)
                self._close_tui_slot_pane(main, host, old_reg)
            res = self.bus.rotate_slot(
                main, caller_role, parsed["slot"], parsed.get("task"), parsed["reason"],
                _start_fn, close_fn=_close_fn, prompt=parsed.get("prompt") or "",
                caller_session=caller_session, via="coordinator-bus",
                enqueue_prompt=not is_tui,
            )
            if is_tui and res["slot"].get("slot") != "coordinator":
                pane_id = self._open_tui_worker_pane(main, host, res["slot"], res.get("launch_prompt") or "")
                res["slot"]["pane_id"] = pane_id
            drain = self.drain_bus(project, main)
            return {"ok": True, **res, "dispatched": drain["dispatched"]}

        if sub == "retire":
            old_reg = None
            if is_tui:
                snap = self.bus.status_snapshot(main)
                old_reg = next((s for s in snap.get("slots") or [] if s.get("slot") == str(parsed["slot"]).strip().lower()), None)

            def _retire_close(old_sid):
                try:
                    _close_fn(old_sid)
                finally:
                    if is_tui:
                        self._close_tui_slot_pane(main, host, old_reg)

            res = self.bus.retire_slot(
                main, caller_role, parsed["slot"], parsed["reason"],
                close_fn=_retire_close, caller_session=caller_session, via="coordinator-bus",
            )
            return {"ok": True, **res}

        raise BusError("unsupported bus subcommand %r" % sub)

    def start_cli_host(
        self,
        project,
        root,
        port=8765,
        driver="headless",
        max_active_sessions=6,
        max_per_role=2,
        switch_host=False,
        prompt="",
        split_backend=None,
        coord_pane_id=None,
        tmux_socket=None,
        client_path=None,
        anthropic_base_url=None,
        tui_relay_port=None,
    ):
        """Acquire CLI host lock for `root`, ensure an active Coordinator slot, and start the watchdog."""
        main = teamlib.main_folder(root).resolve()
        prev_host = self.bus.get_host(main)
        if prev_host.get("active") and prev_host.get("driver") and prev_host.get("driver") != driver:
            prev_snap = self.bus.status_snapshot(main)
            for item in prev_snap.get("slots") or []:
                if item.get("status") == "active" and item.get("session_id"):
                    try:
                        self.interrupt(project, item["session_id"])
                    except Exception:  # noqa: BLE001
                        pass

        host = self.bus.acquire_cli_host(
            main, port=port, pid=os.getpid(), driver=driver,
            max_active_sessions=max_active_sessions, max_per_role=max_per_role,
            switch_host=switch_host,
            split_backend=split_backend,
            coord_pane_id=coord_pane_id,
            tmux_socket=tmux_socket,
            client_path=client_path,
            anthropic_base_url=anthropic_base_url,
            tui_relay_port=tui_relay_port,
        )
        is_tui = (driver == "tui")
        self.bus.retire_missing_worktrees(main)
        snap = self.bus.status_snapshot(main)
        active_coord = next(
            (s for s in snap["slots"] if s.get("slot") == "coordinator" and s.get("status") == "active"),
            None,
        )
        queued_msg = None
        launch_prompt = str(prompt or "").strip() if is_tui else ""
        if active_coord is None:
            def _start_fn(role_name, task_name, title=None, slot_name=None):
                return self.start_session(
                    project, main, role_name, task=task_name, prompt="",
                    title=title, slot_name=slot_name, via="cli",
                    record_synthetic_start=not is_tui, driver=driver,
                )

            spawned = self.bus.spawn_slot(
                main, "coordinator", "coordinator", "records", _start_fn,
                slot="coordinator", prompt=prompt or "", caller_session="author",
                via="cli", via_author=True, enqueue_prompt=not is_tui,
            )
            active_coord = spawned["slot"]
            queued_msg = spawned.get("message")
            if is_tui and coord_pane_id:
                updated = self.bus.update_slot_pane(main, "coordinator", coord_pane_id, pane_backend=split_backend)
                if updated:
                    active_coord = updated
        elif is_tui:
            if coord_pane_id:
                updated = self.bus.update_slot_pane(main, "coordinator", coord_pane_id, pane_backend=split_backend)
                if updated:
                    active_coord = updated
        elif str(prompt or "").strip():
            queued_msg = self.bus.enqueue_signal(
                main, from_slot="author", from_role="author",
                to="coordinator", message=str(prompt).strip(), task="records",
            )
        self._ensure_bus_watchdog(project, main)
        drain = self.drain_bus(project, main)
        out = {
            "ok": True,
            "host": host,
            "coordinator": active_coord,
            "message": queued_msg,
            "dispatched": drain["dispatched"],
        }
        if is_tui:
            out["launch_prompt"] = launch_prompt
            out["permission_mode"] = self._resolve_permission_mode(main, active_coord["session_id"])
        return out

    def stop_cli_host(self, project, root):
        """Interrupt active bus slots on `root` and release the CLI host lock back to `desktop`."""
        main = teamlib.main_folder(root).resolve()
        host = self.bus.get_host(main)
        is_tui = (host.get("driver") == "tui")
        snap = self.bus.status_snapshot(main)
        for item in snap["slots"]:
            if item.get("status") == "active" and item.get("session_id"):
                try:
                    self.interrupt(project, item["session_id"])
                except Exception:  # noqa: BLE001
                    pass
                if is_tui and item.get("slot") != "coordinator":
                    self._close_tui_slot_pane(main, host, item)
        host = self.bus.release_cli_host(main)
        authorlib.typed(main, "author", "bus cli-stop", "released cli host", via="cli")
        return {"ok": True, "host": host}
