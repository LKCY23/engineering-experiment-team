"""Mobile device pairing and per-device session store for the status server (Python 3.12 stdlib only)."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

SLIDING_TTL = 90 * 86400  # 90 days sliding session validity
PAIR_TTL = 90             # seconds a one-time QR / 6-digit pairing ticket stays valid
MAX_ATTEMPTS = 5          # max failed 6-digit tries before a ticket is invalidated
TOUCH_INTERVAL = 300      # minimum seconds between sliding-TTL disk writes per device
LAST_PAIRED_WINDOW = 15   # seconds `last_paired_name` stays surfaced to polling clients


def _iso(stamp: float) -> str:
    return datetime.fromtimestamp(stamp, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def parse_device_ua(user_agent: str) -> tuple[str, str]:
    """Return a clean `(label, kind)` pair from an HTTP `User-Agent`, where `kind` is `'phone'` or `'computer'`."""
    ua = str(user_agent or "")
    if "iPhone" in ua:
        platform, kind = "iPhone", "phone"
    elif "iPad" in ua:
        platform, kind = "iPad", "phone"
    elif "Android" in ua:
        platform, kind = "Android", "phone"
    elif "Macintosh" in ua or "Mac OS X" in ua:
        platform, kind = "Mac", "computer"
    elif "Windows" in ua:
        platform, kind = "Windows", "computer"
    elif "Linux" in ua:
        platform, kind = "Linux", "computer"
    else:
        platform, kind = "Device", "phone"

    if "Edg/" in ua or "EdgiOS/" in ua:
        browser = "Edge"
    elif "CriOS/" in ua or ("Chrome/" in ua and "Edg/" not in ua):
        browser = "Chrome"
    elif "FxiOS/" in ua or "Firefox/" in ua:
        browser = "Firefox"
    elif "Safari/" in ua:
        browser = "Safari"
    else:
        browser = ""

    name = f"{platform} · {browser}" if browser else platform
    return name, kind


class PairingStore:
    """Thread-safe, `0600`-persisted store for paired devices and the single active one-time pairing ticket."""

    def __init__(self, folder=None):
        self._folder = Path(folder) if folder is not None else None
        self._lock = threading.Lock()

    def _path(self) -> Path:
        if self._folder is not None:
            return self._folder / "devices.json"
        from . import web
        return web.home() / "devices.json"

    def _load_unlocked(self, now: float) -> dict:
        path = self._path()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        devices = [d for d in (raw.get("devices") or []) if isinstance(d, dict) and float(d.get("expires_at") or 0) > now]
        pending = raw.get("pending_ticket")
        if not isinstance(pending, dict) or float(pending.get("expires_at") or 0) <= now:
            pending = None
        last_paired = raw.get("last_paired")
        if not isinstance(last_paired, dict) or now - float(last_paired.get("at") or 0) > LAST_PAIRED_WINDOW:
            last_paired = None
        return {"devices": devices, "pending_ticket": pending, "last_paired": last_paired}

    def _save_unlocked(self, data: dict) -> None:
        path = self._path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    def _public_ticket(self, pending: dict, now: float) -> dict:
        exp = float(pending["expires_at"])
        return {
            "code": str(pending["code"]),
            "ticket": str(pending["ticket"]),
            "expires_at": _iso(exp),
            "ttl_seconds": max(0, int(round(exp - now))),
        }

    def _mint_unlocked(self, data: dict, now: float) -> dict:
        pending = {
            "code": f"{secrets.randbelow(900000) + 100000:06d}",
            "ticket": secrets.token_urlsafe(24),
            "expires_at": now + PAIR_TTL,
            "attempts_left": MAX_ATTEMPTS,
        }
        data["pending_ticket"] = pending
        self._save_unlocked(data)
        return self._public_ticket(pending, now)

    def mint_ticket(self, now: float | None = None) -> dict:
        """Create and persist a fresh 90-second single-use ticket, replacing any older unredeemed ticket."""
        ts = time.time() if now is None else now
        with self._lock:
            data = self._load_unlocked(ts)
            return self._mint_unlocked(data, ts)

    def get_or_mint_ticket(self, now: float | None = None) -> dict:
        """Return the active ticket if still valid, otherwise mint a fresh one."""
        ts = time.time() if now is None else now
        with self._lock:
            data = self._load_unlocked(ts)
            if data["pending_ticket"] is not None:
                return self._public_ticket(data["pending_ticket"], ts)
            return self._mint_unlocked(data, ts)

    def _issue_device_unlocked(self, data: dict, user_agent: str, via: str, now: float) -> tuple[str, dict]:
        raw_token = secrets.token_urlsafe(32)
        name, kind = parse_device_ua(user_agent)
        record = {
            "id": "dev_" + secrets.token_hex(6),
            "token_hash": _sha256(raw_token),
            "name": name,
            "kind": kind,
            "via": via,
            "paired_at": _iso(now),
            "last_seen": _iso(now),
            "last_seen_ts": now,
            "expires_at": now + SLIDING_TTL,
        }
        data["devices"].append(record)
        data["pending_ticket"] = None
        data["last_paired"] = {"name": name, "at": now}
        self._save_unlocked(data)
        return raw_token, self._public_device(record, current=True)

    def _public_device(self, record: dict, current: bool) -> dict:
        return {
            "id": record["id"],
            "name": record["name"],
            "kind": record.get("kind") or "phone",
            "via": record.get("via") or "https",
            "paired_at": record.get("paired_at"),
            "last_seen": record.get("last_seen"),
            "current": current,
        }

    def redeem_ticket(self, ticket_str: str, user_agent: str, via: str, now: float | None = None) -> tuple[str, dict] | None:
        """Consume a one-time QR ticket and issue an independent device session, or return None."""
        ts = time.time() if now is None else now
        candidate = str(ticket_str or "").strip()
        if not candidate:
            return None
        with self._lock:
            data = self._load_unlocked(ts)
            pending = data["pending_ticket"]
            if pending is None or not secrets.compare_digest(str(pending.get("ticket") or ""), candidate):
                return None
            return self._issue_device_unlocked(data, user_agent, via, ts)

    def redeem_code(self, code_str: str, user_agent: str, via: str, now: float | None = None) -> tuple[str | None, dict | None, int, str | None]:
        """Verify a 6-digit pairing code. Returns `(raw_token, device, attempts_left, error_code)`."""
        ts = time.time() if now is None else now
        clean = "".join(ch for ch in str(code_str or "") if ch.isdigit())
        with self._lock:
            data = self._load_unlocked(ts)
            pending = data["pending_ticket"]
            if pending is None:
                return None, None, 0, "expired"
            if len(clean) == 6 and secrets.compare_digest(str(pending.get("code") or ""), clean):
                raw_token, device = self._issue_device_unlocked(data, user_agent, via, ts)
                return raw_token, device, MAX_ATTEMPTS, None
            left = max(0, int(pending.get("attempts_left") or 1) - 1)
            if left <= 0:
                data["pending_ticket"] = None
            else:
                pending["attempts_left"] = left
            self._save_unlocked(data)
            return None, None, left, "invalid_pair_code"

    def authenticate(self, cookie_token: str, master_token: str | None, now: float | None = None) -> dict | None:
        """Authenticate a cookie value against either `master_token` or a non-expired paired device."""
        ts = time.time() if now is None else now
        if not master_token:
            return {"id": "master", "kind": "computer", "token": "", "refresh_cookie": False}
        if not cookie_token:
            return None
        if secrets.compare_digest(cookie_token, master_token):
            return {"id": "master", "kind": "computer", "token": master_token, "refresh_cookie": False}
        digest = _sha256(cookie_token)
        with self._lock:
            data = self._load_unlocked(ts)
            for dev in data["devices"]:
                if secrets.compare_digest(str(dev.get("token_hash") or ""), digest):
                    last_ts = float(dev.get("last_seen_ts") or 0)
                    should_touch = ts - last_ts >= TOUCH_INTERVAL
                    if should_touch:
                        dev["last_seen"] = _iso(ts)
                        dev["last_seen_ts"] = ts
                        dev["expires_at"] = ts + SLIDING_TTL
                        self._save_unlocked(data)
                    return {
                        "id": dev["id"],
                        "kind": dev.get("kind") or "phone",
                        "token": cookie_token,
                        "refresh_cookie": should_touch,
                    }
        return None

    def list_devices(self, current_id: str, current_ua: str = "", now: float | None = None) -> tuple[list[dict], str | None]:
        """Return `(devices_list_including_master, last_paired_name)`."""
        ts = time.time() if now is None else now
        with self._lock:
            data = self._load_unlocked(ts)
            master_name = parse_device_ua(current_ua)[0] if current_id == "master" and current_ua else "This computer"
            master = {
                "id": "master",
                "name": master_name,
                "kind": "computer",
                "via": "local",
                "paired_at": None,
                "last_seen": _iso(ts),
                "current": current_id == "master",
            }
            items = [master] + [self._public_device(dev, current=(dev["id"] == current_id)) for dev in data["devices"]]
            last_name = str(data["last_paired"]["name"]) if data["last_paired"] else None
            return items, last_name

    def count_total(self, now: float | None = None) -> int:
        """Total active authorized devices including the master computer."""
        ts = time.time() if now is None else now
        with self._lock:
            data = self._load_unlocked(ts)
            return 1 + len(data["devices"])

    def revoke(self, device_id: str, now: float | None = None) -> dict:
        """Remove a paired device by id so its cookie stops working immediately."""
        if device_id == "master":
            raise ValueError("cannot_revoke_master")
        ts = time.time() if now is None else now
        with self._lock:
            data = self._load_unlocked(ts)
            found = next((d for d in data["devices"] if d.get("id") == device_id), None)
            if found is None:
                raise KeyError(device_id)
            data["devices"] = [d for d in data["devices"] if d.get("id") != device_id]
            self._save_unlocked(data)
            return self._public_device(found, current=False)
