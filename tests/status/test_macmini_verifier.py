"""Offline unit tests for `scripts/verify_macmini_live.py` helpers and safety guards (never executes live `claude`)."""
from __future__ import annotations

import importlib.util
import json
import types
import urllib.request

import spec


def _load_verifier():
    path = spec.ROOT / "scripts" / "verify_macmini_live.py"
    module_spec = importlib.util.spec_from_file_location("verify_macmini_live", path)
    mod = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(mod)
    return mod


def test_machine_guard_blocks_without_flag_or_when_forbidden():
    mod = _load_verifier()
    assert mod._check_machine_guard(types.SimpleNamespace(on_mac_mini=False, allow_host=True)) is False
    # `tests/conftest.py` sets TEAM_FORBID_LIVE_CLAUDE=1 so even with --on-mac-mini it must refuse on MacBook tests
    assert mod._check_machine_guard(types.SimpleNamespace(on_mac_mini=True, allow_host=True)) is False


def test_bus_loop_mode_cli_arg_is_accepted_and_guarded():
    mod = _load_verifier()
    assert callable(mod.verify_bus_loop)
    assert mod.main(["--on-mac-mini", "--mode", "bus-loop"]) == 2
    assert callable(mod.verify_real_bus)
    assert mod.main(["--on-mac-mini", "--mode", "real-bus"]) == 2


def test_make_throwaway_project_creates_directory_and_page(tmp_path):
    mod = _load_verifier()
    proj, page = mod._make_throwaway_project(tmp_path)
    assert proj.root.is_dir() and (proj.root / "team" / "project.json").is_file()
    assert (page / "index.html").is_file()


def test_fake_anthropic_server_handles_streaming_and_non_streaming():
    mod = _load_verifier()
    server, url = mod._make_fake_anthropic_server()
    try:
        # GET returns 200 JSON
        with urllib.request.urlopen(url + "/v1/models", timeout=5) as resp:
            assert resp.status == 200 and json.loads(resp.read().decode("utf-8")) == {}

        # Non-streaming POST
        req = urllib.request.Request(
            url + "/v1/messages",
            data=json.dumps({"model": "claude-sonnet-4-5", "stream": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            assert resp.status == 200 and data["content"][0]["text"] == "FAKE_MODEL_READY"

        # Streaming SSE POST
        req_sse = urllib.request.Request(
            url + "/v1/messages",
            data=json.dumps({"model": "claude-sonnet-4-5", "stream": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_sse, timeout=5) as resp:
            body = resp.read().decode("utf-8")
            assert resp.status == 200 and "text/event-stream" in resp.headers.get("Content-Type", "")
            assert "FAKE_MODEL_READY" in body and "message_stop" in body
    finally:
        server.shutdown()
        server.server_close()
