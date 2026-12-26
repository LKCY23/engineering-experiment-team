"""The status tool: from the recorder's lines to a session's state, the record of a project, and the server (docs/status.md)."""
import json
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import spec

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402
import teamlib  # noqa: E402
from status.server import background, build, events, web  # noqa: E402
from status.server.__main__ import as_start, as_text, main  # noqa: E402

NOW = 1_800_000_000.0


def line(event, ago, session="s1", **fields):
    """One line of the recorder, `ago` seconds before now."""
    return dict({"at": NOW - ago, "event": event, "session": session, "cwd": "/p"}, **fields)


def state(*lines):
    return events.sessions(sorted(lines, key=lambda item: item["at"]), NOW)["s1"]


# --- from events to a session's state ---

def test_a_session_works_from_its_prompt_and_is_idle_from_the_end_of_its_turn():
    assert state(line("SessionStart", 100))["state"] == "idle"
    working = state(line("SessionStart", 100), line("UserPromptSubmit", 90, session_title="Developer · S1-T3"), line("PostToolBatch", 30))
    assert (working["state"], working["since"], working["title"]) == ("working", NOW - 90, "Developer · S1-T3")
    idle = state(line("UserPromptSubmit", 90), line("Stop", 20, text="Done.", background=1))
    assert (idle["state"], idle["since"], idle["text"], idle["background"]) == ("idle", NOW - 20, "Done.", 1)


def test_a_permission_request_waits_for_the_author_until_the_session_goes_on():
    asking = state(line("UserPromptSubmit", 90), line("PermissionRequest", 60, tool_name="Bash"),
                   line("Notification", 54, notification_type="permission_prompt", message="Claude needs your permission"))
    assert (asking["state"], asking["since"], asking["waiting_for"]) == ("waiting", NOW - 60, "A permission: Bash")
    after = state(line("UserPromptSubmit", 90), line("PermissionRequest", 60, tool_name="Bash"), line("PostToolBatch", 40))
    assert (after["state"], after["waiting_for"], after["asks"]) == ("working", None, None)


@pytest.mark.parametrize("kind, waits", [("agent_needs_input", True), ("elicitation_dialog", True),
                                         ("idle_prompt", False), ("auth_success", False)])
def test_only_some_notifications_mean_that_the_session_waits(kind, waits):
    found = state(line("UserPromptSubmit", 90), line("Notification", 30, notification_type=kind))
    assert (found["state"] == "waiting") is waits


def test_a_session_that_was_working_and_gives_no_sign_is_stale_and_an_ended_one_is_ended():
    assert state(line("UserPromptSubmit", 16 * 60))["state"] == "stale"
    assert state(line("UserPromptSubmit", 14 * 60))["state"] == "working"
    assert state(line("UserPromptSubmit", 16 * 60), line("Stop", 15 * 60 + 30))["state"] == "idle", "idle is no silence"
    assert state(line("UserPromptSubmit", 90), line("SessionEnd", 10, reason="other"))["state"] == "ended"
    assert state(line("UserPromptSubmit", 90), line("StopFailure", 10))["state"] == "failed"


def test_workers_are_counted_from_their_start_to_their_end():
    found = state(line("SubagentStart", 50, agent="a1", agent_type="developer"), line("SubagentStart", 40, agent="a2", agent_type="developer"),
                  line("SubagentStop", 30, agent="a1"), line("SubagentStop", 20, agent="zz"))
    assert list(found["workers"]) == ["a2"], "an end without a start is a helper of Claude Code's own"


def test_a_session_whose_turn_ended_while_a_worker_runs_is_still_at_work():
    """Seen in the desktop app: the turn ends with the worker in the background, and begins again when the worker ends."""
    running = state(line("UserPromptSubmit", 90), line("SubagentStart", 60, agent="a1", agent_type="developer"),
                    line("Stop", 50, text="The worker runs in the background.", background=1), line("PostToolBatch", 20, agent="a1"))
    assert (running["state"], running["since"], running["text"]) == ("working", NOW - 50, "The worker runs in the background.")
    done = state(line("UserPromptSubmit", 90), line("SubagentStart", 60, agent="a1", agent_type="developer"),
                 line("Stop", 50, text="x"), line("SubagentStop", 20, agent="a1"))
    assert done["state"] == "idle"


def test_a_worker_that_asks_for_a_permission_makes_its_session_wait():
    asking = state(line("UserPromptSubmit", 90), line("SubagentStart", 60, agent="a1", agent_type="developer"),
                   line("PermissionRequest", 30, agent="a1", tool_name="Bash"))
    assert (asking["state"], asking["waiting_for"]) == ("waiting", "A permission for its worker: Bash")
    assert asking["asks"] == {"what": "permission", "tool": "Bash", "worker": True}
    given = state(line("UserPromptSubmit", 90), line("SubagentStart", 60, agent="a1", agent_type="developer"),
                  line("PermissionRequest", 30, agent="a1", tool_name="Bash"), line("PostToolBatch", 10, agent="a1"))
    assert given["state"] == "working"


