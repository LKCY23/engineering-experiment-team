"""Interactive terminal attach panel and tri-backend auto-splitter (Ghostty 1.3+, iTerm2, tmux).

Every agent session remains owned by the headless `status.server` (`SDKRuntime` + `BusStore`), so
closing any terminal pane or detaching with Ctrl-C never kills running sessions and Web/Mobile
Dashboard stays 100% in sync. Each split pane simply runs a lightweight `team-status attach` view.
"""
from __future__ import annotations

import json
import os
import select
import shlex
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import termios
    import tty
except ImportError:  # pragma: no cover - non-POSIX
    termios = None
    tty = None

from . import background, build
from .web import Projects, bridge_secret, csrf_token, the_token

# ANSI escape helpers (disabled automatically when NO_COLOR is set or stdout is not a TTY)
_RESET = "\033[0m"
_BOLD = "\033[1m"
_DIM = "\033[2m"
_RED = "\033[31m"
_GREEN = "\033[32m"
_YELLOW = "\033[33m"
_BLUE = "\033[34m"
_CYAN = "\033[36m"
_MAGENTA = "\033[35m"

SPLIT_CHOICES = ("auto", "ghostty", "iterm", "tmux", "none")

_GHOSTTY_CURRENT_SCRIPT = (
    'tell application "Ghostty" to return id of focused terminal of selected tab of front window'
)

_GHOSTTY_SPLIT_SCRIPT = """on run argv
    set targetId to item 1 of argv
    set dirName to item 2 of argv
    set workDir to item 3 of argv
    set cmdText to item 4 of argv
    tell application "Ghostty"
        set cfg to new surface configuration
        set initial working directory of cfg to workDir
        set command of cfg to cmdText
        set wait after command of cfg to false
        set targetTerm to first terminal whose id is targetId
        if dirName is "right" then
            set newTerm to split targetTerm direction right with configuration cfg
        else
            set newTerm to split targetTerm direction down with configuration cfg
        end if
        focus targetTerm
        return id of newTerm
    end tell
end run
"""

_ITERM_CURRENT_SCRIPT = (
    'tell application "iTerm2" to return unique ID of current session of current window'
)

_ITERM_SPLIT_SCRIPT = """on run argv
    set targetId to item 1 of argv
    set dirName to item 2 of argv
    set cmdText to item 3 of argv
    tell application "iTerm2"
        repeat with w in windows
            repeat with t in tabs of w
                repeat with s in sessions of t
                    if unique ID of s is targetId then
                        tell s
                            if dirName is "right" then
                                set newSess to (split vertically with same profile command cmdText)
                            else
                                set newSess to (split horizontally with same profile command cmdText)
                            end if
                            select s
                            return unique ID of newSess
                        end tell
                    end if
                end repeat
            end repeat
        end repeat
    end tell
    error "iTerm2 session not found: " & targetId
end run
"""


def _use_color(stream=None):
    target = stream if stream is not None else sys.stdout
    if os.environ.get("NO_COLOR"):
        return False
    try:
        return bool(target.isatty())
    except Exception:  # noqa: BLE001
        return False


def _style(text, code, enabled=True):
    return ("%s%s%s" % (code, text, _RESET)) if enabled else text


def detect_split_backend(requested="auto", env=None):
    """Resolve the active terminal split backend (`tmux`, `ghostty`, `iterm`, or `None`)."""
    if requested in (None, False):
        return None
    req = str(requested).strip().lower()
    if req in ("none", "off", "false", ""):
        return None
    if req in ("tmux", "ghostty", "iterm"):
        return req
    if req != "auto":
        raise ValueError("unknown split backend %r; expected auto, ghostty, iterm, tmux, or none" % requested)
    source = os.environ if env is None else env
    if source.get("TMUX"):
        return "tmux"
    term_prog = str(source.get("TERM_PROGRAM") or "").strip().lower()
    if term_prog == "ghostty" or source.get("GHOSTTY_RESOURCES_DIR"):
        return "ghostty"
    if term_prog == "iterm.app" or source.get("ITERM_SESSION_ID"):
        return "iterm"
    return None


