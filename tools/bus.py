#!/usr/bin/env python3
"""Agent-facing CLI for the dual-host signaling bus (docs/session-bus.md, Section 3.3).

    bus.py send   --to <role_or_slot> [--task <task_id>] --message "<pointer>"
    bus.py status [--json]
    bus.py spawn  --role <role> [--slot <name>] [--task <task_id>] [--prompt "<pointer>"]
    bus.py rotate --slot <name> [--task <task_id>] --reason <reason> [--prompt "<pointer>"]
    bus.py retire --slot <name> --reason <reason>

Pure Python 3.12 standard library: it lies beside `role.py` and `check.py`, in the
plugin or in a project, and a session runs it as `eet bus`. Caller identity is verified before execution by
`hooks/command_guard.py` via a short-lived pending ticket consumed by `status.server`.

Exit codes: 0 done; 2 refused or bus error; 1 wrong CLI usage.
"""
from __future__ import annotations

import os
import sys

if sys.version_info < (3, 12):
    sys.stderr.write("[team bus] this needs Python 3.12 or later, and was started with %d.%d (%s)\n"
                     % (sys.version_info[0], sys.version_info[1], sys.executable))
    sys.exit(2)

# A deployed file compiles nothing into the project.
sys.dont_write_bytecode = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import argparse  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
import urllib.error  # noqa: E402
import urllib.request  # noqa: E402
from pathlib import Path  # noqa: E402

import installed  # noqa: E402
import teamlib  # noqa: E402


def _status_home():
    return Path(os.environ.get("TEAM_STATUS_HOME") or "~/.claude/team-status").expanduser()


def _read_server_info():
    home = _status_home()
    try:
        info = json.loads((home / "server.json").read_text(encoding="utf-8"))
        secret = (home / "bridge.secret").read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return None, ""
    if not isinstance(info, dict):
        return None, ""
    port = info.get("port")
    pid = info.get("pid")
    if not isinstance(port, int) or port <= 0 or not secret:
        return None, ""
    if isinstance(pid, int) and pid > 0:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return None, ""
        except PermissionError:
            pass
    return port, secret


class OtherRelease(teamlib.TeamError):
    """The status server is of another release than the plugin that this session has."""


def _check_its_release():
    """The server starts sessions with the hooks of its own release, so a session of the plugin uses no other one."""
    if not teamlib.as_plugin():
        return
    runs = json.loads((_status_home() / "server.json").read_text(encoding="utf-8")).get("version")
    if runs != teamlib.loaded_version():
        raise OtherRelease("the status server that runs is of the release %s of the team, and this session has %s. Tell the author, who "
                           "starts the server of this release with `team-status start`" % (runs or "unknown", teamlib.loaded_version()))


