"""The team's own work reaches the default branch of a project that holds none of the team's files, by `eet deliver` alone."""
import json

import pytest

from github import GREEN, FakeGitHub

TASK = "S1-T3"
PROJECT_GREEN = [dict(check, name=name) for check, name in zip(GREEN, ("project-tests", "project-integrity"))]


@pytest.fixture
def hub(tmp_path):
    from _plugin import Loaded
    project = Loaded(tmp_path)
    project.set_map(delivery={"checks": ["project-tests", "project-integrity"], "since": ""}, record_format=1)
    project.add_task(TASK)
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    project.hub = FakeGitHub(project)
    project.records = project.worktree("records", "records")
    project.tree = project.passed_task(TASK)
    project.head_7 = project.hub.open(7, project.branch_of(TASK), "S1-T3: a task", tree=project.tree, task=TASK, checks=PROJECT_GREEN)
    assert project.shell("eet role set coordinator records", cwd=project.records)[0] == 0
    return project


def test_the_coordinator_delivers_with_the_project_s_own_checks(hub):
    code, said = hub.shell("eet deliver 7 --head " + hub.head_7, cwd=hub.records)
    assert code == 0, said
    assert len(hub.hub.merges()) == 1 and "--squash" in hub.hub.merges()[0] and hub.head_7 in hub.hub.merges()[0]
    body = hub.git("log", "-1", "--format=%B", "main", cwd=hub.remote)
    assert "project-tests" in body and "Team-Version: " in body
    assert "Every task that was merged was delivered by the team" in hub.shell("eet deliver --audit", cwd=hub.records)[1]


def test_a_check_of_the_project_that_did_not_pass_or_is_missing_stops_it(hub):
    hub.hub.set(7, statusCheckRollup=PROJECT_GREEN[:1])
    code, said = hub.shell("eet deliver 7 --head " + hub.head_7, cwd=hub.records)
    assert code in (2, 3) and "project-integrity" in said and hub.hub.merges() == []


def test_a_task_that_was_merged_by_hand_is_found_from_the_day_the_project_began(hub):
    """There is no commit that brought the team's files: the project map stands in for it."""
    hub.hub.merge_by_hand(7)
    code, said = hub.shell("eet deliver --audit", cwd=hub.records)
    assert code == 4 and TASK in said, said


def test_a_ticket_is_the_guard_s_to_give(hub):
    """Without the hook, as in a session that was resumed without the plugin, the command alone merges nothing."""
    import fixtures
    done = fixtures.run(["bash", "-c", "eet deliver 7 --head " + hub.head_7], hub.records, check=False, env=hub.env())
    assert done.returncode == 2 and "NOT delivered" in done.stderr and hub.hub.merges() == []


def test_the_team_s_own_checks_pass_without_a_lock(hub):
    code, said = hub.shell("eet check", cwd=hub.records)
    assert code == 0 and "11 of 11 passed" in said, said
    code, said = hub.shell("eet check --task " + TASK, cwd=hub.tree)
    assert ".claude/" not in said, json.dumps(said)
