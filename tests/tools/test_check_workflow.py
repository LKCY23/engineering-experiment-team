"""P2-8: the workflow commands of `check.py`: --leave, --launch,
--reserved-merges, --learning-report and --request with --issue-body.

Each command has a project in which it succeeds, and one for each way it must fail.
"""
from __future__ import annotations

import json
import re
import sys

import pytest

import _skills_examples
import _sound
import spec
from _sound import check, failed
from fixtures import Project
from test_check_task import TITLE, body_of, handed_over

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402


def only(output, number):
    assert failed(output) == [number], output


# ---------------------------------------------------------------------------
# --leave


def leave(project, tree, *args):
    return check(project, "--leave", *args, cwd=tree)


def pushed(project):
    tree = handed_over(project)
    project.git("push", "-q", cwd=tree)
    return tree


def test_leave_a_worktree_that_holds_nothing_passes(project):
    tree = pushed(project)
    code, output, _ = leave(project, tree)
    assert code == 0, output
    assert "6 of 6 passed" in output


def test_leave_the_checks_are_those_of_the_design(project):
    rows = spec.table(spec.section(spec.document("task-workflow.md"), "12.6 The leave check"), "#")
    _, output, _ = leave(project, pushed(project))
    assert re.findall(r"^  \[x\] +(\d+)  (.*)$", output, re.M) == [(number, text) for number, text in rows]


def test_leave_1_an_uncommitted_change_and_an_untracked_file(project):
    tree = pushed(project)
    project.write("src/model.py", "VALUE = 5\n", tree)
    project.write("src/new.py", "X = 1\n", tree)
    code, output, _ = leave(project, tree)
    assert code == 2
    only(output, 1)
    assert "src/model.py" in output and "src/new.py" in output


def test_leave_1_a_file_that_git_ignores_is_disposable(project):
    tree = pushed(project)
    project.write(".scratch/try.txt", "x\n", tree)
    assert leave(project, tree)[0] == 0


def test_leave_2_a_commit_that_is_not_on_the_remote(project):
    tree = pushed(project)
    project.work("S1-T2", tree, text="VALUE = 6\n")
    _, output, _ = leave(project, tree)
    only(output, 2)
    assert "1 commits of this checkout are on no branch of the remote" in output


def merged_and_deleted(project):
    """A task passed and merged by squash; GitHub has deleted its branch, and the owner has fetched."""
    tree = handed_over(project)
    project.review("S1-T2", 1, tree)
    project.git("push", "-q", cwd=tree)
    project.merge("S1-T2", tree)
    project.git("push", "-q", "origin", "--delete", "s1/t2-work")
    project.git("fetch", "-q", "--prune", "origin", cwd=tree)
    return tree


def test_leave_2_after_the_squash_merge_the_branch_s_work_counts_as_merged(project):
    tree = merged_and_deleted(project)
    assert teamlib.git(tree, "rev-list", "--count", "HEAD", "--not", "--remotes=origin") != "0"
    code, output, _ = leave(project, tree)
    assert code == 0, output


def test_leave_2_work_added_after_the_merge_is_not_merged(project):
    tree = merged_and_deleted(project)
    project.work("S1-T2", tree, text="VALUE = 7\n")
    _, output, _ = leave(project, tree)
    only(output, 2)


def test_leave_2_a_mode_set_after_the_merge_is_not_merged(project):
    """From the automated review of pull request 60: the merge commit holds the content, and not the mode."""
    tree = merged_and_deleted(project)
    (tree / "src/model.py").chmod(0o755)
    project.commit("S1-T2: the model runs", tree)
    _, output, _ = leave(project, tree)
    only(output, 2)


def squashed(project, branch, title, tree=None):
    """What GitHub does with a pull request that names no task: one commit on the default branch, the branch deleted."""
    project.git("fetch", "-q", "origin")
    project.git("merge", "-q", "--squash", "origin/" + branch)
    project.git("commit", "-q", "-m", title)
    project.git("push", "-q", "origin", "main")
    project.git("push", "-q", "origin", "--delete", branch)
    project.git("fetch", "-q", "--prune", "origin", cwd=tree)


def test_leave_2_a_reviewer_s_detached_checkout_of_a_merged_task_holds_nothing(project):
    """Issue 54: the checkout has no branch, and after the merge no remote branch names its task."""
    tree = pushed(project)
    review = project.worktree("review", start="origin/s1/t2-work", detach=True)
    project.review("S1-T2", 1, review)
    project.git("push", "-q", "origin", "HEAD:s1/t2-work", cwd=review)
    project.git("fetch", "-q", "origin", cwd=tree)
    project.git("merge", "-q", "--ff-only", "origin/s1/t2-work", cwd=tree)
    project.merge("S1-T2", tree)
    project.git("push", "-q", "origin", "--delete", "s1/t2-work")
    project.git("fetch", "-q", "--prune", "origin", cwd=review)
    assert teamlib.git(review, "rev-list", "--count", "HEAD", "--not", "--remotes=origin") != "0"
    code, output, _ = leave(project, review)
    assert code == 0, output


