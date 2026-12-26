"""Native multi-pane `claude` Code CLI TUI launcher, AppleScript relay, and tri-backend pane splitters.

Supports iTerm2, Ghostty 1.3+, and `tmux` split panes for interactive `cli` host runs (`tui` mode).
"""
from __future__ import annotations

import json
import os
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import build, native_sessions, team_plugin
from .bus_store import BusStore
from .web import bridge_secret, home as status_home

SPLIT_CHOICES = ("auto", "ghostty", "iterm", "tmux", "none")

_GHOSTTY_CURRENT_SCRIPT = (
    'tell application "Ghostty" to return id of focused terminal of selected tab of front window'
)

_GHOSTTY_TTY_SCRIPT = """on run argv
    set ttyPath to item 1 of argv
    tell application "Ghostty"
        return id of (first terminal whose tty is ttyPath)
    end tell
end run
"""

_GHOSTTY_SPLIT_SCRIPT = """on run argv
    set targetId to item 1 of argv
    set dirName to item 2 of argv
    set initCmd to item 3 of argv
    tell application "Ghostty"
        set targetTerm to first terminal whose id is targetId
        if dirName is "right" then
            set newTerm to split targetTerm direction right
        else
            set newTerm to split targetTerm direction down
        end if
        if initCmd is not "" then
            delay 0.35
            input text initCmd to newTerm
            delay 0.1
            send key "enter" to newTerm
        end if
        focus targetTerm
        return id of newTerm
    end tell
end run
"""

_GHOSTTY_SEND_SCRIPT = """on run argv
    set targetId to item 1 of argv
    set msgText to item 2 of argv
    tell application "Ghostty"
        set targetTerm to first terminal whose id is targetId
        input text msgText to targetTerm
        delay 0.18
        send key "enter" to targetTerm
        return "ok"
    end tell
end run
"""

_ITERM_CURRENT_SCRIPT = (
    'tell application "iTerm2" to return unique ID of current session of current window'
)

_ITERM_SPLIT_SCRIPT = """on run argv
    set targetId to item 1 of argv
    set dirName to item 2 of argv
    set initCmd to item 3 of argv
    tell application "iTerm2"
        repeat with w in windows
            repeat with t in tabs of w
                repeat with s in sessions of t
                    if unique ID of s is targetId then
                        if dirName is "right" then
                            tell s to set newSess to (split vertically with same profile)
                        else
                            tell s to set newSess to (split horizontally with same profile)
                        end if
                        if newSess is missing value then
                            return ""
                        end if
                        if initCmd is not "" then
                            tell newSess to write text initCmd
                        end if
                        tell s to select
                        return unique ID of newSess
                    end if
                end repeat
            end repeat
        end repeat
    end tell
    error "iTerm2 session not found: " & targetId
end run
"""

_ITERM_SEND_SCRIPT = """on run argv
    set targetId to item 1 of argv
    set msgText to item 2 of argv
    tell application "iTerm2"
        repeat with w in windows
            repeat with t in tabs of w
                repeat with s in sessions of t
                    if unique ID of s is targetId then
                        tell s to write text msgText newline no
                        delay 0.18
                        tell s to write text ""
                        return "ok"
                    end if
                end repeat
            end repeat
        end repeat
    end tell
    error "iTerm2 session not found: " & targetId
end run
"""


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

    def send_text(self, target_id, text):
        raise NotImplementedError

    def close_pane(self, target_id):
        try:
            self.send_text(target_id, "/exit")
        except Exception:  # noqa: BLE001
            pass