def test_the_events_file_is_read_whatever_is_in_it_and_is_trimmed_when_it_grows(tmp_path):
    good = json.dumps(line("Stop", 5))
    (tmp_path / "events.jsonl").write_text("not json\n[1]\n{\"event\": \"Stop\"}\n" + good + "\n", encoding="utf-8")
    assert [item["event"] for item in events.read_events(tmp_path)] == ["Stop"]
    assert events.read_events(tmp_path / "missing") == []
    many = [line("SessionStart", 99999, session="old")] + [line("PostToolBatch", 9000 - index, text="x" * 300) for index in range(4000)]
    (tmp_path / "events.jsonl").write_text("".join(json.dumps(item) + "\n" for item in many), encoding="utf-8")
    assert len(events.read_events(tmp_path)) == 4001
    kept = events.read_events(tmp_path)
    assert len(kept) == events.KEPT_AFTER_TRIM + 2 and kept[0]["session"] == "old", "the first line of each session stays"


# --- the record of a project ---

def turned_on(project):
    folder = build.status_folder(project.root)
    folder.mkdir(exist_ok=True)
    return folder


def write_events(project, *lines):
    path = turned_on(project) / "events.jsonl"
    path.write_text("".join(json.dumps(item) + "\n" for item in sorted(lines, key=lambda item: item["at"])), encoding="utf-8")


@pytest.fixture
def stage(project):
    """A stage with three tasks: one approved, one in work on its branch, one merged; and a plan that names two stages."""
    plan = project.read("plan/research-plan.md")
    project.write("plan/research-plan.md", plan + "\n### Stage 1: the code\n\nText.\n\n### Stage 2: the runs\n")
    project.add_task("S1-T1", state="merged", title="· the core")
    project.add_task("S1-T2", state="in progress", title="· the loader")
    project.add_task("S1-T3", state="approved", title="· the tables", owner="analyst")
    project.commit("stage 1")
    project.git("push", "-q", "origin", "main")
    project.tree = project.start_task("S1-T2")
    return project


def test_the_record_holds_the_stages_of_the_plan_and_the_tasks_of_the_board(stage):
    record = build.project_record(stage.root, now=NOW, pulls={})
    assert (record["v"], record["label"], record["stage"]) == (1, "p1", 1)
    assert record["stages"] == [{"n": 1, "title": "the code", "state": "open"}, {"n": 2, "title": "the runs", "state": "ahead"}]
    tasks = {task["id"]: task for task in record["tasks"]}
    assert (tasks["S1-T1"]["step"], tasks["S1-T3"]["step"], tasks["S1-T3"]["owner"]) == (4, 1, "Analyst")
    assert tasks["S1-T2"]["title"] == "the loader" and tasks["S1-T2"]["branch"] == "s1/t2-work"
    assert (tasks["S1-T2"]["state"], tasks["S1-T2"]["holder"], tasks["S1-T2"]["round"]) == ("in progress", "owner", 1)
    assert record["turned_on"] is False and record["roles"] == [], "nothing is known of the sessions until it is turned on"


def test_a_task_s_folder_counts_before_the_board(stage):
    stage.work("S1-T2", stage.tree)
    stage.inner("S1-T2", 1, stage.tree)
    stage.report("S1-T2", 1, stage.tree)
    task = {task["id"]: task for task in build.project_record(stage.root, now=NOW, pulls={})["tasks"]}["S1-T2"]
    assert (task["state"], task["step"], task["holder"]) == ("handed over", 3, "reviewer"), "the board still says in progress"


def test_pull_requests_give_the_checks_and_what_waits_for_the_author(stage):
    pulls = {
        "s1/t2-work": {"number": 12, "title": "S1-T2: the loader", "headRefName": "s1/t2-work", "state": "OPEN",
                       "url": "https://example.invalid/pull/12", "updatedAt": "2027-01-15T07:59:00Z", "body": "",
                       "headRefOid": stage.git("rev-parse", "HEAD", cwd=stage.tree),
                       "statusCheckRollup": [{"name": "project-tests", "status": "IN_PROGRESS", "conclusion": ""}]},
        "records": {"number": 13, "title": "Records: stage 1", "headRefName": "records", "state": "OPEN", "files": [{"path": "team/board.md"}, {"path": "plan/research-plan.md"}],
                    "url": "https://example.invalid/pull/13", "updatedAt": "2027-01-15T07:00:00Z", "statusCheckRollup": [],
                    "body": "## Records · stage 1\n\nOccasion:        task list for approval\nAsked of you:    approve the task list of stage 1\n"},
        "s1/t9-frozen": {"number": 14, "title": "S1-T9: frozen configurations", "headRefName": "s1/t9-frozen", "state": "OPEN",
                         "files": [{"path": "data/list.csv"}], "url": "u", "updatedAt": "2027-01-15T07:30:00Z", "body": "", "statusCheckRollup": []},
        "old": {"number": 3, "title": "merged long ago", "headRefName": "old", "state": "MERGED", "files": [{"path": "data/list.csv"}]},
    }
    record = build.project_record(stage.root, now=NOW, pulls=pulls)
    task = {task["id"]: task for task in record["tasks"]}["S1-T2"]
    assert (task["pr"], task["checks"], task["pr_url"]) == (12, "running", "https://example.invalid/pull/12")
    assert [(item["kind"], item["pr"], item["task"]) for item in record["waiting"]] == [("merge", 14, "S1-T9"), ("approve", 13, None)]


