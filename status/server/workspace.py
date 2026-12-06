"""Multi-machine workspace metadata (`workspace.json`) and Hub/Peer federation (`peers.json` + `peer_cache/`)."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HOME_ENV = "TEAM_STATUS_HOME"
PRIVATE_NETWORK = ipaddress.ip_network("100.64.0.0/10")
DEFAULT_TUNNEL_PORT_START = 18765


def _home_dir(folder=None) -> Path:
    if folder is not None:
        return Path(folder)
    return Path(os.environ.get(HOME_ENV) or "~/.claude/team-status").expanduser()


def _iso(seconds: float | None = None) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds if seconds is not None else time.time()))


def _write_json_0600(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    raw = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, raw.encode("utf-8"))
    finally:
        os.close(fd)
    os.replace(tmp, path)
    try:
        path.chmod(0o600)
    except OSError:
        pass


def slugify(text: str, fallback: str = "node") -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", str(text or "").strip().lower()).strip("-")
    return cleaned[:48] or fallback


def abbreviate_home(path_str: str) -> str:
    """Replace user home directory prefix with `~/` for clean UI display."""
    text = str(path_str or "")
    if not text:
        return ""
    home_str = str(Path.home())
    if text == home_str:
        return "~"
    if text.startswith(home_str + os.sep):
        return "~/" + text[len(home_str) + 1:]
    return text


def default_machine_identity() -> tuple[str, str]:
    """Derive a stable slug ID and friendly display name from the local hostname."""
    raw = socket.gethostname() or "local"
    base = raw.split(".", 1)[0].strip() or "local"
    low = base.lower()
    if "macbook" in low:
        return "macbook", "MacBook"
    if "mini" in low and ("mac" in low or low == "mini"):
        return "mac-mini", "Mac mini"
    if "studio" in low and "mac" in low:
        return "mac-studio", "Mac Studio"
    return slugify(base, "local"), base


def discover_team_repos(
    registered_folders: list[str],
    removed_roots: list[str] | None = None,
    search_roots: list[Path] | None = None,
    limit: int = 12,
) -> list[dict]:
    """Find unregistered local directories containing `team/project.json` for 1-click re-add."""
    registered = set()
    for folder in registered_folders:
        try:
            registered.add(str(Path(folder).resolve()))
        except OSError:
            registered.add(str(folder))

    candidates: list[Path] = []
    seen: set[str] = set()

    def _consider(path: Path) -> None:
        try:
            resolved = path.resolve()
        except OSError:
            return
        key = str(resolved)
        if key in registered or key in seen:
            return
        if not resolved.is_dir():
            return
        if (resolved / "team" / "project.json").is_file():
            seen.add(key)
            candidates.append(resolved)

    for raw in removed_roots or []:
        _consider(Path(raw).expanduser())

    if search_roots is None:
        if os.environ.get(HOME_ENV):
            roots = [Path(os.environ[HOME_ENV]).expanduser().parent]
        else:
            roots = [Path.home()]
    else:
        roots = [Path(r) for r in search_roots]

    extra: list[Path] = []
    for base in roots:
        if not base.is_dir():
            continue
        try:
            entries = sorted(base.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for child in entries:
            if child.name.startswith("."):
                continue
            try:
                if child.is_dir() and (child / "team" / "project.json").is_file():
                    extra.append(child)
            except OSError:
                continue

    for child in extra:
        _consider(child)

    out = []
    for item in candidates[:limit]:
        out.append({
            "path": str(item),
            "display_path": abbreviate_home(str(item)),
            "title": item.name,
        })
    return out


class WorkspaceStore:
    """Dashboard-only project preferences (`title`, `pinned`, `order`, `archived`) and local machine name."""

    def __init__(self, folder=None):
        self.folder = _home_dir(folder)
        self.path = self.folder / "workspace.json"
        self._lock = threading.Lock()

    def _load_unlocked(self) -> dict:
        default_id, default_name = default_machine_identity()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        projects = data.get("projects")
        if not isinstance(projects, dict):
            projects = {}
        removed = data.get("removed_roots")
        if not isinstance(removed, list):
            removed = []
        return {
            "machine_id": slugify(str(data.get("machine_id") or default_id), default_id),
            "machine_name": str(data.get("machine_name") or default_name).strip() or default_name,
            "projects": projects,
            "removed_roots": [str(item) for item in removed if isinstance(item, str)],
        }

    def _save_unlocked(self, data: dict) -> None:
        _write_json_0600(self.path, data)

    def machine_identity(self) -> tuple[str, str]:
        with self._lock:
            data = self._load_unlocked()
            return data["machine_id"], data["machine_name"]

    def set_machine_name(self, name: str, machine_id: str | None = None) -> dict:
        clean = str(name or "").strip()
        if not clean:
            raise ValueError("machine name cannot be empty")
        if len(clean) > 64:
            raise ValueError("machine name must be 64 characters or fewer")
        with self._lock:
            data = self._load_unlocked()
            data["machine_name"] = clean
            if machine_id:
                data["machine_id"] = slugify(machine_id, data["machine_id"])
            self._save_unlocked(data)
            return {"id": data["machine_id"], "name": data["machine_name"]}

    def meta_for(self, key: str, default_order: int = 0) -> dict:
        with self._lock:
            data = self._load_unlocked()
            raw = data["projects"].get(key)
            if not isinstance(raw, dict):
                raw = {}
            title = raw.get("title")
            clean_title = str(title).strip() if isinstance(title, str) and title.strip() else None
            return {
                "title": clean_title,
                "pinned": bool(raw.get("pinned", False)),
                "pin_order": int(raw["pin_order"]) if isinstance(raw.get("pin_order"), int) else default_order,
                "order": int(raw["order"]) if isinstance(raw.get("order"), int) else default_order,
                "archived": bool(raw.get("archived", False)),
            }

    def update_project(
        self,
        key: str,
        *,
        title: str | None = None,
        pinned: bool | None = None,
        archived: bool | None = None,
        has_title: bool = False,
    ) -> dict:
        with self._lock:
            data = self._load_unlocked()
            entry = dict(data["projects"].get(key) or {})
            if has_title:
                clean = str(title or "").strip()
                if len(clean) > 80:
                    raise ValueError("project title must be 80 characters or fewer")
                entry["title"] = clean or None
            if pinned is not None:
                want_pin = bool(pinned)
                if want_pin and not entry.get("pinned"):
                    max_pin = max(
                        (int(v.get("pin_order", -1)) for v in data["projects"].values() if isinstance(v, dict) and v.get("pinned")),
                        default=-1,
                    )
                    entry["pin_order"] = max_pin + 1
                entry["pinned"] = want_pin
                if want_pin:
                    entry["archived"] = False
            if archived is not None:
                want_arch = bool(archived)
                entry["archived"] = want_arch
                if want_arch:
                    entry["pinned"] = False
            data["projects"][key] = entry
            self._save_unlocked(data)
            return {
                "title": entry.get("title"),
                "pinned": bool(entry.get("pinned", False)),
                "pin_order": int(entry.get("pin_order", 0)),
                "order": int(entry.get("order", 0)),
                "archived": bool(entry.get("archived", False)),
            }

    def reorder(self, group: str, ordered_keys: list[str]) -> None:
        field = "pin_order" if group == "pinned" else "order"
        with self._lock:
            data = self._load_unlocked()
            for idx, key in enumerate(ordered_keys):
                if not key:
                    continue
                entry = dict(data["projects"].get(key) or {})
                entry[field] = idx
                data["projects"][key] = entry
            self._save_unlocked(data)

    def removed_roots(self) -> list[str]:
        with self._lock:
            return list(self._load_unlocked()["removed_roots"])

    def record_removed(self, root_str: str) -> None:
        clean = str(root_str or "").strip()
        if not clean:
            return
        with self._lock:
            data = self._load_unlocked()
            roots = [item for item in data["removed_roots"] if item != clean]
            roots.insert(0, clean)
            data["removed_roots"] = roots[:24]
            self._save_unlocked(data)

    def clear_removed(self, root_str: str) -> None:
        clean = str(root_str or "").strip()
        if not clean:
            return
        with self._lock:
            data = self._load_unlocked()
            data["removed_roots"] = [item for item in data["removed_roots"] if item != clean]
            self._save_unlocked(data)


def validate_peer_url(url: str) -> str:
    """Validate peer server URL: loopback HTTP, Tailscale 100.64.0.0/10 HTTP, or HTTPS only."""
    raw = str(url or "").strip().rstrip("/")
    parts = urllib.parse.urlsplit(raw)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("peer URL must be http://127.0.0.1:<port>, Tailscale HTTP, or https://")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("peer URL must not include a path or query")
    if parts.scheme == "http":
        host = parts.hostname.lower()
        if host not in ("127.0.0.1", "localhost"):
            try:
                addr = ipaddress.ip_address(host)
            except ValueError as err:
                raise ValueError("plain HTTP peer URL must target loopback (127.0.0.1) or Tailscale") from err
            if not (addr.is_loopback or (addr.version == 4 and addr in PRIVATE_NETWORK)):
                raise ValueError("plain HTTP peer URL must target loopback (127.0.0.1) or Tailscale")
    return f"{parts.scheme}://{parts.netloc}"


class PeerStore:
    """Registered remote Peer status servers (`peers.json`) and offline cached snapshots (`peer_cache/`)."""

    def __init__(self, folder=None):
        self.folder = _home_dir(folder)
        self.path = self.folder / "peers.json"
        self.cache_dir = self.folder / "peer_cache"
        self._lock = threading.Lock()

    def _load_unlocked(self) -> list[dict]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not isinstance(raw, list):
            return []
        out = []
        for item in raw:
            if isinstance(item, dict) and item.get("id") and item.get("url"):
                out.append(item)
        return out

    def _save_unlocked(self, items: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        raw = json.dumps(items, indent=2, ensure_ascii=False) + "\n"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.fchmod(fd, 0o600)
            os.write(fd, raw.encode("utf-8"))
        finally:
            os.close(fd)
        os.replace(tmp, self.path)
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def list_peers(self) -> list[dict]:
        with self._lock:
            return [dict(item) for item in self._load_unlocked()]

    def get(self, peer_id: str) -> dict | None:
        want = str(peer_id or "")
        with self._lock:
            for item in self._load_unlocked():
                if item.get("id") == want:
                    return dict(item)
        return None

    def next_tunnel_port(self) -> int:
        used = set()
        for peer in self.list_peers():
            port = peer.get("tunnel_port")
            if isinstance(port, int):
                used.add(port)
            parsed = urllib.parse.urlsplit(peer.get("url") or "")
            if parsed.port:
                used.add(parsed.port)
        port = DEFAULT_TUNNEL_PORT_START
        while port in used:
            port += 1
        return port

    def add_or_update(
        self,
        name: str,
        url: str,
        token: str,
        peer_id: str | None = None,
        tunnel_port: int | None = None,
    ) -> dict:
        clean_name = str(name or "").strip()
        if not clean_name:
            raise ValueError("node name cannot be empty")
        if len(clean_name) > 64:
            raise ValueError("node name must be 64 characters or fewer")
        norm_url = validate_peer_url(url)
        clean_token = str(token or "").strip()
        if not clean_token:
            raise ValueError("peer token cannot be empty")
        parsed = urllib.parse.urlsplit(norm_url)
        effective_port = int(tunnel_port) if tunnel_port else (parsed.port or 8765)
        with self._lock:
            items = self._load_unlocked()
            existing = None
            target_id = slugify(peer_id or clean_name, "peer")
            for item in items:
                if item["id"] == target_id or item["url"] == norm_url:
                    existing = item
                    break
            if existing is not None:
                existing["name"] = clean_name
                existing["url"] = norm_url
                existing["token"] = clean_token
                existing["tunnel_port"] = effective_port
                saved = dict(existing)
            else:
                # Ensure unique slug ID
                base_id = target_id
                suffix = 2
                taken = {item["id"] for item in items}
                while target_id in taken:
                    target_id = f"{base_id}-{suffix}"
                    suffix += 1
                saved = {
                    "id": target_id,
                    "name": clean_name,
                    "url": norm_url,
                    "token": clean_token,
                    "tunnel_port": effective_port,
                    "added_at": _iso(),
                }
                items.append(saved)
            self._save_unlocked(items)
            return saved

    def rename(self, peer_id: str, name: str) -> dict:
        clean = str(name or "").strip()
        if not clean:
            raise ValueError("node name cannot be empty")
        if len(clean) > 64:
            raise ValueError("node name must be 64 characters or fewer")
        with self._lock:
            items = self._load_unlocked()
            for item in items:
                if item["id"] == peer_id:
                    item["name"] = clean
                    self._save_unlocked(items)
                    return dict(item)
        raise KeyError(peer_id)

    def remove(self, peer_id: str) -> dict:
        with self._lock:
            items = self._load_unlocked()
            kept = []
            removed = None
            for item in items:
                if item["id"] == peer_id:
                    removed = dict(item)
                else:
                    kept.append(item)
            if removed is None:
                raise KeyError(peer_id)
            self._save_unlocked(kept)
        cache_file = self._cache_path(peer_id)
        try:
            cache_file.unlink(missing_ok=True)
        except OSError:
            pass
        return removed

    def _cache_path(self, peer_id: str) -> Path:
        return self.cache_dir / f"{slugify(peer_id, 'peer')}.json"

    def _read_cache(self, peer_id: str) -> tuple[dict | None, str | None]:
        try:
            raw = json.loads(self._cache_path(peer_id).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None, None
        if not isinstance(raw, dict):
            return None, None
        rec = raw.get("record")
        seen = raw.get("last_seen")
        return (rec if isinstance(rec, dict) else None), (str(seen) if seen else None)

    def _write_cache(self, peer_id: str, record: dict, last_seen: str) -> None:
        try:
            _write_json_0600(self._cache_path(peer_id), {"last_seen": last_seen, "record": record})
        except OSError:
            pass

    def probe(self, peer_id: str, timeout: float = 6.0) -> dict:
        """Fetch peer `/status.json`, caching on success or falling back to last snapshot when offline."""
        peer = self.get(peer_id)
        if peer is None:
            raise KeyError(peer_id)
        url = peer["url"] + "/status.json"
        req = urllib.request.Request(url, method="GET", headers={"X-Team-Peer": peer["token"]})
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("invalid peer status payload")
            rtt_ms = max(1, int(round((time.monotonic() - t0) * 1000)))
            now_iso = _iso()
            self._write_cache(peer_id, data, now_iso)
            return {
                "ok": True,
                "rtt_ms": rtt_ms,
                "record": data,
                "last_seen": now_iso,
                "error": None,
            }
        except urllib.error.HTTPError as err:
            reason = f"HTTP {err.code} from {urllib.parse.urlsplit(peer['url']).netloc}"
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as err:
            detail = getattr(err, "reason", err)
            reason = f"{urllib.parse.urlsplit(peer['url']).netloc}: {detail}"
        cached_record, cached_seen = self._read_cache(peer_id)
        return {
            "ok": False,
            "rtt_ms": None,
            "record": cached_record,
            "last_seen": cached_seen,
            "error": reason[:200],
        }

    def proxy_request(
        self,
        peer_id: str,
        method: str,
        subpath: str,
        query: dict | None = None,
        body: dict | None = None,
        timeout: float = 30.0,
    ) -> tuple[int, dict]:
        """Forward an authenticated API request to a registered peer over its tunnel URL."""
        peer = self.get(peer_id)
        if peer is None:
            return 404, {"error": "unknown_node", "detail": peer_id}
        qs = urllib.parse.urlencode(query or {}, doseq=True)
        url = peer["url"] + subpath + (f"?{qs}" if qs else "")
        headers = {"X-Team-Peer": peer["token"]}
        data = None
        if method in ("POST", "PATCH"):
            headers["Content-Type"] = "application/json"
            data = json.dumps(body if isinstance(body, dict) else {}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                parsed = json.loads(raw.decode("utf-8")) if raw else {}
                return resp.status, parsed if isinstance(parsed, dict) else {"result": parsed}
        except urllib.error.HTTPError as err:
            raw = err.read()
            try:
                parsed = json.loads(raw.decode("utf-8")) if raw else {"error": f"HTTP {err.code}"}
            except ValueError:
                parsed = {"error": raw.decode("utf-8", errors="replace").strip() or f"HTTP {err.code}"}
            return err.code, parsed if isinstance(parsed, dict) else {"error": str(parsed)}
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            detail = getattr(err, "reason", err)
            return 409, {"error": "machine_offline", "detail": str(detail)[:200]}


def peer_endpoint_label(url: str) -> str:
    parsed = urllib.parse.urlsplit(str(url or ""))
    return parsed.netloc or str(url or "")


def project_display_title(record: dict, override: str | None = None) -> str:
    if override and override.strip():
        return override.strip()
    folder_name = record.get("folder_name")
    if isinstance(folder_name, str) and folder_name.strip():
        return folder_name.strip()
    root = record.get("root")
    if isinstance(root, str) and root.strip():
        name = Path(root).name
        if name:
            return name
    return str(record.get("title") or record.get("label") or "project")
