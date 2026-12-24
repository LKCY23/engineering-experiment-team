"""`check.py --records`: the branch `records` starts again once its pull request has merged (issue 25, D-29)."""
from __future__ import annotations

import sys

import pytest

import fixtures
import spec
from _sound import check, failed
from test_check_task import handed_over

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402

LOG = "plan/decision-log.md"
BOARD = "team/board.md"


def entry(number):
    return ("\n### D-%d · 2026-12-01 · a choice · class 1 · decided\nTrigger:    the work\nDecision:   as it was\n"
            "Not taken:  none\nEvidence:   plan/research-plan.md\n" % number)


def record(project, tree, number, state):
    """One commit of records: an entry at the end of the log, and a row of the board rewritten in place."""
    project.write(LOG, project.read(LOG, tree) + entry(number), tree)
    project.set_state("S1-T5", state, cwd=tree)
    return project.commit("Records: D-%d" % number, tree)


@pytest.fixture
def records(project):
    """The Coordinator's worktree: two commits of records, pushed."""
    tree = project.worktree("records", "records")
    project.add_task("S1-T5", cwd=tree)
    project.commit("Records: S1-T5 added", tree)
    record(project, tree, 10, "in progress")  # the template of the log holds an example, D-1
    project.git("push", "-q", "origin", "records", cwd=tree)
    project.tree = tree
    return project


def squash(project, number=1, delete=True):
    """What GitHub does with a records pull request: one commit, and the branch deleted."""
    project.git("fetch", "-q", "origin")
    project.git("merge", "-q", "--squash", "origin/records")
    project.git("commit", "-q", "-m", "Records: stage 1, some records (#%d)" % number)
    project.git("push", "-q", "origin", "main")
    if delete:
        project.git("push", "-q", "origin", "--delete", "records")
    project.git("fetch", "-q", "--prune", "origin", cwd=project.tree)


def commands(output):
    return [line[2:].split("    #")[0].strip() for line in output.split("\n")
            if line.startswith(("  git ", "  python3 "))]


def run(project, output):
    """Run the printed commands, each one first through the command guard, as the Coordinator."""
    fixtures.hold(project.tree, "session-C", "coordinator", "records")
    for command in commands(output):
        done = project.hook("command_guard.py", {"tool_name": "Bash", "session_id": "session-C",
                                                 "tool_input": {"command": command}}, cwd=project.tree)
        assert done.returncode == 0, command + ": " + done.stderr
        if command.startswith("git "):
            project.git(*command.split()[1:], cwd=project.tree)
        else:
            code, said, error = check(project, cwd=project.tree)
            assert code == 0, said + error


def restart(project):
    code, output, error = check(project, "--records", cwd=project.tree)
    assert code == 0, error
    return output


def test_the_conflict_of_issue_25(records):
    squash(records)
    record(records, records.tree, 2, "handed over")
    done = records.git("merge", "--no-edit", "origin/main", cwd=records.tree, check=False)
    assert "CONFLICT" in done and BOARD in done


def test_before_a_merge_the_branch_goes_on_as_it_is(records):
    assert "goes on as it is" in restart(records) and commands(restart(records)) == []


def test_after_a_merge_with_nothing_newer(records):
    squash(records)
    output = restart(records)
    assert "nothing; no commit is newer" in output
    run(records, output)
    assert records.git("diff", "--name-only", "origin/main", cwd=records.tree) == ""
    assert "goes on as it is" in restart(records)


def test_two_records_pull_requests_in_a_row_each_followed_by_a_further_commit(records):
    number = 10
    for state_a, state_b in (("handed over", "in review"), ("changes requested", "in progress")):
        squash(records)
        number += 1
        record(records, records.tree, number, state_a)
        run(records, restart(records))
        assert records.git("rev-list", "--count", "origin/main..records", cwd=records.tree) == "1", "only what is new"
        number += 1
        record(records, records.tree, number, state_b)
        records.git("push", "-q", "origin", "records", cwd=records.tree)
    log = records.read(LOG, records.tree)
    assert [log.count("### D-%d ·" % each) for each in range(10, number + 1)] == [1] * 5


def test_what_a_task_merged_meanwhile_is_kept(records):
    records.write("src/model.py", "VALUE = 9\n")
    records.commit("S1-T9: merged")
    squash(records)
    record(records, records.tree, 2, "handed over")
    run(records, restart(records))
    assert records.read("src/model.py", records.tree) == "VALUE = 9\n"


def test_a_clean_merge_of_the_default_branch_in_between_is_not_replayed(records):
    records.write("src/model.py", "VALUE = 9\n")
    records.commit("S1-T9: merged")
    records.git("push", "-q", "origin", "main")
    records.git("fetch", "-q", "origin", cwd=records.tree)
    output = restart(records)
    assert commands(output) == ["git merge --no-edit origin/main"]
    record(records, records.tree, 2, "handed over")
    records.git("merge", "-q", "--no-edit", "origin/main", cwd=records.tree)
    late = record(records, records.tree, 3, "in review")
    records.git("push", "-q", "origin", "records", cwd=records.tree)
    squash(records)
    last = record(records, records.tree, 4, "changes requested")
    output = restart(records)
    assert late[:12] in output and "git cherry-pick " + last[:12] in commands(output)
    run(records, output)