def an_open_one(stage, tree, files=None, **fields):
    names = files if files is not None else stage.git("diff", "--name-only", "origin/main...HEAD", cwd=tree).split("\n")
    return dict({"number": 9, "title": "x", "state": "OPEN", "headRefName": stage.git("branch", "--show-current", cwd=tree), "url": "u", "body": "",
                 "headRefOid": stage.git("rev-parse", "HEAD", cwd=tree), "files": [{"path": name} for name in names]}, **fields)


def waits(stage, pull):
    found = build.waiting_pulls({pull["headRefName"]: pull}, stage.root, teamlib.ProjectMap.load(stage.root))
    return [(item["where"], item.get("reserved")) for item in found]


def test_what_is_reserved_is_read_from_the_default_branch_and_no_label_is_needed(stage):
    tree = stage.worktree("mine", "my-work")
    stage.write("src/model.py", "VALUE = 9\n", tree)
    stage.commit("code", tree)
    assert waits(stage, an_open_one(stage, tree)) == [], "nobody waits for what changes no reserved path"
    stage.set_map(tree, reserved={})
    stage.write("CLAUDE.md", "mine\n", tree)
    stage.commit("nothing is reserved any more", tree)
    assert waits(stage, an_open_one(stage, tree)) == [("Reserved path", ["R1"])]


def test_a_long_pull_request_is_read_from_git_where_github_cuts_the_list_short(stage):
    tree = stage.worktree("long", "long-work")
    for number in range(100):
        stage.write("src/m%03d.py" % number, "x\n", tree)
    stage.write("tools/z.py", "x\n", tree)
    stage.write("CLAUDE.md", "mine\n", tree)
    stage.commit("much", tree)
    shown = ["src/m%03d.py" % number for number in range(100)]
    assert waits(stage, an_open_one(stage, tree, shown)) == [("Reserved path", ["R1"])]
    unread = an_open_one(stage, tree, shown, headRefOid="0" * 40)
    assert waits(stage, unread) == [("Not read: its commits are not on this computer", None)], "GitHub's list is cut short, and nobody knows of the rest"
    found, = build.waiting_pulls({"long-work": unread}, stage.root, teamlib.ProjectMap.load(stage.root))
    assert found["not_read"] is True


def test_a_reserved_file_that_is_renamed_waits_by_its_old_name_as_well(stage):
    """GitHub's list, and `git diff` with renames, name the new path alone."""
    tree = stage.worktree("renamed", "renamed-work")
    stage.git("mv", "plan/research-plan.md", "src/notes.md", cwd=tree)
    stage.commit("a move", tree)
    pull = an_open_one(stage, tree, ["src/notes.md"])
    assert waits(stage, pull) == [("Reserved path", ["R2"])]
    board = "## For the author\n\n| No. | Since | What | Blocks | Settle it with |\n|---|---|---|---|---|\n| A-1 | 6 Dec 2026 | A move | x | Merge PR 9 |\n"
    row, = build.listed(board, [], NOW, root=stage.root, pmap=teamlib.ProjectMap.load(stage.root), pulls={"renamed-work": pull})
    assert row["reserved"] == ["R2"] and "not_read" not in row


def test_a_sealed_path_and_a_change_of_the_delegations_wait_where_the_map_reserves_neither(stage):
    stage.set_map(sealed=["data/held-out/**"], reserved={"R2": ["plan/research-plan.md"]})
    stage.commit("the map")
    stage.git("push", "-q", "origin", "main")
    tree = stage.worktree("held", "held-work")
    stage.write("data/held-out/day.csv", "1\n", tree)
    stage.commit("held-out data", tree)
    assert waits(stage, an_open_one(stage, tree)) == [("Sealed path", None)]
    given = stage.worktree("given", "records")
    entry = "\n## G-4 · Sweeps\nKind of decision: sweeps\nBounds: five seeds\nStatus: %s\n"
    text = stage.read("team/delegations.md", given)
    stage.write("team/delegations.md", text + entry % "proposed", given)
    stage.commit("proposed", given)
    assert waits(stage, an_open_one(stage, given)) == [], "to propose one needs nobody"
    stage.write("team/delegations.md", text + entry % "in force", given)
    stage.commit("in force", given)
    assert waits(stage, an_open_one(stage, given)) == [("The delegations file", None)]


