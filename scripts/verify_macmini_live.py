#!/usr/bin/env python3
"""Mac mini L4 live verification suite for Dashboard 1.0 (docs/status.md, Section 10).

SAFETY BOUNDARY (Invariant I1):
  Never run this script on the MacBook development machine. It requires `--on-mac-mini`,
  refuses if `TEAM_FORBID_LIVE_CLAUDE=1`, and refuses hostnames containing `macbook` unless
  explicitly overridden with `--allow-host`.

Modes:
  --mode fake-model   Loopback fake Anthropic Messages SSE server + real local `claude` CLI / SDK
                      end-to-end loop (zero token cost): linked worktree start, resume, streaming,
                      `status_bridge.py` permission/question/wrap_up, native `.jsonl` readback.
  --mode public-net   Tailscale `status --json`, `--reach public` (and optional `--public-origin`),
                      cookie + CSRF write pass, spoofed Origin 403 refusal.
  --mode real-smoke   Single bounded real-model prompt through `status.server` in a throwaway repo.
  --mode all          Runs `fake-model`, `public-net`, and `real-smoke` in sequence.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import teamlib  # noqa: E402
from status.server import build, web  # noqa: E402
from status.server.broker import ApprovalBroker  # noqa: E402
from status.server.sdk_runtime import SDKRuntime  # noqa: E402


def _req(url, method="GET", body=None, headers=None, timeout=30):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    hdrs = dict(headers or {})
    if data is not None:
        hdrs.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8"), dict(resp.headers)
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8"), dict(err.headers)


def _check_machine_guard(args):
    if not args.on_mac_mini:
        sys.stderr.write("Refused: pass --on-mac-mini to confirm you are running on Mac mini (Invariant I1).\n")
        return False
    if os.environ.get("TEAM_FORBID_LIVE_CLAUDE") == "1":
        sys.stderr.write("Refused: TEAM_FORBID_LIVE_CLAUDE=1 is set.\n")
        return False
    host = socket.gethostname()
    if "macbook" in host.lower() and not args.allow_host:
        sys.stderr.write("Refused: hostname %r looks like a MacBook. Run on Mac mini or pass --allow-host.\n" % host)
        return False
    if not shutil.which("claude"):
        sys.stderr.write("Refused: `claude` CLI is not on PATH.\n")
        return False
    return True


def _make_fake_anthropic_server():
    """Minimal loopback Anthropic Messages SSE server for zero-cost deterministic CLI/SDK verification."""

    class FakeAnthropic(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):  # noqa: N802
            payload = b"{}"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(length) if length else b"{}"
            try:
                body = json.loads(raw.decode("utf-8"))
            except ValueError:
                body = {}
            stream = bool(body.get("stream"))
            reply = "FAKE_MODEL_READY"
            model = body.get("model") or "claude-sonnet-4-5"
            if stream:
                events = [
                    ("message_start", {"type": "message_start", "message": {
                        "id": "msg_fake_1", "type": "message", "role": "assistant", "content": [],
                        "model": model, "stop_reason": None,
                        "usage": {"input_tokens": 10, "output_tokens": 1},
                    }}),
                    ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
                    ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": reply}}),
                    ("content_block_stop", {"type": "content_block_stop", "index": 0}),
                    ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 4}}),
                    ("message_stop", {"type": "message_stop"}),
                ]
                payload = "".join("event: %s\ndata: %s\n\n" % (name, json.dumps(data)) for name, data in events).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(payload)
                self.wfile.flush()
                return
            payload = json.dumps({
                "id": "msg_fake_1", "type": "message", "role": "assistant",
                "model": model, "content": [{"type": "text", "text": reply}],
                "stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 4},
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(payload)
            self.wfile.flush()

    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAnthropic)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, "http://127.0.0.1:%d" % server.server_address[1]


def _make_throwaway_project(base):
    """Build a fresh synthetic team project and minimal static page inside `base`."""
    sys.path.insert(0, str(ROOT / "tests"))
    from fixtures import Project
    proj_base = Path(base) / "proj"
    proj_base.mkdir(parents=True, exist_ok=True)
    proj = Project(proj_base)
    build.status_folder(proj.root).mkdir(exist_ok=True)
    page = Path(base) / "page"
    page.mkdir(parents=True, exist_ok=True)
    (page / "index.html").write_text("<!doctype html><title>Team status</title>\n", encoding="utf-8")
    return proj, page


def _wait_for_turn_done(base, sid, cookie, after=0, timeout=45.0):
    deadline = time.monotonic() + timeout
    last = {"events": [], "state": "working", "next_seq": after}
    while time.monotonic() < deadline:
        code, ev_body, _ = _req(
            "%s/api/projects/p1/sessions/%s/events?after=%d" % (base, sid, after),
            headers={"Cookie": cookie},
        )
        assert code == 200, (code, ev_body)
        last = json.loads(ev_body)
        if last.get("state") == "idle" and any(e.get("type") == "turn_done" for e in last.get("events", [])):
            return last
        time.sleep(0.3)
    raise AssertionError("session %s did not finish turn within %.0fs: %r" % (sid, timeout, last))


def verify_fake_model():
    print("[L4/fake-model] Starting loopback Anthropic server + real status.server + claude CLI...")
    fake_api, api_url = _make_fake_anthropic_server()
    old_env = {k: os.environ.get(k) for k in ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", web.HOME)}
    try:
        with tempfile.TemporaryDirectory(prefix="team-l4-fake-") as td:
            tmp = Path(td)
            os.environ["ANTHROPIC_BASE_URL"] = api_url
            os.environ["ANTHROPIC_API_KEY"] = "sk-ant-fake-macmini-verify"
            os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)
            os.environ[web.HOME] = str(tmp / "status_home")

            proj, page = _make_throwaway_project(tmp)
            # Pre-create linked worktree and write local settings so local env overrides any user CC Switch settings
            wt = proj.worktree("developer-s1-t1", "s1/t1-dev")
            local_settings = wt / ".claude" / "settings.local.json"
            local_settings.parent.mkdir(parents=True, exist_ok=True)
            local_settings.write_text(json.dumps({
                "env": {
                    "ANTHROPIC_BASE_URL": api_url,
                    "ANTHROPIC_API_KEY": "sk-ant-fake-macmini-verify",
                    "ANTHROPIC_AUTH_TOKEN": "",
                }
            }, indent=2) + "\n", encoding="utf-8")

            web.Projects().add(proj.root)
            broker = ApprovalBroker()
            runtime = SDKRuntime(broker=broker)
            server = web.serve(port=0, token="l4-secret", ask_github=False, page=page, reach="local", broker=broker, runtime=runtime)
            port = server.server_address[1]
            (Path(os.environ[web.HOME]) / "server.json").write_text(json.dumps({"pid": os.getpid(), "port": port, "reach": "local"}), encoding="utf-8")
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = "http://127.0.0.1:%d" % port
            try:
                code, body, _ = _req(base + "/status.json?k=l4-secret")
                assert code == 200, body
                csrf = json.loads(body)["csrf"]
                cookie = "team_status=l4-secret"
                hdrs = {"Cookie": cookie, "Origin": base, "X-Team-CSRF": csrf}

                # 0. Main folder must be rejected as a session worktree
                bad_code, bad_body, _ = _req(
                    base + "/api/projects/p1/sessions", method="POST", headers=hdrs,
                    body={"role": "developer", "task": "S1-T1", "worktree": str(proj.root), "prompt": "No", "operation_id": "l4-bad-wt"},
                )
                assert bad_code == 400 and "linked worktree" in bad_body, (bad_code, bad_body)

                # 1. Start session in linked worktree with real claude CLI against fake Anthropic server
                code, body, _ = _req(
                    base + "/api/projects/p1/sessions", method="POST", headers=hdrs,
                    body={"role": "developer", "task": "S1-T1", "worktree": str(wt), "prompt": "Say ready", "operation_id": "l4-start-1"},
                )
                assert code == 200, (code, body)
                started = json.loads(body)
                assert not teamlib.is_main_folder(started["worktree"]), "session must run in linked worktree"
                sid = started["session_id"]

                ev1 = _wait_for_turn_done(base, sid, cookie, after=0, timeout=45.0)
                errors1 = [e for e in ev1["events"] if e.get("type") == "error"]
                assert not errors1, "Turn 1 SDK error: %r" % (errors1,)
                text1 = "".join(e.get("text", "") for e in ev1["events"] if e.get("type") == "text_delta")
                assert "FAKE_MODEL_READY" in text1, "Expected FAKE_MODEL_READY in turn 1 output, got: %r (events=%r)" % (text1, ev1["events"])
                print("  turn-1 start & stream OK (%s)" % sid)

                # 2. Resume the same native session on turn 2 (disconnect idle client first to force --resume)
                runtime.reap_idle(now=time.time() + 3600)
                after1 = ev1["next_seq"]
                code, body, _ = _req(
                    base + "/api/projects/p1/sessions/%s/messages" % sid, method="POST", headers=hdrs,
                    body={"operation_id": "l4-msg-2", "text": "Second turn", "queue": True},
                )
                assert code == 200, (code, body)
                ev2 = _wait_for_turn_done(base, sid, cookie, after=after1, timeout=45.0)
                errors2 = [e for e in ev2["events"] if e.get("type") == "error"]
                assert not errors2, "Turn 2 resume SDK error: %r" % (errors2,)
                text2 = "".join(e.get("text", "") for e in ev2["events"] if e.get("type") == "text_delta")
                assert "FAKE_MODEL_READY" in text2, "Expected FAKE_MODEL_READY on resume turn, got: %r" % (text2,)
                print("  turn-2 native --resume OK")

                # 3. Verify status_bridge.py round-trip (PermissionRequest, AskUserQuestion, wrap_up)
                def _resolve_next(decision, answers=None):
                    def worker():
                        for _ in range(100):
                            pending = broker.pending_for_project(proj.root)
                            if pending:
                                _req(
                                    base + "/api/projects/p1/approvals/%s/resolve" % pending[0]["id"],
                                    method="POST", headers=hdrs,
                                    body={"decision": decision, **({"answers": answers} if answers else {})},
                                )
                                return
                            time.sleep(0.05)
                    t = threading.Thread(target=worker)
                    t.start()
                    return t

                t = _resolve_next("allow")
                done = proj.hook(
                    "status_bridge.py",
                    {"hook_event_name": "PermissionRequest", "session_id": sid, "tool_name": "Bash", "tool_input": {"command": "echo ok"}},
                    cwd=wt,
                )
                t.join(timeout=10)
                assert done.returncode == 0 and "allow" in done.stdout, (done.returncode, done.stdout, done.stderr)

                q_input = {"questions": [{"header": "Mode", "question": "Proceed?", "multiSelect": False, "options": [{"label": "Yes", "description": ""}]}]}
                t = _resolve_next("allow", answers={"Proceed?": "Yes"})
                done = proj.hook(
                    "status_bridge.py",
                    {"hook_event_name": "PreToolUse", "session_id": sid, "tool_name": "AskUserQuestion", "tool_input": q_input},
                    cwd=wt,
                )
                t.join(timeout=10)
                assert done.returncode == 0 and "Yes" in done.stdout, (done.returncode, done.stdout, done.stderr)

                t = _resolve_next("allow", answers={"answer": "Continue stage 2"})
                done = proj.hook(
                    "status_bridge.py",
                    {"hook_event_name": "PreToolUse", "session_id": sid, "tool_name": "mcp__ccd_turn__wrap_up", "tool_input": {"recap": "Done", "ask": "Next?"}},
                    cwd=wt,
                )
                t.join(timeout=10)
                assert done.returncode == 2 and "[Author via Dashboard]" in done.stderr, (done.returncode, done.stdout, done.stderr)
                print("  status_bridge.py (PermissionRequest + AskUserQuestion + wrap_up) OK")
                print("[L4/fake-model] PASS")
            finally:
                broker.close()
                runtime.close()
                server.shutdown()
                server.server_close()
    finally:
        fake_api.shutdown()
        fake_api.server_close()
        for k, v in old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def verify_public_net(public_origin=None):
    print("[L4/public-net] Checking Tailscale & `--reach public` contract...")
    ts_ip, ts_dns = web.private_network_address()
    print("  Tailscale Self: ip=%s dns=%s" % (ts_ip, ts_dns))
    if not ts_ip and not public_origin:
        raise RuntimeError("Neither Tailscale IP (100.64/10) nor --public-origin is available on this host")

    old_home = os.environ.get(web.HOME)
    try:
        with tempfile.TemporaryDirectory(prefix="team-l4-public-") as td:
            tmp = Path(td)
            os.environ[web.HOME] = str(tmp / "status_home")
            proj, page = _make_throwaway_project(tmp)
            web.Projects().add(proj.root)
            server = web.serve(port=0, token="pub-secret", ask_github=False, page=page, reach="public", public_origin=public_origin)
            port = server.server_address[1]
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                target = ("http://%s:%d" % (ts_ip, port)) if ts_ip else ("http://127.0.0.1:%d" % port)
                origin = public_origin or target
                assert _req(target + "/status.json")[0] == 403, "missing secret must return 403"
                code, body, hdrs = _req(target + "/status.json?k=pub-secret", headers={"Origin": origin})
                assert code == 200, (code, body)
                data = json.loads(body)
                assert data["can_write"] is True and data["reach"] == "public", data
                csrf = data["csrf"]
                if public_origin and not ts_ip:
                    assert "Secure" in hdrs.get("Set-Cookie", "")

                # Valid write succeeds
                code, body, _ = _req(
                    target + "/api/projects/p1/worker-limit", method="POST", body={"limit": 3},
                    headers={"Cookie": "team_status=pub-secret", "Origin": origin, "X-Team-CSRF": csrf},
                )
                assert code == 200, (code, body)

                # Spoofed Origin is refused with 403
                code, _, _ = _req(
                    target + "/api/projects/p1/worker-limit", method="POST", body={"limit": 2},
                    headers={"Cookie": "team_status=pub-secret", "Origin": "https://evil.example.invalid", "X-Team-CSRF": csrf},
                )
                assert code == 403
                print("[L4/public-net] PASS (%s)" % target)
            finally:
                server.shutdown()
                server.server_close()
    finally:
        if old_home is None:
            os.environ.pop(web.HOME, None)
        else:
            os.environ[web.HOME] = old_home


def verify_real_smoke():
    print("[L4/real-smoke] Running single bounded real-model smoke turn via status.server...")
    old_home = os.environ.get(web.HOME)
    try:
        with tempfile.TemporaryDirectory(prefix="team-l4-smoke-") as td:
            tmp = Path(td)
            os.environ[web.HOME] = str(tmp / "status_home")
            proj, page = _make_throwaway_project(tmp)
            web.Projects().add(proj.root)
            broker = ApprovalBroker()
            runtime = SDKRuntime(broker=broker)
            server = web.serve(port=0, token="smoke-secret", ask_github=False, page=page, reach="local", broker=broker, runtime=runtime)
            port = server.server_address[1]
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = "http://127.0.0.1:%d" % port
            try:
                _, body, _ = _req(base + "/status.json?k=smoke-secret")
                csrf = json.loads(body)["csrf"]
                cookie = "team_status=smoke-secret"
                hdrs = {"Cookie": cookie, "Origin": base, "X-Team-CSRF": csrf}
                code, body, _ = _req(
                    base + "/api/projects/p1/sessions", method="POST", headers=hdrs,
                    body={"role": "developer", "task": "S1-T1", "prompt": "Reply with the exact word READY and nothing else.", "operation_id": "smoke-1"},
                )
                assert code == 200, (code, body)
                sid = json.loads(body)["session_id"]
                ev = _wait_for_turn_done(base, sid, cookie, after=0, timeout=60.0)
                errors = [e for e in ev["events"] if e.get("type") == "error"]
                assert not errors, "real-smoke SDK error: %r" % (errors,)
                text = "".join(e.get("text", "") for e in ev["events"] if e.get("type") == "text_delta")
                print("  real-smoke reply: %r" % text.strip()[:120])

                # Confirm native .jsonl is readable via /messages
                mcode, mbody, _ = _req(base + "/api/projects/p1/sessions/%s/messages" % sid, headers={"Cookie": cookie})
                assert mcode == 200, (mcode, mbody)
                msgs = json.loads(mbody).get("messages") or []
                assert len(msgs) >= 1, "expected native .jsonl messages for %s, got %r" % (sid, mbody)
                print("  native .jsonl readback OK (%d messages)" % len(msgs))
                print("[L4/real-smoke] PASS")
            finally:
                broker.close()
                runtime.close()
                server.shutdown()
                server.server_close()
    finally:
        if old_home is None:
            os.environ.pop(web.HOME, None)
        else:
            os.environ[web.HOME] = old_home


def main(argv=None):
    parser = argparse.ArgumentParser(description="Mac mini L4 live verifier for Dashboard 1.0")
    parser.add_argument("--on-mac-mini", action="store_true", help="Required safety flag confirming Mac mini host")
    parser.add_argument("--allow-host", action="store_true", help="Override hostname macbook check if running on a custom host")
    parser.add_argument("--mode", choices=("fake-model", "public-net", "real-smoke", "all"), default="all")
    parser.add_argument("--public-origin", default=None, help="Optional HTTPS --public-origin to verify in public-net mode")
    args = parser.parse_args(argv)
    if not _check_machine_guard(args):
        return 2
    if args.mode in ("fake-model", "all"):
        verify_fake_model()
    if args.mode in ("public-net", "all"):
        verify_public_net(public_origin=args.public_origin)
    if args.mode in ("real-smoke", "all"):
        verify_real_smoke()
    print("All requested Mac mini L4 checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