@pytest.mark.parametrize("newer", [False, True])
def test_where_the_old_branch_is_still_on_the_remote_it_is_deleted_and_never_forced(records, newer):
    squash(records, delete=False)
    record(records, records.tree, 2, "handed over")
    if newer:
        records.git("push", "-q", "origin", "records", cwd=records.tree)
    output = restart(records)
    assert "git push origin --delete records" in commands(output) and "Only when no" in output
    assert "force" not in output
    run(records, output)


def test_a_record_that_someone_else_changed_in_the_merge_stops_it(records):
    records.git("fetch", "-q", "origin")
    records.git("merge", "-q", "--squash", "origin/records")
    records.write(BOARD, records.read(BOARD).replace("in progress", "blocked"))
    records.commit("Records: stage 1, edited before the merge (#1)")
    records.git("push", "-q", "origin", "main")
    records.git("fetch", "-q", "origin", cwd=records.tree)
    head = records.head(records.tree)
    code, _, error = check(records, "--records", cwd=records.tree)
    assert code == 2 and BOARD in error and "tell the author" in error
    assert records.head(records.tree) == head


def test_a_record_that_someone_else_changed_after_the_merge_makes_the_replay_conflict_and_there_is_a_way_back(records):
    squash(records)
    records.write(BOARD, records.read(BOARD).replace("in progress", "blocked"))
    records.commit("the author stops the task")
    records.git("push", "-q", "origin", "main")
    records.git("fetch", "-q", "origin", cwd=records.tree)
    record(records, records.tree, 2, "handed over")
    old = records.git("rev-parse", "records", cwd=records.tree)
    output = restart(records)
    steps = commands(output)
    records.git(*steps[0].split()[1:], cwd=records.tree)
    assert "CONFLICT" in records.git(*steps[1].split()[1:], cwd=records.tree, check=False)
    assert teamlib.unfinished(records.tree) == "cherry-pick"
    records.git("cherry-pick", "--abort", cwd=records.tree)
    back = [line for line in output.split("\n") if line.startswith("Way back:")][0].split("git ")[1]
    records.git(*back.split(), cwd=records.tree)
    assert records.git("rev-parse", "records", cwd=records.tree) == old


def test_a_merge_with_changes_of_its_own_is_not_lost_in_a_replay(records):
    squash(records)
    record(records, records.tree, 2, "handed over")
    records.git("switch", "-q", "-c", "side", "records~1", cwd=records.tree)
    records.write(BOARD, records.read(BOARD, records.tree).replace("in progress", "blocked"), records.tree)
    records.commit("a side", records.tree)
    records.git("switch", "-q", "records", cwd=records.tree)
    records.git("merge", "--no-edit", "side", cwd=records.tree, check=False)
    records.git("checkout", "--ours", BOARD, cwd=records.tree)
    records.write(BOARD, records.read(BOARD, records.tree).replace("handed over", "in review"), records.tree)
    records.commit("a merge with a change of its own", records.tree)
    code, _, error = check(records, "--records", cwd=records.tree)
    assert code == 2 and "holds changes of its own" in error


def test_commits_on_the_remote_that_are_not_here_stop_it(records):
    squash(records, delete=False)
    other = records.worktree("other", "other", start="origin/records")
    records.write("team/requests/note.txt", "x\n", other)
    records.commit("from elsewhere", other)
    records.git("push", "-q", "origin", "HEAD:records", cwd=other)
    records.git("fetch", "-q", "origin", cwd=records.tree)
    code, _, error = check(records, "--records", cwd=records.tree)
    assert code == 2 and "holds commits that this worktree does not have" in error


def test_it_is_run_on_records_with_everything_committed(records):
    code, _, error = check(records, "--records")
    assert code == 2 and "on the branch `records`" in error
    records.write(BOARD, records.read(BOARD, records.tree) + "\n", records.tree)
    code, _, error = check(records, "--records", cwd=records.tree)
    assert code == 2 and "not committed" in error


# --- an unfinished merge ---

def half_merged(records):
    squash(records)
    record(records, records.tree, 2, "handed over")
    records.git("merge", "--no-edit", "origin/main", cwd=records.tree, check=False)
    return records.tree


@pytest.mark.parametrize("options", [[], ["--records"], ["--leave"], ["--ci"], ["--task", "S1-T5"]])
def test_nothing_is_checked_while_a_merge_is_unfinished(records, options):
    code, _, error = check(records, *options, cwd=half_merged(records))
    assert code == 2 and "a merge is unfinished" in error and "git merge --abort" in error


def test_the_lessons_are_still_printed(records):
    assert check(records, "--lessons", "reviewer", cwd=half_merged(records))[0] == 0


def test_no_role_pushes_while_a_merge_is_unfinished(records):
    tree = half_merged(records)
    push = {"tool_name": "Bash", "session_id": "session-C", "tool_input": {"command": "git push origin records"}}
    assert records.hook("command_guard.py", push, cwd=tree).returncode == 0, "a session outside the team is left alone"
    fixtures.hold(tree, "session-C", "coordinator", "records")
    done = records.hook("command_guard.py", push, cwd=tree)
    assert done.returncode == 2 and "a merge is unfinished" in done.stderr
    records.git("merge", "--abort", cwd=tree)
    assert records.hook("command_guard.py", push, cwd=tree).returncode == 0


def test_a_task_s_worktree_with_a_finished_merge_is_checked_as_before(project):
    tree = handed_over(project)
    assert teamlib.unfinished(tree) is None
    assert 5 not in failed(check(project, cwd=tree)[1])