class SplitBackend:
    name = "base"

    def __init__(self, runner=subprocess.run, env=None):
        self._runner = runner
        self._env = os.environ if env is None else env

    def current_pane_id(self):
        raise NotImplementedError

    def split_pane(self, target_id, direction, cwd, cmd_str):
        raise NotImplementedError


class TmuxSplitter(SplitBackend):
    name = "tmux"

    def current_pane_id(self):
        pane = str(self._env.get("TMUX_PANE") or "").strip()
        if pane:
            return pane
        done = self._runner(["tmux", "display-message", "-p", "#{pane_id}"], capture_output=True, text=True, timeout=5)
        if done.returncode != 0:
            return None
        return done.stdout.strip() or None

    def split_pane(self, target_id, direction, cwd, cmd_str):
        flag = "-h" if direction == "right" else "-v"
        cmd = ["tmux", "split-window", "-d", "-P", "-F", "#{pane_id}", flag, "-t", str(target_id)]
        if cwd:
            cmd += ["-c", str(cwd)]
        cmd.append(str(cmd_str))
        done = self._runner(cmd, capture_output=True, text=True, timeout=10)
        if done.returncode != 0:
            raise RuntimeError((done.stderr or done.stdout or "tmux split-window failed").strip())
        return done.stdout.strip() or None


class GhosttySplitter(SplitBackend):
    name = "ghostty"

    def current_pane_id(self):
        done = self._runner(["osascript", "-e", _GHOSTTY_CURRENT_SCRIPT], capture_output=True, text=True, timeout=8)
        if done.returncode != 0:
            return None
        return done.stdout.strip() or None

    def split_pane(self, target_id, direction, cwd, cmd_str):
        dir_arg = "right" if direction == "right" else "down"
        work_dir = str(cwd or os.getcwd())
        # Ghostty 1.2+ `shell:` prefix guarantees explicit POSIX shell parsing with quoted paths.
        wrapped = cmd_str if str(cmd_str).startswith("shell:") else ("shell:" + str(cmd_str))
        done = self._runner(
            ["osascript", "-e", _GHOSTTY_SPLIT_SCRIPT, "--", str(target_id), dir_arg, work_dir, wrapped],
            capture_output=True, text=True, timeout=12,
        )
        if done.returncode != 0:
            raise RuntimeError((done.stderr or done.stdout or "Ghostty AppleScript split failed").strip())
        return done.stdout.strip() or None


class ITermSplitter(SplitBackend):
    name = "iterm"

    def current_pane_id(self):
        raw = str(self._env.get("ITERM_SESSION_ID") or "").strip()
        if raw:
            return raw.split(":", 1)[-1]
        done = self._runner(["osascript", "-e", _ITERM_CURRENT_SCRIPT], capture_output=True, text=True, timeout=8)
        if done.returncode != 0:
            return None
        return done.stdout.strip() or None

    def split_pane(self, target_id, direction, cwd, cmd_str):
        dir_arg = "right" if direction == "right" else "down"
        full_cmd = ("cd %s && exec %s" % (shlex.quote(str(cwd)), cmd_str)) if cwd else ("exec " + str(cmd_str))
        done = self._runner(
            ["osascript", "-e", _ITERM_SPLIT_SCRIPT, "--", str(target_id), dir_arg, full_cmd],
            capture_output=True, text=True, timeout=12,
        )
        if done.returncode != 0:
            raise RuntimeError((done.stderr or done.stdout or "iTerm2 AppleScript split failed").strip())
        return done.stdout.strip() or None


def make_splitter(backend_name, runner=subprocess.run, env=None):
    if backend_name == "tmux":
        return TmuxSplitter(runner=runner, env=env)
    if backend_name == "ghostty":
        return GhosttySplitter(runner=runner, env=env)
    if backend_name == "iterm":
        return ITermSplitter(runner=runner, env=env)
    return None