class TmuxSplitter(SplitBackend):
    name = "tmux"

    def __init__(self, runner=subprocess.run, env=None, tmux_socket=None):
        super().__init__(runner=runner, env=env)
        if tmux_socket:
            self._tmux_socket = str(tmux_socket).strip()
        else:
            raw = str(self._env.get("TMUX") or "").strip()
            self._tmux_socket = raw.split(",", 1)[0].strip() if raw and "," in raw else ""

    def _base_cmd(self):
        return ["tmux", "-S", self._tmux_socket] if self._tmux_socket else ["tmux"]

    def current_pane_id(self):
        pane = str(self._env.get("TMUX_PANE") or "").strip()
        if pane:
            return pane
        done = self._runner(self._base_cmd() + ["display-message", "-p", "#{pane_id}"], capture_output=True, text=True, timeout=5)
        if done.returncode != 0:
            return None
        return done.stdout.strip() or None

    def split_pane(self, target_id, direction, cwd, cmd_str):
        flag = "-h" if direction == "right" else "-v"
        cmd = self._base_cmd() + ["split-window", "-d", "-P", "-F", "#{pane_id}", flag, "-t", str(target_id)]
        if cwd:
            cmd += ["-c", str(cwd)]
        cmd.append(str(cmd_str))
        done = self._runner(cmd, capture_output=True, text=True, timeout=10)
        if done.returncode != 0:
            raise RuntimeError((done.stderr or done.stdout or "tmux split-window failed").strip())
        return done.stdout.strip() or None

    def send_text(self, target_id, text):
        done1 = self._runner(
            self._base_cmd() + ["send-keys", "-t", str(target_id), "-l", str(text)],
            capture_output=True, text=True, timeout=10,
        )
        if done1.returncode != 0:
            raise RuntimeError((done1.stderr or done1.stdout or "tmux send-keys text failed").strip())
        time.sleep(0.18)
        done2 = self._runner(
            self._base_cmd() + ["send-keys", "-t", str(target_id), "Enter"],
            capture_output=True, text=True, timeout=10,
        )
        if done2.returncode != 0:
            raise RuntimeError((done2.stderr or done2.stdout or "tmux send-keys Enter failed").strip())
        return True

    def close_pane(self, target_id):
        try:
            self.send_text(target_id, "/exit")
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.4)
        try:
            self._runner(
                self._base_cmd() + ["kill-pane", "-t", str(target_id)],
                capture_output=True, text=True, timeout=5,
            )
        except Exception:  # noqa: BLE001
            pass


class GhosttySplitter(SplitBackend):
    name = "ghostty"

    def current_pane_id(self):
        if self._runner is subprocess.run:
            try:
                if sys.stdin.isatty():
                    tty_path = os.ttyname(sys.stdin.fileno())
                    if tty_path:
                        by_tty = self._runner(
                            ["osascript", "-e", _GHOSTTY_TTY_SCRIPT, "--", tty_path],
                            capture_output=True, text=True, timeout=8,
                        )
                        if by_tty.returncode == 0 and by_tty.stdout.strip():
                            return by_tty.stdout.strip()
            except OSError:
                pass
        done = self._runner(["osascript", "-e", _GHOSTTY_CURRENT_SCRIPT], capture_output=True, text=True, timeout=8)
        if done.returncode != 0:
            return None
        return done.stdout.strip() or None

    def split_pane(self, target_id, direction, cwd, cmd_str):
        dir_arg = "right" if direction == "right" else "down"
        init_cmd = ("cd %s && clear && %s" % (shlex.quote(str(cwd)), cmd_str)) if cwd else ("clear && " + str(cmd_str))
        done = self._runner(
            ["osascript", "-e", _GHOSTTY_SPLIT_SCRIPT, "--", str(target_id), dir_arg, init_cmd],
            capture_output=True, text=True, timeout=12,
        )
        if done.returncode != 0:
            raise RuntimeError((done.stderr or done.stdout or "Ghostty AppleScript split failed").strip())
        return done.stdout.strip() or None

    def send_text(self, target_id, text):
        done = self._runner(
            ["osascript", "-e", _GHOSTTY_SEND_SCRIPT, "--", str(target_id), str(text)],
            capture_output=True, text=True, timeout=12,
        )
        if done.returncode != 0:
            raise RuntimeError((done.stderr or done.stdout or "Ghostty AppleScript input failed").strip())
        return True

    def close_pane(self, target_id):
        try:
            self.send_text(target_id, "/exit")
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)
        try:
            self.send_text(target_id, "exit")
        except Exception:  # noqa: BLE001
            pass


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
        init_cmd = ("cd %s && clear && %s" % (shlex.quote(str(cwd)), cmd_str)) if cwd else ("clear && " + str(cmd_str))
        done = self._runner(
            ["osascript", "-e", _ITERM_SPLIT_SCRIPT, "--", str(target_id), dir_arg, init_cmd],
            capture_output=True, text=True, timeout=12,
        )
        if done.returncode != 0:
            raise RuntimeError((done.stderr or done.stdout or "iTerm2 AppleScript split failed").strip())
        return done.stdout.strip() or None

    def send_text(self, target_id, text):
        done = self._runner(
            ["osascript", "-e", _ITERM_SEND_SCRIPT, "--", str(target_id), str(text)],
            capture_output=True, text=True, timeout=12,
        )
        if done.returncode != 0:
            raise RuntimeError((done.stderr or done.stdout or "iTerm2 AppleScript write failed").strip())
        return True

    def close_pane(self, target_id):
        try:
            self.send_text(target_id, "/exit")
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)
        try:
            self.send_text(target_id, "exit")
        except Exception:  # noqa: BLE001
            pass


