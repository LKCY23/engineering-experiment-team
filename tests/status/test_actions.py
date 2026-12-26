"""Offline tests for `status/server/actions.py` and shared `tools/authorlib.py` actions (docs/status.md, Section 5.2)."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

import spec
from github import GREEN, FakeGitHub

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402
from status.server import actions, build, web  # noqa: E402


def _fake_gh_runner(pr_data, diff_text="diff --git a/a.py b/a.py\n+hello\n", merged_after=True):
    calls = []
    state = {"merged": False}

    def runner(cmd, cwd=None, capture_output=True, text=True, timeout=60):
        calls.append(list(cmd))
        if cmd[0] == "git":
            return subprocess.run(cmd, cwd=cwd, capture_output=capture_output, text=text, timeout=timeout)
        assert cmd[0] == "gh"
        if cmd[1:3] == ["pr", "view"]:
            if "--json" in cmd and cmd[cmd.index("--json") + 1] == "state":
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"state": "MERGED" if state["merged"] else "OPEN"}), stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(pr_data), stderr="")
        if cmd[1:3] == ["pr", "diff"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=diff_text, stderr="")
        if cmd[1:3] == ["pr", "merge"]:
            if merged_after:
                state["merged"] = True
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if cmd[1:3] in (["pr", "comment"], ["pr", "close"]):
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        raise AssertionError("unexpected gh command: %r" % (cmd,))

    return runner, calls


def test_inspect_pr_diff_truncation_and_reserved_classification(project):
    pr = {
        "number": 55, "title": "Update plan and code", "state": "OPEN", "isDraft": False,
        "headRefOid": "abcdef1234567890", "headRefName": "s1/t2-work", "url": "https://example.invalid/pr/55",
        "body": "Body text",
        "files": [
            {"path": "plan/research-plan.md", "additions": 10, "deletions": 2},
            {"path": "src/model.py", "additions": 5, "deletions": 1},
        ],
        "comments": [{"author": {"login": "reviewer"}, "createdAt": "2026-12-05T00:00:00Z", "body": "Looks good"}],
        "statusCheckRollup": [
            {"name": "project-tests", "conclusion": "SUCCESS"},
            {"name": "project-integrity", "conclusion": "SUCCESS"},
        ],
    }
    runner, _ = _fake_gh_runner(pr, diff_text="+" + ("x" * 200))
    detail = actions.get_pr_detail(project.root, 55, max_bytes=64, run=runner)
    assert detail["number"] == 55 and detail["head_oid"] == "abcdef1234567890"
    assert detail["reserved_classes"] == ["R2"]
    assert detail["checks"] == [
        {"name": "project-tests", "state": "passing"},
        {"name": "project-integrity", "state": "passing"},
    ]
    assert detail["diff_truncated"] is True and "[diff truncated]" in detail["diff"]


def _open_pull(project, monkeypatch, files, checks=GREEN):
    monkeypatch.setenv("PATH", str(project.bin) + os.pathsep + os.environ["PATH"])
    tree = project.worktree("proposal", "s1-rules")
    for name in files:
        project.write(name, "changed\n", tree)
    project.commit("Touch rules", tree)
    project.git("push", "-q", "origin", "s1-rules", cwd=tree)
    hub = FakeGitHub(project)
    return hub, hub.open(56, "s1-rules", "Touch rules", checks=checks)


def test_merge_pr_enforces_head_oid_pinning_and_reserved_confirmation_and_audits(project, tmp_path, monkeypatch):
    monkeypatch.setenv(web.HOME, str(tmp_path / "status_home"))
    projects = web.Projects()
    projects.add(project.root)
    status = web.Status(projects, ask_github=False)
    status.record()
    assert status._record is not None
    hub, head = _open_pull(project, monkeypatch, ["CLAUDE.md"])

    with pytest.raises(ValueError, match="head_oid_mismatch"):
        actions.merge_pr(project.root, 56, "deadbeef", confirm_reserved=True, status=status)
    with pytest.raises(ValueError, match="confirm_reserved_required"):
        actions.merge_pr(project.root, 56, head, confirm_reserved=False, status=status)
    assert hub.merges() == [] and authorlib.approved_pulls(project.root) == {}

    res = actions.merge_pr(project.root, 56, head, confirm_reserved=True, status=status)
    assert res["merged"] is True and res["certified"] is True and res["reserved_classes"] == ["R1"]
    assert status._record is None, "status cache invalidated immediately after merge"
    call, = hub.merges()
    assert "--match-head-commit " + head in call and "--auto" not in call
    entries = authorlib.commands(project.root)
    assert entries[-1]["via"] == "dashboard" and "merge PR 56" in entries[-1]["typed"]


def test_a_renamed_reserved_file_and_a_commit_that_is_not_here_ask_for_the_confirmation(project):
    tree = project.worktree("moved", "moved")
    project.git("mv", "plan/research-plan.md", "src/notes.md", cwd=tree)
    project.commit("a move", tree)
    moved = project.git("rev-parse", "HEAD", cwd=tree)

    def shows(oid):
        return _fake_gh_runner({"number": 58, "title": "x", "state": "OPEN", "headRefOid": oid, "headRefName": "moved", "files": [
            {"path": "src/notes.md", "additions": 0, "deletions": 0}], "comments": [], "statusCheckRollup": GREEN})[0]
    detail = authorlib.inspect_pr(project.root, 58, run=shows(moved))
    assert detail["reserved_classes"] == ["R2"] and detail["judged"] is True
    assert [item["path"] for item in detail["files"]] == ["plan/research-plan.md", "src/notes.md"]
    with pytest.raises(ValueError, match="confirm_reserved_required: PR 58 touches reserved classes"):
        actions.merge_pr(project.root, 58, moved, run=shows(moved))
    assert authorlib.inspect_pr(project.root, 58, run=shows("0" * 40))["judged"] is False
    with pytest.raises(ValueError, match="confirm_reserved_required: the commits of PR 58 could not be fetched"):
        actions.merge_pr(project.root, 58, "0" * 40, run=shows("0" * 40))


def test_the_confirmation_is_asked_for_against_the_default_branch_as_the_remote_has_it(project):
    """This computer's copy is behind: the reserved file came since, and the pull request takes it away again."""
    project.git("rm", "-q", "--ignore-unmatch", "CLAUDE.md")
    project.commit("without it") if project.git("status", "--porcelain") else None
    project.git("push", "-q", "origin", "main")
    behind, tree = project.git("rev-parse", "origin/main"), project.worktree("newer", "newer")
    project.write("CLAUDE.md", "a rule\n", tree)
    project.commit("a rule", tree)
    project.git("push", "-q", "origin", "HEAD:main", cwd=tree)
    project.git("rm", "-q", "CLAUDE.md", cwd=tree)
    project.commit("and away", tree)
    project.git("update-ref", "refs/remotes/origin/main", behind)
    head = project.git("rev-parse", "HEAD", cwd=tree)
    run = _fake_gh_runner({"number": 59, "title": "x", "state": "OPEN", "headRefOid": head, "headRefName": "newer", "files": [{"path": "CLAUDE.md"}],
                           "comments": [], "statusCheckRollup": GREEN})[0]
    detail = authorlib.inspect_pr(project.root, 59, run=run)
    assert detail["reserved_classes"] == ["R1"] and detail["judged"] is True
    with pytest.raises(ValueError, match="confirm_reserved_required"):
        actions.merge_pr(project.root, 59, head, run=run)