def build_attach_command(root, slot_name, port, python_executable=None, env=None):
    """Build a self-contained shell command launching `attach` for a worker split pane."""
    py = str(python_executable or sys.executable)
    source = os.environ if env is None else env
    parts = []
    if source.get("TEAM_STATUS_HOME"):
        parts.append("TEAM_STATUS_HOME=" + shlex.quote(str(source["TEAM_STATUS_HOME"])))
    parts += [
        shlex.quote(py),
        "-m", "status.server",
        "attach", shlex.quote(str(root)),
        "--slot", shlex.quote(str(slot_name)),
        "--no-split",
        "--port", str(int(port)),
    ]
    return " ".join(parts)


class PaneOrchestrator:
    """Tracks Coordinator + right-hand stacked worker panes across Ghostty, iTerm2, or tmux."""

    def __init__(self, splitter, root, port, python_executable=None, env=None):
        self.splitter = splitter
        self.root = str(root)
        self.port = int(port)
        self.python_executable = python_executable or sys.executable
        self.env = os.environ if env is None else env
        self.coord_pane_id = splitter.current_pane_id()
        self.worker_panes: dict[str, str] = {}
        self.last_worker_pane_id: str | None = None
        self.last_error: str | None = None

    def sync_slots(self, slots):
        """Open split panes for newly active non-coordinator slots; clear retired tracking."""
        if not self.coord_pane_id:
            self.coord_pane_id = self.splitter.current_pane_id()
        if not self.coord_pane_id:
            return []

        active_names = set()
        opened = []
        for item in slots or []:
            sname = str(item.get("slot") or "")
            if not sname or sname == "coordinator":
                continue
            status = item.get("status")
            if status == "active":
                active_names.add(sname)
                if sname in self.worker_panes:
                    continue
                cwd = item.get("worktree") or self.root
                cmd_str = build_attach_command(
                    self.root, sname, self.port, python_executable=self.python_executable, env=self.env,
                )
                pane_id = self._open_worker_pane(cwd, cmd_str)
                if pane_id:
                    self.worker_panes[sname] = pane_id
                    self.last_worker_pane_id = pane_id
                    opened.append((sname, pane_id))
            elif status == "retired":
                old_pane = self.worker_panes.pop(sname, None)
                if old_pane and self.last_worker_pane_id == old_pane:
                    self.last_worker_pane_id = next(reversed(self.worker_panes.values()), None)
        return opened

    def _open_worker_pane(self, cwd, cmd_str):
        if self.last_worker_pane_id:
            try:
                pane_id = self.splitter.split_pane(self.last_worker_pane_id, "down", cwd, cmd_str)
                if pane_id:
                    self.last_error = None
                    return pane_id
            except Exception as exc:  # noqa: BLE001
                self.last_error = str(exc)
        try:
            pane_id = self.splitter.split_pane(self.coord_pane_id, "right", cwd, cmd_str)
            if pane_id:
                self.last_error = None
                return pane_id
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc)
        return None


def _summarize_tool_input(tool_name, tool_input):
    if not isinstance(tool_input, dict):
        return str(tool_input or "")[:160]
    for key in ("command", "file_path", "path", "pattern", "query", "message", "prompt", "url"):
        val = tool_input.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip().replace("\n", " ")[:180]
    return json.dumps(tool_input, ensure_ascii=False)[:180]


