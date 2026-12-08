"""Read-only discovery and transcript projection for native Claude Code `.jsonl` sessions (docs/status.md, Section 4.2)."""
from __future__ import annotations

import calendar
import json
import os
import re
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import teamlib  # noqa: E402

try:
    import claude_agent_sdk  # type: ignore[import-not-found]
except ImportError:
    claude_agent_sdk = None

TOOL_OUTPUT_LIMIT = 16 * 1024  # fold tool_result outputs larger than 16 KB
CACHE_LIMIT = 128              # maximum cached transcripts in memory
_NOISE_PREFIXES = ("<local-command-", "<command-name>", "<task-notification>")
_SKIP_TYPES = {"file-history-snapshot", "summary", "queue-operation", "progress", "system"}

_CACHE_LOCK = threading.Lock()
_TRANSCRIPT_CACHE: OrderedDict[tuple[str, int, int], dict] = OrderedDict()


def safe_session_name(session_id):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(session_id or ""))


def claude_home():
    """Root of Claude Code's native session storage (`~/.claude`, overridable via `TEAM_CLAUDE_HOME`)."""
    return Path(os.environ.get("TEAM_CLAUDE_HOME") or "~/.claude").expanduser().resolve()


def desktop_sessions_dirs():
    """Directories holding Claude Desktop sidebar `local_*.json` metadata (read-only)."""
    override = os.environ.get("TEAM_DESKTOP_SESSIONS_DIR")
    if override:
        path = Path(override).expanduser()
        return [path] if path.is_dir() else []
    base = Path("~/Library/Application Support").expanduser()
    if not base.is_dir():
        return []
    return sorted(p for p in base.glob("Claude*/claude-code-sessions") if p.is_dir())


VALID_PERMISSION_MODES = {"default", "acceptEdits", "plan", "bypassPermissions", "dontAsk", "auto"}


