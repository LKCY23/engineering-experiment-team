"""Dedicated offline verification of `--reach public` dual topologies, CSRF, Origin and LAN write gates (docs/status.md, Section 10.2)."""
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
import teamlib  # noqa: E402
from status.server import web  # noqa: E402


def _req(url, method="GET", body=None, headers=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    hdrs = dict(headers or {})
    if data is not None:
        hdrs.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8"), dict(resp.headers)
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8"), dict(err.headers)


@pytest.fixture
def live_server(project, tmp_path, monkeypatch):
    monkeypatch.setenv(web.HOME, str(tmp_path / "status_home"))
    web.Projects().add(project.root)
    page = tmp_path / "page"
    page.mkdir()
    (page / "index.html").write_text("<!doctype html><title>Team</title>", encoding="utf-8")

    started = []

    def start(**kwargs):
        server = web.serve(port=0, token="secret-token", ask_github=False, page=page, **kwargs)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        started.append(server)
        return server, "http://127.0.0.1:%d" % server.server_address[1]

    yield start
    for server in started:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("client, dialed, ok", [
    ("100.64.0.1", "100.127.255.254", True),
    ("100.101.102.103", "100.90.1.1", True),
    ("8.8.8.8", "100.90.1.1", False),
    ("8.8.8.8", "8.8.4.4", False),
    ("192.168.1.20", "100.90.1.1", False),
    ("100.101.102.103", "192.168.1.5", False),
])
def test_public_reach_address_matrix(client, dialed, ok):
    assert web.answers("public", client, dialed) is ok


def test_allowed_origins_includes_tailscale_ip_magicdns_and_public_origin():
    fake_ts = lambda: ("100.101.102.103", "macmini.tail123.ts.net")  # noqa: E731
    origins = web.allowed_origins(
        "public", 8765, public_origin="https://status.example.ts.net/",
        lan=lambda: "192.168.1.50", private=fake_ts,
    )
    assert "http://127.0.0.1:8765" in origins
    assert "http://100.101.102.103:8765" in origins
    assert "http://macmini.tail123.ts.net:8765" in origins
    assert "https://status.example.ts.net" in origins
    assert "http://192.168.1.50:8765" in origins


def test_validate_public_origin_requires_https_and_no_path():
    assert web.validate_public_origin("https://desk.example.ts.net/") == "https://desk.example.ts.net"
    assert web.validate_public_origin("https://desk.example.ts.net:8443") == "https://desk.example.ts.net:8443"
    for bad in ("http://desk.example.ts.net", "https://desk.example.ts.net/sub", "https://desk.example.ts.net?a=1", "not-a-url"):
        with pytest.raises(teamlib.TeamError):
            web.validate_public_origin(bad)


def test_public_origin_loopback_proxy_sets_secure_cookie_and_allows_csrf_write(live_server):
    server, base = live_server(reach="public", public_origin="https://mini.example.ts.net")
    code, body, headers = _req(
        base + "/status.json?k=secret-token",
        headers={"Origin": "https://mini.example.ts.net"},
    )
    assert code == 200
    assert "Secure" in headers["Set-Cookie"]
    data = json.loads(body)
    assert data["reach"] == "public" and data["can_write"] is True
    csrf = data["csrf"]

    # Valid Origin + Cookie + CSRF succeeds
    code, body, _ = _req(
        base + "/api/projects/p1/worker-limit",
        method="POST",
        body={"limit": 3},
        headers={
            "Cookie": "team_status=secret-token",
            "Origin": "https://mini.example.ts.net",
            "X-Team-CSRF": csrf,
        },
    )
    assert code == 200 and json.loads(body) == {"limit": 3}

    # Spoofed cross-port Origin is refused with 403
    code, body, _ = _req(
        base + "/api/projects/p1/worker-limit",
        method="POST",
        body={"limit": 2},
        headers={
            "Cookie": "team_status=secret-token",
            "Origin": "https://mini.example.ts.net:9999",
            "X-Team-CSRF": csrf,
        },
    )
    assert code == 403 and json.loads(body)["error"] == "forbidden_origin"

    # Missing or wrong CSRF is refused with 403
    code, body, _ = _req(
        base + "/api/projects/p1/worker-limit",
        method="POST",
        body={"limit": 2},
        headers={
            "Cookie": "team_status=secret-token",
            "Origin": "https://mini.example.ts.net",
            "X-Team-CSRF": "wrong",
        },
    )
    assert code == 403 and json.loads(body)["error"] == "invalid_csrf"

    # Query ?k= without Cookie is refused on POST
    code, body, _ = _req(
        base + "/api/projects/p1/worker-limit?k=secret-token",
        method="POST",
        body={"limit": 2},
        headers={"Origin": "https://mini.example.ts.net", "X-Team-CSRF": csrf},
    )
    assert code == 403 and json.loads(body)["error"] == "auth_required"


def test_lan_is_read_only_by_default_and_writable_with_flag(live_server, monkeypatch):
    # Simulate LAN client arrival
    monkeypatch.setattr(web, "kind_of", lambda addr: "lan")
    _, base_ro = live_server(reach="lan", allow_lan_writes=False, origins_fn=lambda r, p, po: {"http://192.168.1.5:%d" % p})
    code, body, _ = _req(base_ro + "/status.json?k=secret-token")
    assert code == 200
    status_ro = json.loads(body)
    assert status_ro["reach"] == "lan" and status_ro["can_write"] is False

    port_ro = int(base_ro.rsplit(":", 1)[1])
    code, body, _ = _req(
        base_ro + "/api/projects/p1/worker-limit",
        method="POST",
        body={"limit": 4},
        headers={
            "Cookie": "team_status=secret-token",
            "Origin": "http://192.168.1.5:%d" % port_ro,
            "X-Team-CSRF": status_ro["csrf"],
        },
    )
    assert code == 403 and json.loads(body)["error"] == "read_only_lan"

    _, base_rw = live_server(reach="lan", allow_lan_writes=True, origins_fn=lambda r, p, po: {"http://192.168.1.5:%d" % p})
    code, body, _ = _req(base_rw + "/status.json?k=secret-token")
    status_rw = json.loads(body)
    assert status_rw["can_write"] is True
    port_rw = int(base_rw.rsplit(":", 1)[1])
    code, body, _ = _req(
        base_rw + "/api/projects/p1/worker-limit",
        method="POST",
        body={"limit": 4},
        headers={
            "Cookie": "team_status=secret-token",
            "Origin": "http://192.168.1.5:%d" % port_rw,
            "X-Team-CSRF": status_rw["csrf"],
        },
    )
    assert code == 200 and json.loads(body) == {"limit": 4}


def test_internal_wait_requires_loopback_and_bridge_secret(live_server):
    _, base = live_server(reach="local")
    code, body, _ = _req(base + "/api/internal/wait", method="POST", body={"tool_name": "Bash"})
    assert code == 403 and json.loads(body)["error"] == "forbidden_bridge"

    secret = web.bridge_secret()
    code, body, _ = _req(
        base + "/api/internal/wait",
        method="POST",
        body={"tool_name": "Bash", "timeout": 0.1},
        headers={"X-Team-Bridge": secret},
    )
    assert code == 200 and json.loads(body)["decision"] == "fallback_local"


def test_daemon_threads_enabled_and_addresses_include_public_origin():
    assert web.StatusHTTPServer.daemon_threads is True
    found = web.addresses("public", 8765, "tok", lan=lambda: "192.168.1.2",
                          private=lambda: ("100.64.0.9", "box.ts.net"),
                          public_origin="https://box.ts.net")
    assert ("Over HTTPS", "https://box.ts.net/?k=tok", "") in found


def test_tailscale_path_candidates_and_four_state_diagnostics():
    assert "/opt/homebrew/bin/tailscale" in web.TAILSCALE
    assert "/usr/local/bin/tailscale" in web.TAILSCALE
    assert "/Applications/Tailscale.app/Contents/MacOS/Tailscale" in web.TAILSCALE

    # 1. Not installed / daemon absent
    missing = web.addresses("public", 8765, "tok", lan=lambda: None, ask=lambda: None)
    assert missing[2][1] is None
    assert "Tailscale is not installed" in missing[2][2]
    assert "https://tailscale.com/download" in missing[2][2]
    assert "--public-origin" in missing[2][2]

    # 2. Installed but Stopped (even with cached Self.TailscaleIPs)
    stopped_raw = json.dumps({
        "BackendState": "Stopped",
        "Self": {"TailscaleIPs": ["100.107.14.57"], "DNSName": "mini.tail.ts.net."},
    })
    assert web.private_network_address(lambda: stopped_raw) == (None, None)
    stopped = web.addresses("public", 8765, "tok", lan=lambda: None, ask=lambda: stopped_raw)
    assert stopped[2][1] is None
    assert "stopped" in stopped[2][2] and "tailscale up" in stopped[2][2]

    # 3. Installed, NeedsLogin (with AuthURL and without AuthURL)
    login_raw = json.dumps({"BackendState": "NeedsLogin", "AuthURL": "https://login.tailscale.com/a/demo"})
    login = web.addresses("public", 8765, "tok", lan=lambda: None, ask=lambda: login_raw)
    assert login[2][1] is None
    assert "needs sign-in" in login[2][2] and "https://login.tailscale.com/a/demo" in login[2][2]
    assert "needs sign-in" in web.tailscale_note(json.dumps({"BackendState": "NeedsLogin"}))

    # 4. Other transitional state (e.g. Starting)
    starting_raw = json.dumps({"BackendState": "Starting"})
    starting = web.addresses("public", 8765, "tok", lan=lambda: None, ask=lambda: starting_raw)
    assert starting[2][1] is None and "state: Starting" in starting[2][2]

    # 5. Running -> returns live address + MagicDNS note
    running_raw = json.dumps({
        "BackendState": "Running",
        "Self": {"TailscaleIPs": ["100.107.14.57"], "DNSName": "mini.tail.ts.net."},
    })
    running = web.addresses("public", 8765, "tok", lan=lambda: None, ask=lambda: running_raw)
    assert running[2][1] == "http://100.107.14.57:8765/?k=tok"
    assert "mini.tail.ts.net" in running[2][2]