def format_approval_box(approval, color=True):
    """Render a highlighted inline permission or structured-question prompt box."""
    asks = approval.get("asks") or {}
    what = asks.get("what") or "permission"
    tool = asks.get("tool") or approval.get("tool_name") or "Tool"
    lines = [""]
    if what == "answer":
        lines.append(_style("┏━━ ? QUESTION (%s) ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" % tool, _MAGENTA + _BOLD, color))
        questions = asks.get("questions") or []
        if questions:
            q0 = questions[0]
            lines.append(_style("┃ ", _MAGENTA, color) + str(q0.get("question") or approval.get("title") or ""))
            for idx, opt in enumerate(q0.get("options") or [], start=1):
                desc = (" — " + opt["description"]) if opt.get("description") else ""
                lines.append(_style("┃   [%d] " % idx, _CYAN + _BOLD, color) + str(opt.get("label") or "") + desc)
            if q0.get("options"):
                lines.append(_style("┗━━ Press [1-%d] choose option   [t] type reply   [n] dismiss" % len(q0["options"]), _MAGENTA + _BOLD, color))
            else:
                lines.append(_style("┗━━ Press [t] or [Enter] to type reply   [n] dismiss", _MAGENTA + _BOLD, color))
        else:
            lines.append(_style("┃ ", _MAGENTA, color) + str(approval.get("title") or "Question waiting"))
            lines.append(_style("┗━━ Press [t] or [Enter] to type reply   [n] dismiss", _MAGENTA + _BOLD, color))
    else:
        cmd_preview = str(asks.get("command") or approval.get("title") or "")
        lines.append(_style("┏━━ ⚠ PERMISSION REQUIRED: %s ━━━━━━━━━━━━━━━━━━━━━━━" % tool, _YELLOW + _BOLD, color))
        if cmd_preview:
            lines.append(_style("┃ ", _YELLOW, color) + cmd_preview)
        lines.append(_style("┗━━ Press [y] Allow once   [s] Allow session   [n] Deny", _YELLOW + _BOLD, color))
    return "\n".join(lines) + "\n"


class _LocalStatusClient:
    """Thin stdlib HTTP client talking to loopback `status.server`."""

    def __init__(self, port, token=None, bridge_key=None):
        self.base = "http://127.0.0.1:%d" % int(port)
        self.token = token if token is not None else the_token()
        self.bridge_key = bridge_key if bridge_key is not None else bridge_secret()
        self.csrf = csrf_token(self.token)

    def _req(self, method, path, body=None, bridge=False, timeout=15):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        headers = {}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if bridge:
            headers["X-Team-Bridge"] = self.bridge_key
        else:
            if self.token:
                headers["Cookie"] = "team_status=" + self.token
            headers["Origin"] = self.base
            headers["X-Team-CSRF"] = self.csrf
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                return resp.status, (json.loads(raw) if raw.strip() else {})
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8", "replace")
            try:
                parsed = json.loads(raw)
            except ValueError:
                parsed = {"error": raw or str(err)}
            return err.code, parsed

    def bus_status(self, root):
        code, data = self._req("POST", "/api/internal/cli-host", body={"action": "status", "root": str(root)}, bridge=True)
        if code != 200:
            raise RuntimeError(data.get("error") or ("cli-host status HTTP %d" % code))
        return data

    def status_json(self):
        suffix = ("?k=" + urllib.parse.quote(self.token)) if self.token else ""
        code, data = self._req("GET", "/status.json" + suffix)
        if code != 200:
            return {}
        return data

    def messages(self, project_label, session_id, limit=10):
        q = urllib.parse.quote(str(project_label), safe="")
        s = urllib.parse.quote(str(session_id), safe="")
        code, data = self._req("GET", "/api/projects/%s/sessions/%s/messages?limit=%d" % (q, s, int(limit)))
        return data if code == 200 else {"messages": [], "next_live_seq": 0}

    def events(self, project_label, session_id, after=0):
        q = urllib.parse.quote(str(project_label), safe="")
        s = urllib.parse.quote(str(session_id), safe="")
        code, data = self._req("GET", "/api/projects/%s/sessions/%s/events?after=%d" % (q, s, int(after)))
        return data if code == 200 else {"events": [], "next_seq": after, "state": "idle"}

    def send_message(self, project_label, session_id, text):
        q = urllib.parse.quote(str(project_label), safe="")
        s = urllib.parse.quote(str(session_id), safe="")
        return self._req(
            "POST", "/api/projects/%s/sessions/%s/messages" % (q, s),
            body={"text": text, "queue": True},
        )

    def resolve_approval(self, project_label, approval_id, decision, answers=None, message=""):
        q = urllib.parse.quote(str(project_label), safe="")
        a = urllib.parse.quote(str(approval_id), safe="")
        payload = {"decision": decision}
        if answers:
            payload["answers"] = answers
        if message:
            payload["message"] = message
        return self._req("POST", "/api/projects/%s/approvals/%s/resolve" % (q, a), body=payload)