def test_leave_4_a_merged_branch_that_names_no_task_holds_nothing(project):
    """Issue 54: the branch of a deployment or of a change of the map, squash-merged, its remote branch deleted."""
    tree = pushed(project)
    other = project.worktree("map-change", "team-update")
    project.write("docs/note.md", "a note\n", other)
    project.commit("Team: a note", other)
    project.git("push", "-q", "origin", "team-update", cwd=other)
    project.git("worktree", "remove", str(other))
    squashed(project, "team-update", "Team: a note (#9)", tree)
    assert teamlib.git(tree, "rev-list", "--count", "team-update", "--not", "--remotes=origin") != "0"
    code, output, _ = leave(project, tree)
    assert code == 0, output


def test_leave_4_a_merged_branch_stays_merged_when_its_files_change_again(project):
    tree = pushed(project)
    other = project.worktree("map-change", "team-update")
    project.write("docs/note.md", "a note\n", other)
    project.commit("Team: a note", other)
    project.git("push", "-q", "origin", "team-update", cwd=other)
    project.git("worktree", "remove", str(other))
    squashed(project, "team-update", "Team: a note (#9)", tree)
    project.write("docs/note.md", "a note, changed later\n")
    project.commit("Team: the note again")
    project.git("push", "-q", "origin", "main")
    project.git("fetch", "-q", "origin", cwd=tree)
    assert leave(project, tree)[0] == 0


def test_leave_4_the_same_content_with_another_mode_is_not_the_same_work(project):
    """From the automated review of pull request 59: a mode that only this branch holds would be lost."""
    tree = pushed(project)
    other = project.worktree("map-change", "team-update")
    project.write("docs/run.sh", "echo run\n", other)
    (other / "docs/run.sh").chmod(0o755)
    project.commit("Team: a script that runs", other)
    project.git("worktree", "remove", str(other))
    project.write("docs/run.sh", "echo run\n")
    project.commit("Team: the script, not executable")
    project.git("push", "-q", "origin", "main")
    project.git("fetch", "-q", "origin", cwd=tree)
    _, output, _ = leave(project, tree)
    only(output, 4)


def test_leave_4_a_branch_that_names_no_task_and_was_merged_only_in_part_is_not_merged(project):
    tree = pushed(project)
    other = project.worktree("map-change", "team-update")
    project.write("docs/note.md", "a note\n", other)
    project.commit("Team: a note", other)
    project.git("push", "-q", "origin", "team-update", cwd=other)
    project.write("docs/more.md", "more, never pushed\n", other)
    project.commit("Team: more", other)
    project.git("worktree", "remove", str(other))
    squashed(project, "team-update", "Team: a note (#9)", tree)
    _, output, _ = leave(project, tree)
    only(output, 4)
    assert "the branch team-update holds" in output


def test_leave_2_commits_that_change_nothing_in_the_end_are_still_not_on_the_remote(project):
    tree = pushed(project)
    project.work("S1-T2", tree, text="VALUE = 6\n")
    project.work("S1-T2", tree, text="VALUE = 2\n")
    assert teamlib.git(tree, "diff", "--stat", "origin/s1/t2-work", "HEAD") == ""
    _, output, _ = leave(project, tree)
    only(output, 2)


def test_leave_3_a_stash(project):
    tree = pushed(project)
    project.write("src/model.py", "VALUE = 5\n", tree)
    project.git("stash", "-q", cwd=tree)
    _, output, _ = leave(project, tree)
    only(output, 3)


def test_leave_4_another_local_branch_with_work_that_is_nowhere_else(project):
    tree = pushed(project)
    project.work("S1-T2", tree, text="VALUE = 8\n")
    project.git("branch", "spare", cwd=tree)
    project.git("reset", "-q", "--hard", "origin/s1/t2-work", cwd=tree)
    _, output, _ = leave(project, tree)
    only(output, 4)
    assert "the branch spare holds 1 commits that are neither merged nor pushed" in output


def test_leave_4_a_branch_checked_out_in_another_worktree_is_that_worktree_s(project):
    tree = pushed(project)
    other = project.worktree("other", "s1/t3-work")
    project.write("src/other.py", "Y = 1\n", other)
    project.commit("S1-T3: work", other)
    assert leave(project, tree)[0] == 0
    assert 2 in failed(leave(project, other)[1])


def test_leave_4_a_worker_s_commit_on_the_branch_claude_code_made_is_seen_in_its_own_worktree(project):
    """Issue 64: an isolated worker that did not make `<task branch>-w<n>` commits where no other check looks."""
    tree = pushed(project)
    worker = project.worktree("agent-a1", "worktree-agent-a1")
    assert 4 not in failed(leave(project, tree)[1]), "as Claude Code makes it, it holds nothing"
    project.write("src/piece.py", "P = 1\n", worker)
    project.commit("a piece", worker)
    _, output, _ = leave(project, tree)
    assert failed(output) == [4, 5]
    assert "the branch worktree-agent-a1, which Claude Code made for a worker, holds 1 commits" in output
    project.git("merge", "-q", "--no-edit", "worktree-agent-a1", cwd=tree)
    assert 4 not in failed(leave(project, tree)[1]), "merged into this checkout, it is kept"


