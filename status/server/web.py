"""The server of the status page: authenticated control plane answering only as far as the author let it reach (docs/status.md, Section 7)."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import mimetypes
import os
import secrets
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

from . import build
from .pairing import SLIDING_TTL, PairingStore
from .workspace import (
    PeerStore,
    WorkspaceStore,
    abbreviate_home,
    discover_team_repos,
    peer_endpoint_label,
    project_display_title,
)

HOME = "TEAM_STATUS_HOME"           # where the list of projects is kept; for tests
PAGE = Path(__file__).resolve().parents[1] / "ui" / "dist"
RECORD_KEPT = 2                     # seconds a built record is served again
GITHUB_KEPT = 60                    # seconds GitHub's answer is served again
MAX_BODY_BYTES = 256 * 1024         # maximum JSON request body accepted on /api/*

# How far the server reaches. Each level answers what the one before it answers, and one kind of address more.
REACH = {"local": ("local",), "lan": ("local", "lan"), "public": ("local", "lan", "public")}
DEFAULT_REACH = "lan"
LAN = tuple(ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16"))
PRIVATE_NETWORK = ipaddress.ip_network("100.64.0.0/10")  # the addresses Tailscale gives the devices of one account
TAILSCALE = (
    "tailscale",
    "/opt/homebrew/bin/tailscale",
    "/usr/local/bin/tailscale",
    "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
)


class StatusHTTPServer(ThreadingHTTPServer):
    """Multi-threaded HTTP server with daemon request threads so blocked hook long-polls never hang shutdown."""
    daemon_threads = True
    allow_reuse_address = True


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


def can_write_for(conn_kind, reach, allow_lan_writes=False):
    """Whether mutations are permitted for a request arriving over `conn_kind` under server `reach`."""
    if conn_kind == "local":
        return True
    if conn_kind == "public":
        return "public" in REACH[reach]
    if conn_kind == "lan":
        return bool(allow_lan_writes) and "lan" in REACH[reach]
    return False


def validate_public_origin(origin):
    """Validate and normalise `--public-origin https://<host>[:port]`. Returns None when unset."""
    if not origin:
        return None
    parts = urlsplit(str(origin).strip())
    if parts.scheme != "https" or not parts.netloc or parts.path not in ("", "/") or parts.query or parts.fragment:
        raise build.teamlib.TeamError(
            "--public-origin must be an https:// origin with no path or query, such as https://desk.example.ts.net"
        )
    return "https://" + parts.netloc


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
    fallback = None
    for program in TAILSCALE:
        try:
            done = subprocess.run([program, "status", "--json"], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            continue
        if done.returncode == 0 and done.stdout:
            return done.stdout
        if fallback is None and done.stdout and done.stdout.lstrip().startswith("{"):
            fallback = done.stdout
    return fallback


def tailscale_note(raw):
    """Human-readable diagnostic when Tailscale has no active 100.64.0.0/10 address."""
    not_installed = (
        "Tailscale is not installed or not connected on this computer "
        "(install from https://tailscale.com/download, or pass --public-origin https://<host>)"
    )
    if not raw:
        return not_installed
    try:
        data = json.loads(raw)
    except ValueError:
        return not_installed
    if not isinstance(data, dict):
        return not_installed
    state = str(data.get("BackendState") or "")
    if state == "NeedsLogin":
        auth_url = str(data.get("AuthURL") or "").strip()
        if auth_url:
            return "Tailscale needs sign-in (open %s or run: tailscale up)" % auth_url
        return "Tailscale needs sign-in (open the Tailscale app or run: tailscale up)"
    if state == "Stopped":
        return "Tailscale is installed but stopped (connect in the Tailscale app or run: tailscale up)"
    if state and state != "Running":
        return "Tailscale is installed but not connected (state: %s; check the Tailscale app or run: tailscale up)" % state
    return not_installed


def private_network_address(ask=ask_tailscale):
    """This computer's address and name in the private network, or (None, None)."""
    try:
        data = json.loads(ask() or "{}")
    except ValueError:
        return None, None
    if not isinstance(data, dict):
        return None, None
    state = data.get("BackendState")
    if state and state != "Running":
        return None, None
    me = data.get("Self") or {}
    if not isinstance(me, dict):
        return None, None
    address = next((item for item in me.get("TailscaleIPs") or [] if kind_of(item) == "public"), None)
    name = str(me.get("DNSName") or "").rstrip(".")
    return address, (name or None) if address else None


def allowed_origins(reach, port, public_origin=None, lan=lan_address, private=private_network_address):
    """Origins allowed to issue authenticated POST/PATCH mutations to this server."""
    origins = {"http://127.0.0.1:%d" % port, "http://localhost:%d" % port}
    if "lan" in REACH[reach]:
        address = lan()
        if address:
            origins.add("http://%s:%d" % (address, port))
    if "public" in REACH[reach]:
        address, name = private()
        if address:
            origins.add("http://%s:%d" % (address, port))
        if name:
            origins.add("http://%s:%d" % (name, port))
    if public_origin:
        origins.add(validate_public_origin(public_origin))
    return origins


def addresses(reach, port, token, lan=lan_address, private=private_network_address, public_origin=None, ask=ask_tailscale):
    """The addresses the page has at this level, each with the secret: (where, address or None, a note)."""
    end = ":%d/%s" % (port, "?k=" + token if token else "")
    found = [("On this computer", "http://127.0.0.1" + end, "")]
    if "lan" in REACH[reach]:
        address = lan()
        found.append(("On the local network", "http://" + address + end if address else None,
                      "" if address else "this computer has no address on a local network now"))
    if "public" in REACH[reach]:
        raw = None
        if private is private_network_address:
            raw = ask()
            address, name = private_network_address(lambda: raw)
        else:
            address, name = private()
        found.append(("Over the private network", "http://" + address + end if address else None,
                      ("or with the name %s in place of the number" % name if name else "") if address
                      else tailscale_note(raw)))
    if public_origin:
        normal = validate_public_origin(public_origin)
        found.append(("Over HTTPS", normal + ("/?k=" + token if token else "/"), ""))
    return found