def pushed_from_another_computer(stage, change):
    """An open pull request whose commit this computer does not have: (its commit, what `gh` lists of it)."""
    other = stage.base / "another computer"
    stage.git("clone", "-q", str(stage.remote), str(other), cwd=stage.base)
    for key, value in (("user.name", "O"), ("user.email", "o@example.invalid")):
        stage.git("config", key, value, cwd=other)
    stage.git("switch", "-q", "-c", "far-work", cwd=other)
    change(other)
    stage.commit("far work", other)
    stage.git("push", "-q", "origin", "far-work", "far-work:refs/pull/9/head", cwd=other)
    head = stage.git("rev-parse", "HEAD", cwd=other)
    assert not teamlib.git_ok(stage.root, "cat-file", "-e", head)
    names = [name for name in stage.git("diff", "--name-only", "origin/main...HEAD", cwd=other).split("\n")]
    return head, {"number": 9, "title": "x", "state": "OPEN", "headRefName": "far-work", "url": "u", "body": "", "headRefOid": head,
                  "files": [{"path": name} for name in names]}


def test_a_commit_from_another_computer_is_fetched_and_moves_no_ref(stage):
    lesson = "### L-reviewer-7 · 2026-12-06 · stage 1 · from S1-T1\nWhen:      always\nDo:        this\nWhy:       that\nStatus:    standing\n"
    path = "team/lessons/reviewer.md"
    head, pull = pushed_from_another_computer(stage, lambda other: stage.write(
        path, stage.read(path, other).replace("## In effect\n", "## In effect\n\n" + lesson, 1), other))
    refs, pmap = stage.git("for-each-ref"), teamlib.ProjectMap.load(stage.root)
    assert waits(stage, pull) == [("Not read: its commits are not on this computer", None)]

    def gh(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps([pull] if "open" in command else []))
    pulls = build.pull_requests(stage.root, run=gh)
    assert [item["where"] for item in build.waiting_pulls(pulls, stage.root, pmap)] == ["A standing lesson"]
    assert teamlib.git_ok(stage.root, "cat-file", "-e", head) and stage.git("for-each-ref") == refs
    assert not (teamlib.common_dir(stage.root) / "FETCH_HEAD").exists() or head not in (teamlib.common_dir(stage.root) / "FETCH_HEAD").read_text()


def test_a_default_branch_that_is_behind_here_hides_nothing(stage):
    """What came to the default branch since the last fetch, and what a pull request takes away or moves again: against the older
    copy here neither is a change."""
    def new_and_reserved(other):
        stage.write("CLAUDE.md", "a rule\n", other)
        stage.write("plan/research-plan_ZH.md", "a translation\n", other)
        stage.commit("rules and a translation", other)
        stage.git("push", "-q", "origin", "HEAD:main", cwd=other)
        stage.git("fetch", "-q", "origin", cwd=other)
        stage.git("rm", "-q", "CLAUDE.md", cwd=other)
        stage.git("mv", "plan/research-plan_ZH.md", "src/notes.md", cwd=other)
    stage.set_map(reserved={"R1": ["CLAUDE.md"], "R2": ["plan/**"]})
    stage.commit("the map")
    stage.git("push", "-q", "origin", "main")
    _, pull = pushed_from_another_computer(stage, new_and_reserved)
    pull["files"] = [{"path": "src/notes.md"}]
    behind = stage.git("rev-parse", "origin/main")

    def gh(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps([dict(pull)] if "open" in command else []))
    pulls = build.pull_requests(stage.root, run=gh)
    item, = build.waiting_pulls(pulls, stage.root, teamlib.ProjectMap.load(stage.root))
    assert item["reserved"] == ["R1", "R2"] and "not_read" not in item and stage.git("rev-parse", "origin/main") == behind
    stage.git("remote", "set-url", "origin", str(stage.base / "nowhere"))
    pulls = build.pull_requests(stage.root, run=gh)
    item, = build.waiting_pulls(pulls, stage.root, teamlib.ProjectMap.load(stage.root))
    assert item["not_read"] is True, "without the remote's own tip nothing is taken for whole"


def test_the_acceptance_of_a_stage_note_and_a_standing_lesson_wait_as_well(stage):
    noted = stage.worktree("noted", "noted")
    stage.write("results/stage-1/NOTE.md", "accepted\n", noted)
    stage.commit("a note", noted)
    assert waits(stage, an_open_one(stage, noted)) == [], "the Analyst's own, on a task's branch"
    assert waits(stage, an_open_one(stage, noted, headRefName="records")) == [("The acceptance of a stage note", None)]
    tree = stage.worktree("notes", "notes")
    lesson = "### L-reviewer-%d · 2026-12-06 · stage 1 · from S1-T1\nWhen:      always\nDo:        this\nWhy:       that\nStatus:    %s\n"
    path = "team/lessons/reviewer.md"
    for status, expected in (("provisional", []), ("standing", [("A standing lesson", None)])):
        text = stage.read(path, tree).replace("## In effect\n", "## In effect\n\n" + lesson % (7 if status == "standing" else 6, status), 1)
        stage.write(path, text, tree)
        stage.commit(status, tree)
        assert waits(stage, an_open_one(stage, tree)) == expected, (status, teamlib.lessons(text))