def make_splitter(backend_name, runner=subprocess.run, env=None, tmux_socket=None):
    if backend_name == "tmux":
        return TmuxSplitter(runner=runner, env=env, tmux_socket=tmux_socket)
    if backend_name == "ghostty":
        return GhosttySplitter(runner=runner, env=env)
    if backend_name == "iterm":
        return ITermSplitter(runner=runner, env=env)
    return None


class RelaySplitter(SplitBackend):
    """Forwards GUI AppleScript pane operations to the terminal-owned `tui-relay` helper."""

    def __init__(self, backend_name, relay_port, bridge_key=None):
        super().__init__()
        self.name = str(backend_name)
        self.relay_port = int(relay_port)
        self.bridge_key = bridge_key if bridge_key is not None else bridge_secret()

    def _call(self, op, **kwargs):
        payload = {"backend": self.name, "op": op}
        payload.update(kwargs)
        req = urllib.request.Request(
            "http://127.0.0.1:%d/tui-op" % self.relay_port,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Team-Bridge": self.bridge_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8", "replace").strip()
            try:
                msg = json.loads(raw).get("error") or raw
            except ValueError:
                msg = raw or str(err)
            raise RuntimeError("tui-relay %s failed (HTTP %d): %s" % (op, err.code, msg)) from err
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise RuntimeError("tui-relay %s failed: %s" % (op, exc)) from exc
        if not data.get("ok"):
            raise RuntimeError(str(data.get("error") or ("tui-relay %s failed" % op)))
        return data.get("result")

    def split_pane(self, target_id, direction, cwd, cmd_str):
        return self._call(
            "split_pane",
            target_id=str(target_id),
            direction=str(direction),
            cwd=str(cwd or ""),
            cmd_str=str(cmd_str),
        )

    def send_text(self, target_id, text):
        return bool(self._call("send_text", target_id=str(target_id), text=str(text)))

    def close_pane(self, target_id):
        try:
            self._call("close_pane", target_id=str(target_id))
        except Exception:  # noqa: BLE001
            pass


def _make_tui_relay_server(port=0, bridge_key=None, splitter_factory=None):
    expected_secret = bridge_key if bridge_key is not None else bridge_secret()
    factory = splitter_factory if splitter_factory is not None else make_splitter

    class _RelayHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, payload):
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):  # noqa: N802
            if self.path != "/tui-op":
                self._send(404, {"ok": False, "error": "not_found"})
                return
            given = self.headers.get("X-Team-Bridge", "")
            if self.client_address[0] != "127.0.0.1" or not expected_secret or not secrets.compare_digest(given, expected_secret):
                self._send(403, {"ok": False, "error": "forbidden_bridge"})
                return
            try:
                length = int(self.headers.get("Content-Length") or "0")
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            except (ValueError, OSError) as exc:
                self._send(400, {"ok": False, "error": str(exc)})
                return
            backend = str(body.get("backend") or "").strip().lower()
            op = str(body.get("op") or "").strip()
            splitter = factory(backend)
            if splitter is None:
                self._send(400, {"ok": False, "error": "unsupported backend %r" % backend})
                return
            try:
                if op == "split_pane":
                    result = splitter.split_pane(
                        body.get("target_id") or "",
                        body.get("direction") or "right",
                        body.get("cwd") or "",
                        body.get("cmd_str") or "",
                    )
                elif op == "send_text":
                    result = splitter.send_text(body.get("target_id") or "", body.get("text") or "")
                elif op == "close_pane":
                    splitter.close_pane(body.get("target_id") or "")
                    result = True
                else:
                    self._send(400, {"ok": False, "error": "unsupported op %r" % op})
                    return
                self._send(200, {"ok": True, "result": result})
            except Exception as exc:  # noqa: BLE001
                self._send(500, {"ok": False, "error": str(exc)})

    return ThreadingHTTPServer(("127.0.0.1", int(port)), _RelayHandler)