def home():
    return Path(os.environ.get(HOME) or "~/.claude/team-status").expanduser()


def csrf_token(token):
    """Deterministic per-token CSRF secret sent in `/status.json` and required in `X-Team-CSRF`."""
    if not token:
        return "local-no-token"
    return hmac.new(token.encode("utf-8"), b"team-status-csrf", hashlib.sha256).hexdigest()[:32]


def bridge_secret(folder=None):
    """The loopback secret shared with `hooks/status_bridge.py`: created once with mode 0600."""
    path = Path(folder or home()) / "bridge.secret"
    try:
        secret = path.read_text(encoding="utf-8").strip()
    except OSError:
        secret = ""
    if not secret:
        secret = secrets.token_urlsafe(32)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secret + "\n", encoding="utf-8")
        path.chmod(0o600)
    return secret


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

    def canonical_label(self, root):
        """Stable project label for internal broker/runtime keys."""
        root_path = Path(root)
        try:
            pmap = build.teamlib.ProjectMap.load(root_path)
            return pmap.data.get("project_label") or root_path.name
        except Exception:  # noqa: BLE001
            return root_path.name

    def resolve(self, label):
        """Resolve a project label (or folder name, or `<hub>~<label>`) from the registered list to its main Path, or None."""
        want = str(label or "")
        tail = want.split("~", 1)[1] if "~" in want else want
        for folder in self.folders():
            root = Path(folder)
            name = self.canonical_label(root)
            if want in (name, root.name) or tail in (name, root.name):
                return root
        return None


class Status:
    """The records of all listed projects (local + connected peers), built on request and kept for a moment."""

    def __init__(self, projects, ask_github=True, broker=None, runtime=None, workspace=None, peers=None, port=8765):
        self.projects, self.ask_github = projects, ask_github
        self.broker, self.runtime = broker, runtime
        base_dir = projects.path.parent
        self.workspace = workspace if workspace is not None else WorkspaceStore(base_dir)
        self.peers = peers if peers is not None else PeerStore(base_dir)
        self.port = int(port)
        self._lock = threading.Lock()
        self._local_lock = threading.Lock()
        self._pulls, self._record, self._made = {}, None, 0.0
        self._local_record, self._local_made = None, 0.0

    def invalidate(self, root=None):
        """Drop cached status record (and cached GitHub pull requests for `root`, or all roots when None)."""
        with self._lock:
            self._record = None
            self._made = 0.0
        with self._local_lock:
            self._local_record = None
            self._local_made = 0.0
            if root is None:
                self._pulls.clear()
            else:
                self._pulls.pop(str(root), None)

    def pulls(self, root, now):
        if not self.ask_github:
            return None
        kept = self._pulls.get(root)
        if kept is None or now - kept[0] > GITHUB_KEPT:
            kept = (now, build.pull_requests(root))
            self._pulls[root] = kept
        return kept[1]

    def _enrich_local(self, one, root, idx, hub_id, hub_name):
        try:
            key = str(Path(root).resolve())
        except OSError:
            key = str(root)
        meta = self.workspace.meta_for(key, default_order=idx)
        enriched = dict(one)
        enriched["title"] = project_display_title(enriched, meta["title"])
        enriched["display_path"] = abbreviate_home(str(root))
        enriched["machine_id"] = hub_id
        enriched["machine_name"] = hub_name
        enriched["machine_online"] = True
        enriched["pinned"] = meta["pinned"]
        enriched["pin_order"] = meta["pin_order"]
        enriched["order"] = meta["order"]
        enriched["archived"] = meta["archived"]
        return enriched

    def _enrich_peer_project(self, remote_proj, peer, online, idx):
        remote_label = str(remote_proj.get("label") or Path(str(remote_proj.get("root") or "project")).name)
        comp_label = f"{peer['id']}~{remote_label}"
        meta = self.workspace.meta_for(comp_label, default_order=idx)
        enriched = dict(remote_proj)
        enriched["label"] = comp_label
        enriched["remote_label"] = remote_label
        enriched["title"] = meta["title"] or remote_proj.get("title") or project_display_title(remote_proj)
        enriched["display_path"] = remote_proj.get("display_path") or abbreviate_home(str(remote_proj.get("root") or ""))
        enriched["machine_id"] = peer["id"]
        enriched["machine_name"] = peer["name"]
        enriched["machine_online"] = bool(online)
        enriched["pinned"] = meta["pinned"]
        enriched["pin_order"] = meta["pin_order"]
        enriched["order"] = meta["order"]
        enriched["archived"] = meta["archived"]
        return enriched

    def local_record(self):
        """Build and cache ONLY this machine's local projects and machine metadata (never probes peers)."""
        with self._local_lock:
            now = time.time()
            if self._local_record is None or now - self._local_made > RECORD_KEPT:
                hub_id, hub_name = self.workspace.machine_identity()
                local_folders = self.projects.folders()
                found = []
                for idx, root in enumerate(local_folders):
                    try:
                        pulls = self.pulls(root, now)
                        one = build.project_record(
                            root, now=now, pulls=pulls if pulls is not None else {}, ask_github=False,
                            broker=self.broker, runtime=self.runtime,
                        )
                        one["github"] = {"ok": pulls is not None, "asked": self.ask_github}
                        if pulls is None and self.ask_github:
                            one["problems"].append(build.NO_GITHUB)
                    except Exception as error:  # noqa: BLE001 - one project that cannot be read does not hide the others
                        one = {"v": build.VERSION, "label": Path(root).name, "folder_name": Path(root).name,
                               "root": root, "error": "%s: %s" % (type(error).__name__, error)}
                    found.append(self._enrich_local(one, root, idx, hub_id, hub_name))

                machines = [{
                    "id": hub_id,
                    "name": hub_name,
                    "role": "hub",
                    "online": True,
                    "endpoint": "127.0.0.1:%d" % self.port,
                    "last_seen": build.iso(now),
                    "rtt_ms": 0,
                    "error": None,
                    "discovered_repos": discover_team_repos(local_folders, self.workspace.removed_roots()),
                }]
                self._local_record = {
                    "v": build.VERSION,
                    "made_at": build.iso(now),
                    "machines": machines,
                    "projects": found,
                }
                self._local_made = now
            return self._local_record

    def record(self):
        with self._lock:
            now = time.time()
            if self._record is None or now - self._made > RECORD_KEPT:
                local = self.local_record()
                found = list(local["projects"])
                machines = list(local["machines"])

                peer_list = self.peers.list_peers()
                if peer_list:
                    probes = {}
                    with ThreadPoolExecutor(max_workers=min(4, len(peer_list))) as pool:
                        futures = {peer["id"]: pool.submit(self.peers.probe, peer["id"]) for peer in peer_list}
                        for pid, fut in futures.items():
                            try:
                                probes[pid] = fut.result()
                            except Exception as err:  # noqa: BLE001
                                probes[pid] = {"ok": False, "rtt_ms": None, "record": None, "last_seen": None, "error": str(err)}
                    for peer in peer_list:
                        probe = probes.get(peer["id"]) or {"ok": False, "rtt_ms": None, "record": None, "last_seen": None, "error": "unreachable"}
                        remote_rec = probe.get("record") or {}
                        remote_machines = remote_rec.get("machines") if isinstance(remote_rec, dict) else None
                        remote_discovered = []
                        if probe["ok"] and isinstance(remote_machines, list) and remote_machines:
                            first_m = remote_machines[0]
                            if isinstance(first_m, dict) and isinstance(first_m.get("discovered_repos"), list):
                                remote_discovered = first_m["discovered_repos"]
                        machines.append({
                            "id": peer["id"],
                            "name": peer["name"],
                            "role": "peer",
                            "online": bool(probe["ok"]),
                            "endpoint": peer_endpoint_label(peer["url"]),
                            "last_seen": probe.get("last_seen"),
                            "rtt_ms": probe.get("rtt_ms"),
                            "error": probe.get("error"),
                            "discovered_repos": remote_discovered,
                        })
                        remote_projects = remote_rec.get("projects") if isinstance(remote_rec, dict) else []
                        if isinstance(remote_projects, list):
                            for r_idx, rp in enumerate(remote_projects):
                                if isinstance(rp, dict):
                                    found.append(self._enrich_peer_project(rp, peer, probe["ok"], r_idx))

                self._record = {
                    "v": build.VERSION,
                    "made_at": local["made_at"],
                    "machines": machines,
                    "projects": found,
                }
                self._made = now
            return self._record


