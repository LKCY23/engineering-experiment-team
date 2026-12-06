"""Unified Agent SDK runtime with per-session slots, 5s external busy guard, message queue and linked-worktree creation (docs/status.md, Section 4.3)."""
from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import shutil
import sys
import threading
import time
import uuid
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import authorlib  # noqa: E402
import teamlib  # noqa: E402

from . import actions, build, events as live_events, native_sessions  # noqa: E402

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


class SDKRuntime:
    """Dedicated asyncio event-loop thread driving native Claude Code turns via `ClaudeSDKClient`."""

    def __init__(self, broker=None, client_factory=None, busy_window_ms=5000, idle_timeout_s=600, drain_poll_s=0.25):
        self.broker = broker
        self._client_factory = client_factory
        self.busy_window_ms = float(busy_window_ms)
        self.idle_timeout_s = float(idle_timeout_s)
        self.drain_poll_s = float(drain_poll_s)
        self._lock = threading.Lock()
        self._slots: dict[tuple[str, str], SessionSlot] = {}
        self._ledger: OrderedDict[tuple[str, str], dict] = OrderedDict()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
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

        slot = self._get_or_create_slot(project, root, session_id)

        # Direct slash-command bypass
        if body.startswith("/team-"):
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

    async def _run_turn(self, slot, text, op_id, agent=None):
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

        client = slot.active_client
        saw_text = False
        saw_thinking = False
        try:
            if client is None:
                is_new = bool(agent or slot.started_fresh)
                options = {
                    "cwd": slot.cwd,
                    "resume": None if is_new else slot.session_id,
                    "session_id": slot.session_id if is_new else None,
                    "agent": agent,
                    "permission_mode": self._resolve_permission_mode(slot.root, slot.session_id),
                    "can_use_tool": can_use_tool,
                }
                client = self._make_client(options)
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
                    with self._lock:
                        slot.append_event(kind, **payload)
        except Exception as error:  # noqa: BLE001
            with self._lock:
                slot.append_event("error", message=str(error), operation_id=op_id)
            try:
                if client is not None:
                    await client.disconnect()
            except Exception:  # noqa: BLE001
                pass
            slot.active_client = None
        finally:
            slot.last_sdk_write_ms = time.time() * 1000.0
            with self._lock:
                slot.running = False
                slot.active_op_id = None
                slot.append_event("turn_done", operation_id=op_id)
                has_more = bool(slot.queue)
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

    def _prepare_linked_worktree(self, root, role, task=None, requested_worktree=None):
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
        wt_dir = main / ".claude" / "worktrees" / ("%s-%s" % (role, safe_slug))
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

    def start_session(self, project, root, role, task=None, prompt="", operation_id="", worktree=None):
        """Start a new native role session in a verified linked worktree and record its role marker."""
        role_name = str(role or "").strip().lower()
        if role_name not in teamlib.ROLES:
            raise ValueError("unknown role %r; expected one of %s" % (role, ", ".join(teamlib.ROLES)))
        op_id = str(operation_id or ("start-" + secrets.token_hex(6)))
        with self._lock:
            cached = self._ledger.get((project, op_id))
            if cached is not None:
                return dict(cached, duplicate=True)

        self._check_sdk_available()
        wt = self._prepare_linked_worktree(root, role_name, task=task, requested_worktree=worktree)
        session_id = str(uuid.uuid4())
        task_name = "records" if role_name == "coordinator" else (task or "records")
        teamlib.write_marker(wt, session_id, role_name, task_name)

        status_dir = build.status_folder(root)
        status_dir.mkdir(exist_ok=True)
        sessions_dir = status_dir / "sessions"
        sessions_dir.mkdir(exist_ok=True)
        (sessions_dir / (native_sessions.safe_session_name(session_id) + ".json")).write_text(
            json.dumps({"session_id": session_id, "cwd": str(wt), "updated_at": round(time.time(), 3)}) + "\n",
            encoding="utf-8",
        )
        with open(status_dir / "events.jsonl", "a", encoding="utf-8") as out:
            out.write(json.dumps({
                "at": round(time.time(), 3), "event": "SessionStart", "session": session_id,
                "cwd": str(wt), "source": "dashboard",
            }) + "\n")

        slot = self._get_or_create_slot(project, root, session_id, cwd=wt, role=role_name, task=None if task_name == "records" else task_name)
        slot.started_fresh = True
        authorlib.typed(Path(root), session_id, "start session %s (%s)" % (role_name, task_name), str(wt), via="dashboard")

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
            "operation_id": op_id,
            "status": "started" if prompt_text else "ready",
        }
        with self._lock:
            self._record_ledger(project, op_id, res)
        return res
