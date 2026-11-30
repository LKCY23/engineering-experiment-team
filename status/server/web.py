"""The server of the status page: read-only, on this computer only (docs/status.md, Section 8)."""
from __future__ import annotations

import json
import mimetypes
import os
import secrets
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


def handler(status, token, page=PAGE):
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


def serve(port=8765, token=None, ask_github=True, page=PAGE):
    """Start the server on this computer only. Returns it; the caller runs `serve_forever`."""
    status = Status(Projects(), ask_github=ask_github)
    return ThreadingHTTPServer(("127.0.0.1", port), handler(status, token, page))
