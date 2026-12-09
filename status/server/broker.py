"""Unified permission & structured question broker for SDK turns and desktop hook turns (docs/status.md, Section 4.4)."""
from __future__ import annotations

import asyncio
import json
import secrets
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import authorlib  # noqa: E402
import teamlib  # noqa: E402

try:
    from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny  # type: ignore[import-not-found]
except ImportError:
    @dataclass
    class PermissionResultAllow:  # type: ignore[no-redef]
        behavior: str = "allow"
        updated_input: dict | None = None

    @dataclass
    class PermissionResultDeny:  # type: ignore[no-redef]
        behavior: str = "deny"
        message: str = ""
        interrupt: bool = False

MAX_INPUT_BYTES = 100 * 1024  # refuse tool inputs larger than 100 KB so truncated payloads are never approved
QUESTION_TOOLS = ("AskUserQuestion", "mcp__ccd_turn__wrap_up")


def _iso(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def _summarize_tool_input(tool_name, tool_input):
    if not isinstance(tool_input, dict):
        return str(tool_input or "")[:240]
    for key in ("command", "file_path", "path", "url", "pattern", "query"):
        val = tool_input.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()[:240]
    return json.dumps(tool_input, ensure_ascii=False)[:240]


def _extract_questions(tool_name, tool_input):
    if not isinstance(tool_input, dict):
        return []
    if tool_name == "AskUserQuestion":
        raw = tool_input.get("questions")
        if isinstance(raw, list):
            out = []
            for item in raw:
                if not isinstance(item, dict):
                    continue
                opts = []
                for opt in item.get("options") or []:
                    if isinstance(opt, dict) and opt.get("label"):
                        opts.append({"label": str(opt["label"]), "description": str(opt.get("description") or "")})
                out.append({
                    "header": str(item.get("header") or ""),
                    "question": str(item.get("question") or ""),
                    "multiSelect": bool(item.get("multiSelect")),
                    "options": opts,
                })
            return out
        return []
    if tool_name == "mcp__ccd_turn__wrap_up":
        ask = str(tool_input.get("ask") or "").strip()
        return [{"header": "Question", "question": ask, "multiSelect": False, "options": []}] if ask else []
    return []


def _build_asks(tool_name, tool_input):
    if tool_name in QUESTION_TOOLS:
        questions = _extract_questions(tool_name, tool_input)
        return {"what": "answer", "tool": tool_name, "worker": False, "questions": questions}
    return {
        "what": "permission",
        "tool": tool_name,
        "worker": False,
        "command": _summarize_tool_input(tool_name, tool_input),
    }


def _build_title(role, tool_name, tool_input):
    who = "The %s" % role if role else "A session"
    if tool_name in QUESTION_TOOLS:
        questions = _extract_questions(tool_name, tool_input)
        qtext = questions[0]["question"] if questions else "your answer"
        return "%s asks: %s" % (who, qtext[:120])
    return "%s asks for a permission: %s" % (who, tool_name)


class PendingApproval:
    """One pending permission or structured question waiting for the author's decision."""

    def __init__(self, approval_id, project, root, session_id, role, task, source,
                 event_name, tool_name, tool_input, tool_use_id="", operation_id=""):
        self.id = approval_id
        self.project = project
        self.root = str(root)
        self.session_id = session_id
        self.role = role
        self.task = task
        self.source = source
        self.event_name = event_name
        self.tool_name = tool_name
        self.tool_input = dict(tool_input) if isinstance(tool_input, dict) else {}
        self.tool_use_id = tool_use_id
        self.operation_id = operation_id
        self.created_at = time.time()
        self.state = "pending"
        self.decision = None
        self.updated_input = None
        self.answer_text = ""
        self.message = ""
        self.asks = _build_asks(tool_name, self.tool_input)
        self.title = _build_title(role, tool_name, self.tool_input)
        self._event = threading.Event()
        self._futures: list[tuple[asyncio.AbstractEventLoop, asyncio.Future]] = []

    def to_public(self):
        return {
            "id": self.id,
            "project": self.project,
            "session_id": self.session_id,
            "role": self.role,
            "task": self.task,
            "source": self.source,
            "tool_name": self.tool_name,
            "title": self.title,
            "asks": self.asks,
            "state": self.state,
            "created_at": _iso(self.created_at),
        }

    def attach_future(self, loop, future):
        self._futures.append((loop, future))

    def wake_waiters(self, result_payload):
        self._event.set()
        for loop, future in self._futures:
            if not future.done():
                try:
                    loop.call_soon_threadsafe(lambda f=future, r=result_payload: (not f.done()) and f.set_result(r))
                except RuntimeError:
                    pass


class ApprovalBroker:
    """Thread-safe & asyncio-friendly broker unifying SDK `can_use_tool` and `hooks/status_bridge.py`."""

    def __init__(self):
        self._lock = threading.Lock()
        self._items: dict[str, PendingApproval] = {}
        self._by_fingerprint: dict[tuple[str, str], str] = {}
        self._session_allowed_tools: dict[tuple[str, str], set[str]] = {}
        self._closed = False

    def _is_session_allowed(self, root, session_id, tool_name):
        if not root or not session_id or tool_name in QUESTION_TOOLS:
            return False
        key = (str(Path(root).resolve()), str(session_id))
        with self._lock:
            return tool_name in self._session_allowed_tools.get(key, ())

    def close(self):
        """Expire all pending approvals cleanly (used on server shutdown)."""
        with self._lock:
            self._closed = True
            pending = [item for item in self._items.values() if item.state == "pending"]
            for item in pending:
                item.state = "expired"
                item.decision = "fallback_local"
                item.wake_waiters({"decision": "fallback_local"})

    def pending_for_project(self, root):
        target = str(Path(root).resolve())
        with self._lock:
            out = []
            for item in self._items.values():
                if item.state == "pending" and str(Path(item.root).resolve()) == target:
                    out.append(item.to_public())
            return out

    def pending_for_session(self, root, session_id):
        target = str(Path(root).resolve())
        with self._lock:
            return [
                item.to_public() for item in self._items.values()
                if item.state == "pending"
                and str(Path(item.root).resolve()) == target
                and item.session_id == session_id
            ]

    def _register(self, project, root, session_id, role, task, source, event_name,
                  tool_name, tool_input, tool_use_id="", operation_id=""):
        raw_bytes = json.dumps(tool_input if tool_input is not None else {}, sort_keys=True, ensure_ascii=False).encode("utf-8")
        if len(raw_bytes) > MAX_INPUT_BYTES:
            return None, "Tool input exceeds 100 KB dashboard safety limit; handle locally"
        fingerprint = (str(session_id), str(tool_use_id)) if (session_id and tool_use_id) else None
        norm_root = str(Path(root).resolve()) if root else ""
        now = time.time()
        with self._lock:
            if self._closed:
                return None, "Approval broker is closed"
            if fingerprint and fingerprint in self._by_fingerprint:
                existing = self._items.get(self._by_fingerprint[fingerprint])
                if existing is not None and existing.state == "pending":
                    return existing, None
            # Also deduplicate simultaneous `sdk` (`can_use_tool`) and `bridge` (`PermissionRequest` hook)
            # arrivals for the same tool call when the hook payload omits `tool_use_id`.
            if session_id:
                for existing in self._items.values():
                    if existing.state != "pending":
                        continue
                    if (
                        existing.session_id == session_id
                        and existing.tool_name == tool_name
                        and (str(Path(existing.root).resolve()) if existing.root else "") == norm_root
                        and (now - existing.created_at) <= 10.0
                    ):
                        ex_bytes = json.dumps(
                            existing.tool_input if existing.tool_input is not None else {},
                            sort_keys=True, ensure_ascii=False,
                        ).encode("utf-8")
                        if ex_bytes == raw_bytes:
                            if fingerprint:
                                self._by_fingerprint[fingerprint] = existing.id
                            return existing, None
            approval_id = "appr-" + secrets.token_hex(8)
            item = PendingApproval(
                approval_id, project, root, session_id, role, task, source,
                event_name, tool_name, tool_input, tool_use_id=tool_use_id, operation_id=operation_id,
            )
            self._items[approval_id] = item
            if fingerprint:
                self._by_fingerprint[fingerprint] = approval_id
            return item, None

    async def await_sdk_approval(self, project, root, session_id, role, task, tool_name, tool_input,
                                 tool_use_id="", operation_id="", allow_tools=None, timeout=540):
        """Async callback for `ClaudeAgentOptions.can_use_tool`."""
        if (allow_tools and tool_name in allow_tools and tool_name not in QUESTION_TOOLS) or self._is_session_allowed(root, session_id, tool_name):
            return PermissionResultAllow(updated_input=dict(tool_input) if isinstance(tool_input, dict) else {})
        item, err = self._register(
            project, root, session_id, role, task, "sdk",
            "PreToolUse" if tool_name in QUESTION_TOOLS else "PermissionRequest",
            tool_name, tool_input, tool_use_id=tool_use_id, operation_id=operation_id,
        )
        if err is not None:
            return PermissionResultDeny(message=err)

        loop = asyncio.get_running_loop()
        future = loop.create_future()
        with self._lock:
            if item.state != "pending":
                future.set_result({
                    "decision": item.decision, "updated_input": item.updated_input, "message": item.message,
                })
            else:
                item.attach_future(loop, future)
        try:
            payload = await asyncio.wait_for(future, timeout=timeout)
        except asyncio.TimeoutError:
            with self._lock:
                if item.state == "pending":
                    item.state = "expired"
                    item.decision = "fallback_local"
            return PermissionResultDeny(message="Approval timed out waiting for the author on the dashboard")

        decision = payload.get("decision")
        if decision in ("allow", "allow_session", "answered"):
            updated = payload.get("updated_input")
            return PermissionResultAllow(updated_input=updated if updated is not None else item.tool_input)
        return PermissionResultDeny(message=payload.get("message") or "Denied by the author on the dashboard")

    def wait_bridge_approval(self, payload, timeout=540):
        """Synchronous blocking wait called by `/api/internal/wait` for `hooks/status_bridge.py`."""
        root = str(payload.get("root") or "")
        project = str(payload.get("project") or (Path(root).name if root else ""))
        session_id = str(payload.get("session_id") or "")
        role = payload.get("role")
        task = payload.get("task")
        event_name = str(payload.get("event_name") or "PermissionRequest")
        tool_name = str(payload.get("tool_name") or "Tool")
        tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
        tool_use_id = str(payload.get("tool_use_id") or "")
        wait_limit = float(payload.get("timeout") or timeout)

        if root:
            try:
                if teamlib.bus_host(Path(root)).get("driver") == "tui":
                    return {"decision": "fallback_local"}
            except Exception:  # noqa: BLE001
                pass
            if self._is_session_allowed(root, session_id, tool_name):
                return {"decision": "allow", "updated_input": dict(tool_input)}

        item, err = self._register(
            project, root, session_id, role, task, "bridge", event_name,
            tool_name, tool_input, tool_use_id=tool_use_id,
        )
        if err is not None:
            return {"decision": "fallback_local", "reason": err}

        if not item._event.wait(timeout=wait_limit):
            with self._lock:
                if item.state == "pending":
                    item.state = "expired"
                    item.decision = "fallback_local"
            return {"decision": "fallback_local", "reason": "timeout"}

        with self._lock:
            if item.tool_name == "mcp__ccd_turn__wrap_up" and item.decision in ("allow", "allow_session", "answered"):
                return {"decision": "wrap_up_answer", "answer": item.answer_text}
            out = {"decision": item.decision or "fallback_local"}
            if item.updated_input is not None:
                out["updated_input"] = item.updated_input
            if item.message:
                out["message"] = item.message
            return out

    def resolve(self, project, approval_id, decision, answers=None, message="", session_allow_callback=None):
        """Resolve a pending approval or structured question from the dashboard HTTP API."""
        if decision not in ("allow", "allow_session", "deny", "fallback_local"):
            raise ValueError("decision must be allow, allow_session, deny or fallback_local")
        with self._lock:
            item = self._items.get(approval_id)
            if item is None:
                raise KeyError(approval_id)
            if item.state != "pending":
                raise ValueError("approval %s is already resolved (%s)" % (approval_id, item.state))

            updated_input = None
            answer_text = ""
            if item.tool_name == "AskUserQuestion" and decision in ("allow", "allow_session"):
                if not isinstance(answers, dict) or not answers:
                    raise ValueError("AskUserQuestion requires non-empty `answers`")
                questions = _extract_questions("AskUserQuestion", item.tool_input)
                valid_keys = {q["question"] for q in questions if q.get("question")}
                normalized = {}
                if len(questions) == 1 and set(answers.keys()) == {"answer"} and valid_keys:
                    only_key = next(iter(valid_keys))
                    val = str(answers["answer"]).strip()
                    if not val:
                        raise ValueError("answer cannot be empty")
                    normalized[only_key] = val
                else:
                    for k, v in answers.items():
                        if valid_keys and k not in valid_keys:
                            raise ValueError("unknown question key %r" % k)
                        val = str(v).strip()
                        if not val:
                            raise ValueError("answer for %r cannot be empty" % k)
                        normalized[k] = val
                updated_input = dict(item.tool_input)
                updated_input["answers"] = normalized
                answer_text = "; ".join(normalized.values())
                item.state = "answered"
            elif item.tool_name == "mcp__ccd_turn__wrap_up" and decision in ("allow", "allow_session"):
                if isinstance(answers, dict) and answers:
                    answer_text = "; ".join(str(v).strip() for v in answers.values() if str(v).strip())
                elif isinstance(message, str) and message.strip():
                    answer_text = message.strip()
                if not answer_text:
                    raise ValueError("wrap_up requires a non-empty answer")
                item.state = "answered"
            else:
                item.state = {
                    "allow": "allowed",
                    "allow_session": "allowed",
                    "deny": "denied",
                    "fallback_local": "fallback_local",
                }[decision]
                updated_input = dict(item.tool_input) if decision in ("allow", "allow_session") else None

            item.decision = decision
            item.updated_input = updated_input
            item.answer_text = answer_text
            item.message = str(message or "")
            payload = {
                "decision": decision,
                "updated_input": updated_input,
                "answer": answer_text,
                "message": item.message,
            }
            item.wake_waiters(payload)
            if decision == "allow_session" and item.tool_name not in QUESTION_TOOLS and item.root and item.session_id:
                skey = (str(Path(item.root).resolve()), str(item.session_id))
                self._session_allowed_tools.setdefault(skey, set()).add(item.tool_name)

        if decision == "allow_session" and session_allow_callback is not None and item.tool_name not in QUESTION_TOOLS:
            session_allow_callback(item.root, item.session_id, item.tool_name)

        if item.root:
            try:
                authorlib.typed(
                    Path(item.root), item.session_id,
                    "approval %s (%s): %s" % (item.id, item.tool_name, decision),
                    answer_text[:200] if answer_text else item.state,
                    via="dashboard",
                )
            except Exception:  # noqa: BLE001
                pass

        return {"id": item.id, "state": item.state, "decision": decision}
