"""The Coordinator's command as it is run, and what an uncertified task holds back (tools/deliver.py; task workflow, Section 13.7).

Here everything goes through its own process, as in a session: the command guard sees the command, and then the command runs.
"""
import json
import os
import sys

import pytest

import fixtures
import spec
from github import GREEN, FakeGitHub

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402

DELIVER = "python3 .claude/team/deliver.py %d --head %s"


@pytest.fixture
def hub(project):
    project.hub = FakeGitHub(project)
    for task in ("S1-T3", "S1-T4"):
        project.add_task(task)
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    project.tree = project.passed_task("S1-T3")
    project.head_7 = project.hub.open(7, project.branch_of("S1-T3"), "S1-T3: a task", tree=project.tree, task="S1-T3")
    project.records = project.worktree("coordinator", "records")
    fixtures.hold(project.records, "session-C", "coordinator", "records")
    return project


def guard(project, command, session="session-C", cwd=None):
    return project.hook("command_guard.py", {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": session},
                        cwd=cwd or project.records, deployed=True)


def run(project, number=7, head=None, session="session-C"):
    """The command as Claude Code runs it: the guard first, and the command only where that lets it through."""
    head = head or project.hub.head(number)
    seen = guard(project, DELIVER % (number, head), session)
    assert seen.returncode == 0, seen.stderr
    return project.tool("deliver.py", str(number), "--head", head, cwd=project.records, deployed=True)


def audit(project):
    assert guard(project, "python3 .claude/team/deliver.py --audit").returncode == 0
    return project.tool("deliver.py", "--audit", cwd=project.records, deployed=True)


def test_the_command_goes_the_whole_way(hub):
    done = run(hub)
    assert done.returncode == 0, done.stderr
    assert 'PR 7 "S1-T3: a task" is merged at %s' % hub.head_7[:7] in done.stdout and "exactly what was checked" in done.stdout
    again = hub.tool("deliver.py", "7", "--head", hub.head_7, cwd=hub.records, deployed=True)
    assert again.returncode == 2 and "there is no ticket for this delivery" in again.stderr, "a ticket is not used twice"
    assert run(hub, head=hub.head_7).returncode == 0 and len(hub.hub.merges()) == 1, "with a new one it only looks at what landed"
    assert audit(hub).returncode == 0


def test_without_the_guard_there_is_no_delivery(hub):
    done = hub.tool("deliver.py", "7", "--head", hub.head_7, cwd=hub.records, deployed=True)
    assert done.returncode == 2 and "NOT delivered" in done.stderr and "the hooks are not active" in done.stderr
    assert hub.gh_calls() == [], "nothing is asked before the ticket is taken"


def test_the_exit_code_tells_waiting_from_refused(hub):
    hub.hub.set(7, statusCheckRollup=GREEN[1:])
    done = run(hub)
    assert done.returncode == 3 and "Not delivered yet" in done.stderr and "gh pr checks 7 --watch" in done.stderr
    hub.hub.set(7, statusCheckRollup=[dict(GREEN[0], conclusion="FAILURE")] + GREEN[1:])
    done = run(hub)
    assert done.returncode == 2 and "`tests` says failure" in done.stderr and "Nothing was merged" in done.stderr
    assert hub.hub.merges() == []


@pytest.mark.parametrize("arguments", [[], ["7"], ["7", "--head"], ["7", "--head", "abc1234"], ["x", "--head", "a" * 40], ["--audit", "7"]])
def test_a_wrong_call_says_how(hub, arguments):
    done = hub.tool("deliver.py", *arguments, cwd=hub.records, deployed=True)
    assert done.returncode == 1 and "usage: deliver.py" in done.stderr


def uncertified(hub):
    hub.hub.merge_by_hand(7)
    done = audit(hub)
    assert done.returncode == 4 and "- S1-T3, PR 7 at" in done.stdout and "merged by hand" in done.stdout and "/team-approve PR 7" in done.stdout
    return hub


def dependent(hub, *inputs):
    tree = hub.worktree("next", hub.branch_of("S1-T4"))
    hub.write("team/tasks/S1-T4/brief.md", hub.brief("S1-T4").replace("inputs: []", "inputs: [%s]" % ", ".join(inputs)), tree)
    hub.commit("S1-T4: brief", tree)
    return tree


def set_role(hub, role, task, session, tree):
    return guard(hub, "python3 .claude/team/role.py set %s %s" % (role, task), session, tree)


def test_a_task_that_rests_on_an_uncertified_one_is_not_taken_up_until_the_author_accepts_it(hub):
    uncertified(hub)
    tree = dependent(hub, "S1-T3 report-1.md")
    done = set_role(hub, "developer", "S1-T4", "session-D", tree)
    assert done.returncode == 2 and "rests on work that is not certified: S1-T3 (it was merged by hand" in done.stderr
    assert set_role(hub, "reviewer", "S1-T4", "session-R", hub.worktree("review", "a-review")).returncode == 0, "looking at it is open"
    typed = hub.hook("author_command.py", {"hook_event_name": "UserPromptExpansion", "expansion_type": "slash_command",
                                           "command_name": "team-approve", "command_args": "PR 7", "session_id": "session-A"})
    assert typed.returncode == 0 and "is accepted as it landed" in typed.stdout
    assert set_role(hub, "developer", "S1-T4", "session-D", tree).returncode == 0
    assert audit(hub).returncode == 0


def test_a_task_that_no_pull_request_brought_is_accepted_by_its_id(hub):
    hub.write("team/tasks/S1-T4/brief.md", hub.brief("S1-T4"))
    hub.commit("S1-T4: straight to the default branch")
    hub.git("push", "-q", "origin", "HEAD:main")
    done = audit(hub)
    assert done.returncode == 4 and "S1-T4, pushed at" in done.stdout and "`/team-approve S1-T4`" in done.stdout
    typed = hub.hook("author_command.py", {"hook_event_name": "UserPromptExpansion", "expansion_type": "slash_command",
                                           "command_name": "team-approve", "command_args": "S1-T4", "session_id": "session-A"})
    assert typed.returncode == 0 and "is accepted as it landed" in typed.stdout and audit(hub).returncode == 0


def test_other_work_goes_on(hub):
    uncertified(hub)
    tree = dependent(hub, "configs/e1.toml", "S1-T1 report-1.md")
    assert set_role(hub, "developer", "S1-T4", "session-D", tree).returncode == 0


def push_brief(hub, tree):
    return hub.git("push", "-q", "origin", hub.branch_of("S1-T4"), cwd=tree)


def test_a_session_that_is_at_the_task_already_is_told_and_not_thrown_out(hub):
    """It resumes with `role.py set`, which says what happened. Its slot stays, what it has begun it may commit and push, and
    the delivery waits."""
    import slots
    tree = dependent(hub, "S1-T3 report-1.md")
    assert set_role(hub, "developer", "S1-T4", "session-D", tree).returncode == 0
    push_brief(hub, tree)
    uncertified(hub)
    done = set_role(hub, "developer", "S1-T4", "session-D", tree)
    assert done.returncode == 2 and "rests on work that is not certified: S1-T3" in done.stderr
    assert slots.standing(tree, "session-D") is None
    hub.write("src/new.py", "x = 1\n", tree)
    for command in ("git commit -m work", "git push origin " + hub.branch_of("S1-T4")):
        assert guard(hub, command, "session-D", tree).returncode == 0, command


def by_hand(hub):
    """Merged by hand, and nobody has looked: what holds the work back has to look for itself."""
    hub.hub.merge_by_hand(7)
    return hub


def test_a_brief_that_names_uncertified_work_is_neither_committed_nor_pushed(hub):
    """On the Desktop the role is set before there is a brief, so the brief itself is asked."""
    by_hand(hub)
    tree = hub.worktree("next", hub.branch_of("S1-T4"))
    assert set_role(hub, "developer", "S1-T4", "session-D", tree).returncode == 0, "nothing names an input yet"
    body = hub.brief("S1-T4").replace("inputs: []", "inputs: [S1-T3 report-1.md]")
    hub.write("team/tasks/S1-T4/brief.md", body, tree)
    commands = ("git commit -m brief", "git add -A && git commit -m brief", "git -C . commit -am brief")
    for command in commands:
        done = guard(hub, command, "session-D", tree)
        assert done.returncode == 2 and "the brief of S1-T4 is not committed now" in done.stderr and "S1-T3 (it was merged by hand" in done.stderr
    hub.commit("S1-T4: brief", tree)
    done = guard(hub, "git push origin " + hub.branch_of("S1-T4"), "session-D", tree)
    assert done.returncode == 2 and "the brief of S1-T4 is not pushed now" in done.stderr
    delivery_accept(hub)
    assert guard(hub, "git push origin " + hub.branch_of("S1-T4"), "session-D", tree).returncode == 0


def delivery_accept(hub):
    typed = hub.hook("author_command.py", {"hook_event_name": "UserPromptExpansion", "expansion_type": "slash_command",
                                           "command_name": "team-approve", "command_args": "PR 7", "session_id": "session-A"})
    assert typed.returncode == 0 and "is accepted as it landed" in typed.stdout


def test_a_later_brief_that_adds_uncertified_work_is_asked_as_well(hub):
    by_hand(hub)
    tree = dependent(hub)
    fixtures.hold(tree, "session-D", "developer", "S1-T4")
    push_brief(hub, tree)
    assert guard(hub, "git commit -m work", "session-D", tree).returncode == 0
    hub.write("team/tasks/S1-T4/brief-2.md", hub.brief("S1-T4").replace("inputs: []", "inputs: [team/tasks/S1-T3/report-1.md]"), tree)
    done = guard(hub, "git commit -m brief-2", "session-D", tree)
    assert done.returncode == 2 and "S1-T3 (it was merged by hand" in done.stderr


def test_a_brief_that_is_there_already_is_asked_as_its_task_is_taken_up(hub):
    """A fresh session, in a worktree that has the brief, or in one that does not and whose task's branch has it."""
    by_hand(hub)
    tree = dependent(hub, "S1-T3 report-1.md")
    done = set_role(hub, "developer", "S1-T4", "session-D", tree)
    assert done.returncode == 2 and "the task S1-T4 is not taken up now" in done.stderr and "S1-T3 (it was merged by hand" in done.stderr
    push_brief(hub, tree)
    other = hub.worktree("other", "somewhere-else")
    assert not (other / "team/tasks/S1-T4").exists()
    done = set_role(hub, "developer", "S1-T4", "session-E", other)
    assert done.returncode == 2 and "S1-T3 (it was merged by hand" in done.stderr
    assert set_role(hub, "reviewer", "S1-T4", "session-R", other).returncode == 0


def test_the_bus_starts_no_owner_on_a_brief_that_names_uncertified_work(hub):
    from status.server.bus_store import BusStore
    by_hand(hub)
    BusStore().acquire_cli_host(hub.root)
    fixtures.hold(hub.records, "session-C", "coordinator", "records")
    spawn = "python3 .claude/team/bus.py spawn --role %s --task S1-T4 --prompt go"
    assert guard(hub, spawn % "developer").returncode == 0, "nobody has written the brief yet: it is asked as it is committed"
    tree = dependent(hub, "S1-T3 report-1.md")
    push_brief(hub, tree)
    done = guard(hub, spawn % "developer")
    assert done.returncode == 2 and "the task S1-T4 is not taken up now" in done.stderr
    assert guard(hub, spawn % "reviewer").returncode == 0
    fixtures.hold(hub.tree, "session-D", "developer", "S1-T3")
    rotate = "python3 .claude/team/bus.py rotate --slot developer --reason stale"
    assert guard(hub, rotate).returncode == 0 and guard(hub, rotate + " --task S1-T3").returncode == 0, "going on with its own task"
    assert guard(hub, rotate + " --task S1-T4").returncode == 2


def test_what_is_known_counts_where_the_default_branch_cannot_be_looked_at_in_time(hub, monkeypatch):
    import time
    import delivery
    by_hand(hub)
    monkeypatch.setenv("PATH", str(hub.bin) + os.pathsep + os.environ["PATH"])
    with monkeypatch.context() as patch:
        patch.setattr(delivery, "look_over", lambda *_, **__: time.sleep(30))
        began = time.monotonic()
        assert delivery.what_holds(hub.root, ["S1-T3"], seconds=1) == [] and time.monotonic() - began < 10
    assert len(delivery.what_holds(hub.root, ["S1-T3"])) == 1
    with monkeypatch.context() as patch:
        patch.setattr(delivery, "look_over", lambda *_, **__: time.sleep(30))
        assert len(delivery.what_holds(hub.root, ["S1-T3"], seconds=1)) == 1
    assert delivery.what_holds(hub.root, []) == []


def test_a_session_that_the_server_started_is_asked_as_it_takes_the_task_up(hub):
    import teamlib
    uncertified(hub)
    tree = dependent(hub, "S1-T3 report-1.md")
    fixtures.hold(tree, "session-D", "developer", "S1-T4")
    teamlib.drop_marker(tree, "session-D")
    teamlib.write_marker(tree, "session-D", "developer", "S1-T4", by="server")
    done = set_role(hub, "developer", "S1-T4", "session-D", tree)
    assert done.returncode == 2 and "rests on work that is not certified" in done.stderr


def test_a_merge_by_hand_a_minute_ago_holds_the_delivery_that_rests_on_it(hub):
    """No audit has run: the delivery looks for itself."""
    hub.hub.merge_by_hand(7)
    hub.git("fetch", "-q", "origin")
    tree = dependent(hub, "S1-T3 report-1.md")
    hub.write("src/new.py", "x = 1\n", tree)
    hub.commit("S1-T4: the work", tree)
    hub.report("S1-T4", 1, tree)
    hub.review("S1-T4", 1, tree)
    hub.git("push", "-q", "origin", hub.branch_of("S1-T4"), cwd=tree)
    hub.hub.open(8, hub.branch_of("S1-T4"), "S1-T4: a task", tree=tree, task="S1-T4")
    done = run(hub, 8)
    assert done.returncode == 2 and "rests on work that is not certified: S1-T3" in done.stderr


def test_the_coordinator_and_the_page_show_what_is_uncertified(hub, monkeypatch):
    from status.server import actions, build
    uncertified(hub)
    told = hub.hook("mode_line.py", {"hook_event_name": "UserPromptSubmit", "session_id": "session-C"}, cwd=hub.records)
    assert "Uncertified: S1-T3: it was merged by hand" in told.stdout and "/team-approve PR 7" in told.stdout
    shown = [item for item in build.project_record(hub.root, ask_github=False)["waiting"] if item["id"].startswith("uncertified-")]
    assert len(shown) == 1 and shown[0]["task"] == "S1-T3" and shown[0]["where"] == "/team-approve PR 7"
    assert (shown[0]["pr"], shown[0]["ref_pr"], shown[0]["ref_pr_state"]) == (None, 7, "merged") and shown[0]["at"]
    monkeypatch.setenv("PATH", str(hub.bin) + os.pathsep + os.environ["PATH"])
    assert "is accepted as it landed" in actions.execute_slash_command(hub.root, "/team-approve PR 7")["text"]
    assert authorlib.uncertified(hub.root) == {} and authorlib.commands(hub.root)[-1]["via"] == "dashboard"
    with pytest.raises(ValueError, match="use the PR merge sheet"):
        actions.execute_slash_command(hub.root, "/team-approve PR 7")
    assert not [item for item in build.project_record(hub.root, ask_github=False)["waiting"] if item["id"].startswith("uncertified-")]


def test_the_page_looks_before_it_says_that_nothing_waits(hub, monkeypatch):
    from status.server import actions
    monkeypatch.setenv("PATH", str(hub.bin) + os.pathsep + os.environ["PATH"])
    by_hand(hub)
    assert authorlib.uncertified(hub.root) == {}, "no audit has run"
    assert "S1-T3, which landed at" in actions.execute_slash_command(hub.root, "/team-approve PR 7")["text"]
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    hub.bin.joinpath("gh").unlink()
    with pytest.raises(ValueError, match="use the PR merge sheet"):
        actions.execute_slash_command(hub.root, "/team-approve something")


@pytest.mark.parametrize("where", ["page", "another session"])
def test_the_coordinator_is_reminded_until_the_log_names_what_the_author_accepted(hub, monkeypatch, where):
    from status.server import actions
    monkeypatch.setenv("PATH", str(hub.bin) + os.pathsep + os.environ["PATH"])

    def told(session="session-C"):
        return hub.hook("mode_line.py", {"hook_event_name": "UserPromptSubmit", "session_id": session}, cwd=hub.records).stdout
    uncertified(hub)
    if where == "page":
        actions.execute_slash_command(hub.root, "/team-approve PR 7")
    else:
        delivery_accept(hub)
    commit = hub.hub.pull(7)["mergeCommit"]["oid"][:7]
    line = "To log: the author accepted S1-T3 as it landed at %s (PR 7)" % commit
    assert line in told() and line in told(), "it stays until it is done"
    assert "To log" not in told("session-A")
    log = hub.read("plan/decision-log.md", hub.records) + "\n### D-1 · S1-T3 accepted as it landed at %s\n" % commit
    hub.write("plan/decision-log.md", log, hub.records)
    assert "To log" not in told() and authorlib.not_logged(hub.root), "written, and not yet where it stays"
    hub.commit("Records: S1-T3 accepted", hub.records)
    hub.git("push", "-q", "-f", "origin", "HEAD:records", cwd=hub.records)
    hub.git("fetch", "-q", "origin")
    assert "To log" not in told() and authorlib.not_logged(hub.root) == {}


def test_a_record_of_what_landed_that_cannot_be_read_is_told_and_not_taken_for_an_empty_one(hub):
    from status.server import build
    uncertified(hub)
    (authorlib.folder(hub.root) / "delivered.json").write_text("{broken")
    told = hub.hook("mode_line.py", {"hook_event_name": "UserPromptSubmit", "session_id": "session-C"}, cwd=hub.records)
    assert "nobody knows what is certified" in told.stdout and "deliver.py --audit" in told.stdout
    assert "uncertified-unknown" in [item["id"] for item in build.project_record(hub.root, ask_github=False)["waiting"]]
    assert audit(hub).returncode == 4, "read again from the default branch"


@pytest.mark.parametrize("delivery, said", [
    ({"checks": ["project-tests"], "since": ""}, None), ({"checks": [], "since": "a" * 40}, None),
    ([], "`delivery` must be an object"), ({"checks": "tests"}, "`delivery.checks` must be a list of names"),
    ({"checks": ["tests", ""]}, "`delivery.checks` must be a list of names"), ({"since": "v1"}, "`delivery.since` must be a whole commit"),
    ({"check": ["tests"]}, "unknown fields under `delivery`: check"),
])
def test_a_slip_in_the_map_is_found_by_the_check_tool(project, delivery, said):
    import check
    import teamlib
    problems = check.compute_map_problems(teamlib.ProjectMap(json.loads(project.read("team/project.json")) | {"delivery": delivery}, project.root))
    assert problems == [] if said is None else said in problems[0]