def test_merge_pr_keeps_the_approval_while_a_check_runs_and_says_why_it_is_refused(project, monkeypatch):
    hub, head = _open_pull(project, monkeypatch, ["src/model.py"], checks=[])
    res = actions.merge_pr(project.root, 56, head)
    assert res["merged"] is False and res["state"] == "OPEN" and "not merged yet" in res["summary"]
    assert authorlib.approved_pulls(project.root) == {56: head}
    hub.set(56, statusCheckRollup=[dict(GREEN[0], conclusion="FAILURE")] + GREEN[1:])
    with pytest.raises(ValueError, match="not_delivered: PR 56 was not merged: a check has not passed: `project-tests` says failure"):
        actions.merge_pr(project.root, 56, head)
    assert authorlib.approved_pulls(project.root) == {} and hub.merges() == []


def test_comment_pr_and_delegation_approval_and_mode_switch_and_worker_limit(project):
    pr = {"number": 57, "title": "x", "state": "OPEN", "isDraft": False, "headRefOid": "abc", "headRefName": "b",
          "url": "", "body": "", "files": [], "comments": [], "statusCheckRollup": []}
    runner, calls = _fake_gh_runner(pr)
    res = actions.comment_pr(project.root, 57, body="Please add a seed check.", close=True, run=runner)
    assert res == {"number": 57, "commented": True, "closed": True}
    assert any(cmd[1:3] == ["pr", "comment"] for cmd in calls)
    assert any(cmd[1:3] == ["pr", "close"] for cmd in calls)

    # Proposed delegation on main
    delegations = project.read("team/delegations.md") + (
        "\n## G-4 · Stand-in hyperparameter sweeps\n"
        "Kind of decision: hyperparameter sweeps\n"
        "Who decides:      Coordinator\n"
        "Bounds:           max 5 seeds under configs/**\n"
        "Told:             at the close of the stage\n"
        "Given:            2026-12-05\n"
        "Status:           proposed\n"
    )
    project.write("team/delegations.md", delegations)
    project.commit("propose G-4")
    project.git("push", "-q", "origin", "main")

    approved = actions.approve_delegation(project.root, "g-4", run=runner)
    assert approved["gid"] == "G-4" and approved["status"] == "approved"

    # Mode switch: reject R1/R4 in allow_reserved, allow R2/R3, switch autopilot <-> manual with report
    with pytest.raises(ValueError, match="R1"):
        actions.set_mode(project.root, "manual", allowed_reserved=["R1"], run=runner)
    with pytest.raises(ValueError, match="R4"):
        actions.set_mode(project.root, "manual", allowed_reserved=["R4"], run=runner)

    res_auto = actions.set_mode(project.root, "autopilot", end_words="2h", allowed_reserved=["R2", "R3"], run=runner)
    assert res_auto["autopilot"] is True and res_auto["allowed_reserved"] == ["R2", "R3"]
    authorlib.decided(project.root, "A4", "D-10", "Keep five seeds across sweeps", "s1")

    res_manual = actions.set_mode(project.root, "manual", run=runner)
    assert res_manual["autopilot"] is False and res_manual["allowed_reserved"] == ["R2", "R3"]
    assert res_manual["report"] is not None and any("D-10" in line for line in res_manual["report"]["decided"])

    wl = actions.set_worker_limit(project.root, 4)
    assert wl == {"limit": 4}
    mode_rec = build.mode_of(project.root)
    assert mode_rec["allowed_reserved"] == ["R2", "R3"] and mode_rec["worker_limit"] == 4

    # Slash command execution directly via composer
    slash = actions.execute_slash_command(project.root, "/team-worker-parallel 3")
    assert "3" in slash["text"]
    assert all(entry.get("via") == "dashboard" for entry in authorlib.commands(project.root))