class SlotAttachSession:
    """Live streaming ANSI terminal UI attached to one bus slot (with optional worker auto-splitting)."""

    def __init__(self, root, port, slot_name="coordinator", session_id=None, split_mode=None, out=None):
        self.root = Path(root).resolve()
        self.port = int(port)
        self.slot_name = str(slot_name or "coordinator").strip().lower()
        self.session_id = session_id
        self.split_mode = split_mode
        self.out = out if out is not None else sys.stdout
        self.color = _use_color(self.out)
        self.client = _LocalStatusClient(self.port)
        self.project_label = self.root.name
        self.title = self.slot_name
        self.worktree = str(self.root)
        self.seq = 0
        self.session_state = "working"
        self.in_text_stream = False
        self.in_think_stream = False
        self.active_approval: dict | None = None
        self.active_approvals: list[dict] = []
        self.shown_approval_ids: set[str] = set()
        self.orchestrator: PaneOrchestrator | None = None
        self._saved_termios = None

    def _write(self, text):
        self.out.write(text)
        self.out.flush()

    def _end_stream_line(self):
        if self.in_text_stream or self.in_think_stream:
            self._write("\n")
            self.in_text_stream = False
            self.in_think_stream = False

    def _set_pane_title(self, title):
        if self.color:
            self._write("\033]0;%s\007" % str(title).replace("\n", " "))

    def _resolve_initial_slot(self):
        info = self.client.bus_status(self.root)
        self.project_label = info.get("project_label") or self.root.name
        bus = info.get("bus") or {}
        slots = bus.get("slots") or []
        if self.session_id:
            match = next((s for s in slots if s.get("session_id") == self.session_id), None)
            if match:
                self.slot_name = match.get("slot") or self.slot_name
                self.title = match.get("title") or self.slot_name
                self.worktree = match.get("worktree") or str(self.root)
            else:
                self.title = self.session_id[:12]
            return bus
        match = next((s for s in slots if s.get("slot") == self.slot_name and s.get("status") == "active"), None)
        if match is None:
            match = next((s for s in slots if s.get("slot") == self.slot_name), None)
        if match is None:
            raise build.teamlib.TeamError(
                "no bus slot named %r on %s (start it first with `team-status cli-start`)" % (self.slot_name, self.root)
            )
        self.session_id = match["session_id"]
        self.title = match.get("title") or ("%s · %s" % (self.slot_name, match.get("task") or "records"))
        self.worktree = match.get("worktree") or str(self.root)
        return bus

    def _print_banner(self, split_backend):
        self._set_pane_title(self.title)
        wt_short = Path(self.worktree).name if self.worktree else ""
        split_note = ("  split:" + split_backend) if split_backend else ""
        self._write(
            _style("╭─ ● %s" % self.title, _CYAN + _BOLD, self.color)
            + _style("  [%s]  wt:%s%s\n" % (str(self.session_id)[:8], wt_short, split_note), _DIM, self.color)
            + _style("╰─ Keys: [y] allow  [s] session  [n] deny  [m] message  [/] command  [Ctrl-C] detach\n", _DIM, self.color)
        )

    def _print_history(self):
        hist = self.client.messages(self.project_label, self.session_id, limit=10)
        for msg in hist.get("messages") or []:
            role = msg.get("role")
            blocks = msg.get("blocks") or []
            if role == "user":
                text = " ".join(str(b.get("text") or "") for b in blocks if b.get("type") == "text").strip()
                if text:
                    self._write(_style("\n▶ %s\n" % text[:300], _CYAN + _BOLD, self.color))
            elif role == "assistant":
                for blk in blocks:
                    btype = blk.get("type")
                    if btype == "text" and str(blk.get("text") or "").strip():
                        self._write(str(blk["text"]).rstrip() + "\n")
                    elif btype == "tool_use":
                        summary = _summarize_tool_input(blk.get("name"), blk.get("input"))
                        self._write(_style("  ⚙ %s: %s\n" % (blk.get("name"), summary), _BLUE, self.color))
        self.seq = int(hist.get("next_live_seq") or 0)

    def _render_event(self, ev):
        etype = ev.get("type")
        if etype == "user":
            self._end_stream_line()
            self._write(_style("\n▶ %s\n" % str(ev.get("text") or "").strip(), _CYAN + _BOLD, self.color))
        elif etype == "thinking_delta":
            chunk = str(ev.get("thinking") or "")
            if chunk:
                if self.in_text_stream:
                    self._end_stream_line()
                if not self.in_think_stream:
                    self._write(_style("💭 ", _DIM, self.color))
                    self.in_think_stream = True
                self._write(_style(chunk, _DIM, self.color))
        elif etype == "text_delta":
            chunk = str(ev.get("text") or "")
            if chunk:
                if self.in_think_stream:
                    self._end_stream_line()
                self.in_text_stream = True
                self._write(chunk)
        elif etype == "tool_use":
            self._end_stream_line()
            summary = _summarize_tool_input(ev.get("name"), ev.get("input"))
            self._write(_style("  ⚙ %s: %s\n" % (ev.get("name"), summary), _BLUE, self.color))
        elif etype == "error":
            self._end_stream_line()
            self._write(_style("  ✖ Error: %s\n" % str(ev.get("message") or "unknown"), _RED + _BOLD, self.color))
        elif etype == "turn_done":
            self._end_stream_line()
            self._write(_style("  ✓ Turn complete (idle)\n", _GREEN + _DIM, self.color))
        elif etype == "interrupted":
            self._end_stream_line()
            self._write(_style("  ■ Interrupted\n", _YELLOW, self.color))

    def _poll_approvals(self):
        data = self.client.status_json()
        projects = data.get("projects") or []
        proj = next((p for p in projects if p.get("label") == self.project_label), None)
        approvals = (proj or {}).get("approvals") or []
        mine_list = [a for a in approvals if a.get("session_id") == self.session_id and a.get("state") == "pending"]
        self.active_approvals = mine_list
        mine = mine_list[0] if mine_list else None
        if mine is None:
            if self.active_approval is not None:
                self._end_stream_line()
                self._write(_style("  ✓ Pending request resolved\n", _GREEN + _DIM, self.color))
                self.active_approval = None
            return
        self.active_approval = mine
        aid = mine.get("id")
        if aid and aid not in self.shown_approval_ids:
            self.shown_approval_ids.add(aid)
            self._end_stream_line()
            self._write(format_approval_box(mine, color=self.color))

    def _poll_bus_and_splits(self):
        try:
            info = self.client.bus_status(self.root)
        except Exception:  # noqa: BLE001
            return True
        bus = info.get("bus") or {}
        slots = bus.get("slots") or []
        if self.orchestrator is not None:
            opened = self.orchestrator.sync_slots(slots)
            for sname, _pid in opened:
                self._end_stream_line()
                self._write(_style("  ◫ Opened split pane for slot %s\n" % sname, _CYAN, self.color))
            if self.orchestrator.last_error:
                err = self.orchestrator.last_error
                self.orchestrator.last_error = None
                self._end_stream_line()
                self._write(_style("  ! Split warning: %s\n" % err, _YELLOW, self.color))

        mine = next((s for s in slots if s.get("slot") == self.slot_name), None)
        if mine:
            new_sid = mine.get("session_id")
            if new_sid and new_sid != self.session_id and mine.get("status") == "active":
                self._end_stream_line()
                self.session_id = new_sid
                self.title = mine.get("title") or self.title
                self.seq = 0
                self._set_pane_title(self.title)
                self._write(_style("\n↻ Slot %s rotated -> session %s\n" % (self.slot_name, new_sid[:8]), _YELLOW, self.color))
            if mine.get("status") == "retired":
                self._end_stream_line()
                self._write(_style("\n■ Slot %s retired (%s).\n" % (self.slot_name, mine.get("retire_reason") or "done"), _DIM, self.color))
                return False
        return True

    def _enter_cbreak(self, flush=False):
        if termios is None or tty is None or not sys.stdin.isatty():
            return
        try:
            fd = sys.stdin.fileno()
            if self._saved_termios is None:
                self._saved_termios = termios.tcgetattr(fd)
            attrs = termios.tcgetattr(fd)
            # Non-canonical, no-echo single-keystroke mode while preserving ISIG (Ctrl-C -> SIGINT)
            attrs[3] &= ~(termios.ICANON | termios.ECHO)
            attrs[6][termios.VMIN] = 1
            attrs[6][termios.VTIME] = 0
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
            if flush:
                termios.tcflush(fd, termios.TCIFLUSH)
        except Exception:  # noqa: BLE001
            self._saved_termios = None

    def _restore_termios(self):
        if termios is None or self._saved_termios is None:
            return
        try:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self._saved_termios)
        except Exception:  # noqa: BLE001
            pass

    def _prompt_line(self, label):
        self._end_stream_line()
        self._restore_termios()
        try:
            return input(_style(label, _CYAN + _BOLD, self.color)).strip()
        except EOFError:
            return ""
        finally:
            self._enter_cbreak(flush=False)

    def _handle_key(self, ch):
        appr = self.active_approval
        if appr is not None:
            aid = appr["id"]
            asks = appr.get("asks") or {}
            what = asks.get("what") or "permission"
            if what == "permission":
                decision_map = {"y": ("allow", "Allowed once"), "s": ("allow_session", "Allowed for session"), "n": ("deny", "Denied")}
                if ch.lower() in decision_map:
                    dec, label = decision_map[ch.lower()]
                    target_ids = [
                        a["id"] for a in (self.active_approvals or [appr])
                        if a.get("tool_name") == appr.get("tool_name")
                    ] or [aid]
                    ok_any = False
                    last_err = ""
                    for target_aid in target_ids:
                        code, res = self.client.resolve_approval(self.project_label, target_aid, dec)
                        if code == 200:
                            ok_any = True
                        else:
                            last_err = res.get("error") or ("HTTP %d" % code)
                    self._end_stream_line()
                    if ok_any:
                        self._write(_style("  ✓ %s\n" % label, _GREEN, self.color))
                        self.active_approval = None
                        self.active_approvals = []
                    else:
                        self._write(_style("  ! %s\n" % last_err, _RED, self.color))
                    return
                if ch in ("\r", "\n"):
                    self._end_stream_line()
                    self._write(_style("  (Waiting for permission — press [y] allow once, [s] allow session, or [n] deny)\n", _YELLOW, self.color))
                return
            else:
                questions = asks.get("questions") or []
                opts = (questions[0].get("options") or []) if questions else []
                q_key = (questions[0].get("question") or "answer") if questions else "answer"
                if ch.isdigit() and 1 <= int(ch) <= len(opts):
                    chosen = opts[int(ch) - 1]["label"]
                    code, res = self.client.resolve_approval(self.project_label, aid, "allow", answers={q_key: chosen})
                    self._end_stream_line()
                    if code == 200:
                        self._write(_style("  ✓ Answered: %s\n" % chosen, _GREEN, self.color))
                        self.active_approval = None
                    else:
                        self._write(_style("  ! %s\n" % (res.get("error") or ("HTTP %d" % code)), _RED, self.color))
                    return
                if ch.lower() == "n":
                    self.client.resolve_approval(self.project_label, aid, "deny")
                    self._end_stream_line()
                    self._write(_style("  ✖ Dismissed\n", _YELLOW, self.color))
                    self.active_approval = None
                    return
                if ch in ("\r", "\n", "t", "T"):
                    reply = self._prompt_line("Answer > ")
                    if reply:
                        code, res = self.client.resolve_approval(self.project_label, aid, "allow", answers={q_key: reply}, message=reply)
                        if code == 200:
                            self._write(_style("  ✓ Answered: %s\n" % reply, _GREEN, self.color))
                            self.active_approval = None
                        else:
                            self._write(_style("  ! %s\n" % (res.get("error") or ("HTTP %d" % code)), _RED, self.color))
                    return
                return

        if ch in ("m", "M", "/") or (ch in ("\r", "\n") and self.session_state == "idle"):
            prefix = "/" if ch == "/" else ""
            prompt = self._prompt_line("Message (%s) > %s" % (self.slot_name, prefix))
            text = (prefix + prompt).strip()
            if text:
                code, res = self.client.send_message(self.project_label, self.session_id, text)
                if code != 200:
                    self._write(_style("  ! Send failed: %s\n" % (res.get("error") or ("HTTP %d" % code)), _RED, self.color))
        elif ch in ("\r", "\n"):
            self._end_stream_line()
            self._write(_style("  (Agent is working — press [m] to queue a message, or [Ctrl-C] to detach)\n", _DIM, self.color))

    def run(self):
        bus = self._resolve_initial_slot()
        backend_name = detect_split_backend(self.split_mode) if self.slot_name == "coordinator" else None
        if backend_name:
            splitter = make_splitter(backend_name)
            if splitter is not None:
                self.orchestrator = PaneOrchestrator(splitter, self.root, self.port)

        self._print_banner(backend_name)
        self._print_history()

        if self.orchestrator is not None:
            opened = self.orchestrator.sync_slots(bus.get("slots") or [])
            for sname, _pid in opened:
                self._write(_style("  ◫ Opened split pane for slot %s\n" % sname, _CYAN, self.color))

        last_ev = 0.0
        last_appr = 0.0
        last_bus = 0.0
        stdin_fd = sys.stdin.fileno() if sys.stdin.isatty() else None
        self._enter_cbreak(flush=True)
        try:
            while True:
                now = time.monotonic()
                if now - last_ev >= 0.2:
                    last_ev = now
                    ev_data = self.client.events(self.project_label, self.session_id, after=self.seq)
                    self.session_state = str(ev_data.get("state") or self.session_state)
                    for ev in ev_data.get("events") or []:
                        self._render_event(ev)
                    self.seq = max(self.seq, int(ev_data.get("next_seq") or self.seq))
                if now - last_appr >= 0.35:
                    last_appr = now
                    self._poll_approvals()
                if now - last_bus >= 0.8:
                    last_bus = now
                    if not self._poll_bus_and_splits():
                        break

                if stdin_fd is not None:
                    try:
                        ready, _, _ = select.select([stdin_fd], [], [], 0.1)
                    except (OSError, ValueError):
                        ready = []
                    if ready:
                        try:
                            raw = os.read(stdin_fd, 32)
                        except OSError:
                            raw = b""
                        if not raw:
                            break
                        if b"\x03" in raw:
                            raise KeyboardInterrupt
                        # Ignore terminal escape sequences (arrows, mouse, iTerm2/Ghostty focus events `\x1b[I` / `\x1b[O`)
                        if raw.startswith(b"\x1b"):
                            continue
                        for ch in raw.decode("utf-8", "ignore"):
                            self._handle_key(ch)
                else:
                    time.sleep(0.15)
        except KeyboardInterrupt:
            self._end_stream_line()
            self._write(_style("Detached (background sessions continue running).\n", _DIM, self.color))
        finally:
            self._restore_termios()
        return 0


def resolve_project_folder(folder=None):
    """Resolve explicit folder, current working directory project, or sole registered project."""
    if folder:
        return build.teamlib.main_folder(build.teamlib.project_root(folder) or folder).resolve()
    here = build.teamlib.project_root(os.getcwd())
    if here is not None:
        return build.teamlib.main_folder(here).resolve()
    listed = Projects().folders()
    if len(listed) == 1:
        return Path(listed[0]).resolve()
    raise build.teamlib.TeamError("pass a project folder, or run `team-status attach` inside a team project")


def attach_project(folder=None, slot="coordinator", session_id=None, port=None, split_mode=None):
    """Attach the interactive terminal panel to a running CLI-host project."""
    root = resolve_project_folder(folder)
    found = background.running()
    target_port = int(port or (found or {}).get("port") or 8765)
    session = SlotAttachSession(root, target_port, slot_name=slot, session_id=session_id, split_mode=split_mode)
    return session.run()
