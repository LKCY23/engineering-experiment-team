"""The server of the status page: read-only, and answering only as far as the author let it reach (docs/status.md, Section 7)."""
from __future__ import annotations

import ipaddress
import json
import mimetypes
import os
import secrets
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import build

HOME = "TEAM_STATUS_HOME"           # where the list of projects is kept; for tests
PAGE = Path(__file__).resolve().parents[1] / "ui" / "dist"
RECORD_KEPT = 2                     # seconds a built record is served again
GITHUB_KEPT = 60                    # seconds GitHub's answer is served again

# How far the server reaches. Each level answers what the one before it answers, and one kind of address more.
REACH = {"local": ("local",), "lan": ("local", "lan"), "public": ("local", "lan", "public")}
DEFAULT_REACH = "lan"
LAN = tuple(ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16"))
PRIVATE_NETWORK = ipaddress.ip_network("100.64.0.0/10")  # the addresses Tailscale gives the devices of one account
TAILSCALE = ("tailscale", "/Applications/Tailscale.app/Contents/MacOS/Tailscale")


def kind_of(address):
    """Which kind of address this is: of this computer, of a local network, of the private network, or none of them."""
    try:
        found = ipaddress.ip_address(address)
    except ValueError:
        return None
    if found.is_loopback:
        return "local"
    if found.version == 4 and any(found in net for net in LAN):
        return "lan"
    if found.version == 4 and found in PRIVATE_NETWORK:
        return "public"
    return None


def answers(reach, client, dialed):
    """Whether a request is answered: it came from, and was sent to, addresses of one kind that the level allows.
    An address of the open internet is of no kind, so no level answers it."""
    kind = kind_of(client)
    return kind is not None and kind == kind_of(dialed) and kind in REACH[reach]


def host_of(reach):
    """Where the server listens: on this computer only, or on every network of it, where `answers` then decides."""
    return "127.0.0.1" if reach == "local" else "0.0.0.0"


def lan_address():
    """This computer's address on the local network, or None. Nothing is sent: the socket only picks the route."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))
        found = probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()
    return found if kind_of(found) == "lan" else None


def ask_tailscale():
    """What Tailscale's own command says of this computer, as text; None where it is not installed or does not answer."""
    for program in TAILSCALE:
        try:
            done = subprocess.run([program, "status", "--json"], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            continue
        if done.returncode == 0:
            return done.stdout
    return None


def private_network_address(ask=ask_tailscale):
    """This computer's address and name in the private network, or (None, None)."""
    try:
        me = json.loads(ask() or "{}").get("Self") or {}
    except (ValueError, AttributeError):
        return None, None
    address = next((item for item in me.get("TailscaleIPs") or [] if kind_of(item) == "public"), None)
    name = str(me.get("DNSName") or "").rstrip(".")
    return address, (name or None) if address else None


def addresses(reach, port, token, lan=lan_address, private=private_network_address):
    """The addresses the page has at this level, each with the secret: (where, address or None, a note)."""
    end = ":%d/%s" % (port, "?k=" + token if token else "")
    found = [("On this computer", "http://127.0.0.1" + end, "")]
    if "lan" in REACH[reach]:
        address = lan()
        found.append(("On the local network", "http://" + address + end if address else None,
                      "" if address else "this computer has no address on a local network now"))
    if "public" in REACH[reach]:
        address, name = private()
        found.append(("Over the private network", "http://" + address + end if address else None,
                      ("or with the name %s in place of the number" % name if name else "") if address
                      else "Tailscale is not installed or not connected on this computer"))
    return found


def home():
    return Path(os.environ.get(HOME) or "~/.claude/team-status").expanduser()


class Projects:
    """The list of the projects the author turned the tool on for: their main folders, in a file outside every project."""

    def __init__(self, folder=None):
        self.path = Path(folder or home()) / "projects.json"

    def folders(self):
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [str(item) for item in found] if isinstance(found, list) else []

    def save(self, folders):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(sorted(set(folders)), indent=2) + "\n", encoding="utf-8")

    def add(self, folder):
        """Turn the tool on for a project: put its main folder on the list and make its status folder."""
        root = build.teamlib.project_root(folder)
        if root is None:
            raise build.teamlib.TeamError("%s is not inside a project of the team: no %s above it" % (folder, build.teamlib.MAP_FILE))
        main = build.teamlib.main_folder(root)
        build.teamlib.ProjectMap.load(main)
        build.status_folder(main).mkdir(exist_ok=True)
        self.save(self.folders() + [str(main)])
        return main

    def forget(self, folder):
        root = build.teamlib.project_root(folder)
        main = str(build.teamlib.main_folder(root)) if root else str(Path(folder).resolve())
        self.save([item for item in self.folders() if item != main])
        return main


class Status:
    """The records of all listed projects, built on request and kept for a moment."""

    def __init__(self, projects, ask_github=True):
        self.projects, self.ask_github = projects, ask_github
        self._lock = threading.Lock()
        self._pulls, self._record, self._made = {}, None, 0.0

    def pulls(self, root, now):
        if not self.ask_github:
            return None
        kept = self._pulls.get(root)
        if kept is None or now - kept[0] > GITHUB_KEPT:
            kept = (now, build.pull_requests(root))
            self._pulls[root] = kept
        return kept[1]

    def record(self):
        with self._lock:
            now = time.time()
            if self._record is None or now - self._made > RECORD_KEPT:
                found = []
                for root in self.projects.folders():
                    try:
                        pulls = self.pulls(root, now)
                        one = build.project_record(root, now=now, pulls=pulls if pulls is not None else {}, ask_github=False)
                        one["github"] = {"ok": pulls is not None, "asked": self.ask_github}
                        if pulls is None and self.ask_github:
                            one["problems"].append("GitHub did not answer; pull requests and checks are missing")
                    except Exception as error:  # noqa: BLE001 - one project that cannot be read does not hide the others
                        one = {"v": build.VERSION, "label": Path(root).name, "root": root, "error": "%s: %s" % (type(error).__name__, error)}
                    found.append(one)
                self._record, self._made = {"v": build.VERSION, "made_at": build.iso(now), "projects": found}, now
            return self._record


def handler(status, token, page=PAGE, reach="local"):
    class Handler(BaseHTTPRequestHandler):
        server_version = "TeamStatus"

        def log_message(self, *args):  # the terminal the author started the server in stays quiet
            pass

        def send(self, code, body, kind, headers=()):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def allowed(self, query):
            if not token:
                return True, ()
            if secrets.compare_digest(query.get("k", [""])[0], token):
                return True, (("Set-Cookie", "team_status=%s; HttpOnly; SameSite=Strict; Path=/" % token),)
            cookies = dict(part.strip().split("=", 1) for part in self.headers.get("Cookie", "").split(";") if "=" in part)
            return secrets.compare_digest(cookies.get("team_status", ""), token), ()

        def do_GET(self):  # noqa: N802 - the name the standard library calls
            url = urlsplit(self.path)
            if not answers(reach, self.client_address[0], self.connection.getsockname()[0]):
                self.send(403, b"The status server does not answer requests from this address.\n", "text/plain; charset=utf-8")
                return
            ok, headers = self.allowed(parse_qs(url.query))
            if not ok:
                self.send(403, b"This page needs the secret in its address.\n", "text/plain; charset=utf-8")
                return
            if url.path == "/status.json":
                self.send(200, json.dumps(status.record(), ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", headers)
                return
            target = (page / url.path.lstrip("/")).resolve()
            if not target.is_file() or page.resolve() not in target.parents:
                target = page / "index.html"  # the page finds its own screen from the address
            if not target.is_file():
                self.send(503, b"The page is not built yet. In the team's repository: pnpm --dir status/ui install && pnpm --dir status/ui build\n",
                          "text/plain; charset=utf-8")
                return
            kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self.send(200, target.read_bytes(), kind + ("; charset=utf-8" if kind.startswith("text/") else ""), headers)

    return Handler


def the_token(folder=None):
    """The secret of the page's address: made once, kept beside the list of projects."""
    path = Path(folder or home()) / "token"
    try:
        token = path.read_text(encoding="utf-8").strip()
    except OSError:
        token = ""
    if not token:
        token = secrets.token_urlsafe(24)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(token + "\n", encoding="utf-8")
        path.chmod(0o600)
    return token


def serve(port=8765, token=None, ask_github=True, page=PAGE, reach=DEFAULT_REACH):
    """Start the server as far as `reach` says. Returns it; the caller runs `serve_forever`."""
    if reach != "local" and not token:
        raise build.teamlib.TeamError("Beyond this computer the page is served only with the secret in its address: "
                                      "leave out --no-token, or add --reach local.")
    status = Status(Projects(), ask_github=ask_github)
    return ThreadingHTTPServer((host_of(reach), port), handler(status, token, page, reach))