def _cookie_header(value, secure=False, max_age=None):
    cookie = "team_status=%s; HttpOnly; SameSite=Strict; Path=/" % value
    if max_age is not None:
        cookie += "; Max-Age=%d" % int(max_age)
    if secure:
        cookie += "; Secure"
    return ("Set-Cookie", cookie)


def pair_routes(reach, port, public_origin=None, allow_lan_writes=False, lan=lan_address, private=private_network_address):
    """Reachable entry routes presented in the desktop pairing dialog (preferred first)."""
    routes = []
    if public_origin:
        routes.append({"id": "https", "origin": validate_public_origin(public_origin), "recommended": True})
    if "public" in REACH[reach]:
        ts_addr, _ = private()
        if ts_addr:
            entry = {"id": "tailscale", "origin": "http://%s:%d" % (ts_addr, port)}
            if not routes:
                entry["recommended"] = True
            routes.append(entry)
    if "lan" in REACH[reach]:
        lan_addr = lan()
        if lan_addr:
            entry = {"id": "lan", "origin": "http://%s:%d" % (lan_addr, port), "read_only": not allow_lan_writes}
            if not routes:
                entry["recommended"] = True
            routes.append(entry)
    if not routes:
        routes.append({"id": "lan", "origin": "http://127.0.0.1:%d" % port, "recommended": True})
    return routes