def test_the_author_s_list_and_the_mode_are_in_the_record(stage):
    record = build.project_record(stage.root, now=NOW, pulls={})
    assert record["mode"] == {"autopilot": False, "since": None, "end": None, "stage": None}
    board = teamlib.show(stage.root, "records", "team/board.md") or stage.read("team/board.md")
    rows = ("\n## For the author\n\n| No. | Since | What | Blocks | Settle it with |\n|---|---|---|---|---|\n"
            "| L-1 | 1 Dec | Four edge cases | S1-T2 | D-325 |\n| L-2 | 1 Dec | Frozen, PR 14 | nothing | /team-approve PR 14 |\n")
    board = board.partition("\n## For the author")[0] + rows
    listed = build.listed(board, [{"pr": 14}], NOW)
    assert [(item["id"], item["kind"], item["title"], item["where"], item["task"]) for item in listed] == [
        ("list-L-1", "decide", "Four edge cases", "D-325", "S1-T2")], "what a pull request shows already is not shown twice"
    assert all(item["at"] and item["at"] < build.iso(NOW) for item in listed), "a day ahead lies in the last year"
    assert build.since_when("2026-12-01 05:53", NOW) and build.since_when("last night", NOW) is None
    assert build.listed("# Task board\n", [], NOW) == [], "a board of an earlier release has no list"
    authorlib.set_mode(stage.root, {"mode": "autopilot", "since": NOW - 600, "end": time.time() + 3600, "last_stage": 3})
    mode = build.mode_of(stage.root)
    assert mode["autopilot"] and mode["stage"] == 3 and mode["since"].endswith("Z") and mode["end"].endswith("Z")
    text = as_text(build.project_record(stage.root, now=NOW, pulls={}), now=NOW)
    assert "Autopilot, for 10m" in text and "to the close of stage 3" in text


@pytest.mark.parametrize("rollup, word", [([{"conclusion": "SUCCESS"}, {"conclusion": "SKIPPED"}], "passing"),
                                          ([{"conclusion": "SUCCESS"}, {"conclusion": "FAILURE"}], "failing"),
                                          ([{"status": "QUEUED", "conclusion": ""}], "running"), ([], None)])
def test_the_checks_of_a_pull_request_in_one_word(rollup, word):
    assert build.checks_of({"statusCheckRollup": rollup}) == word


def test_an_open_pull_request_is_found_however_many_others_there_are(stage):
    asked = []

    def gh(command, **kwargs):
        asked.append(command)
        old = {"number": 3, "headRefName": "records/stage-1", "state": "OPEN", "title": "Task list"}
        if command[command.index("--state") + 1] == "open":
            return subprocess.CompletedProcess(command, 0, stdout=json.dumps([dict(old, files=[{"path": "CLAUDE.md"}], body="", statusCheckRollup=[])]))
        merged = [{"number": number, "headRefName": "s1/t%d" % number, "state": "MERGED"} for number in range(4, 704)]
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps([old] + merged))
    pulls = build.pull_requests(stage.root, run=gh)
    assert len(pulls) == 701 and [item["pr"] for item in build.waiting_pulls(pulls, stage.root, teamlib.ProjectMap.load(stage.root))] == [3]
    assert all(int(command[command.index("--limit") + 1]) >= 10000 for command in asked)
    assert "statusCheckRollup" not in asked[0][-1] and "statusCheckRollup" in asked[1][-1], "the checks of every merged one are not asked for"


def test_github_that_does_not_answer_is_said_and_hides_nothing_else(stage):
    def no_answer(*args, **kwargs):
        raise OSError("no gh here")
    assert build.pull_requests(stage.root, run=no_answer) is None

    def half_an_answer(command, **kwargs):
        return subprocess.CompletedProcess(command, 1 if "open" in command else 0, stdout="[]")
    assert build.pull_requests(stage.root, run=half_an_answer) is None, "without the open ones nothing would seem to wait"
    record = build.project_record(stage.root, now=NOW, pulls=None, ask_github=False)
    assert record["github"]["ok"] is False and len(record["tasks"]) == 3


def test_a_role_is_shown_with_what_its_session_does_and_its_whole_last_message(stage):
    teamlib.write_marker(stage.tree, "s1", "developer", "S1-T2")
    teamlib.write_marker(stage.root, "s2", "coordinator", "records")
    write_events(stage,
                 line("UserPromptSubmit", 600, session_title="Developer · the loader"), line("Stop", 500, text="First line."),
                 line("UserPromptSubmit", 400), line("PermissionRequest", 120, tool_name="Bash"),
                 line("UserPromptSubmit", 300, session="s2"), line("PostToolBatch", 30, session="s2"),
                 line("UserPromptSubmit", 50, session="mine"))
    said = "First line.\n\nThe whole message, with its last paragraph."
    (turned_on(stage) / "last").mkdir()
    (turned_on(stage) / "last" / "s1.txt").write_text(said, encoding="utf-8")
    record = build.project_record(stage.root, now=NOW, pulls={})
    coordinator, developer = record["roles"]
    assert [role["role"] for role in record["roles"]] == ["coordinator", "developer"], "a session that set no role is not shown"
    assert (developer["state"], developer["task"], developer["waiting_for"]) == ("waiting", "S1-T2", "A permission: Bash")
    assert developer["session"] == "Developer · the loader" and developer["last"] == said
    assert (coordinator["state"], coordinator["task"], coordinator["session"]) == ("working", None, "Coordinator · records")
    waits, = record["waiting"]
    assert (waits["kind"], waits["role"], waits["task"]) == ("answer", "developer", "S1-T2")
    assert waits["title"] == "The developer asks for a permission: Bash"
    assert [(item["role"], item["kind"]) for item in record["events"]] == [("developer", "asked"), ("developer", "said")]