def serve_tui_relay(parent_pid, ready_file=None, port=0):
    """Run loopback HTTP relay inside the terminal app's process tree until `parent_pid` exits."""
    try:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    except Exception:  # noqa: BLE001
        pass
    server = _make_tui_relay_server(port=port)
    actual_port = int(server.server_address[1])
    if ready_file:
        rpath = Path(ready_file)
        rpath.parent.mkdir(parents=True, exist_ok=True)
        tmp = rpath.with_suffix(".partial")
        tmp.write_text(json.dumps({"port": actual_port, "pid": os.getpid()}) + "\n", encoding="utf-8")
        try:
            tmp.chmod(0o600)
        except OSError:
            pass
        os.replace(tmp, rpath)

    pid_to_watch = int(parent_pid)

    def _watch_parent():
        while True:
            time.sleep(2.0)
            try:
                os.kill(pid_to_watch, 0)
            except ProcessLookupError:
                server.shutdown()
                return
            except PermissionError:
                continue
            except OSError:
                server.shutdown()
                return

    threading.Thread(target=_watch_parent, name="tui-relay-watch", daemon=True).start()
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
    return 0


def start_tui_relay(parent_pid=None, home_dir=None, python_executable=None, timeout=5.0):
    """Spawn a terminal-attributed `tui-relay` child process and return its loopback port."""
    base = Path(home_dir) if home_dir is not None else status_home()
    launches = base / "launches"
    launches.mkdir(parents=True, exist_ok=True)
    ready_file = launches / ("relay-%s.json" % secrets.token_hex(6))
    ready_file.unlink(missing_ok=True)
    py = str(python_executable or sys.executable)
    cmd = [
        py, "-m", "status.server", "tui-relay",
        "--parent-pid", str(int(parent_pid or os.getpid())),
        "--ready-file", str(ready_file),
    ]
    subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
    )
    deadline = time.monotonic() + float(timeout)
    while time.monotonic() < deadline:
        if ready_file.is_file():
            try:
                data = json.loads(ready_file.read_text(encoding="utf-8"))
                port = int(data.get("port") or 0)
                if port > 0:
                    ready_file.unlink(missing_ok=True)
                    return port
            except (OSError, ValueError):
                pass
        time.sleep(0.05)
    ready_file.unlink(missing_ok=True)
    raise build.teamlib.TeamError("timed out starting local tui-relay helper")


def find_claude_cli(env=None):
    """Locate the local `claude` CLI executable."""
    source = os.environ if env is None else env
    override = str(source.get("CLAUDE_CLI_PATH") or "").strip()
    if override and os.path.isfile(override) and os.access(override, os.X_OK):
        return override
    found = shutil.which("claude", path=source.get("PATH"))
    if found:
        return found
    for cand in (
        Path.home() / ".local" / "bin" / "claude",
        Path("/opt/homebrew/bin/claude"),
        Path("/usr/local/bin/claude"),
    ):
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return None


def write_tui_launch_file(payload, home_dir=None):
    """Write a temporary 0600 JSON launch descriptor for a spawned native `claude` CLI TUI pane."""
    base = Path(home_dir) if home_dir is not None else status_home()
    launches = base / "launches"
    launches.mkdir(parents=True, exist_ok=True)
    sid = native_sessions.safe_session_name(str(payload.get("session_id") or "pane"))
    target = launches / ("launch-%s.json" % sid)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        target.chmod(0o600)
    except OSError:
        pass
    return target


def build_tui_pane_command(launch_file, python_executable=None, env=None):
    """Build a clean, metacharacter-free command invoking `tui-pane` for a split pane."""
    py = str(python_executable or sys.executable)
    source = os.environ if env is None else env
    parts = []
    if source.get("TEAM_STATUS_HOME"):
        parts.append("TEAM_STATUS_HOME=" + shlex.quote(str(source["TEAM_STATUS_HOME"])))
    parts += [
        shlex.quote(py),
        "-m", "status.server",
        "tui-pane",
        shlex.quote(str(launch_file)),
    ]
    return " ".join(parts)