def desktop_permission_mode(session_id):
    """Read-only lookup of Claude Desktop `permissionMode` for `session_id`, if valid."""
    target = str(session_id or "").strip()
    if not target:
        return None
    for folder in desktop_sessions_dirs():
        for path in folder.rglob("local_*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            sid = data.get("cliSessionId") or data.get("sessionId") or data.get("session_id")
            mode = data.get("permissionMode")
            if str(sid) == target and isinstance(mode, str) and mode in VALID_PERMISSION_MODES:
                return mode
    return None


def desktop_titles():
    """Read-only mapping `{session_id: custom_title}` from Claude Desktop `local_*.json` files."""
    titles = {}
    for folder in desktop_sessions_dirs():
        for path in folder.rglob("local_*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            sid = data.get("cliSessionId") or data.get("sessionId") or data.get("session_id")
            title = (data.get("customTitle") or data.get("title") or "").strip()
            if sid and title:
                titles[str(sid)] = title
    return titles


def session_titles(root=None):
    """Unified `{session_id: title}` map merging Desktop `local_*.json`, CLI/SDK session metadata, and bus slots."""
    titles = desktop_titles()
    if root is None:
        return titles
    try:
        common = teamlib.common_dir(root)
    except Exception:  # noqa: BLE001
        return titles
    sessions_dir = common / teamlib.STATUS_FOLDER / "sessions"
    if sessions_dir.is_dir():
        for path in sessions_dir.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            sid = str(data.get("session_id") or "").strip()
            title = str(data.get("title") or "").strip()
            if sid and title:
                titles[sid] = title
    reg_path = common / teamlib.BUS_FOLDER / "registry.json"
    if reg_path.is_file():
        try:
            reg = json.loads(reg_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            reg = {}
        slots = reg.get("slots") if isinstance(reg, dict) else None
        if isinstance(slots, dict):
            for slot in slots.values():
                if not isinstance(slot, dict):
                    continue
                sid = str(slot.get("session_id") or "").strip()
                title = str(slot.get("title") or "").strip()
                if sid and title:
                    titles[sid] = title
    return titles


def _allowed_roots(root):
    roots = [claude_home()]
    try:
        roots.append(teamlib.common_dir(root).resolve())
    except Exception:  # noqa: BLE001
        pass
    return roots


def _is_safe_jsonl(path, root):
    try:
        resolved = Path(path).expanduser().resolve()
    except OSError:
        return None
    if resolved.suffix != ".jsonl" or not resolved.is_file():
        return None
    for base in _allowed_roots(root):
        try:
            resolved.relative_to(base)
            return resolved
        except ValueError:
            continue
    return None


def session_meta(root, session_id):
    """Read `team-status/sessions/<session_id>.json` if present."""
    try:
        folder = teamlib.common_dir(root) / teamlib.STATUS_FOLDER / "sessions"
    except Exception:  # noqa: BLE001
        return None
    path = folder / (safe_session_name(session_id) + ".json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def resolve_transcript_path(root, session_id):
    """Safely resolve a native `.jsonl` transcript path for `(root, session_id)`, or None."""
    safe = safe_session_name(session_id)
    if not safe:
        return None
    meta = session_meta(root, session_id)
    if meta and meta.get("transcript_path"):
        found = _is_safe_jsonl(meta["transcript_path"], root)
        if found is not None:
            return found

    projects_dir = claude_home() / "projects"
    if projects_dir.is_dir():
        for candidate in projects_dir.glob("*/%s.jsonl" % safe):
            found = _is_safe_jsonl(candidate, root)
            if found is not None:
                return found

    # Optional SDK session discovery only when live Claude access is permitted
    if claude_agent_sdk is not None and os.environ.get("TEAM_FORBID_LIVE_CLAUDE") != "1":
        list_fn = getattr(claude_agent_sdk, "list_sessions", None)
        if callable(list_fn):
            try:
                for item in list_fn(directory=str(root), include_worktrees=True) or []:
                    sid = getattr(item, "session_id", None) or (item.get("session_id") if isinstance(item, dict) else None)
                    tpath = getattr(item, "transcript_path", None) or (item.get("transcript_path") if isinstance(item, dict) else None)
                    if str(sid) == str(session_id) and tpath:
                        found = _is_safe_jsonl(tpath, root)
                        if found is not None:
                            return found
            except Exception:  # noqa: BLE001
                pass
    return None


def _iso_to_epoch(value):
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1]
    if "." in text:
        text = text.split(".", 1)[0]
    try:
        return float(calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M:%S")))
    except ValueError:
        return None


def _tool_summary(name, tool_input):
    if not isinstance(tool_input, dict):
        return str(tool_input or "")[:140]
    for key in ("command", "file_path", "path", "pattern", "query", "url", "description", "prompt"):
        val = tool_input.get(key)
        if isinstance(val, str) and val.strip():
            line = val.strip().splitlines()[0]
            return line[:140]
    raw = json.dumps(tool_input, ensure_ascii=False)
    return raw[:140]


def _flatten_tool_result_content(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                kind = item.get("type")
                if kind == "text":
                    parts.append(str(item.get("text") or ""))
                elif kind == "image":
                    parts.append("[image omitted]")
                else:
                    parts.append(json.dumps(item, ensure_ascii=False))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts)
    if content is None:
        return ""
    return json.dumps(content, ensure_ascii=False)


def _is_noise_text(text):
    stripped = text.strip()
    return not stripped or any(stripped.startswith(prefix) for prefix in _NOISE_PREFIXES)


def _parse_transcript(path):
    """Parse a native Claude Code `.jsonl` transcript into projected turns and full tool outputs."""
    messages = []
    tool_index = {}     # tool_use_id -> tool dict inside a message
    tool_outputs = {}   # tool_use_id -> full untruncated string

    try:
        raw_lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {"messages": [], "tool_outputs": {}}

    for line in raw_lines:
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict):
            continue
        if entry.get("isMeta") is True:
            continue
        etype = entry.get("type")
        if etype in _SKIP_TYPES:
            continue
        msg = entry.get("message") if isinstance(entry.get("message"), dict) else entry
        role = msg.get("role") or (etype if etype in ("user", "assistant") else None)
        if role not in ("user", "assistant"):
            continue
        content = msg.get("content")
        timestamp = entry.get("timestamp")
        at_epoch = _iso_to_epoch(timestamp)

        if role == "user":
            if isinstance(content, str):
                if _is_noise_text(content):
                    continue
                paragraphs = [p.strip() for p in re.split(r"\n\s*\n", content) if p.strip()]
                if paragraphs:
                    messages.append({
                        "seq": len(messages) + 1, "role": "user", "at": timestamp, "at_epoch": at_epoch,
                        "text": paragraphs,
                    })
                continue
            if isinstance(content, list):
                user_texts = []
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    btype = block.get("type")
                    if btype == "tool_result":
                        tid = str(block.get("tool_use_id") or "")
                        full = _flatten_tool_result_content(block.get("content"))
                        is_err = bool(block.get("is_error"))
                        encoded = full.encode("utf-8")
                        truncated = len(encoded) > TOOL_OUTPUT_LIMIT
                        shown = (encoded[:TOOL_OUTPUT_LIMIT].decode("utf-8", "ignore") + "\n... [output truncated]") if truncated else full
                        if tid:
                            tool_outputs[tid] = full
                            if tid in tool_index:
                                tool_index[tid]["output"] = shown
                                tool_index[tid]["error"] = is_err
                                tool_index[tid]["truncated"] = truncated
                    elif btype == "text":
                        txt = str(block.get("text") or "")
                        if not _is_noise_text(txt):
                            user_texts.append(txt.strip())
                    elif btype == "image":
                        user_texts.append("[image omitted]")
                if user_texts:
                    messages.append({
                        "seq": len(messages) + 1, "role": "user", "at": timestamp, "at_epoch": at_epoch,
                        "text": user_texts,
                    })
            continue

        # Assistant turn
        thinking_parts = []
        text_parts = []
        tools = []
        if isinstance(content, str):
            if not _is_noise_text(content):
                text_parts = [p.strip() for p in re.split(r"\n\s*\n", content) if p.strip()]
        elif isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "thinking":
                    t = str(block.get("thinking") or block.get("text") or "").strip()
                    if t:
                        thinking_parts.append(t)
                elif btype == "text":
                    t = str(block.get("text") or "")
                    if not _is_noise_text(t):
                        text_parts.extend(p.strip() for p in re.split(r"\n\s*\n", t) if p.strip())
                elif btype == "image":
                    text_parts.append("[image omitted]")
                elif btype == "tool_use":
                    tid = str(block.get("id") or "tool-%d-%d" % (len(messages) + 1, len(tools) + 1))
                    tname = str(block.get("name") or "tool")
                    tblock = {
                        "id": tid,
                        "name": tname,
                        "summary": _tool_summary(tname, block.get("input")),
                        "output": "",
                        "error": False,
                        "truncated": False,
                    }
                    tools.append(tblock)
                    tool_index[tid] = tblock
        if not thinking_parts and not text_parts and not tools:
            continue
        record = {
            "seq": len(messages) + 1, "role": "assistant", "at": timestamp, "at_epoch": at_epoch,
            "text": text_parts,
        }
        if thinking_parts:
            record["thinking"] = "\n\n".join(thinking_parts)
        if tools:
            record["tools"] = tools
        messages.append(record)

    return {"messages": messages, "tool_outputs": tool_outputs}


def read_transcript(path):
    """Read and parse a `.jsonl` file, cached by `(path, mtime_ns, size)`."""
    target = Path(path)
    try:
        st = target.stat()
    except OSError:
        return {"messages": [], "tool_outputs": {}}
    key = (str(target), st.st_mtime_ns, st.st_size)
    with _CACHE_LOCK:
        cached = _TRANSCRIPT_CACHE.get(key)
        if cached is not None:
            _TRANSCRIPT_CACHE.move_to_end(key)
            return cached
    parsed = _parse_transcript(target)
    with _CACHE_LOCK:
        _TRANSCRIPT_CACHE[key] = parsed
        _TRANSCRIPT_CACHE.move_to_end(key)
        while len(_TRANSCRIPT_CACHE) > CACHE_LIMIT:
            _TRANSCRIPT_CACHE.popitem(last=False)
    return parsed


def _public_message(item, now):
    at_epoch = item.get("at_epoch")
    ago = max(0, int((now - at_epoch) // 60)) if at_epoch is not None else 0
    out = {"seq": item["seq"], "role": item["role"], "ago": ago, "at": item.get("at"), "text": list(item.get("text") or [])}
    if item.get("thinking"):
        out["thinking"] = item["thinking"]
    if item.get("tools"):
        out["tools"] = [dict(tool) for tool in item["tools"]]
    return out


def get_messages(root, session_id, before=None, limit=60, now=None):
    """Return paginated native messages `{messages, has_more, next_live_seq}` for `(root, session_id)`."""
    now = time.time() if now is None else now
    path = resolve_transcript_path(root, session_id)
    if path is None:
        return {"messages": [], "has_more": False, "next_live_seq": 0}
    parsed = read_transcript(path)
    all_msgs = parsed["messages"]
    if before is not None:
        filtered = [m for m in all_msgs if m["seq"] < before]
    else:
        filtered = all_msgs
    has_more = len(filtered) > limit
    chosen = filtered[-limit:] if limit > 0 else []
    return {
        "messages": [_public_message(m, now) for m in chosen],
        "has_more": has_more,
        "next_live_seq": 0,
    }


def get_tool_output(root, session_id, tool_use_id):
    """Return untruncated `{id, output}` for a folded tool_result, or None if not found."""
    path = resolve_transcript_path(root, session_id)
    if path is None:
        return None
    parsed = read_transcript(path)
    outputs = parsed.get("tool_outputs") or {}
    if str(tool_use_id) not in outputs:
        return None
    return {"id": str(tool_use_id), "output": outputs[str(tool_use_id)]}


def is_busy_externally(path, last_sdk_write_ms=0.0, busy_window_ms=5000, now_ms=None):
    """Return True if the `.jsonl` file was modified within `busy_window_ms` by an external process."""
    if path is None:
        return False
    try:
        mtime_ms = Path(path).stat().st_mtime_ns / 1_000_000.0
    except OSError:
        return False
    now = time.time() * 1000.0 if now_ms is None else float(now_ms)
    if mtime_ms <= float(last_sdk_write_ms or 0.0) + 50.0:
        return False
    return (now - mtime_ms) < float(busy_window_ms)