def test_a_role_s_newest_live_session_is_the_one_shown_and_a_long_ended_one_is_not(stage):
    teamlib.write_marker(stage.root, "old", "developer", "S1-T1")
    teamlib.write_marker(stage.tree, "new", "developer", "S1-T2")
    teamlib.write_marker(stage.root, "gone", "reviewer", "S1-T1")
    write_events(stage, line("UserPromptSubmit", 5000, session="old"), line("SessionEnd", 4000, session="old"),
                 line("UserPromptSubmit", 200, session="new"),
                 line("UserPromptSubmit", 3 * 86400, session="gone"), line("SessionEnd", 2 * 86400, session="gone"))
    roles = build.project_record(stage.root, now=NOW, pulls={})["roles"]
    assert [(role["role"], role["session_id"], role["task"]) for role in roles] == [("developer", "new", "S1-T2")]


def test_parallel_active_sessions_of_one_role_are_all_shown_while_old_idle_markers_collapse(stage):
    teamlib.write_marker(stage.root, "old-merged", "developer", "S1-T1")
    teamlib.write_marker(stage.tree, "dev-t2", "developer", "S1-T2")
    teamlib.write_marker(stage.root, "dev-t3", "developer", "S1-T3")
    write_events(
        stage,
        line("UserPromptSubmit", 10_000, session="old-merged"),
        line("Stop", 9_900, session="old-merged", text="Done with S1-T1."),
        line("UserPromptSubmit", 300, session="dev-t2"),
        line("Notification", 240, session="dev-t2", notification_type="agent_needs_input"),
        line("UserPromptSubmit", 120, session="dev-t3"),
        line("PostToolBatch", 60, session="dev-t3"),
    )
    record = build.project_record(stage.root, now=NOW, pulls={})
    devs = [(role["role"], role["session_id"], role["task"], role["state"]) for role in record["roles"]]
    assert devs == [
        ("developer", "dev-t3", "S1-T3", "working"),
        ("developer", "dev-t2", "S1-T2", "waiting"),
    ]
    waits, = record["waiting"]
    assert waits["session_id"] == "dev-t2" and waits["task"] == "S1-T2"


def test_workers_of_a_session_are_its_writing_ones_from_the_records_and_its_reading_ones_from_the_events(stage):
    teamlib.write_marker(stage.tree, "s1", "developer", "S1-T2")
    teamlib.write_worker(stage.root, {"agent": "w1", "session": "s1", "worktree": "/x", "branch": "s1/t2-work-w1", "ended": None})
    teamlib.write_worker(stage.root, {"agent": "w0", "session": "s1", "worktree": "/y", "branch": "s1/t2-work-w0", "ended": 5})
    write_events(stage, line("UserPromptSubmit", 90), line("SubagentStart", 60, agent="w1", agent_type="developer"),
                 line("SubagentStart", 50, agent="r1", agent_type="developer"))
    role, = build.project_record(stage.root, now=NOW, pulls={})["roles"]
    assert role["workers"] == [{"id": "w1", "branch": "s1/t2-work-w1", "writes": True}, {"id": "r1", "branch": None, "writes": False}]


# --- the list of projects, the text form and the server ---

@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv(web.HOME, str(tmp_path / "home"))
    return tmp_path / "home"


def test_adding_a_project_turns_the_tool_on_for_it_and_forgetting_takes_it_off_the_list(stage, home, capsys):
    assert main(["add", str(stage.tree)]) == 0, "any folder of the project names it"
    assert web.Projects().folders() == [str(stage.root.resolve())] or web.Projects().folders() == [str(stage.root)]
    assert build.status_folder(stage.root).is_dir()
    assert main(["list"]) == 0 and str(stage.root.name) in capsys.readouterr().out
    assert main(["forget", str(stage.root)]) == 0 and web.Projects().folders() == []
    assert build.status_folder(stage.root).is_dir(), "what was recorded stays until the author removes it"
    assert main(["add", str(home)]) == 2 and "not inside a project of the team" in capsys.readouterr().err


def test_the_text_form_names_what_needs_the_author_the_roles_and_the_tasks(stage):
    teamlib.write_marker(stage.tree, "s1", "developer", "S1-T2")
    write_events(stage, line("UserPromptSubmit", 400), line("PermissionRequest", 120, tool_name="Bash"))
    text = as_text(build.project_record(stage.root, now=NOW, pulls={}), now=NOW)
    for words in ("p1   stage 1, 0 of 2 stages closed", "Needs you: 1", "developer      NEEDS YOU  2m    S1-T2",
                  "In work", "S1-T2   the loader", "Done", "S1-T1   the core"):
        assert words in text, text


