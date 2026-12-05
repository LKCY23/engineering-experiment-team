"""Offline tests for `status/server/native_sessions.py` (docs/status.md, Section 4.2)."""
from __future__ import annotations

import json
import os
import sys
import time

import spec

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402
from status.server import build, native_sessions  # noqa: E402


def _write_jsonl(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n", encoding="utf-8")


def test_parse_transcript_filters_noise_strips_images_folds_large_tools_and_paginates(project, tmp_path, monkeypatch):
    claude_home = tmp_path / "claude_home"
    monkeypatch.setenv("TEAM_CLAUDE_HOME", str(claude_home))
    jsonl = claude_home / "projects" / "slug-p1" / "sess-1.jsonl"

    huge = "line\n" * 5000  # > 16 KB
    entries = [
        {"type": "file-history-snapshot", "snapshot": {}},
        {"type": "user", "isMeta": True, "message": {"role": "user", "content": "meta noise"}},
        {"type": "user", "timestamp": "2026-12-05T01:00:00Z", "message": {"role": "user", "content": "<local-command-stdout>ok</local-command-stdout>"}},
        {"type": "user", "timestamp": "2026-12-05T01:01:00Z", "message": {"role": "user", "content": "Please run the unit tests."}},
        {
            "type": "assistant", "timestamp": "2026-12-05T01:02:00Z",
            "message": {
                "role": "assistant",
                "content": [
                    {"type": "thinking", "thinking": "Checking test command in project map."},
                    {"type": "tool_use", "id": "tu-1", "name": "Bash", "input": {"command": "pytest -q"}},
                    {"type": "text", "text": "Running pytest now."},
                ],
            },
        },
        {
            "type": "user", "timestamp": "2026-12-05T01:03:00Z",
            "message": {
                "role": "user",
                "content": [
                    {"type": "tool_result", "tool_use_id": "tu-1", "content": huge, "is_error": False},
                    {"type": "image", "source": {"type": "base64", "data": "AAAA" * 1000}},
                ],
            },
        },
        {"type": "assistant", "timestamp": "2026-12-05T01:04:00Z", "message": {"role": "assistant", "content": "All tests passed."}},
    ]
    _write_jsonl(jsonl, entries)

    page = native_sessions.get_messages(project.root, "sess-1", limit=2)
    assert page["has_more"] is True and len(page["messages"]) == 2
    earlier = native_sessions.get_messages(project.root, "sess-1", before=page["messages"][0]["seq"], limit=10)
    assert earlier["has_more"] is False
    combined = earlier["messages"] + page["messages"]
    assert [m["role"] for m in combined] == ["user", "assistant", "user", "assistant"]
    assert combined[0]["text"] == ["Please run the unit tests."]
    assert combined[1]["thinking"] == "Checking test command in project map."
    tool = combined[1]["tools"][0]
    assert tool["id"] == "tu-1" and tool["name"] == "Bash" and tool["summary"] == "pytest -q"
    assert tool["truncated"] is True and "[output truncated]" in tool["output"]
    assert combined[2]["text"] == ["[image omitted]"]

    full = native_sessions.get_tool_output(project.root, "sess-1", "tu-1")
    assert full == {"id": "tu-1", "output": huge}
    assert native_sessions.get_tool_output(project.root, "sess-1", "missing") is None


def test_safe_path_lookup_rejects_paths_outside_claude_home(project, tmp_path, monkeypatch):
    monkeypatch.setenv("TEAM_CLAUDE_HOME", str(tmp_path / "claude_home"))
    outside = tmp_path / "escape.jsonl"
    _write_jsonl(outside, [{"type": "user", "message": {"role": "user", "content": "secret"}}])

    sessions_dir = build.status_folder(project.root) / "sessions"
    sessions_dir.mkdir(parents=True, exist_ok=True)
    (sessions_dir / "sess-bad.json").write_text(json.dumps({"session_id": "sess-bad", "transcript_path": str(outside)}), encoding="utf-8")
    assert native_sessions.resolve_transcript_path(project.root, "sess-bad") is None


def test_desktop_titles_and_external_busy_detection(project, tmp_path, monkeypatch):
    desktop = tmp_path / "desktop"
    desktop.mkdir()
    (desktop / "local_abc.json").write_text(json.dumps({"cliSessionId": "sess-9", "customTitle": "QUBO Loader Debug"}), encoding="utf-8")
    monkeypatch.setenv("TEAM_DESKTOP_SESSIONS_DIR", str(desktop))
    assert native_sessions.desktop_titles() == {"sess-9": "QUBO Loader Debug"}

    claude_home = tmp_path / "claude_home"
    monkeypatch.setenv("TEAM_CLAUDE_HOME", str(claude_home))
    jsonl = claude_home / "projects" / "slug" / "sess-9.jsonl"
    _write_jsonl(jsonl, [{"type": "user", "message": {"role": "user", "content": "hi"}}])

    now_ms = time.time() * 1000.0
    assert native_sessions.is_busy_externally(jsonl, last_sdk_write_ms=0.0, busy_window_ms=5000, now_ms=now_ms) is True
    assert native_sessions.is_busy_externally(jsonl, last_sdk_write_ms=now_ms, busy_window_ms=5000, now_ms=now_ms) is False
    old = time.time() - 30.0
    os.utime(jsonl, (old, old))
    assert native_sessions.is_busy_externally(jsonl, last_sdk_write_ms=0.0, busy_window_ms=5000, now_ms=now_ms) is False

    # Confirm build.project_record surfaces Desktop title on role
    teamlib.write_marker(project.root, "sess-9", "developer", "S1-T2")
    status_dir = build.status_folder(project.root)
    status_dir.mkdir(exist_ok=True)
    (status_dir / "events.jsonl").write_text(
        json.dumps({"at": time.time() - 10, "event": "Stop", "session": "sess-9", "cwd": str(project.root), "text": "Ready."}) + "\n",
        encoding="utf-8",
    )
    record = build.project_record(project.root, pulls={})
    assert record["roles"][0]["title"] == "QUBO Loader Debug"
