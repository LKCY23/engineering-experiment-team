"""Tests for mobile QR + 6-digit device pairing, per-device sessions, revocation, and CLI `pair`."""
from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.request

import pytest

import spec

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
from status.server import web  # noqa: E402
from status.server.__main__ import main  # noqa: E402
from status.server.pairing import PairingStore, parse_device_ua  # noqa: E402


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect())


def _req(url, method="GET", body=None, headers=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    hdrs = dict(headers or {})
    if data is not None:
        hdrs.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with _OPENER.open(request, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8"), dict(resp.headers)
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8"), dict(err.headers)


def _cookie_token(headers: dict) -> str:
    raw = headers.get("Set-Cookie") or headers.get("set-cookie") or ""
    assert raw.startswith("team_status="), raw
    return raw.split("=", 1)[1].split(";", 1)[0]


@pytest.fixture
def live_server(project, tmp_path, monkeypatch):
    monkeypatch.setenv(web.HOME, str(tmp_path / "status_home"))
    web.Projects().add(project.root)
    page = tmp_path / "page"
    (page / "assets").mkdir(parents=True)
    (page / "index.html").write_text("<!doctype html><title>Team status</title>", encoding="utf-8")
    (page / "assets" / "app.js").write_text("console.log('ui')", encoding="utf-8")

    started = []

    def start(**kwargs):
        server = web.serve(port=0, token="master-secret", ask_github=False, page=page, **kwargs)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        started.append(server)
        return server, "http://127.0.0.1:%d" % server.server_address[1]

    yield start
    for server in started:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("ua, expected", [
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1", ("iPhone · Safari", "phone")),
    ("Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36", ("Android · Chrome", "phone")),
    ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36", ("Mac · Chrome", "computer")),
    ("", ("Device", "phone")),
])
def test_parse_device_ua(ua, expected):
    assert parse_device_ua(ua) == expected


def test_unauthenticated_root_returns_403_html_and_assets_are_served(live_server):
    _, base = live_server(reach="local")
    code, body, headers = _req(base + "/")
    assert code == 403
    assert "text/html" in headers["Content-Type"]
    assert "<title>Team status</title>" in body

    code, body, _ = _req(base + "/assets/app.js")
    assert code == 200 and body == "console.log('ui')"

    code, _, _ = _req(base + "/status.json")
    assert code == 403
    code, _, _ = _req(base + "/api/devices")
    assert code == 403


def test_qr_scan_one_time_pairing_and_device_revocation(live_server):
    _, base = live_server(reach="public", public_origin="https://120.25.223.44:9443")

    # Master fetches /status.json and /api/devices
    code, body, _ = _req(base + "/status.json?k=master-secret")
    assert code == 200
    master_status = json.loads(body)
    assert master_status["device_count"] == 1
    master_csrf = master_status["csrf"]

    code, body, _ = _req(base + "/api/devices", headers={"Cookie": "team_status=master-secret"})
    assert code == 200
    info = json.loads(body)
    assert info["routes"][0]["id"] == "https" and info["routes"][0]["origin"] == "https://120.25.223.44:9443"
    ticket = info["ticket"]["ticket"]
    assert len(info["ticket"]["code"]) == 6

    # Phone scans QR over HTTPS reverse proxy -> 303 + Secure HttpOnly 90-day cookie
    iphone_ua = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Version/18.0 Mobile Safari/604.1"
    code, _, headers = _req(
        base + f"/pair?c={ticket}",
        headers={"Host": "120.25.223.44:9443", "X-Forwarded-Proto": "https", "User-Agent": iphone_ua},
    )
    assert code == 303
    assert headers["Location"] == "/?paired=1"
    set_cookie = headers["Set-Cookie"]
    assert "HttpOnly" in set_cookie and "Secure" in set_cookie and "Max-Age=7776000" in set_cookie
    phone_token = _cookie_token(headers)
    assert phone_token != "master-secret"

    # Replaying the exact same QR ticket fails -> 303 to /?pair_error=expired
    code, _, headers = _req(base + f"/pair?c={ticket}")
    assert code == 303 and headers["Location"] == "/?pair_error=expired"

    # Phone authenticates with its independent device token & gets its own CSRF token
    code, body, _ = _req(
        base + "/status.json",
        headers={"Cookie": f"team_status={phone_token}", "Host": "120.25.223.44:9443", "X-Forwarded-Proto": "https"},
    )
    assert code == 200
    phone_status = json.loads(body)
    assert phone_status["device_count"] == 2
    assert phone_status["reach"] == "public" and phone_status["can_write"] is True
    phone_csrf = phone_status["csrf"]
    assert phone_csrf != master_csrf

    # Phone can mutate using its own CSRF token, and fails if using master's CSRF
    code, body, _ = _req(
        base + "/api/projects/p1/worker-limit",
        method="POST", body={"limit": 3},
        headers={"Cookie": f"team_status={phone_token}", "Origin": "https://120.25.223.44:9443", "X-Team-CSRF": master_csrf},
    )
    assert code == 403 and json.loads(body)["error"] == "invalid_csrf"

    code, body, _ = _req(
        base + "/api/projects/p1/worker-limit",
        method="POST", body={"limit": 3},
        headers={"Cookie": f"team_status={phone_token}", "Origin": "https://120.25.223.44:9443", "X-Team-CSRF": phone_csrf},
    )
    assert code == 200 and json.loads(body) == {"limit": 3}

    # Master sees the paired iPhone in /api/devices (with last_paired_name) and revokes it
    code, body, _ = _req(base + "/api/devices", headers={"Cookie": "team_status=master-secret"})
    devices_info = json.loads(body)
    assert devices_info["last_paired_name"] == "iPhone · Safari"
    phone_dev = next(d for d in devices_info["devices"] if d["id"] != "master")
    assert phone_dev["name"] == "iPhone · Safari" and phone_dev["via"] == "https"

    # Cannot revoke master
    code, body, _ = _req(
        base + "/api/devices/master/revoke",
        method="POST", body={},
        headers={"Cookie": "team_status=master-secret", "Origin": base, "X-Team-CSRF": master_csrf},
    )
    assert code == 400

    # Revoke the iPhone -> immediate 403 on phone's next request, master stays valid
    code, body, _ = _req(
        base + f"/api/devices/{phone_dev['id']}/revoke",
        method="POST", body={},
        headers={"Cookie": "team_status=master-secret", "Origin": base, "X-Team-CSRF": master_csrf},
    )
    assert code == 200 and json.loads(body)["revoked"] == phone_dev["id"]

    code, _, _ = _req(base + "/status.json", headers={"Cookie": f"team_status={phone_token}"})
    assert code == 403
    code, body, _ = _req(base + "/status.json", headers={"Cookie": "team_status=master-secret"})
    assert code == 200 and json.loads(body)["device_count"] == 1


def test_six_digit_otp_verify_origin_gate_lockout_and_cli_pair(live_server, capsys):
    _, base = live_server(reach="public", public_origin="https://120.25.223.44:9443")

    # Mint via CLI `status.server pair` -> server reads the same persisted devices.json ticket!
    assert main(["pair"]) == 0
    out = capsys.readouterr().out
    assert "One-time pairing code" in out
    store = PairingStore()
    active_code = store.get_or_mint_ticket()["code"]

    # Spoofed Origin is refused on /api/pair/verify
    code, body, _ = _req(
        base + "/api/pair/verify",
        method="POST", body={"code": active_code},
        headers={"Origin": "https://evil.example"},
    )
    assert code == 403 and json.loads(body)["error"] == "forbidden_origin"

    # 5 wrong attempts invalidate the ticket
    for remaining in (4, 3, 2, 1, 0):
        code, body, _ = _req(
            base + "/api/pair/verify",
            method="POST", body={"code": "000000"},
            headers={"Origin": "https://120.25.223.44:9443"},
        )
        assert code == 403 and json.loads(body)["attempts_left"] == remaining

    # Even the previously valid code is now rejected because the ticket was destroyed
    code, body, _ = _req(
        base + "/api/pair/verify",
        method="POST", body={"code": active_code},
        headers={"Origin": "https://120.25.223.44:9443"},
    )
    assert code == 403 and json.loads(body)["error"] == "expired"

    # Mint fresh ticket via POST /api/pair/new and redeem via POST /api/pair/verify
    _, status_body, _ = _req(base + "/status.json?k=master-secret")
    master_csrf = json.loads(status_body)["csrf"]
    code, body, _ = _req(
        base + "/api/pair/new",
        method="POST", body={},
        headers={"Cookie": "team_status=master-secret", "Origin": base, "X-Team-CSRF": master_csrf},
    )
    assert code == 200
    fresh_code = json.loads(body)["ticket"]["code"]

    code, body, headers = _req(
        base + "/api/pair/verify",
        method="POST", body={"code": f"{fresh_code[:3]} {fresh_code[3:]}"},
        headers={"Origin": "https://120.25.223.44:9443", "User-Agent": "Mozilla/5.0 (iPhone) Safari/604.1"},
    )
    assert code == 200 and json.loads(body)["ok"] is True
    assert "Secure" in headers["Set-Cookie"]
    dev_token = _cookie_token(headers)
    assert _req(base + "/status.json", headers={"Cookie": f"team_status={dev_token}"})[0] == 200