def _ensure_server():
    port, secret = _read_server_info()
    if port and secret:
        _check_its_release()
        return port, secret
    if os.environ.get("TEAM_BUS_NO_AUTOSTART") == "1":
        return None, ""
    # Try local installed copy (or team repository when running directly from source)
    # The plugin starts the server of its own release: the sessions that it starts must have the same hooks as this one.
    own = Path(__file__).resolve().parents[1]
    candidates = [own] if teamlib.as_plugin() else [installed.place(), own]
    for folder in candidates:
        if not (folder / "status" / "server" / "__main__.py").is_file():
            continue
        py = installed.ensure_venv(folder)
        try:
            subprocess.run(
                [str(py), "-m", "status.server", "start", "--reach", "local"],
                cwd=str(folder), capture_output=True, text=True, timeout=30,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            port, secret = _read_server_info()
            if port and secret:
                return port, secret
            time.sleep(0.15)
    return None, ""


def _build_parser():
    parser = argparse.ArgumentParser(prog="bus.py", description="Signaling bus CLI for the Engineering Experiment Team.")
    subs = parser.add_subparsers(dest="subcommand", required=True)

    p_send = subs.add_parser("send", help="send a pointer signal to another role or slot")
    p_send.add_argument("--to", required=True, help="target role name or explicit slot name")
    p_send.add_argument("--task", default=None, help="optional task id to disambiguate parallel slots")
    p_send.add_argument("--message", required=True, help="pointer message text")

    p_status = subs.add_parser("status", help="print active slots, pending messages, and breaker state")
    p_status.add_argument("--json", action="store_true", dest="as_json", help="print raw JSON")

    p_spawn = subs.add_parser("spawn", help="Coordinator only: start a new role session slot")
    p_spawn.add_argument("--role", required=True, help="role name")
    p_spawn.add_argument("--slot", default=None, help="optional explicit slot name (e.g. developer-2)")
    p_spawn.add_argument("--task", default=None, help="task id (or records for coordinator)")
    p_spawn.add_argument("--prompt", default="", help="optional initial pointer prompt")

    p_rotate = subs.add_parser("rotate", help="Coordinator only: replace an active slot with a fresh session")
    p_rotate.add_argument("--slot", required=True, help="active slot name to replace")
    p_rotate.add_argument("--task", default=None, help="task id for the new session")
    p_rotate.add_argument("--reason", required=True, help="rotation reason (compaction, failed, stale)")
    p_rotate.add_argument("--prompt", default="", help="optional resume pointer prompt")

    p_retire = subs.add_parser("retire", help="Coordinator only: retire an active non-coordinator slot")
    p_retire.add_argument("--slot", required=True, help="active slot name to retire")
    p_retire.add_argument("--reason", required=True, help="retirement reason (task-merged, stage-closed)")
    return parser


def _format_output(subcommand, data, as_json=False):
    if as_json:
        return json.dumps(data, ensure_ascii=False, indent=2)
    if subcommand == "send":
        msg = data.get("message") or {}
        dispatched = data.get("dispatched") or []
        state = "dispatched" if msg.get("id") in dispatched else msg.get("state", "queued")
        return "Signal %s -> %s (%s): %s" % (msg.get("id", "?"), msg.get("to_slot", "?"), msg.get("to_session", "?"), state)
    if subcommand == "spawn":
        slot = data.get("slot") or {}
        line = "Spawned slot %s (%s · %s): session %s in %s" % (
            slot.get("slot", "?"), slot.get("role", "?"), slot.get("task", "?"),
            slot.get("session_id", "?"), slot.get("worktree", "?"),
        )
        if data.get("message"):
            line += " [initial prompt %s]" % data["message"].get("id", "?")
        return line
    if subcommand == "rotate":
        slot = data.get("slot") or {}
        return "Rotated slot %s -> session %s (previous %s, rebound %d queued)" % (
            slot.get("slot", "?"), slot.get("session_id", "?"),
            data.get("previous_session_id", "?"), int(data.get("rebound") or 0),
        )
    if subcommand == "retire":
        slot = data.get("slot") or {}
        return "Retired slot %s (session %s, reason: %s)" % (
            slot.get("slot", "?"), slot.get("session_id", "?"), slot.get("retire_reason", "?"),
        )
    if subcommand == "status":
        lines = ["Host mode: %s" % data.get("host_mode", "desktop")]
        if data.get("circuit_open"):
            lines.append("Circuit breaker: OPEN (%s)" % (data["circuit_open"].get("reason") or "?"))
        slots = data.get("slots") or []
        lines.append("Slots: %d" % len(slots))
        for item in slots:
            extra = []
            if item.get("queued"):
                extra.append("queued=%d" % item["queued"])
            if item.get("delivering"):
                extra.append("delivering=%d" % item["delivering"])
            if item.get("needs_rotation"):
                extra.append("needs-rotation")
            suffix = ("  [" + ", ".join(extra) + "]") if extra else ""
            lines.append("  %-14s %-12s %-8s task=%-8s turns=%d%s" % (
                item.get("slot", "?"), item.get("role", "?"), item.get("status", "?"),
                item.get("task", "-"), int(item.get("turns") or 0), suffix,
            ))
        return "\n".join(lines)
    return json.dumps(data, ensure_ascii=False)


def main(arguments):
    parser = _build_parser()
    try:
        ns = parser.parse_args(list(arguments))
    except SystemExit as exc:
        return 1 if exc.code else 0

    root = teamlib.project_root(os.getcwd())
    if root is None:
        sys.stderr.write("this folder is not inside a project of the team: no team/project.json above it\n")
        return 2
    try:
        main_root = teamlib.main_folder(root).resolve()
    except teamlib.TeamError as error:
        sys.stderr.write(str(error) + "\n")
        return 2

    try:
        port, secret = _ensure_server()
    except OtherRelease as error:
        sys.stderr.write("[team bus] %s\n" % error)
        return 2
    if not port or not secret:
        sys.stderr.write(
            "[team bus] local status.server is not running or bridge.secret is missing; "
            "start it with `/team-dashboard` or `python -m status.server start --reach local`\n"
        )
        return 2

    payload = json.dumps({"root": str(main_root), "argv": list(arguments)}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:%d/api/internal/bus" % port,
        data=payload,
        headers={"Content-Type": "application/json", "X-Team-Bridge": secret},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", "replace").strip()
        try:
            detail = json.loads(raw).get("error") or raw
        except ValueError:
            detail = raw or str(err)
        sys.stderr.write("[team bus] %s\n" % detail)
        return 2
    except (urllib.error.URLError, OSError, ValueError) as error:
        sys.stderr.write("[team bus] could not reach local status.server: %s\n" % error)
        return 2

    print(_format_output(ns.subcommand, body, as_json=bool(getattr(ns, "as_json", False))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
