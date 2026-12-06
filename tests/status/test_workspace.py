"""Tests for multi-machine Hub/Peer federation, workspace project management, and HTTPS origin redaction."""
from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

import spec

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
sys.path.insert(0, str(spec.ROOT / "hooks"))
import author_command  # noqa: E402
from status.server import web  # noqa: E402
from status.server.workspace import PeerStore, WorkspaceStore, validate_peer_url  # noqa: E402


def _req(url, method="GET", body=None, headers=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    hdrs = dict(headers or {})
    if data is not None:
        hdrs.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8")), dict(resp.headers)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = {"raw": raw}
        return err.code, parsed, dict(err.headers)


def _start_server(status_home: Path, token: str, page: Path):
    projects = web.Projects(status_home)
    ws = WorkspaceStore(status_home)
    peers = PeerStore(status_home)
    status = web.Status(projects, ask_github=False, workspace=ws, peers=peers, port=0)
    dispatch = web._default_api_dispatch(status)
    server = web.StatusHTTPServer(
        ("127.0.0.1", 0),
        web.handler(status, token, page=page, reach="local", api_dispatch=dispatch),
    )
    status.port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, status, f"http://127.0.0.1:{server.server_address[1]}"


def _auth_headers(base: str, token: str):
    return {
        "Cookie": f"team_status={token}",
        "Origin": base,
        "X-Team-CSRF": web.csrf_token(token),
    }


def test_folder_basename_title_and_workspace_management(project, tmp_path, monkeypatch):
    # Rename project folder label in project.json to short code "tia" while folder name stays distinct
    pmap_path = project.root / "team" / "project.json"
    pmap_data = json.loads(pmap_path.read_text(encoding="utf-8"))
    pmap_data["project_label"] = "tia"
    pmap_path.write_text(json.dumps(pmap_data, indent=2) + "\n", encoding="utf-8")

    home_dir = tmp_path / "hub_home"
    monkeypatch.setenv(web.HOME, str(home_dir))
    web.Projects(home_dir).add(project.root)

    page = tmp_path / "page"
    page.mkdir()
    (page / "index.html").write_text("<!doctype html><title>Team</title>", encoding="utf-8")
    server, status, base = _start_server(home_dir, "hub-secret", page)
    try:
        hdrs = _auth_headers(base, "hub-secret")
        code, data, _ = _req(f"{base}/status.json", headers={"Cookie": "team_status=hub-secret"})
        assert code == 200
        assert len(data["projects"]) == 1
        proj = data["projects"][0]
        assert proj["label"] == "tia"
        assert proj["title"] == project.root.name  # defaults to folder basename, not "tia"
        assert proj["pinned"] is False
        assert proj["archived"] is False

        # Pin & custom rename
        code, res, _ = _req(
            f"{base}/api/workspace/projects/tia",
            method="PATCH",
            body={"title": "IEEE TIA Paper", "pinned": True},
            headers=hdrs,
        )
        assert code == 200 and res["ok"] is True
        code, data, _ = _req(f"{base}/status.json", headers={"Cookie": "team_status=hub-secret"})
        assert data["projects"][0]["title"] == "IEEE TIA Paper"
        assert data["projects"][0]["pinned"] is True

        # Archive automatically unpins
        code, _, _ = _req(
            f"{base}/api/workspace/projects/tia",
            method="PATCH",
            body={"archived": True},
            headers=hdrs,
        )
        assert code == 200
        code, data, _ = _req(f"{base}/status.json", headers={"Cookie": "team_status=hub-secret"})
        assert data["projects"][0]["archived"] is True
        assert data["projects"][0]["pinned"] is False

        # Forget project -> appears in hub discovered_repos for 1-click re-add
        hub_id = data["machines"][0]["id"]
        code, res, _ = _req(
            f"{base}/api/machines/{hub_id}/projects/tia/forget",
            method="POST",
            body={},
            headers=hdrs,
        )
        assert code == 200 and res["ok"] is True
        code, data, _ = _req(f"{base}/status.json", headers={"Cookie": "team_status=hub-secret"})
        assert data["projects"] == []
        discovered = data["machines"][0]["discovered_repos"]
        assert any(item["path"] == str(project.root.resolve()) for item in discovered)

        # Re-add project via machine API
        code, res, _ = _req(
            f"{base}/api/machines/{hub_id}/projects",
            method="POST",
            body={"path": str(project.root), "title": "Restored TIA"},
            headers=hdrs,
        )
        assert code == 200 and res["title"] == "Restored TIA"
        code, data, _ = _req(f"{base}/status.json", headers={"Cookie": "team_status=hub-secret"})
        assert len(data["projects"]) == 1
        assert data["projects"][0]["title"] == "Restored TIA"
    finally:
        server.shutdown()
        server.server_close()


def test_hub_peer_federation_proxy_and_offline_snapshot(project, tmp_path, monkeypatch):
    peer_home = tmp_path / "peer_home"
    hub_home = tmp_path / "hub_home"
    monkeypatch.setenv(web.HOME, str(hub_home))

    page = tmp_path / "page"
    page.mkdir()
    (page / "index.html").write_text("<!doctype html><title>Team</title>", encoding="utf-8")

    # Configure Peer (MacBook) with one project
    web.Projects(peer_home).add(project.root)
    WorkspaceStore(peer_home).set_machine_name("MacBook", machine_id="macbook")
    peer_srv, _, peer_base = _start_server(peer_home, "peer-secret", page)

    # Configure Hub (Mac mini) with zero local projects + MacBook as peer
    WorkspaceStore(hub_home).set_machine_name("Mac mini", machine_id="mac-mini")
    hub_srv, _, hub_base = _start_server(hub_home, "hub-secret", page)

    try:
        # Wrong peer token is rejected on peer
        code, _, _ = _req(f"{peer_base}/status.json", headers={"X-Team-Peer": "wrong-token"})
        assert code == 403

        # Register peer on Hub via /api/nodes
        hdrs = _auth_headers(hub_base, "hub-secret")
        code, res, _ = _req(
            f"{hub_base}/api/nodes",
            method="POST",
            body={"name": "MacBook", "url": peer_base, "token": "peer-secret", "id": "macbook"},
            headers=hdrs,
        )
        assert code == 200
        assert res["probe"]["ok"] is True
        assert isinstance(res["probe"]["rtt_ms"], int)

        # Hub aggregates peer project with composite key `macbook~<label>`
        code, status_data, _ = _req(f"{hub_base}/status.json", headers={"Cookie": "team_status=hub-secret"})
        assert code == 200
        assert [m["name"] for m in status_data["machines"]] == ["Mac mini", "MacBook"]
        assert all(m["online"] for m in status_data["machines"])
        assert len(status_data["projects"]) == 1
        p = status_data["projects"][0]
        assert p["label"].startswith("macbook~")
        assert p["machine_id"] == "macbook"
        assert p["machine_online"] is True

        # Transparent API proxy from Hub -> Peer (`POST /api/projects/macbook~.../worker-limit`)
        comp_label = p["label"]
        code, res, _ = _req(
            f"{hub_base}/api/projects/{comp_label}/worker-limit",
            method="POST",
            body={"limit": 4},
            headers=hdrs,
        )
        assert code == 200
        assert res["limit"] == 4

        # Hub workspace metadata (pin/rename) works on peer projects
        code, res, _ = _req(
            f"{hub_base}/api/workspace/projects/{comp_label}",
            method="PATCH",
            body={"pinned": True, "title": "Peer Project"},
            headers=hdrs,
        )
        assert code == 200 and res["ok"] is True

        # Shut down Peer -> Hub falls back to cached offline snapshot + 409 on writes
        peer_srv.shutdown()
        peer_srv.server_close()
        hub_srv.team_status if hasattr(hub_srv, "team_status") else None
        code, test_res, _ = _req(f"{hub_base}/api/nodes/macbook/test", method="POST", body={}, headers=hdrs)
        assert code == 200 and test_res["ok"] is False and test_res["error"]

        code, offline_status, _ = _req(f"{hub_base}/status.json", headers={"Cookie": "team_status=hub-secret"})
        assert code == 200
        peer_node = next(m for m in offline_status["machines"] if m["id"] == "macbook")
        assert peer_node["online"] is False
        assert peer_node["last_seen"] is not None
        assert len(offline_status["projects"]) == 1
        assert offline_status["projects"][0]["title"] == "Peer Project"
        assert offline_status["projects"][0]["machine_online"] is False

        # Writes to offline peer return 409 machine_offline
        code, err_res, _ = _req(
            f"{hub_base}/api/projects/{comp_label}/worker-limit",
            method="POST",
            body={"limit": 2},
            headers=hdrs,
        )
        assert code == 409 and err_res["error"] == "machine_offline"

        # Rename & remove peer node
        code, rn, _ = _req(f"{hub_base}/api/nodes/macbook", method="PATCH", body={"name": "MacBook Pro"}, headers=hdrs)
        assert code == 200 and rn["name"] == "MacBook Pro"
        code, rm, _ = _req(f"{hub_base}/api/nodes/macbook/remove", method="POST", body={}, headers=hdrs)
        assert code == 200 and rm["removed"] == "macbook"
    finally:
        try:
            peer_srv.shutdown()
            peer_srv.server_close()
        except Exception:  # noqa: BLE001
            pass
        hub_srv.shutdown()
        hub_srv.server_close()


def test_validate_peer_url_rejects_open_internet_http():
    assert validate_peer_url("http://127.0.0.1:18765/") == "http://127.0.0.1:18765"
    assert validate_peer_url("http://100.64.1.2:8765") == "http://100.64.1.2:8765"
    assert validate_peer_url("https://mini.example.ts.net:8443") == "https://mini.example.ts.net:8443"
    for bad in ("http://8.8.8.8:8765", "http://192.168.1.10:8765", "http://127.0.0.1:8765/path", "ftp://127.0.0.1"):
        with pytest.raises(ValueError):
            validate_peer_url(bad)


def test_team_dashboard_redacts_over_https_when_not_explicitly_passed(project, monkeypatch):
    class FakeTyped:
        def __init__(self, root, words=""):
            self.root = root
            self.words = words
            self.pmap = None

    monkeypatch.setattr(author_command.installed, "place", lambda: spec.ROOT)
    monkeypatch.setattr(author_command, "build_page", lambda top: [])

    def fake_page(top, *args):
        if args[0] == "add":
            return 0, ["The status tool is on."]
        if args[0] == "start":
            return 0, [
                "Team status, for 1 project.",
                "  On this computer:          http://127.0.0.1:8766/?k=tok",
                "  Over HTTPS:                https://secret.example.invalid:9443/?k=tok",
            ]
        return 0, []

    monkeypatch.setattr(author_command, "page", fake_page)

    lines_default, _ = author_command.team_dashboard(FakeTyped(project.root, ""))
    assert not any("Over HTTPS:" in line or "secret.example.invalid" in line for line in lines_default)
    assert any("127.0.0.1:8766" in line for line in lines_default)

    lines_explicit, _ = author_command.team_dashboard(FakeTyped(project.root, "--public-origin https://secret.example.invalid:9443"))
    assert any("Over HTTPS:" in line for line in lines_explicit)


def test_symmetric_bidirectional_peering_avoids_recursion_and_duplicates(project, tmp_path, monkeypatch):
    from status.server import build as build_mod

    home_a = tmp_path / "home_a"
    home_b = tmp_path / "home_b"
    monkeypatch.setenv(web.HOME, str(home_a))
    page = tmp_path / "page"
    page.mkdir()
    (page / "index.html").write_text("<!doctype html><title>Team</title>", encoding="utf-8")

    web.Projects(home_a).add(project.root)
    WorkspaceStore(home_a).set_machine_name("MacBook", machine_id="macbook")
    srv_a, _, base_a = _start_server(home_a, "tok-a", page)

    WorkspaceStore(home_b).set_machine_name("Mac mini", machine_id="mac-mini")
    srv_b, _, base_b = _start_server(home_b, "tok-b", page)

    try:
        # Register A -> B and B -> A symmetrically
        PeerStore(home_a).add_or_update("Mac mini", base_b, "tok-b", peer_id="mac-mini")
        PeerStore(home_b).add_or_update("MacBook", base_a, "tok-a", peer_id="macbook")

        code_a, data_a, _ = _req(f"{base_a}/status.json", headers={"Cookie": "team_status=tok-a"})
        code_b, data_b, _ = _req(f"{base_b}/status.json", headers={"Cookie": "team_status=tok-b"})
        assert code_a == 200 and code_b == 200
        assert [m["name"] for m in data_a["machines"]] == ["MacBook", "Mac mini"]
        assert [m["name"] for m in data_b["machines"]] == ["Mac mini", "MacBook"]
        # Exactly 1 project on each side (no recursive macbook~mac-mini~... duplication)
        assert len(data_a["projects"]) == 1 and len(data_b["projects"]) == 1
        assert data_b["projects"][0]["label"].startswith("macbook~")
        assert "~" not in data_a["projects"][0]["label"]

        # Verify build.listed enriches item_no, blocks, open PR promotion, and merged ref_pr
        board = (
            "## For the author\n\n"
            "| No. | Since | What | Blocks | Settle it with |\n"
            "|---|---|---|---|---|\n"
            "| A-32 | 6 Dec 2026 | Records pull request 70 | plan v2.3 | Merge PR 70 or override |\n"
            "| A-33 | 6 Dec 2026 | Orphan commits on branch | Nothing | Delete or keep |\n"
            "| A-34 | 6 Dec 2026 | Open PR 71 needs merge | S2-T1 | Merge PR 71 |\n"
        )
        pulls = build_mod.PullMap(
            by_number={
                70: {"number": 70, "state": "MERGED", "url": "https://example.invalid/pr/70"},
                71: {"number": 71, "state": "OPEN", "url": "https://example.invalid/pr/71", "headRefOid": "abc1234", "statusCheckRollup": []},
            }
        )
        items = build_mod.listed(board, [], 1_800_000_000.0, pulls=pulls)
        by_no = {it["item_no"]: it for it in items}
        assert by_no["A-32"]["ref_pr"] == 70 and by_no["A-32"]["ref_pr_state"] == "merged"
        assert by_no["A-33"]["blocks"] == "Nothing" and by_no["A-33"]["kind"] == "decide"
        assert by_no["A-34"]["kind"] == "merge" and by_no["A-34"]["pr"] == 71 and by_no["A-34"]["head_oid"] == "abc1234"
    finally:
        srv_a.shutdown()
        srv_a.server_close()
        srv_b.shutdown()
        srv_b.server_close()


def test_board_date_only_row_uses_git_commit_timestamp(project):
    import os
    import subprocess
    import time
    from status.server import build as build_mod

    board_file = project.root / "team" / "board.md"
    base_ct = int(project.git("log", "-1", "--format=%ct", "origin/main"))
    now = float(base_ct)
    today_str = time.strftime("%d %b %Y", time.localtime(now)).lstrip("0")
    content = board_file.read_text(encoding="utf-8").rstrip("\n") + "\n"
    if "## For the author" not in content:
        content += "\n## For the author\n\n| No. | Since | What | Blocks | Settle it with |\n|---|---|---|---|---|\n"
    content += f"| A-99 | {today_str} | Decide on fresh item | Nothing | Keep or delete |\n"
    board_file.write_text(content, encoding="utf-8")
    env = dict(os.environ, GIT_AUTHOR_DATE=f"{base_ct} +0000", GIT_COMMITTER_DATE=f"{base_ct} +0000")
    subprocess.run(["git", "-C", str(project.root), "add", "team/board.md"], check=True, env=env)
    subprocess.run(["git", "-C", str(project.root), "commit", "-q", "-m", "Add A-99"], check=True, env=env)

    rec = build_mod.project_record(project.root, now=now + 120, ask_github=False)
    items = [w for w in rec["waiting"] if w.get("item_no") == "A-99"]
    assert len(items) == 1
    at_epoch = build_mod.calendar.timegm(time.strptime(items[0]["at"], "%Y-%m-%dT%H:%M:%SZ"))
    assert at_epoch == base_ct, f"expected exact commit timestamp {base_ct}, got {items[0]['at']} ({at_epoch})"