def build_claude_tui_argv(claude_bin, root, session_id, role, title, prompt="", permission_mode=None,
                          plugin=None):
    """Build argv to launch or resume a genuine interactive `claude` Code CLI TUI session.

    `plugin` is what `team_plugin.options_for` says for this project: the plugin, the agent and the settings, which a resumed
    session is given again.
    """
    tpath = native_sessions.resolve_transcript_path(root, session_id) if root and session_id else None
    plugin = plugin or {}
    has_existing = bool(tpath is not None and tpath.is_file() and tpath.stat().st_size > 0)
    if has_existing:
        argv = [str(claude_bin), "--resume", str(session_id)] + (["--agent", plugin["agent"]] if plugin.get("agent") else [])
    else:
        argv = [
            str(claude_bin),
            "--session-id", str(session_id),
            "--agent", str(plugin.get("agent") or role or "coordinator"),
            "-n", str(title or role or "claude"),
        ]
    if plugin:
        argv += ["--plugin-dir", plugin["plugin_dir"], "--settings", plugin["settings"]]
    perm = str(permission_mode or "").strip()
    if perm and perm not in ("default", "manual"):
        argv += ["--permission-mode", perm]
    prompt_text = str(prompt or "").strip()
    if prompt_text:
        argv.append(prompt_text)
    return argv


def _merged_user_path(client_path="", current_path=""):
    seen = set()
    out = []
    extra = [
        str(client_path or ""),
        str(current_path or ""),
        "/opt/homebrew/bin",
        "/usr/local/bin",
        str(Path.home() / ".local" / "bin"),
    ]
    for raw in extra:
        for entry in raw.split(os.pathsep):
            entry = entry.strip()
            if entry and entry not in seen:
                seen.add(entry)
                out.append(entry)
    return os.pathsep.join(out)


def exec_claude_tui(payload, launch_file=None, exec_fn=os.execv):
    """Replace the current terminal pane process with the native interactive `claude` CLI TUI."""
    root = payload.get("root") or ""
    slot_name = payload.get("slot") or ""
    session_id = str(payload.get("session_id") or "").strip()
    role = str(payload.get("role") or "coordinator").strip()
    title = str(payload.get("title") or ("%s · %s" % (slot_name or role, payload.get("task") or "records"))).strip()
    worktree = str(payload.get("worktree") or root or os.getcwd())
    prompt = str(payload.get("prompt") or "").strip()
    perm_mode = payload.get("permission_mode")
    backend = payload.get("split_backend")

    os.environ["PATH"] = _merged_user_path(payload.get("client_path") or "", os.environ.get("PATH") or "")
    os.environ["TEAM_CLI_TUI"] = "1"
    os.environ.pop("CLAUDECODE", None)
    team_plugin.keep_to_itself()
    if payload.get("anthropic_base_url"):
        os.environ["ANTHROPIC_BASE_URL"] = str(payload["anthropic_base_url"])

    detected_pane_id = None
    detected_backend = backend
    raw_iterm = str(os.environ.get("ITERM_SESSION_ID") or "").strip()
    raw_tmux = str(os.environ.get("TMUX_PANE") or "").strip()
    if raw_tmux:
        detected_pane_id = raw_tmux
        detected_backend = detected_backend or "tmux"
    elif raw_iterm:
        detected_pane_id = raw_iterm.split(":", 1)[-1]
        detected_backend = detected_backend or "iterm"
    if root and slot_name and detected_pane_id:
        try:
            BusStore().update_slot_pane(root, slot_name, detected_pane_id, pane_backend=detected_backend)
        except Exception:  # noqa: BLE001
            pass

    os.chdir(worktree)
    if sys.stdout.isatty():
        try:
            sys.stdout.write("\033]0;%s\007" % title.replace("\n", " "))
            sys.stdout.flush()
        except OSError:
            pass

    if launch_file is not None:
        try:
            Path(launch_file).unlink(missing_ok=True)
        except OSError:
            pass

    claude_bin = find_claude_cli(os.environ)
    if not claude_bin:
        raise build.teamlib.TeamError("claude executable not found on PATH")
    argv = build_claude_tui_argv(
        claude_bin, root or worktree, session_id, role, title, prompt=prompt, permission_mode=perm_mode,
        plugin=team_plugin.options_for(root or worktree, role),
    )
    exec_fn(claude_bin, argv)
    return 0


def run_tui_pane(launch_file):
    """Entry point for `python -m status.server tui-pane <launch_file>`."""
    path = Path(launch_file)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return exec_claude_tui(payload, launch_file=path)
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write("[team tui-pane] %s\n" % exc)
        sys.stderr.flush()
        # Keep pane open >5s on startup error so terminal emulators show the error instead of an early-exit alert.
        if sys.stderr.isatty():
            time.sleep(6.0)
        return 1