def test_leave_5_a_worktree_still_on_the_branch_claude_code_made_and_what_is_uncommitted_in_it(project):
    """Issue 70, where the hook that records a worker did not run: its worktree is still seen, on no record."""
    tree = pushed(project)
    worker = project.worktree("agent-a3", "worktree-agent-a3")
    _, output, _ = leave(project, tree)
    only(output, 5)
    assert "which Claude Code made for a worker, is on no record; it is on the branch worktree-agent-a3, with no uncommitted file" in output
    project.write("src/piece.py", "P = 1\n", worker)
    _, output, _ = leave(project, tree)
    only(output, 5)
    assert "agent-a3" in output and "on the branch worktree-agent-a3, with 1 uncommitted files" in output
    project.git("worktree", "remove", "--force", str(worker))
    assert leave(project, tree)[0] == 0, "the branch alone, with nothing on it, holds nothing"


def test_leave_5_the_worker_s_own_worktree_is_not_its_own_leftover(project):
    pushed(project)
    worker = project.worktree("agent-a4", "worktree-agent-a4")
    assert 5 not in failed(leave(project, worker)[1])


def test_leave_5_a_worker_s_named_branch_in_the_worktree_claude_code_made(project):
    tree = pushed(project)
    worker = project.worktree("agent-a2", "worktree-agent-a2")
    project.git("switch", "-q", "-c", "s1/t2-work-w1", "s1/t2-work", cwd=worker)
    project.write("src/piece.py", "P = 1\n", worker)
    project.commit("S1-T2: a piece", worker)
    _, output, _ = leave(project, tree)
    only(output, 5)
    assert "the worker branch s1/t2-work-w1 is still there, with its worktree" in output and "agent-a2" in output


def test_leave_5_a_worker_branch_and_its_worktree_left_over(project):
    tree = pushed(project)
    project.git("branch", "s1/t2-work-w1", cwd=tree)
    _, output, _ = leave(project, tree)
    only(output, 5)
    assert "the worker branch s1/t2-work-w1 is still there" in output
    project.git("worktree", "add", "-q", str(project.base / "worker"), "s1/t2-work-w1", cwd=tree)
    _, output, _ = leave(project, tree)
    only(output, 5)
    assert "with its worktree" in output and "worker" in output


def test_leave_5_another_task_s_worker_is_not_this_worktree_s(project):
    tree = pushed(project)
    project.git("branch", "s1/t9-else-w1", "origin/main", cwd=tree)
    assert leave(project, tree)[0] == 0
    assert 5 in failed(leave(project, project.root)[1]), "the Coordinator sees every worker"


def test_leave_6_the_owner_still_holds_its_task(project):
    project.add_task("S1-T2")
    project.commit("Records: S1-T2 added")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T2")
    _, output, _ = leave(project, tree)
    only(output, 6)
    assert 'the developer holds S1-T2, which is "in progress"' in output


def test_leave_6_the_reviewer_holds_a_task_that_was_handed_over(project):
    tree = pushed(project)
    review = project.worktree("review", start="origin/s1/t2-work", detach=True)
    _, output, _ = leave(project, review)
    only(output, 6)
    assert 'the reviewer holds S1-T2, which is "handed over"' in output
    project.review("S1-T2", 1, review, verdict="changes requested")
    project.git("push", "-q", "origin", "HEAD:s1/t2-work", cwd=review)
    assert leave(project, review)[0] == 0
    project.git("pull", "-q", "--ff-only", cwd=tree)
    assert 6 in failed(leave(project, tree)[1]), "the baton is back with the owner"


def test_leave_6_reads_the_role_markers_of_this_worktree(project):
    project.add_task("S1-T2")
    project.commit("Records: S1-T2 added")
    project.git("push", "-q", "origin", "main")
    project.start_task("S1-T2")
    assert leave(project, project.root)[0] == 0
    teamlib.write_marker(project.root, "session-9", "developer", "S1-T2")
    _, output, _ = leave(project, project.root)
    only(output, 6)
    teamlib.write_marker(project.root, "session-9", "reviewer", "S1-T2")
    assert leave(project, project.root)[0] == 0, "the Reviewer does not hold a task in progress"


def test_leave_reminds_of_lessons_and_holds_nothing_for_them(project):
    """The tool cannot tell whether proposals were sent: it reminds, and the leave check does not fail for it."""
    tree = pushed(project)
    code, output, _ = leave(project, tree)
    assert code == 0 and "6 of 6 passed" in output, output
    assert "note: before you leave, send the Coordinator your proposals for lessons" in output


def test_the_flag_of_an_earlier_release_changes_nothing(project):
    tree = pushed(project)
    assert leave(project, tree, "--lessons-sent")[:2] == leave(project, tree)[:2]


# ---------------------------------------------------------------------------
# --launch