@pytest.fixture
def served(stage, home, tmp_path):
    """The server on a free port, with a secret, a built page of one file, and one project on the list."""
    web.Projects().add(stage.root)
    page = tmp_path / "page"
    (page / "assets").mkdir(parents=True)
    (page / "index.html").write_text("<!doctype html><title>Team status</title>", encoding="utf-8")
    (page / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    server = web.serve(port=0, token="secret", ask_github=False, page=page, reach="local")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % server.server_address[1]
    server.shutdown()
    server.server_close()


def get(url, cookie=None):
    request = urllib.request.Request(url, headers={"Cookie": cookie} if cookie else {})
    try:
        with urllib.request.urlopen(request, timeout=10) as answer:
            return answer.status, answer.read().decode("utf-8"), dict(answer.headers)
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8"), dict(error.headers)


def test_the_server_answers_only_with_the_secret_and_then_with_the_records(served):
    assert get(served + "/status.json")[0] == 403 and get(served + "/")[0] == 403
    assert get(served + "/status.json?k=wrong")[0] == 403
    code, body, headers = get(served + "/status.json?k=secret")
    record = json.loads(body)
    assert code == 200 and record["v"] == 1 and [project["label"] for project in record["projects"]] == ["p1"]
    assert headers["Cache-Control"] == "no-store" and "team_status=secret" in headers["Set-Cookie"]
    assert get(served + "/status.json", cookie="team_status=secret")[0] == 200, "the page's later requests carry the cookie"


def test_the_server_serves_the_built_page_and_nothing_outside_it(served):
    assert "<title>Team status</title>" in get(served + "/?k=secret")[1]
    assert get(served + "/assets/app.js?k=secret")[1] == "console.log(1)"
    assert "<title>Team status</title>" in get(served + "/p/p1/roles?k=secret")[1], "the page finds its own screen"
    assert "<title>Team status</title>" in get(served + "/../../etc/passwd?k=secret")[1]


def test_the_server_refuses_mutations_without_cookie_origin_and_csrf(served):
    request = urllib.request.Request(served + "/status.json?k=secret", data=b"{}", method="POST")
    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(request, timeout=10)
    assert refused.value.code == 403


def test_what_happened_is_sent_in_words_and_as_a_code_the_page_can_put_into_a_language():
    found = events.happenings([line("SessionStart", 90), line("SessionStart", 80, source="resume"), line("PermissionRequest", 70, tool_name="Bash"),
                               line("Notification", 60, notification_type="agent_needs_input"), line("Stop", 50, text="Done."),
                               line("StopFailure", 40), line("SubagentStart", 30, agent="a1", agent_type="developer"), line("SessionEnd", 20)])
    assert [(item["code"], item["detail"]) for item in found[::-1]] == [
        ("started", None), ("resumed", None), ("permission", "Bash"), ("question", None), ("said", "Done."), ("error", None), ("worker", None), ("ended", None)]
    assert all(item["text"] for item in found)


def test_the_page_has_a_chinese_word_for_every_role_kind_state_and_happening():
    words = (spec.ROOT / "status" / "ui" / "src" / "words.ts").read_text(encoding="utf-8")

    def keys(name):
        return set(re.findall(r"(?:'([^']+)'|\b(\w+)): '", re.search(r"const %s: Named = \{(.*?)\}" % name, words, re.S).group(1)))
    flat = lambda name: {one or other for one, other in keys(name)}  # noqa: E731
    assert flat("ZH_ROLE") == set(teamlib.ROLES)
    assert flat("ZH_KIND") == flat("EN_KIND") == set(teamlib.KINDS)
    assert flat("ZH_STATE") == set(build.STEP)


@pytest.mark.parametrize("address, kind", [
    ("127.0.0.1", "local"), ("::1", "local"), ("192.168.1.20", "lan"), ("10.3.2.1", "lan"), ("172.20.0.4", "lan"), ("169.254.7.7", "lan"),
    ("100.101.102.103", "public"), ("100.63.0.1", None), ("172.32.0.1", None), ("8.8.8.8", None), ("155.69.1.1", None),
    ("fd7a:115c:a1e0::1", None), ("not an address", None),
])
def test_an_address_is_of_this_computer_of_a_local_network_of_the_private_network_or_of_none(address, kind):
    assert web.kind_of(address) == kind


@pytest.mark.parametrize("reach, client, dialed, answered", [
    ("local", "127.0.0.1", "127.0.0.1", True), ("local", "192.168.1.20", "192.168.1.5", False),
    ("lan", "127.0.0.1", "127.0.0.1", True), ("lan", "192.168.1.20", "192.168.1.5", True), ("lan", "100.101.102.103", "100.90.1.1", False),
    ("public", "192.168.1.20", "192.168.1.5", True), ("public", "100.101.102.103", "100.90.1.1", True),
    ("public", "8.8.8.8", "192.168.1.5", False), ("public", "8.8.8.8", "8.8.4.4", False), ("public", "192.168.1.20", "100.90.1.1", False),
])
def test_each_level_answers_one_kind_of_address_more_and_none_answers_the_open_internet(reach, client, dialed, answered):
    assert web.answers(reach, client, dialed) is answered


def test_a_request_from_an_address_the_level_does_not_allow_gets_no_page_even_with_the_secret(served, monkeypatch):
    assert get(served + "/status.json?k=secret")[0] == 200
    monkeypatch.setattr(web, "kind_of", lambda address: "lan")  # as if the request came over the local network
    code, body, _ = get(served + "/status.json?k=secret")
    assert code == 403 and "does not answer" in body


def test_the_server_listens_beyond_this_computer_only_where_the_level_says_and_never_without_the_secret(home):
    assert (web.host_of("local"), web.host_of("lan"), web.host_of("public")) == ("127.0.0.1", "0.0.0.0", "0.0.0.0")
    assert web.DEFAULT_REACH == "lan"
    for reach in ("lan", "public"):
        with pytest.raises(build.teamlib.TeamError, match="secret"):
            web.serve(port=0, token=None, ask_github=False, reach=reach)


def test_the_start_names_an_address_for_each_way_in(home):
    tailscale = lambda: json.dumps({"Self": {"DNSName": "desk.example.ts.net.", "TailscaleIPs": ["100.101.102.103", "fd7a:115c:a1e0::1"]}})  # noqa: E731
    private = lambda: web.private_network_address(tailscale)  # noqa: E731
    assert web.addresses("local", 8765, "s") == [("On this computer", "http://127.0.0.1:8765/?k=s", "")]
    found = web.addresses("public", 8765, "s", lan=lambda: "192.168.1.5", private=private)
    assert [item[1] for item in found] == ["http://127.0.0.1:8765/?k=s", "http://192.168.1.5:8765/?k=s", "http://100.101.102.103:8765/?k=s"]
    assert "desk.example.ts.net" in found[2][2]
    missing = web.addresses("public", 8765, "s", lan=lambda: None, private=lambda: web.private_network_address(lambda: None))
    assert missing[1][1] is None and missing[2][1] is None and "Tailscale is not installed" in missing[2][2]
    text = as_start("public", 8765, "s", 2, missing)
    assert "for 2 projects" in text and "over the private network" in text and "none: Tailscale is not installed" in text
    assert web.private_network_address(lambda: "not json") == (None, None)


def test_one_project_that_cannot_be_read_does_not_hide_the_others(stage, home, tmp_path):
    web.Projects().save([str(stage.root), str(tmp_path / "gone")])
    projects = web.Status(web.Projects(), ask_github=False).record()["projects"]
    assert [bool(project.get("error")) for project in sorted(projects, key=lambda project: project["label"])] == [True, False]


# --- the page in the background ---

@pytest.fixture
def port(home):
    """A free port, and no server left behind."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        number = probe.getsockname()[1]
    yield number
    background.stop()


def test_the_page_is_started_once_found_again_and_stopped(home, port, capsys):
    assert main(["start", "--port", str(port), "--reach", "local", "--no-github"]) == 0
    first = background.running()
    assert first["port"] == port and "http://127.0.0.1:%d/?k=" % port in capsys.readouterr().out
    assert main(["start", "--no-github"]) == 0
    assert background.running() == first, "the one that runs is found, with its port and reach"
    assert (home / "server.log").stat().st_mode & 0o077 == 0, "it holds the address with the secret"
    assert main(["stop"]) == 0 and background.running() is None and background.answers(port) is None
    assert "stopped" in capsys.readouterr().out
    assert main(["stop"]) == 0 and "No page runs" in capsys.readouterr().out


def test_the_page_of_an_older_version_is_started_again(home, port):
    assert main(["start", "--port", str(port), "--reach", "local", "--no-github"]) == 0
    first = background.running()
    background.state_file().write_text(json.dumps(dict(first, version="0.0.1")), encoding="utf-8")
    assert main(["start", "--no-github"]) == 0
    assert background.running()["pid"] != first["pid"] and background.running()["port"] == port


def test_a_port_that_something_else_uses_is_left_alone(home, port, capsys):
    other = ThreadingHTTPServer(("127.0.0.1", port), type("Other", (BaseHTTPRequestHandler,), {"log_message": lambda *a: None}))
    threading.Thread(target=other.serve_forever, daemon=True).start()
    try:
        assert main(["start", "--port", str(port), "--reach", "local", "--no-github"]) == 2
        assert "in use by another program" in capsys.readouterr().err and background.running() is None
    finally:
        other.shutdown()
        other.server_close()


def test_a_process_number_that_is_not_a_status_server_is_never_ended(home, port):
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        home.mkdir(parents=True, exist_ok=True)
        background.state_file().write_text(json.dumps({"pid": sleeper.pid, "port": port, "reach": "local"}), encoding="utf-8")
        assert background.running() is None and background.stop() is False
        assert sleeper.poll() is None
    finally:
        sleeper.kill()