def test_project_record_populates_pr_reserved_checks_and_proposed_delegation(project):
    delegations = project.read("team/delegations.md") + (
        "\n## G-4 · Stand-in hyperparameter sweeps\n"
        "Kind of decision: hyperparameter sweeps\n"
        "Who decides:      Coordinator\n"
        "Bounds:           max 5 seeds under configs/**\n"
        "Told:             at the close of the stage\n"
        "Given:            2026-12-05\n"
        "Status:           proposed\n"
    )
    project.write("team/delegations.md", delegations)
    board = project.read("team/board.md").rstrip() + (
        "\n| 1 | 2026-12-05 | Approve delegation G-4 for sweeps | S1-T1 | Coordinator |\n"
    )
    project.write("team/board.md", board)
    project.commit("add proposed G-4 and author-list row")
    project.git("push", "-q", "origin", "main")

    pulls = {
        "team/update-0.18.0": {
            "number": 48,
            "title": "Team: update the Engineering Experiment Team to 0.18.0",
            "state": "OPEN",
            "isDraft": False,
            "headRefName": "team/update-0.18.0",
            "headRefOid": "cafebabe12345678",
            "url": "https://example.invalid/pr/48",
            "body": "",
            "updatedAt": "2026-12-05T10:00:00Z",
            "files": [
                {"path": ".claude/agents/analyst.md", "additions": 2, "deletions": 1},
            ],
            "statusCheckRollup": [
                {"name": "project-tests", "conclusion": "SUCCESS"},
                {"name": "project-integrity", "conclusion": "SUCCESS"},
            ],
        },
    }
    rec = build.project_record(project.root, pulls=pulls, ask_github=False)
    by_id = {item["id"]: item for item in rec["waiting"]}

    pr_item = by_id["pr-48"]
    assert pr_item["head_oid"] == "cafebabe12345678"
    assert pr_item["reserved"] == ["R1"]
    assert pr_item["pr_checks"] == [
        {"name": "project-tests", "state": "passing"},
        {"name": "project-integrity", "state": "passing"},
    ]

    del_item = by_id["list-1"]
    assert del_item["kind"] == "approve"
    assert del_item["delegation"] == {
        "id": "G-4",
        "role": "Coordinator",
        "bounds": "max 5 seeds under configs/**",
        "status": "proposed",
    }