def handler(status, token, page=PAGE, reach="local", public_origin=None, allow_lan_writes=False,
            api_dispatch=None, origins_fn=None, bridge_key=None, pairing=None):
    normal_public = validate_public_origin(public_origin)
    public_host = urlsplit(normal_public).netloc if normal_public else None
    store = pairing if pairing is not None else PairingStore()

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

        def send_json(self, code, data, headers=()):
            self.send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", headers)

        def _is_https_proxy(self, conn_kind):
            if conn_kind != "local" or not normal_public:
                return False
            origin = self.headers.get("Origin", "")
            if origin == normal_public:
                return True
            host = self.headers.get("Host", "")
            proto = (self.headers.get("X-Forwarded-Proto") or "").lower()
            return bool(public_host and host == public_host and proto == "https")

        def _allowed_origins(self):
            port = self.server.server_address[1]
            if origins_fn is not None:
                return origins_fn(reach, port, normal_public)
            return allowed_origins(reach, port, public_origin=normal_public)

        def _cookie_value(self):
            cookies = dict(part.strip().split("=", 1) for part in self.headers.get("Cookie", "").split(";") if "=" in part)
            return cookies.get("team_status", "")

        def _auth_cookie(self):
            return store.authenticate(self._cookie_value(), token)

        def _is_peer_auth(self, conn_kind):
            if conn_kind != "local" or not token:
                return False
            given = self.headers.get("X-Team-Peer", "")
            return bool(given) and secrets.compare_digest(given, token)

        def allowed(self, query, secure_cookie=False, conn_kind=None):
            if self._is_peer_auth(conn_kind):
                return {"id": "peer-hub", "kind": "computer", "token": token, "refresh_cookie": False}, ()
            if not token:
                return {"id": "master", "kind": "computer", "token": "", "refresh_cookie": False}, ()
            if secrets.compare_digest(query.get("k", [""])[0], token):
                session = {"id": "master", "kind": "computer", "token": token, "refresh_cookie": False}
                return session, (_cookie_header(token, secure=secure_cookie),)
            session = self._auth_cookie()
            if session is None:
                return None, ()
            headers = (_cookie_header(session["token"], secure=secure_cookie, max_age=SLIDING_TTL),) if session.get("refresh_cookie") else ()
            return session, headers

        def _read_json_body(self):
            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                return None, "invalid Content-Length"
            if length < 0 or length > MAX_BODY_BYTES:
                return None, "request body too large"
            raw = self.rfile.read(length) if length else b"{}"
            try:
                data = json.loads(raw.decode("utf-8") or "{}")
            except (UnicodeDecodeError, ValueError):
                return None, "invalid JSON body"
            if not isinstance(data, dict):
                return None, "JSON body must be an object"
            return data, None

        def _effective_context(self):
            client_ip = self.client_address[0]
            dialed_ip = self.connection.getsockname()[0]
            if not answers(reach, client_ip, dialed_ip):
                return None
            conn_kind = kind_of(client_ip)
            via_https = self._is_https_proxy(conn_kind)
            effective_reach = "public" if via_https else (conn_kind or reach)
            can_write = True if via_https else can_write_for(conn_kind, reach, allow_lan_writes)
            via_label = "https" if via_https else ("tailscale" if conn_kind == "public" else (conn_kind or "local"))
            return {"client_ip": client_ip, "conn_kind": conn_kind, "via_https": via_https,
                    "via": via_label, "reach": effective_reach, "can_write": can_write}

        def do_GET(self):  # noqa: N802 - the name the standard library calls
            url = urlsplit(self.path)
            ctx = self._effective_context()
            if ctx is None:
                self.send(403, b"The status server does not answer requests from this address.\n", "text/plain; charset=utf-8")
                return

            if url.path == "/pair":
                query = parse_qs(url.query)
                redeemed = store.redeem_ticket(query.get("c", [""])[0], self.headers.get("User-Agent", ""), ctx["via"])
                if redeemed is None:
                    self.send(303, b"", "text/plain; charset=utf-8", (("Location", "/?pair_error=expired"),))
                    return
                raw_token, _device = redeemed
                headers = (
                    ("Location", "/?paired=1"),
                    _cookie_header(raw_token, secure=ctx["via_https"], max_age=SLIDING_TTL),
                )
                self.send(303, b"", "text/plain; charset=utf-8", headers)
                return

            session, headers = self.allowed(parse_qs(url.query), secure_cookie=ctx["via_https"], conn_kind=ctx["conn_kind"])
            if session is None:
                if url.path == "/status.json" or url.path.startswith("/api/"):
                    self.send(403, b"This page needs the secret in its address.\n", "text/plain; charset=utf-8")
                    return
                # Allow built static assets (/assets/*) and serve index.html with HTTP 403 so browsers show the pairing gate.
                assets_root = (page / "assets").resolve()
                if url.path.startswith("/assets/"):
                    asset = (page / url.path.lstrip("/")).resolve()
                    if asset.is_file() and assets_root in asset.parents:
                        kind = mimetypes.guess_type(asset.name)[0] or "application/octet-stream"
                        self.send(200, asset.read_bytes(), kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
                        return
                index_file = page / "index.html"
                if index_file.is_file():
                    self.send(403, index_file.read_bytes(), "text/html; charset=utf-8")
                    return
                self.send(403, b"This page needs the secret in its address.\n", "text/plain; charset=utf-8")
                return

            if url.path == "/status.json":
                # Peer-to-peer probes receive ONLY this machine's local projects so bidirectional peering never recurses.
                source = status.local_record() if session.get("id") == "peer-hub" else status.record()
                payload = dict(source)
                payload["csrf"] = csrf_token(session["token"])
                payload["can_write"] = ctx["can_write"]
                payload["reach"] = ctx["reach"]
                payload["device_count"] = store.count_total()
                self.send_json(200, payload, headers)
                return
            if url.path == "/api/devices":
                if not ctx["can_write"]:
                    self.send_json(403, {"error": "read_only_lan"}, headers)
                    return
                port = self.server.server_address[1]
                routes = pair_routes(reach, port, public_origin=normal_public, allow_lan_writes=allow_lan_writes)
                ticket = store.get_or_mint_ticket()
                devices, last_paired = store.list_devices(session["id"], current_ua=self.headers.get("User-Agent", ""))
                self.send_json(200, {
                    "routes": routes, "ticket": ticket, "devices": devices, "last_paired_name": last_paired,
                }, headers)
                return
            if url.path.startswith("/api/"):
                if api_dispatch is None:
                    self.send_json(404, {"error": "not_found"}, headers)
                    return
                code, result = api_dispatch("GET", url.path, parse_qs(url.query), {}, ctx)
                self.send_json(code, result, headers)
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

        def _handle_mutation(self, method):
            url = urlsplit(self.path)
            if url.path in ("/api/internal/wait", "/api/internal/bus", "/api/internal/cli-host") and method == "POST":
                client_ip = self.client_address[0]
                secret = bridge_key if bridge_key is not None else bridge_secret()
                given = self.headers.get("X-Team-Bridge", "")
                if client_ip != "127.0.0.1" or not secret or not secrets.compare_digest(given, secret):
                    self.send_json(403, {"error": "forbidden_bridge"})
                    return
                body, err = self._read_json_body()
                if err:
                    self.send_json(400, {"error": err})
                    return
                if api_dispatch is None:
                    self.send_json(503, {"error": "bridge_unavailable"})
                    return
                code, result = api_dispatch("POST", url.path, parse_qs(url.query), body, {"internal": True})
                self.send_json(code, result)
                return

            ctx = self._effective_context()
            if ctx is None:
                self.send_json(403, {"error": "forbidden_address"})
                return

            # Unauthenticated 6-digit OTP pairing endpoint (enforces reach + Origin check).
            if url.path == "/api/pair/verify" and method == "POST":
                origin = self.headers.get("Origin", "")
                if not origin or origin not in self._allowed_origins():
                    self.send_json(403, {"error": "forbidden_origin"})
                    return
                body, err = self._read_json_body()
                if err:
                    self.send_json(400, {"error": err})
                    return
                raw_token, device, left, err_code = store.redeem_code(
                    body.get("code") or "", self.headers.get("User-Agent", ""), ctx["via"],
                )
                if raw_token is None:
                    self.send_json(403, {"error": err_code or "invalid_pair_code", "attempts_left": left})
                    return
                cookie = _cookie_header(raw_token, secure=ctx["via_https"], max_age=SLIDING_TTL)
                self.send_json(200, {"ok": True, "device": device}, (cookie,))
                return

            if self._is_peer_auth(ctx["conn_kind"]):
                session = {"id": "peer-hub", "kind": "computer", "token": token}
            else:
                session = self._auth_cookie()
                if session is None:
                    self.send_json(403, {"error": "auth_required"})
                    return
                if not ctx["can_write"]:
                    self.send_json(403, {"error": "read_only_lan"})
                    return
                origin = self.headers.get("Origin", "")
                if not origin or origin not in self._allowed_origins():
                    self.send_json(403, {"error": "forbidden_origin"})
                    return
                given_csrf = self.headers.get("X-Team-CSRF", "")
                if not secrets.compare_digest(given_csrf, csrf_token(session["token"])):
                    self.send_json(403, {"error": "invalid_csrf"})
                    return
            if not url.path.startswith("/api/"):
                self.send_json(404, {"error": "not_found"})
                return
            body, err = self._read_json_body()
            if err:
                self.send_json(400, {"error": err})
                return

            if url.path == "/api/pair/new" and method == "POST":
                self.send_json(200, {"ticket": store.mint_ticket()})
                return
            parts = [unquote(part) for part in url.path.split("/") if part]
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "devices" and parts[3] == "revoke" and method == "POST":
                target_id = parts[2]
                if target_id == session["id"]:
                    self.send_json(400, {"error": "cannot_revoke_current_device"})
                    return
                try:
                    revoked = store.revoke(target_id)
                except ValueError as error:
                    self.send_json(400, {"error": str(error)})
                    return
                except KeyError:
                    self.send_json(404, {"error": "device_not_found"})
                    return
                self.send_json(200, {"revoked": revoked["id"], "device": revoked})
                return

            if api_dispatch is None:
                self.send_json(404, {"error": "not_found"})
                return
            code, result = api_dispatch(method, url.path, parse_qs(url.query), body, ctx)
            self.send_json(code, result)

        def do_POST(self):  # noqa: N802
            self._handle_mutation("POST")

        def do_PATCH(self):  # noqa: N802
            self._handle_mutation("PATCH")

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


def _default_api_dispatch(status, broker=None, runtime=None, run=subprocess.run):
    """Dispatch `/api/*` requests across actions, native_sessions, broker and sdk_runtime."""
    def dispatch(method, path, query, body, ctx):
        if method == "POST" and path == "/api/internal/wait":
            if broker is None:
                return 200, {"decision": "fallback_local"}
            return 200, broker.wait_bridge_approval(body)

        if method == "POST" and path == "/api/internal/bus":
            raw_root = str(body.get("root") or "").strip()
            argv = body.get("argv")
            if not raw_root or not isinstance(argv, list):
                return 400, {"error": "root and argv list are required"}
            try:
                proj_root = build.teamlib.project_root(raw_root) or Path(raw_root)
                main = build.teamlib.main_folder(proj_root).resolve()
            except Exception as error:  # noqa: BLE001
                return 400, {"error": str(error)}
            ticket = build.teamlib.consume_bus_ticket(main, argv)
            if ticket is None:
                return 403, {
                    "error": "bus_ticket_missing_or_expired: bus.py must run through the team's command guard",
                }
            if runtime is None:
                return 503, {"error": "sdk_unavailable"}
            project_label = status.projects.canonical_label(main)
            try:
                res = runtime.handle_bus_command(project_label, main, ticket, argv)
                status.invalidate(main)
                return 200, res
            except Exception as error:  # noqa: BLE001
                code = getattr(error, "status_code", 400)
                return code, {"error": str(error)}

        if method == "POST" and path == "/api/internal/cli-host":
            raw_root = str(body.get("root") or "").strip()
            action = str(body.get("action") or "").strip().lower()
            if not raw_root or action not in ("start", "stop", "status"):
                return 400, {"error": "root and action (start|stop|status) are required"}
            try:
                proj_root = build.teamlib.project_root(raw_root) or Path(raw_root)
                main = build.teamlib.main_folder(proj_root).resolve()
            except Exception as error:  # noqa: BLE001
                return 400, {"error": str(error)}
            if action == "status":
                project_label = status.projects.canonical_label(main)
                if runtime is not None:
                    bus_snap = runtime.bus.status_snapshot(main)
                else:
                    from .bus_store import BusStore
                    bus_snap = BusStore().status_snapshot(main)
                return 200, {"ok": True, "project_label": project_label, "bus": bus_snap}
            if action == "start":
                if runtime is None:
                    return 503, {"error": "sdk_unavailable"}
                try:
                    status.projects.add(main)
                except build.teamlib.TeamError as error:
                    return 400, {"error": str(error)}
                project_label = status.projects.canonical_label(main)
                try:
                    res = runtime.start_cli_host(
                        project_label,
                        main,
                        port=int(status.port or 8765),
                        driver=str(body.get("driver") or "headless"),
                        max_active_sessions=int(body.get("max_active_sessions") or 6),
                        max_per_role=int(body.get("max_per_role") or 2),
                        switch_host=bool(body.get("switch_host", False)),
                        prompt=str(body.get("prompt") or ""),
                        split_backend=body.get("split_backend"),
                        coord_pane_id=body.get("coord_pane_id"),
                        tmux_socket=body.get("tmux_socket"),
                        client_path=body.get("client_path"),
                        anthropic_base_url=body.get("anthropic_base_url"),
                        tui_relay_port=body.get("tui_relay_port"),
                    )
                    status.invalidate(main)
                    return 200, res
                except Exception as error:  # noqa: BLE001
                    code = getattr(error, "status_code", 400)
                    return code, {"error": str(error)}
            project_label = status.projects.canonical_label(main)
            try:
                if runtime is not None:
                    res = runtime.stop_cli_host(project_label, main)
                else:
                    from .bus_store import BusStore
                    res = {"ok": True, "host": BusStore().release_cli_host(main)}
                status.invalidate(main)
                return 200, res
            except Exception as error:  # noqa: BLE001
                code = getattr(error, "status_code", 400)
                return code, {"error": str(error)}

        parts = [unquote(part) for part in path.split("/") if part]
        hub_id, _hub_name = status.workspace.machine_identity()

        # --- Multi-machine nodes management ---
        if parts == ["api", "nodes"] and method == "GET":
            rec = status.record()
            return 200, {
                "machines": rec.get("machines", []),
                "next_tunnel_port": status.peers.next_tunnel_port(),
                "hub_host": hub_id,
            }

        if parts == ["api", "nodes"] and method == "POST":
            try:
                node = status.peers.add_or_update(
                    body.get("name") or "",
                    body.get("url") or "",
                    body.get("token") or "",
                    peer_id=body.get("id"),
                    tunnel_port=body.get("tunnel_port"),
                )
            except ValueError as error:
                return 400, {"error": str(error)}
            probe = status.peers.probe(node["id"])
            status.invalidate()
            return 200, {
                "node": {k: v for k, v in node.items() if k != "token"},
                "probe": {"ok": probe["ok"], "rtt_ms": probe["rtt_ms"], "error": probe["error"], "last_seen": probe["last_seen"]},
            }

        if len(parts) == 3 and parts[:2] == ["api", "nodes"] and method == "PATCH":
            target_id = parts[2]
            try:
                if target_id == hub_id:
                    updated = status.workspace.set_machine_name(body.get("name") or "")
                else:
                    updated = status.peers.rename(target_id, body.get("name") or "")
            except KeyError:
                return 404, {"error": "unknown_node"}
            except ValueError as error:
                return 400, {"error": str(error)}
            status.invalidate()
            return 200, {"ok": True, "id": updated["id"], "name": updated["name"]}

        if len(parts) == 4 and parts[:2] == ["api", "nodes"] and parts[3] == "test" and method == "POST":
            target_id = parts[2]
            if target_id == hub_id:
                return 200, {"ok": True, "rtt_ms": 0, "error": None, "last_seen": build.iso(time.time())}
            try:
                probe = status.peers.probe(target_id)
            except KeyError:
                return 404, {"error": "unknown_node"}
            status.invalidate()
            return 200, {"ok": probe["ok"], "rtt_ms": probe["rtt_ms"], "error": probe["error"], "last_seen": probe["last_seen"]}

        if len(parts) == 4 and parts[:2] == ["api", "nodes"] and parts[3] == "remove" and method == "POST":
            target_id = parts[2]
            if target_id == hub_id:
                return 400, {"error": "cannot_remove_hub"}
            try:
                status.peers.remove(target_id)
            except KeyError:
                return 404, {"error": "unknown_node"}
            status.invalidate()
            return 200, {"removed": target_id}

        # --- Dashboard workspace metadata (pin, rename, archive, drag-and-drop reorder) ---
        if len(parts) == 4 and parts[:3] == ["api", "workspace", "projects"] and method == "PATCH":
            target_label = parts[3]
            if "~" in target_label and target_label.split("~", 1)[0] != hub_id:
                ws_key = target_label
            else:
                local_root = status.projects.resolve(target_label)
                if local_root is None:
                    return 404, {"error": "unknown_project", "detail": target_label}
                ws_key = str(Path(local_root).resolve())
            try:
                meta = status.workspace.update_project(
                    ws_key,
                    title=body.get("title"),
                    has_title="title" in body,
                    pinned=body.get("pinned") if "pinned" in body else None,
                    archived=body.get("archived") if "archived" in body else None,
                )
            except ValueError as error:
                return 400, {"error": str(error)}
            status.invalidate()
            return 200, {"ok": True, "meta": meta}

        if parts == ["api", "workspace", "reorder"] and method == "POST":
            group = str(body.get("group") or "")
            raw_labels = body.get("ordered_labels")
            if not group or not isinstance(raw_labels, list):
                return 400, {"error": "group and ordered_labels are required"}
            keys = []
            for lbl in raw_labels:
                text = str(lbl or "")
                if not text:
                    continue
                if "~" in text and text.split("~", 1)[0] != hub_id:
                    keys.append(text)
                else:
                    local_root = status.projects.resolve(text)
                    keys.append(str(Path(local_root).resolve()) if local_root is not None else text)
            status.workspace.reorder(group, keys)
            status.invalidate()
            return 200, {"ok": True}

        # --- Local project add / forget (also invoked via peer proxy) ---
        def _local_add(payload):
            raw_path = str(payload.get("path") or "").strip()
            if not raw_path:
                return 400, {"error": "project path is required"}
            expanded = Path(raw_path).expanduser()
            try:
                main = status.projects.add(expanded)
            except build.teamlib.TeamError as error:
                return 400, {"error": str(error)}
            status.workspace.clear_removed(str(main))
            custom_title = str(payload.get("title") or "").strip()
            if custom_title:
                try:
                    status.workspace.update_project(str(Path(main).resolve()), title=custom_title, has_title=True)
                except ValueError as error:
                    return 400, {"error": str(error)}
            status.invalidate()
            return 200, {"ok": True, "root": str(main), "label": status.projects.canonical_label(main), "title": custom_title or main.name}

        def _local_forget(target_label):
            local_root = status.projects.resolve(target_label)
            if local_root is None:
                return 404, {"error": "unknown_project", "detail": target_label}
            forgotten = status.projects.forget(str(local_root))
            status.workspace.record_removed(forgotten)
            status.invalidate()
            return 200, {"ok": True, "forgotten": forgotten}

        if parts == ["api", "local", "projects"] and method == "POST":
            return _local_add(body)

        if len(parts) == 5 and parts[:3] == ["api", "local", "projects"] and parts[4] == "forget" and method == "POST":
            return _local_forget(parts[3])

        # --- Machine-scoped project add / forget ---
        if len(parts) == 4 and parts[:2] == ["api", "machines"] and parts[3] == "projects" and method == "POST":
            machine_id = parts[2]
            if machine_id in (hub_id, "local"):
                return _local_add(body)
            code, res = status.peers.proxy_request(machine_id, "POST", "/api/local/projects", {}, body)
            if 200 <= code < 300:
                remote_label = res.get("label")
                custom_title = str(body.get("title") or "").strip()
                if remote_label and custom_title:
                    try:
                        status.workspace.update_project(f"{machine_id}~{remote_label}", title=custom_title, has_title=True)
                    except ValueError:
                        pass
                status.invalidate()
            return code, res

        if len(parts) == 6 and parts[:2] == ["api", "machines"] and parts[3] == "projects" and parts[5] == "forget" and method == "POST":
            machine_id = parts[2]
            target_label = parts[4]
            if machine_id in (hub_id, "local"):
                return _local_forget(target_label)
            remote_label = target_label.split("~", 1)[1] if "~" in target_label else target_label
            sub = f"/api/local/projects/{quote(remote_label, safe='')}/forget"
            code, res = status.peers.proxy_request(machine_id, "POST", sub, {}, {})
            if 200 <= code < 300:
                status.invalidate()
            return code, res

        # --- /api/projects/<project>/... (local or transparent peer proxy) ---
        if len(parts) < 4 or parts[0] != "api" or parts[1] != "projects":
            return 404, {"error": "not_found"}
        raw_project_label = parts[2]
        rest = parts[3:]

        if "~" in raw_project_label:
            peer_id, remote_label = raw_project_label.split("~", 1)
            if peer_id != hub_id:
                if status.peers.get(peer_id) is None:
                    return 404, {"error": "unknown_project", "detail": raw_project_label}
                encoded_rest = "/".join(quote(seg, safe="") for seg in rest)
                sub = f"/api/projects/{quote(remote_label, safe='')}/{encoded_rest}"
                code, res = status.peers.proxy_request(peer_id, method, sub, query, body)
                if method in ("POST", "PATCH") and 200 <= code < 300:
                    status.invalidate()
                return code, res

        root = status.projects.resolve(raw_project_label)
        if root is None:
            return 404, {"error": "unknown_project", "detail": raw_project_label}
        project_label = status.projects.canonical_label(root)
        from . import actions
        if rest == ["worker-limit"] and method == "POST":
            try:
                return 200, actions.set_worker_limit(root, body.get("limit"), status=status)
            except ValueError as error:
                return 400, {"error": str(error)}

        if rest == ["mode"] and method == "POST":
            try:
                return 200, actions.set_mode(
                    root, body.get("mode"), end_words=body.get("end") or "",
                    allowed_reserved=body.get("allowed_reserved"), status=status, run=run,
                )
            except (ValueError, build.teamlib.TeamError) as error:
                return 400, {"error": str(error)}

        if len(rest) == 3 and rest[0] == "delegations" and rest[2] == "approve" and method == "POST":
            try:
                return 200, actions.approve_delegation(root, rest[1], status=status, run=run)
            except (ValueError, build.teamlib.TeamError) as error:
                return 400, {"error": str(error)}

        if len(rest) >= 2 and rest[0] == "prs":
            try:
                number = int(rest[1])
            except ValueError:
                return 400, {"error": "invalid_pr_number"}
            if len(rest) == 2 and method == "GET":
                try:
                    return 200, actions.get_pr_detail(root, number, run=run)
                except build.teamlib.TeamError as error:
                    return 502, {"error": str(error)}
            if len(rest) == 3 and rest[2] == "merge" and method == "POST":
                try:
                    return 200, actions.merge_pr(
                        root, number, body.get("head_oid") or "",
                        confirm_reserved=bool(body.get("confirm_reserved")), status=status, run=run,
                    )
                except ValueError as error:
                    msg = str(error)
                    code = 409 if msg.startswith(("head_oid_mismatch", "pr_not_open", "not_delivered")) else 400
                    return code, {"error": msg}
                except build.teamlib.TeamError as error:
                    return 502, {"error": str(error)}
            if len(rest) == 3 and rest[2] == "comment" and method == "POST":
                try:
                    return 200, actions.comment_pr(
                        root, number, body=body.get("body") or "", close=bool(body.get("close")),
                        status=status, run=run,
                    )
                except ValueError as error:
                    return 400, {"error": str(error)}
                except build.teamlib.TeamError as error:
                    return 502, {"error": str(error)}

        if len(rest) == 3 and rest[0] == "approvals" and rest[2] == "resolve" and method == "POST":
            if broker is None:
                return 404, {"error": "approval_not_found"}
            try:
                allow_cb = runtime.allow_tool_for_session if runtime is not None else None
                res = broker.resolve(
                    project_label, rest[1], body.get("decision"),
                    answers=body.get("answers"), message=body.get("message") or "",
                    session_allow_callback=allow_cb,
                )
                status.invalidate(root)
                return 200, res
            except KeyError:
                return 404, {"error": "approval_not_found"}
            except ValueError as error:
                msg = str(error)
                return (409 if "already resolved" in msg else 400), {"error": msg}

        if rest[0] == "sessions":
            if len(rest) == 1 and method == "POST":
                if runtime is None:
                    return 503, {"error": "sdk_unavailable"}
                try:
                    res = runtime.start_session(
                        project_label, root, body.get("role") or "", body.get("task"),
                        body.get("prompt") or "", body.get("operation_id") or "",
                        worktree=body.get("worktree"),
                    )
                    status.invalidate(root)
                    return 200, res
                except Exception as error:  # noqa: BLE001
                    code = getattr(error, "status_code", 400)
                    return code, {"error": str(error)}
            if len(rest) >= 3:
                session_id = rest[1]
                sub = rest[2:]
                if sub == ["messages"] and method == "GET":
                    from . import native_sessions
                    before_raw = (query.get("before") or [None])[0]
                    limit_raw = (query.get("limit") or ["60"])[0]
                    before = int(before_raw) if before_raw and before_raw.isdigit() else None
                    limit = max(1, min(200, int(limit_raw) if limit_raw.isdigit() else 60))
                    data = native_sessions.get_messages(root, session_id, before=before, limit=limit)
                    if runtime is not None:
                        data["next_live_seq"] = runtime.next_seq(project_label, session_id)
                    else:
                        data.setdefault("next_live_seq", 0)
                    return 200, data
                if len(sub) == 2 and sub[0] == "tool-output" and method == "GET":
                    from . import native_sessions
                    found = native_sessions.get_tool_output(root, session_id, sub[1])
                    if found is None:
                        return 404, {"error": "tool_output_not_found"}
                    return 200, found
                if sub == ["events"] and method == "GET":
                    after_raw = (query.get("after") or ["0"])[0]
                    after = int(after_raw) if after_raw.isdigit() else 0
                    if runtime is None:
                        return 200, {"events": [], "next_seq": after, "state": "idle", "queue": []}
                    return 200, runtime.get_events(project_label, session_id, after=after)
                if sub == ["messages"] and method == "POST":
                    if runtime is None:
                        return 503, {"error": "sdk_unavailable"}
                    try:
                        res = runtime.send_message(
                            project_label, root, session_id, body.get("text") or "",
                            body.get("operation_id") or "", queue_if_busy=bool(body.get("queue", True)),
                        )
                        status.invalidate(root)
                        return 200, res
                    except Exception as error:  # noqa: BLE001
                        code = getattr(error, "status_code", 400)
                        return code, {"error": str(error)}
                if len(sub) == 2 and sub[0] == "queue" and method == "PATCH":
                    if runtime is None:
                        return 503, {"error": "sdk_unavailable"}
                    action = body.get("action")
                    try:
                        if action == "edit":
                            res = runtime.edit_queue(project_label, session_id, sub[1], body.get("text") or "")
                        elif action == "cancel":
                            res = runtime.cancel_queue(project_label, session_id, sub[1])
                        else:
                            return 400, {"error": "action must be edit or cancel"}
                        status.invalidate(root)
                        return 200, res
                    except KeyError:
                        return 409, {"error": "queue_item_not_found_or_dispatched"}
                    except ValueError as error:
                        return 400, {"error": str(error)}
                if sub == ["interrupt"] and method == "POST":
                    if runtime is None:
                        return 503, {"error": "sdk_unavailable"}
                    try:
                        res = runtime.interrupt(project_label, session_id)
                        status.invalidate(root)
                        return 200, res
                    except Exception as error:  # noqa: BLE001
                        code = getattr(error, "status_code", 400)
                        return code, {"error": str(error)}

        return 404, {"error": "not_found"}

    return dispatch


def serve(port=8765, token=None, ask_github=True, page=PAGE, reach=DEFAULT_REACH,
          public_origin=None, allow_lan_writes=False, broker=None, runtime=None,
          origins_fn=None, run=subprocess.run, pairing=None):
    """Start the server as far as `reach` says. Returns it; the caller runs `serve_forever`."""
    if reach != "local" and not token:
        raise build.teamlib.TeamError("Beyond this computer the page is served only with the secret in its address: "
                                      "leave out --no-token, or add --reach local.")
    normal_public = validate_public_origin(public_origin)
    if broker is None:
        try:
            from .broker import ApprovalBroker
            broker = ApprovalBroker()
        except ImportError:
            broker = None
    if runtime is None and broker is not None:
        try:
            from .sdk_runtime import SDKRuntime
            runtime = SDKRuntime(broker=broker)
        except ImportError:
            runtime = None
    bridge_key = bridge_secret()
    store = pairing if pairing is not None else PairingStore()
    status = Status(Projects(), ask_github=ask_github, broker=broker, runtime=runtime, port=port)
    dispatch = _default_api_dispatch(status, broker=broker, runtime=runtime, run=run)
    server = StatusHTTPServer(
        (host_of(reach), port),
        handler(status, token, page, reach, public_origin=normal_public, allow_lan_writes=allow_lan_writes,
                api_dispatch=dispatch, origins_fn=origins_fn, bridge_key=bridge_key, pairing=store),
    )
    status.port = server.server_address[1]
    server.team_status = status
    server.team_broker = broker
    server.team_runtime = runtime
    server.team_pairing = store
    return server