def runs_task(project):
    project.add_task("S1-T2", kind="runs", owner="experimenter")
    project.commit("Records: S1-T2 added")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T2", kind="runs", owner="experimenter", may_write=("configs/**",))
    project.work("S1-T2", tree, path="configs/e2.toml", text="seed = 2\n")
    return tree


def test_launch_names_the_run_commit_in_the_task_worktree(project):
    tree = runs_task(project)
    head = project.head(tree, short=False)
    code, output, _ = check(project, "--launch", "S1-T2", cwd=tree)
    assert code == 0
    assert "S1-T2 may be launched." in output
    assert "Run commit:     %s" % head in output
    assert "Never from the main folder" in output


def test_launch_adds_the_project_s_set_up_command(tmp_path):
    project = Project(tmp_path, setup="uv sync --locked && tools/link-data.sh")
    tree = runs_task(project)
    code, output, _ = check(project, "--launch", "S1-T2", cwd=tree)
    assert code == 0 and "\n  uv sync --locked && tools/link-data.sh\n" in output


def test_launch_refuses_from_the_main_folder(project):
    runs_task(project)
    code, output, error = check(project, "--launch", "S1-T2")
    assert code == 2 and output == ""
    assert "never from the main folder" in error and "Nothing may be launched" in error


def test_launch_refuses_when_behind_default_branch_or_dirty(project):
    tree = runs_task(project)
    project.write("configs/e2.toml", "seed = 99\n", tree)
    code, _, error = check(project, "--launch", "S1-T2", cwd=tree)
    assert code == 2 and "uncommitted changes" in error and "configs/e2.toml" in error
    project.commit("S1-T2: commit config", tree)
    project.write("src/model.py", "VALUE = 9\n")
    project.commit("S1-T7: another task (#8)")
    project.git("push", "-q", "origin", "main")
    code, _, error = check(project, "--launch", "S1-T2", cwd=tree)
    assert code == 2 and "behind origin/main" in error


def test_launch_refuses_a_word_that_is_no_task_id(project):
    code, _, error = check(project, "--launch", "everything")
    assert code == 2 and "'everything' is not a task id" in error


# ---------------------------------------------------------------------------
# the gate of a delivery, on the head of the pull request (tests/tools/test_delivery.py has the delivery itself)


def checkout_of(project, branch, name="head"):
    """What a delivery looks at: the head of the pull request, detached."""
    return project.worktree(name, start="origin/" + branch, detach=True)


def gate(tree):
    import check as tool
    report = tool.merge_gate(tool.Project(tree), "S1-T2")
    return report.ok(), report.render()


def on_the_pull_request(project, tree, body):
    """The ten checks of the task and the gate: (whether both pass, what they say)."""
    project.fake_gh({"pr view": json.dumps({"title": TITLE, "body": body})})
    code, output, _ = check(project, "--task", "S1-T2", cwd=tree)
    opens, said = gate(tree)
    return code == 0 and opens, output + said


def passed_and_pushed(project):
    tree = handed_over(project)
    project.review("S1-T2", 1, tree)
    project.git("push", "-q", cwd=tree)
    return tree


def test_a_task_passes_once_the_reviewer_passed_its_newest_commit(project):
    tree = passed_and_pushed(project)
    passes, said = on_the_pull_request(project, checkout_of(project, "s1/t2-work"), body_of(project, tree))
    assert passes and "10 of 10 passed" in said and "2 of 2 passed" in said, said


def test_a_passed_task_passes_after_records_merged_during_its_review(project):
    """Request TR-13 of the fixture experiment: the logs, the delegations and the lessons gained entries on the
    default branch during the review. The passed branch may take no push, so its checks judge it from its branch point."""
    tree = passed_and_pushed(project)
    project.write("plan/decision-log.md", project.read("plan/decision-log.md") + "\nA later entry.\n")
    project.write("team/delegations.md", project.read("team/delegations.md") + _sound.DELEGATION)
    lessons = "team/lessons/reviewer.md"
    project.write(lessons, _sound.under(project.read(lessons), "## In effect", _sound.LESSON))
    project.commit("Records: merged while S1-T2 was in review")
    project.git("push", "-q", "origin", "main")
    passes, said = on_the_pull_request(project, checkout_of(project, "s1/t2-work"), body_of(project, tree))
    assert passes, said


def test_a_task_that_waits_for_its_review_passes_its_checks_and_not_the_gate(project):
    tree = handed_over(project)
    project.git("push", "-q", cwd=tree)
    passes, said = on_the_pull_request(project, checkout_of(project, "s1/t2-work"), body_of(project, tree))
    assert not passes and "10 of 10 passed" in said and "the Reviewer has not passed the newest hand-over" in said


def test_the_gate_stays_shut_where_the_review_was_made_on_another_commit(project):
    tree = handed_over(project)
    first = project.head(tree)
    project.work("S1-T2", tree, text="VALUE = 3\n")
    project.review("S1-T2", 1, tree, commit=first)
    opens, said = gate(tree)
    assert not opens and "1 of 2 passed" in said and "the review was not made on the state that would be merged" in said


def test_a_commit_after_the_pass_shuts_it_and_fails_the_checks(project):
    tree = passed_and_pushed(project)
    project.work("S1-T2", tree, text="VALUE = 3\n")
    passes, said = on_the_pull_request(project, tree, body_of(project, tree))
    assert not passes and "9 of 10 passed" in said and 'commits follow review-1.md, whose verdict is "pass"' in said


def test_a_check_of_the_project_that_fails_holds_the_task(project):
    tree = handed_over(project)
    project.write(".claude/hooks/team/x.py", "pass\n", tree)
    project.commit("S1-T2: a file of the team's own", tree)
    _, said = on_the_pull_request(project, tree, body_of(project, tree))
    assert "project check 8: 1 files of the team's own are here" in said


def records_branch(project):
    tree = project.worktree("records", "records")
    project.add_task("S1-T5", cwd=tree)
    project.commit("Records: S1-T5 added", tree)
    project.git("push", "-q", "-u", "origin", "records", cwd=tree)
    return tree


def test_records_may_change_the_plan_as_it_was_decided_and_no_code(project):
    """Issue 24 (request TR-11): the plan change that the Coordinator applies passes on `records`."""
    tree = records_branch(project)
    plan = project.read("plan/research-plan.md")
    project.write("archive/2026-12-01_research-plan-1.0.md", plan, tree)
    project.write("plan/research-plan.md", plan + "\nA change that the author decided.\n", tree)
    project.commit("Records: plan 1.1, as the author decided", tree)
    code, output, _ = check(project, cwd=tree)
    assert code == 0, output
    project.write("src/model.py", "VALUE = 3\n", tree)
    project.commit("Records: and a fix", tree)
    code, output, _ = check(project, cwd=tree)
    assert code == 2 and "src/model.py is not one of the Coordinator's records" in output


# ---------------------------------------------------------------------------
# --reserved-merges


@pytest.fixture(scope="module")
def two_stages(tmp_path_factory):
    project = _sound.build(Project(tmp_path_factory.mktemp("stages")))
    project.add_task("S2-T1")
    project.commit("Records: stage 2, task list for approval")
    project.write(".github/workflows/project-ci.yml", "name: project-ci\n")
    project.commit("CI: another runner")
    project.write("src/model.py", "VALUE = 5\n")
    project.commit("S2-T1: a task (#9)")
    project.write("plan/research-plan.md", project.read("plan/research-plan.md") + "\nA late change.\n")
    project.commit("S1-T1: a late fix of stage 1 (#10)")
    project.git("push", "-q", "origin", "main")
    return project


def merges(project, stage, cwd=None):
    code, output, error = check(project, "--reserved-merges", str(stage), cwd=cwd)
    titles = re.findall(r"^  [0-9a-f]{12}  \d{4}-\d\d-\d\d  (.*)$", output, re.M)
    return code, titles, output, error


def test_merges_of_a_stage_that_touched_a_reserved_path(two_stages):
    code, titles, output, _ = merges(two_stages, 1)
    assert code == 0
    assert titles == ["start", "Records: the close of stage 1", "S1-T1: a late fix of stage 1 (#10)"]
    assert "      delegations  team/delegations.md" in output, "it merges by itself, and the author sees it here"
    assert "      R2  plan/research-plan.md" in output
    assert "3 of the 5 merges of stage 1 touched a reserved path" in output


def test_a_merge_that_names_no_stage_belongs_to_the_stage_before_it(two_stages):
    code, titles, output, _ = merges(two_stages, 2)
    assert code == 0
    assert titles == ["CI: another runner"]
    assert "      R1  .github/workflows/project-ci.yml" in output
    assert "1 of the 3 merges of stage 2 touched a reserved path" in output


def test_merges_of_a_stage_without_commits(two_stages):
    code, _, _, error = merges(two_stages, 7)
    assert code == 2 and "no commit on origin/main belongs to stage 7" in error


def test_merges_read_the_default_branch_whatever_the_checkout_holds(two_stages):
    tree = two_stages.worktree("elsewhere", "s2/t5-work", start="origin/main~3")
    two_stages.set_map(tree, reserved={})
    code, titles, _, _ = merges(two_stages, 2, cwd=tree)
    two_stages.git("worktree", "remove", "--force", str(tree))
    assert code == 0 and titles == ["CI: another runner"]


# ---------------------------------------------------------------------------
# --learning-report


def folder_of_a_task(project, task_id, kind="code", owner="developer", verdicts=("pass",), models=""):
    """A task's folder as it lies on the default branch after its merge, written directly."""
    folder = "team/tasks/%s/" % task_id
    project.write(folder + "brief.md", project.brief(task_id, kind=kind, owner=owner))
    for number, verdict in enumerate(verdicts, 1):
        project.write(folder + "inner-%d.md" % number, __import__("fixtures").INNER.format(
            id=task_id, round=number, owner=owner, findings="Findings: none"))
        project.write(folder + "report-%d.md" % number, __import__("fixtures").REPORT.format(
            id=task_id, round=number, owner=owner, decisions="none", inner_answers="", review_answers="") + models)
        project.write(folder + "review-%d.md" % number, __import__("fixtures").REVIEW.format(
            id=task_id, round=number, verdict=verdict, commit="0000000", findings="Findings: none\n", earlier=""))


EVENTS = """
### D-5 · 2026-12-12 · a defect in the model, found after its pass · class 2 · decided
Trigger:    the audit found a wrong sign
Decision:   a new task, S1-T5
Evidence:   results/stage-1/AUDIT.md
Event:      defect after pass, S1-T1

### D-6 · 2026-12-13 · the runs of S1-T3 are blocked · class 2 · decided
Trigger:    the solver does not start
Decision:   diagnosed; the licence file was missing
Evidence:   plan/experiment-log.md
Event:      blocked, S1-T3

### D-7 · 2026-12-13 · the diagnosis of S1-T3, raised · class 1 · decided
Trigger:    rule E3
Decision:   one step of effort
Evidence:   plan/experiment-log.md
Event:      escalation E3, S1-T3
"""


@pytest.fixture
def stage_one(tmp_path):
    project = _sound.build(Project(tmp_path))
    folder_of_a_task(project, "S1-T2", verdicts=("changes requested", "pass"),
                     models="             round 2: build opus/xhigh, raised by E1\n")
    folder_of_a_task(project, "S1-T3", kind="runs", owner="experimenter", verdicts=("blocked",))
    project.write("plan/decision-log.md", project.read("plan/decision-log.md") + EVENTS)
    path = "team/lessons/reviewer.md"
    project.write(path, project.read(path).replace("Status:    provisional", "Status:    active 2026-12-14")
                  .replace("Applied:   0 · defects despite it: 0", "Applied:   2 · defects despite it: 1"))
    return project


def report(project, *args, cwd=None):
    return check(project, "--learning-report", *args, cwd=cwd)


def part(output, heading):
    return output.split("## " + heading + "\n", 1)[1].split("\n## ", 1)[0]


def test_the_report_has_every_measure_of_the_design(stage_one):
    code, output, _ = report(stage_one)
    assert code == 0
    assert output.startswith("# Learning report · stage 1\n")
    for measure, _ in spec.table(spec.section(spec.document("learning.md"), "8. Measuring whether learning helps"), "Measure"):
        assert "\n## %s\n" % measure.replace("Defects after a pass", "Defects after a pass") in output, measure
    assert "\n## Models: the stage by role and kind of work\n" in output


def test_the_report_counts_second_rounds_by_kind_of_work(stage_one):
    rounds = part(report(stage_one)[1], "Second rounds")
    assert "| code | 2 | 1 | 50% |" in rounds
    assert "| runs | 1 | 0 | 0% |" in rounds


def test_the_report_counts_the_events_that_the_log_records(stage_one):
    output = report(stage_one)[1]
    assert "| code | 1 | S1-T1 |" in part(output, "Defects after a pass")
    assert "1: S1-T3" in part(output, "Blocked tasks")
    escalations = part(output, "Escalations")
    assert "| E1 | 1 | S1-T2 |" in escalations and "| E3 | 1 | S1-T3 |" in escalations


def test_the_report_reads_the_events_whatever_the_form_of_the_log(stage_one):
    stage_one.set_map(decision_log_form="own")
    stage_one.write("plan/decision-log.md", "# Path log\n\n## 5. A defect\n\ntag: claude, review\nEvent: defect after pass, S1-T2\n")
    assert "| code | 1 | S1-T2 |" in part(report(stage_one)[1], "Defects after a pass")


def test_an_event_inside_the_form_of_the_template_is_not_counted(stage_one):
    stage_one.write("plan/decision-log.md", "```\nEvent:      defect after pass, S1-T1\n```\n")
    assert "None." in part(report(stage_one)[1], "Defects after a pass")


def test_the_report_on_lessons(stage_one):
    lessons = part(report(stage_one)[1], "Lessons")
    assert "Added:     L-reviewer-1\n" in lessons
    assert "Approved:  L-reviewer-1\n" in lessons
    assert "Rejected:  none\n" in lessons and "Retired:   none\n" in lessons and "Promoted:  none\n" in lessons
    assert "| L-reviewer-1 | 2 | 1 |" in lessons
    assert "Not applied in two stages, for the author to keep or retire: none" in lessons


def test_the_stage_by_role_and_kind_and_no_raise_for_a_single_escalation(stage_one):
    models = part(report(stage_one)[1], "Models: the stage by role and kind of work")
    assert "| developer | code | 2 | 1.5 | 1 | 0 | E1 × 1 |" in models
    assert "| experimenter | runs | 1 | 1.0 | 0 | 1 | E3 × 1 |" in models
    assert "None: no rule raised the same kind of work more than once." in models


def test_a_raise_is_counted_however_the_field_models_words_it(stage_one):
    """Issue 56: one task wrote "raised from high by E4", another "raised by E4", and the report counted one."""
    folder_of_a_task(stage_one, "S1-T6", kind="results", owner="analyst",
                     models="             inner check opus/xhigh, raised from high by E4\n")
    folder_of_a_task(stage_one, "S1-T7", kind="results", owner="analyst",
                     models="             inner check opus/xhigh, raised by E4\n")
    output = report(stage_one)[1]
    assert "| E4 | 2 | S1-T6, S1-T7 |" in part(output, "Escalations")
    assert "| analyst | results | 2 | 1.0 | 0 | 0 | E4 × 2 |" in part(output, "Models: the stage by role and kind of work")


def test_a_rule_that_is_only_spoken_of_outside_the_field_models_is_no_raise(stage_one):
    path = "team/tasks/S1-T3/report-1.md"
    stage_one.write(path, stage_one.read(path).replace("Not done:    none", "Not done:    none; E2 did not apply"))
    assert "E2" not in part(report(stage_one)[1], "Escalations")


def test_a_rule_that_raised_the_same_kind_of_work_twice_gives_a_proposal(stage_one):
    folder_of_a_task(stage_one, "S1-T4", verdicts=("changes requested", "changes requested", "pass"),
                     models="             round 3: build opus/xhigh, raised by E1\n")
    models = part(report(stage_one)[1], "Models: the stage by role and kind of work")
    assert "| developer | code | 3 | 2.0 | 1 | 0 | E1 × 2 |" in models
    assert "- code, developer: rule E1 raised it in 2 tasks (S1-T2, S1-T4). Proposal: raise its default by one step" in models


def test_the_report_never_proposes_a_lower_default(stage_one):
    assert "lower" not in report(stage_one)[1].lower()


def test_a_lesson_whose_status_did_not_change_in_the_stage_is_not_listed_as_approved(tmp_path):
    project = _sound.build(Project(tmp_path))
    project.add_task("S2-T1")
    project.commit("Records: stage 2, task list for approval")
    project.git("push", "-q", "origin", "main")
    folder_of_a_task(project, "S2-T1")
    lessons = part(report(project)[1], "Lessons")
    assert report(project)[1].startswith("# Learning report · stage 2\n"), "the newest stage is reported"
    assert "Added:     none\n" in lessons and "Approved:  none\n" in lessons


def test_a_lesson_not_applied_in_two_stages_is_flagged(tmp_path):
    project = _sound.build(Project(tmp_path))
    for stage in (2, 3):
        project.add_task("S%d-T1" % stage)
        folder_of_a_task(project, "S%d-T1" % stage)
        project.commit("Records: stage %d, task list for approval" % stage)
    project.git("push", "-q", "origin", "main")
    flagged = "Not applied in two stages, for the author to keep or retire: L-reviewer-1"
    assert flagged in report(project)[1]
    assert flagged not in report(project, "--stage", "2")[1], "at the close of stage 2 it had been there for one stage"
    path = "team/lessons/reviewer.md"
    project.write(path, project.read(path).replace("Applied:   0 ·", "Applied:   1 ·"))
    assert flagged not in report(project)[1]


def test_the_report_is_refused_in_a_checkout_that_is_behind_the_default_branch(stage_one):
    tree = stage_one.worktree("old", "s1/t8-work", start="origin/main~1")
    code, _, error = report(stage_one, cwd=tree)
    assert code == 2 and "this checkout is behind origin/main" in error


def test_the_report_of_a_stage_that_has_no_commit(stage_one):
    code, _, error = report(stage_one, "--stage", "4")
    assert code == 2 and "no commit on origin/main belongs to stage 4" in error


def test_stage_goes_only_with_the_learning_report(project):
    code, _, error = check(project, "--stage", "1")
    assert code == 1 and "--stage goes with --learning-report" in error


# ---------------------------------------------------------------------------
# --request <id> --issue-body

REQUEST = _skills_examples.record("request")


def request(project, text=REQUEST, status="approved", name="TR-3"):
    project.write("team/requests/%s.md" % name, text.replace("status: drafted", "status: " + status))
    return check(project, "--request", name, "--issue-body")


def test_the_example_request_of_the_skill_is_printed_once_it_is_approved(project):
    code, output, error = request(project)
    assert code == 0, error
    assert output.startswith("Title:     Code review: compare one day built by hand with the loader's output\n")
    assert "Evidence:  project p1, team/requests/TR-3.md, commit 4f2c9e1" in output
    assert "## " not in output and "The review, the finding and the commits" not in output, "only the issue part is printed"


def test_a_drafted_request_is_printed_under_default_auto_and_refused_under_manual(project):
    code, output, error = request(project, status="drafted")
    assert code == 0, error
    assert output.startswith("Title:     Code review:")
    project.set_map(request_filing="manual")
    code, output, error = request(project, status="drafted")
    assert code == 2 and output == ""
    assert "the request TR-3 has the status 'drafted'" in error


@pytest.mark.parametrize("status", ["withheld", "filed", "released", "declined"])
def test_a_request_that_is_not_open_for_filing_is_not_printed(project, status):
    code, output, error = request(project, status=status)
    assert code == 2 and output == ""
    assert "the request TR-3 has the status '%s'" % status in error


def test_a_request_that_does_not_exist_and_a_word_that_is_no_request(project):
    code, _, error = check(project, "--request", "TR-9", "--issue-body")
    assert code == 2 and "there is no request TR-9" in error
    code, _, error = check(project, "--request", "lessons", "--issue-body")
    assert code == 2 and "'lessons' is not the id of a request" in error


def test_request_and_issue_body_go_together(project):
    assert check(project, "--request", "TR-3")[0] == 1
    assert check(project, "--issue-body")[0] == 1


def with_line(line):
    return REQUEST.replace("## Evidence", line + "\n\n## Evidence")


@pytest.mark.parametrize("line, said", [
    ("See src/loaders/align.py, line 41.", "it names src/loaders/align.py, which is not one of the team's files"),
    ("The file data/test/2024-03-10.csv shows it.", "it names data/test/2024-03-10.csv"),
    ("It is in plan/research-plan.md.", "it names plan/research-plan.md"),
    ("The subset data/train/subset is private.", "it names data/train/subset"),
    ("State lives in .git/team-autopilot/decided.jsonl.", "it names .git/team-autopilot/decided.jsonl"),
    ("The runs r-0012 and r-0013 differ.", "it names runs: r-0012, r-0013"),
    ("| method | success |\n|---|---|\n| ours | 0.93 |", "it holds a table of numbers"),
    ("```\nseed = 1\n```", "it holds a fenced block"),
    ("See https://example.org/pull/12 for more.", "it holds a link"),
])
def test_the_screen_refuses_an_issue_that_seems_to_hold_content_of_the_project(project, line, said):
    code, output, error = request(project, with_line(line))
    assert code == 2 and output == ""
    assert said in error
    assert "An issue describes the problem only in terms of the team's own parts" in error


def test_the_screen_refuses_the_name_of_the_project_s_repository(project):
    project.git("remote", "set-url", "origin", "git@github.com:someone/secret-study.git")
    code, _, error = request(project, with_line("Seen in secret-study at the last review."))
    assert code == 2 and "it names the project's repository" in error
    code, _, error = request(project, with_line("Seen in the project p1 at the last review."))
    assert code == 0, error


@pytest.mark.parametrize("line", [
    "The hook hooks/write_guard.py and the skill skills/team-protocol/reference/handover.md are concerned.",
    "As deployed: .claude/hooks/team/write_guard.py and .claude/team/check.py.",
    "A pass/fail answer and/or a note would do.",
    "Status choices confirmed/overridden/superseded/void and risk tags science/data/budget/irreversible.",
    "Version 0.2.0 of the team; three of 12 tasks were sent back.",
])
def test_the_screen_lets_the_team_s_own_parts_and_plain_words_through(project, line):
    code, output, error = request(project, with_line(line))
    assert code == 0, error
    assert line in output


def test_a_request_without_an_issue_part(project):
    code, _, error = request(project, REQUEST.replace("## Issue", "## Problem"))
    assert code == 2 and 'has no part "## Issue"' in error


# ---------------------------------------------------------------------------
# what `team check` holds for requests (docs/maintenance.md, Section 3.5)


def test_an_approved_request_needs_a_log_entry_and_filed_needs_one_only_under_manual(project):
    project.write("team/requests/TR-3.md", REQUEST.replace("status: drafted", "status: approved"))
    _, output, _ = check(project)
    only(output, 1)
    assert "the status is 'approved', but no entry of the decision log names TR-3" in output
    filed = REQUEST.replace("status: drafted", "status: filed").replace("issue:", "issue: 14")
    project.write("team/requests/TR-3.md", filed)
    assert check(project)[0] == 0, "default auto filing requires no author approval log entry"
    project.set_map(request_filing="manual")
    _, output, _ = check(project)
    only(output, 1)
    assert "the status is 'filed', but no entry of the decision log names TR-3" in output
    project.write("plan/decision-log.md", project.read("plan/decision-log.md")
                  + "\n### D-1 · 2026-12-16 · the request TR-3 · class 3 · decided\nDecision:   filed\nAuthor:     \"file it\"\n")
    assert check(project)[0] == 0


def test_no_two_requests_share_an_issue(project):
    filed = REQUEST.replace("status: drafted", "status: filed").replace("issue:", "issue: 14")
    project.write("team/requests/TR-3.md", filed)
    project.write("team/requests/TR-4.md", filed.replace("id: TR-3", "id: TR-4"))
    project.write("plan/decision-log.md", project.read("plan/decision-log.md")
                  + "\n### D-1 · 2026-12-16 · the requests TR-3 and TR-4 · class 3 · decided\nDecision:   filed\nAuthor:     \"file them\"\n")
    _, output, _ = check(project)
    only(output, 1)
    assert "the requests TR-3 and TR-4 share the issue 14" in output
