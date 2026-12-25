"""The server of the status page in the background: started, found again and stopped (docs/status.md, Section 6)."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import build
from .team_plugin import keep_to_itself
from .web import Projects, home

import slots  # noqa: E402 - `build` puts the tools on the path

TEAM = Path(__file__).resolve().parents[2]
WAIT = 45  # seconds a server has to answer, or to end


def state_file():
    return home() / "server.json"


def log_file():
    return home() / "server.log"


def version():
    return (TEAM / "VERSION").read_text(encoding="utf-8").strip()


def in_the_way(folders=None):
    """The roles that are held in the listed projects by sessions that belong to the running server's release: those that it
    started itself, and every one of a project that loads the team as a plugin. While there is one, no server of another
    release takes its place. A session of the app in a project that holds the team's files has its own copy of the hooks, and
    does not count."""
    found = []
    for folder in Projects().folders() if folders is None else folders:
        if not Path(folder).is_dir():
            continue
        try:
            held = slots.live(slots.load(folder))
        except slots.Damaged:
            found.append("%s: its record of who holds which role cannot be read" % folder)
            continue
        except build.teamlib.TeamError:
            continue  # no repository any more
        own_copy = build.teamlib.tracked_installation(folder) is not None
        found += ["%s: %s on %s" % (Path(folder).name, slot.get("role"), slot.get("task")) for slot in held
                  if not (own_copy and slot.get("host") == "desktop")]
    return found


def give_way(found):
    """End a server of another release, so that this one starts. Refused while roles are held: there is one release of the
    server on a computer, and its sessions would lose the hooks that they began with."""
    if found is None or found.get("version") == version():
        return False
    held = in_the_way()
    if held:
        raise build.teamlib.TeamError(
            "the status server that runs is of the release %s, and this is %s. It is not replaced while roles are held: %s. Close those "
            "sessions and free the roles (`/team-mode release all`, or `team-status cli-stop <project>` for a project on the command "
            "line), and start it again" % (found.get("version") or "unknown", version(), "; ".join(held[:6])))
    stop()
    return True


def answers(port):
    """Whether a status server answers on this port, None where nothing does, False where something else does."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=3) as answer:
            name = answer.headers.get("Server", "")
    except urllib.error.HTTPError as error:  # without the secret the status server refuses, which is an answer
        name = error.headers.get("Server", "")
    except (OSError, urllib.error.URLError):
        return None
    return name.startswith("TeamStatus")


def is_ours(pid):
    """Whether this process is a status server: a number that the system gave to another program is not."""
    done = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True)
    return done.returncode == 0 and "status.server" in done.stdout and " serve" in done.stdout


def running():
    """What runs in the background: its process, port and reach; None where nothing does."""
    try:
        found = json.loads(state_file().read_text(encoding="utf-8"))
        pid, port, reach = int(found["pid"]), int(found["port"]), str(found["reach"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not (is_ours(pid) and answers(port)):
        return None
    info = {"pid": pid, "port": port, "reach": reach, "version": found.get("version")}
    if found.get("public_origin"):
        info["public_origin"] = found["public_origin"]
    if found.get("allow_lan_writes"):
        info["allow_lan_writes"] = True
    return info


def start(port, reach, ask_github=True, public_origin=None, allow_lan_writes=False):
    """Start the server as a process of its own, which goes on when the session or the terminal ends."""
    if answers(port) is not None:
        raise build.teamlib.TeamError("port %d is in use by another %s. Stop it, or choose another port with --port"
                                      % (port, "status server" if answers(port) else "program"))
    home().mkdir(parents=True, exist_ok=True)
    log = os.open(log_file(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # it holds the address with the secret
    os.fchmod(log, 0o600)
    command = [sys.executable, "-u", "-m", "status.server", "serve", "--port", str(port), "--reach", reach]
    if public_origin:
        command += ["--public-origin", public_origin]
    if allow_lan_writes:
        command.append("--allow-lan-writes")
    environment = dict(os.environ)
    keep_to_itself(environment)
    try:
        process = subprocess.Popen(command + ([] if ask_github else ["--no-github"]), cwd=str(TEAM), env=environment, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=log, start_new_session=True)
    finally:
        os.close(log)
    end = time.monotonic() + WAIT
    while not answers(port):
        if process.poll() is not None or time.monotonic() > end:
            if process.poll() is None:
                process.terminate()
            said = log_file().read_text(encoding="utf-8").strip().split("\n")[-1]
            raise build.teamlib.TeamError("the server did not start: %s" % (said or "it said nothing"))
        time.sleep(0.1)
    saved = {"pid": process.pid, "port": port, "reach": reach, "version": version()}
    if public_origin:
        saved["public_origin"] = public_origin
    if allow_lan_writes:
        saved["allow_lan_writes"] = True
    state_file().write_text(json.dumps(saved) + "\n", encoding="utf-8")


def stop():
    """End the server that runs in the background. Whether there was one."""
    found = running()
    if found is None:
        state_file().unlink(missing_ok=True)
        return False
    os.kill(found["pid"], signal.SIGTERM)
    end = time.monotonic() + WAIT
    while answers(found["port"]) and time.monotonic() < end:
        time.sleep(0.1)
    if answers(found["port"]):
        raise build.teamlib.TeamError("the server did not end (process %d)" % found["pid"])
    state_file().unlink(missing_ok=True)
    return True
