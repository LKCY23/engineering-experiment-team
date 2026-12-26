"""P2-7: the checks that need a task's branch: check 5 of the project, the eight checks of
`check.py --task` (docs/task-workflow.md, Section 14), and `--pr-body` (Section 6).

GitHub is replaced by a `gh` that answers from a table, or by the event file that CI gives.
"""
from __future__ import annotations

import json
import re

import pytest

import _sound
import spec
from _sound import check, failed

TITLE = "S1-T2: a task"


def handed_over(project, task_id="S1-T2", **brief):
    """A task on the board, worked and handed over in round 1; returns its worktree."""
    project.add_task(task_id)
    project.commit("Records: %s added" % task_id)
    project.git("push", "-q", "origin", "main")
    tree = project.start_task(task_id, **brief)
    project.work(task_id, tree)
    project.inner(task_id, 1, tree)
    project.report(task_id, 1, tree)
    return tree


def body_of(project, tree, task_id="S1-T2"):
    code, output, error = check(project, "--task", task_id, "--pr-body", cwd=tree)
    assert code == 0, error
    return output


def github(project, tree, task_id="S1-T2", title=TITLE, body=None):
    """Let GitHub answer with a pull request whose body is what the tool produces now."""
    body = body_of(project, tree, task_id) if body is None else body
    project.fake_gh({"pr view": json.dumps({"title": title, "body": body})})


def task_check(project, tree, task_id="S1-T2", env=None):
    return check(project, "--task", task_id, cwd=tree, env=env)


def only(output, number):
    assert failed(output) == [number], output


# --- check 5 of the project ---


def test_5_on_a_task_s_branch_the_work_stays_inside_the_brief(project):
    tree = handed_over(project)
    code, output, _ = check(project, cwd=tree)
    assert code == 0, output
    assert "note: check 5" not in output


@pytest.mark.parametrize("path", ["configs/e1.toml", "plan/decision-log.md", "team/board.md", "team/tasks/S1-T9/brief.md", "README.md"])
def test_5_a_changed_file_outside_the_brief_and_the_role_s_folders(project, path):
    tree = handed_over(project)
    project.write(path, "changed\n", tree)
    code, output, _ = check(project, cwd=tree)
    assert code == 2
    assert 5 in failed(output)
    assert "%s is outside the brief's `may_write`, the folders of the developer, and the task folder of S1-T2" % path in output


def test_5_counts_committed_and_uncommitted_changes_alike(project):
    tree = handed_over(project)
    project.write("configs/e2.toml", "seed = 2\n", tree)
    assert 5 in failed(check(project, cwd=tree)[1])
    project.commit("S1-T2: a configuration", tree)
    assert 5 in failed(check(project, cwd=tree)[1])


def test_5_the_brief_s_may_write_widens_what_the_task_may_change(project):
    tree = handed_over(project, may_write=("src/**", "tests/**", "configs/**"))
    project.write("configs/e2.toml", "seed = 2\n", tree)
    code, output, _ = check(project, cwd=tree)
    assert code == 0, output


def test_5_the_reviewer_s_files_on_the_task_s_branch_are_allowed(project):
    tree = handed_over(project)
    project.write("tests/checks/test_twice.py", "def test_twice():\n    assert True\n", tree)
    project.review("S1-T2", 1, tree)
    code, output, _ = check(project, cwd=tree)
    assert code == 0, output


def test_5_what_the_default_branch_gained_meanwhile_is_not_the_task_s_change(project):
    tree = handed_over(project)
    project.write("configs/e3.toml", "seed = 3\n")
    project.commit("another task, merged")
    project.git("push", "-q", "origin", "main")
    project.git("fetch", "-q", "origin", cwd=tree)
    project.git("merge", "-q", "--no-edit", "origin/main", cwd=tree)
    code, output, _ = check(project, cwd=tree)
    assert code == 0, output


def test_the_records_of_a_dropped_task_are_brought_to_records_as_its_branch_has_them(project):
    """The Coordinator writes none of them: `git checkout <the task's branch> -- <its folder>` copies them, and the checks pass."""
    tree = handed_over(project, "S1-T5")
    project.review("S1-T5", 1, tree, verdict="changes requested",
                   findings="Findings:\nF1\nStatement: the value is wrong\nEvidence:  src/model.py:1\nAffects:   the result\nWeight:    blocks\n")
    project.git("push", "-q", "origin", project.branch_of("S1-T5"), cwd=tree)
    records = project.worktree("records", "records")
    project.git("fetch", "-q", "origin", cwd=records)
    project.git("checkout", "origin/" + project.branch_of("S1-T5"), "--", "team/tasks/S1-T5", cwd=records)
    for name in ("brief.md", "inner-1.md", "report-1.md", "review-1.md"):
        assert project.read("team/tasks/S1-T5/" + name, records) == project.read("team/tasks/S1-T5/" + name, tree), name
    project.set_state("S1-T5", "dropped", cwd=records)
    project.commit("Records: S1-T5, without the note", records)
    code, output, _ = check(project, cwd=records)
    assert code == 2 and "has no dropped.md" in output and "inner-1.md was not committed before report-1.md" in output
    project.write("team/tasks/S1-T5/dropped.md", "Dropped on 2026-12-08: D-9.\n", records)
    project.commit("Records: S1-T5 dropped", records)
    code, output, _ = check(project, cwd=records)
    assert code == 0, output


def test_5_on_the_branch_records_only_the_coordinator_s_records_change(project):
    tree = project.worktree("records", "records")
    project.add_task("S1-T5", cwd=tree)
    project.write("team/tasks/S1-T5/brief.md", project.brief("S1-T5"), tree)
    project.write("team/tasks/S1-T5/dropped.md", "Dropped: D-9.\n", tree)
    code, output, _ = check(project, cwd=tree)
    assert code == 0, output
    project.write("src/model.py", "VALUE = 3\n", tree)
    code, output, _ = check(project, cwd=tree)
    only(output, 5)
    assert "src/model.py is not one of the Coordinator's records, and this is the branch `records`" in output


def test_5_on_the_branch_records_the_plan_change_that_the_coordinator_applies(project):
    """Issue 24 (request TR-11): check 5 allows on `records` what the write guard allows the Coordinator."""
    tree = project.worktree("records", "records")
    plan = project.read("plan/research-plan.md")
    project.write("archive/2026-12-01_research-plan-1.0.md", plan, tree)
    project.write("archive/2026-12-01_research-plan-1.0_ZH.md", "The translation of plan 1.0.\n", tree)
    project.write("plan/research-plan.md", plan + "\nA change that the author decided.\n", tree)
    project.write("plan/research-plan_ZH.md", "The translation of plan 1.1.\n", tree)
    code, output, _ = check(project, cwd=tree)
    assert 5 not in failed(output), output
    project.write("plan/notes.md", "Not the plan.\n", tree)
    code, output, _ = check(project, cwd=tree)
    only(output, 5)
    assert "plan/notes.md is not one of the Coordinator's records" in output

def test_5_a_detached_checkout_of_a_task_s_branch_is_read_as_that_branch(project):
    tree = handed_over(project)
    project.git("push", "-q", cwd=tree)
    review = project.worktree("review", start="origin/s1/t2-work", detach=True)
    project.write("configs/e2.toml", "seed = 2\n", review)
    _, output, _ = check(project, cwd=review)
    assert 5 in failed(output)


def test_1_the_reviewer_s_detached_checkout_with_its_unpushed_review_names_the_task_s_branch(project):
    """Request TR-7 of the fixture experiment: the Reviewer refreshes the body before it pushes, from a
    detached checkout one commit ahead of the remote branch, and the tool found no branch there."""
    tree = handed_over(project)
    project.git("push", "-q", cwd=tree)
    review = project.worktree("review", start="origin/s1/t2-work", detach=True)
    project.review("S1-T2", 1, review)
    before_push = body_of(project, review)
    assert "team check:      10 of 10 passed" in before_push, before_push
    github(project, review, body=before_push)
    code, output, _ = task_check(project, review)
    assert code == 0, output
    project.git("push", "-q", "origin", "HEAD:s1/t2-work", cwd=review)
    ci = project.worktree("ci", start="origin/s1/t2-work", detach=True)
    _, after_push, _ = check(project, "--task", "S1-T2", "--pr-body", cwd=ci)
    assert after_push == before_push, "the body the Reviewer pushed is the body that anybody makes at that commit"


def test_1_a_detached_checkout_of_the_default_branch_names_no_branch_merged_into_it(project):
    project.git("switch", "-q", "-c", "old-work")
    project.write("README.md", "A project, and a line.\n")
    project.commit("an old change")
    project.git("push", "-q", "origin", "old-work")
    project.git("switch", "-q", "main")
    project.git("merge", "-q", "--no-ff", "--no-edit", "old-work")
    project.git("push", "-q", "origin", "main")
    launch = project.worktree("launch", start="origin/main", detach=True)
    module = check_tool()
    assert module.current_branch(module.Project(str(launch))) == ""


def main_moves(project, title="S1-T9: another task (#9)"):
    """Another task's pull request merges: the default branch moves on, one second later."""
    import time
    time.sleep(1.1)  # commit times count in whole seconds
    project.write("configs/later.toml", "seed = %d\n" % int(time.time()))
    project.commit(title)
    project.git("push", "-q", "origin", "main")


def test_6_a_merge_after_the_hand_over_does_not_make_it_late(project):
    """Request TR-8 of the fixture experiment: check 6 failed at review time whenever another pull
    request had merged after the hand-over, and the Reviewer could not pass the brief's command."""
    tree = handed_over(project)
    project.git("push", "-q", cwd=tree)
    main_moves(project)
    review = project.worktree("review", start="origin/s1/t2-work", detach=True)
    github(project, review)
    code, output, _ = task_check(project, review)
    assert code == 0, output


def test_6_a_hand_over_that_was_already_behind_still_fails(project):
    project.add_task("S1-T2")
    project.commit("Records: S1-T2 added")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T2")
    project.work("S1-T2", tree)
    project.inner("S1-T2", 1, tree)
    main_moves(project)
    import time
    time.sleep(1.1)
    project.report("S1-T2", 1, tree)
    github(project, tree)
    _, output, _ = task_check(project, tree)
    only(output, 6)
    assert "the branch was behind origin/main at the hand-over: merge it in before the hand-over" in output
    project.git("merge", "-q", "--no-edit", "origin/main", cwd=tree)
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 0, output


# --- protocol check 1, which reads the order of the commits ---


def test_9_1_the_inner_check_is_committed_before_the_report(project):
    project.add_task("S1-T2")
    project.commit("Records: S1-T2 added")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T2")
    project.work("S1-T2", tree)
    project.report("S1-T2", 1, tree)
    project.inner("S1-T2", 1, tree)
    _, output, _ = check(project, cwd=tree)
    assert 9 in failed(output)
    assert "protocol check 1: S1-T2: inner-1.md was not committed before report-1.md" in output


def test_9_1_records_committed_together_on_a_task_s_branch_are_not_in_order(project):
    project.add_task("S1-T2")
    project.commit("Records: S1-T2 added")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T2")
    project.write("team/tasks/S1-T2/inner-1.md", "x", tree)
    project.report("S1-T2", 1, tree)
    _, output, _ = check(project, cwd=tree)
    assert "inner-1.md was not committed before report-1.md" in output


def test_9_1_after_the_squash_merge_the_records_arrive_together_and_that_is_in_order(project):
    tree = handed_over(project)
    project.review("S1-T2", 1, tree)
    project.git("push", "-q", cwd=tree)
    project.merge("S1-T2", tree)
    code, output, _ = check(project)
    assert code == 0, output


# --- the eight checks of a task ---


def test_a_sound_task_passes_all_ten(project):
    tree = handed_over(project)
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 0, output
    assert "10 of 10 passed" in output
    assert project.gh_calls()[-1].startswith("pr view s1/t2-work --json")


def test_the_checks_of_a_task_are_those_of_the_design(project):
    rows = spec.table(spec.section(spec.document("task-workflow.md"), "14. What holds the rules in place"), "#")
    tree = handed_over(project)
    github(project, tree)
    _, output, _ = task_check(project, tree)
    assert re.findall(r"^  \[x\] +(\d+)  (.*)$", output, re.M) == [(number, text) for number, text in rows]


def test_a_task_without_a_folder_and_a_word_that_is_no_task_id(project):
    code, _, error = check(project, "--task", "S1-T8")
    assert code == 2 and "the task S1-T8 has no folder" in error
    code, _, error = check(project, "--task", "loaders")
    assert code == 2 and "'loaders' is not a task id" in error


def test_1_the_branch_does_not_carry_the_task_s_id(project):
    tree = handed_over(project)
    project.git("switch", "-q", "-c", "s1/t7-work", cwd=tree)
    github(project, tree)
    _, output, _ = task_check(project, tree)
    only(output, 1)
    assert "the branch s1/t7-work does not carry the id S1-T2" in output
    assert "the brief names the branch 's1/t2-work', and this is s1/t7-work" in output


def test_1_the_pull_request_s_title_does_not_begin_with_the_id(project):
    tree = handed_over(project)
    github(project, tree, title="Loaders for two sources")
    _, output, _ = task_check(project, tree)
    only(output, 1)
    assert "it must begin with \"S1-T2: \"" in output


def test_1_the_brief_carries_another_id(project):
    tree = handed_over(project)
    path = "team/tasks/S1-T2/brief.md"
    github(project, tree)
    project.write(path, project.read(path, tree).replace("id: S1-T2", "id: S1-T3"), tree)
    _, output, _ = task_check(project, tree)
    assert {1, 3, 7} <= set(failed(output))
    assert "the brief carries the id 'S1-T3'" in output


def test_1_when_github_cannot_be_asked_the_check_fails_and_says_so(project):
    tree = handed_over(project)
    project.fake_gh({"pr view": [1, ""]})
    code, output, _ = task_check(project, tree)
    assert code == 2
    only(output, 1)
    assert "GitHub could not be asked" in output


def test_2_a_changed_file_outside_the_brief(project):
    tree = handed_over(project)
    project.write("configs/e2.toml", "seed = 2\n", tree)
    project.commit("S1-T2: a configuration", tree)
    github(project, tree)
    _, output, _ = task_check(project, tree)
    only(output, 2)
    assert "configs/e2.toml is outside the brief's `may_write`" in output


def test_2_a_new_copy_in_the_archive_is_every_role_s_to_make(project):
    """The protocol lets every role copy a file it supersedes into the archive; check 4 holds what the archive had."""
    tree = handed_over(project)
    project.write("src/model.py", "VALUE = 3\n", tree)
    project.write("archive/2026-12-02_model-v2.py", "VALUE = 2\n", tree)
    project.commit("S1-T2: a new model, the old one archived", tree)
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 0, output
    code, output, _ = check(project, cwd=tree)
    assert code == 0 and failed(output) == [], output


def test_2_a_copy_that_the_archive_already_holds_is_no_new_copy(project):
    project.write("archive/2026-11-28_model-v1.py", "VALUE = 1\n")
    project.commit("Records: the archive")
    project.git("push", "-q", "origin", "main")
    tree = handed_over(project)
    project.write("archive/2026-11-28_model-v1.py", "VALUE = 0\n", tree)
    project.commit("S1-T2: the archive changed", tree)
    github(project, tree)
    _, output, _ = task_check(project, tree)
    assert 2 in failed(output), "a change of what the archive holds is no new copy"


def test_3_the_brief_changed_in_a_later_commit(project):
    tree = handed_over(project)
    path = "team/tasks/S1-T2/brief.md"
    project.write(path, project.read(path, tree).replace("Objective:  build it", "Objective:  build less"), tree)
    project.commit("S1-T2: the brief, adjusted", tree)
    github(project, tree)
    _, output, _ = task_check(project, tree)
    only(output, 3)
    assert "brief.md was changed after its first commit. A change arrives as brief-2.md" in output


def test_3_the_brief_changed_and_not_committed(project):
    tree = handed_over(project)
    github(project, tree)
    path = "team/tasks/S1-T2/brief.md"
    project.write(path, project.read(path, tree).replace("Objective:  build it", "Objective:  build less"), tree)
    _, output, _ = task_check(project, tree)
    # The body on GitHub still says "8 of 8 passed", which is no longer what the tool produces: before the pass, a note.
    assert failed(output) == [3], output
    assert "brief.md holds an uncommitted change" in output and "note: check 8: the pull request's body" in output


def test_3_a_second_brief_is_how_a_brief_changes(project):
    tree = handed_over(project)
    project.write("team/tasks/S1-T2/brief-2.md", project.brief("S1-T2", title="a task, narrowed"), tree)
    project.commit("S1-T2: brief 2", tree)
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 0, output


def test_project_4_what_the_default_branch_gained_after_the_branch_left_it_is_not_the_branch_s_change(project):
    """Request TR-13 of the fixture experiment: a records pull request merged while a task was in review. The task's
    branch may take no push after its pass, so checks 4, 10 and 11 judge it from where it left the default branch."""
    tree = handed_over(project)
    project.write("plan/decision-log.md", project.read("plan/decision-log.md") + "\nA later entry.\n")
    project.write("archive/2026-12-01_e0.toml", "seed = 0\n")
    project.write("team/delegations.md", project.read("team/delegations.md") + _sound.DELEGATION)
    lessons = "team/lessons/reviewer.md"
    project.write(lessons, _sound.under(project.read(lessons), "## In effect", _sound.LESSON))
    project.commit("Records: an entry, a delegation and a lesson, merged while the task was in review")
    project.git("push", "-q", "origin", "main")
    project.git("fetch", "-q", "origin", cwd=tree)
    code, output, _ = check(project, cwd=tree)
    assert not {4, 10, 11} & set(failed(output)), output
    project.write("plan/decision-log.md", "Rewritten.\n", tree)
    code, output, _ = check(project, cwd=tree)
    assert "plan/decision-log.md was rewritten" in output

def test_4_a_report_needs_no_inner_check_and_a_review_needs_a_report(project):
    project.add_task("S1-T2")
    project.commit("Records: S1-T2 added")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T2")
    project.work("S1-T2", tree)
    project.report("S1-T2", 1, tree)
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 0 and failed(output) == [], output
    (tree / "team/tasks/S1-T2/report-1.md").unlink()
    project.commit("S1-T2: the report, taken back", tree)
    project.review("S1-T2", 1, tree, verdict="changes requested")
    github(project, tree)
    _, output, _ = task_check(project, tree)
    assert 4 in failed(output)
    assert "review-1.md has no report-1.md before it" in output


def test_4_two_rounds_without_inner_checks_pass_task_and_project_checks(project):
    project.add_task("S1-T2")
    project.commit("Records: S1-T2 added")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T2")
    project.work("S1-T2", tree)
    project.report("S1-T2", 1, tree)
    finding = "Findings:\nF1\nStatement: seed not passed\nEvidence:  src/model.py:1\nAffects:   every run\nWeight:    blocks\n"
    project.review("S1-T2", 1, tree, verdict="changes requested", findings=finding)
    project.work("S1-T2", tree, text="VALUE = 3\n")
    project.report("S1-T2", 2, tree, review_answers="Review 1:\n  F1 fixed in 8a1b2c3\n")
    project.review("S1-T2", 2, tree, earlier="Earlier findings:\n  review-1 F1 fixed in 8a1b2c3\n")
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 0 and "10 of 10 passed" in output, output
    code, proj_out, _ = check(project, cwd=tree)
    assert code == 0 and failed(proj_out) == [], proj_out


def test_4_a_round_begun_before_the_last_one_was_reviewed(project):
    tree = handed_over(project)
    project.inner("S1-T2", 2, tree)
    project.report("S1-T2", 2, tree)
    github(project, tree)
    _, output, _ = task_check(project, tree)
    only(output, 4)
    assert "round 1 is not complete, and round 2 has begun: no review-1.md" in output


def test_4_records_committed_out_of_their_order(project):
    project.add_task("S1-T2")
    project.commit("Records: S1-T2 added")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T2")
    project.report("S1-T2", 1, tree)
    project.inner("S1-T2", 1, tree)
    github(project, tree)
    _, output, _ = task_check(project, tree)
    only(output, 4)
    assert "inner-1.md was not committed before report-1.md" in output


def test_5_a_commit_after_a_pass(project):
    tree = handed_over(project)
    project.review("S1-T2", 1, tree)
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 0, output
    project.work("S1-T2", tree, text="VALUE = 3\n")
    github(project, tree)
    _, output, _ = task_check(project, tree)
    only(output, 5)
    assert "1 commits follow review-1.md, whose verdict is \"pass\"" in output


def test_5_an_uncommitted_change_after_a_pass(project):
    tree = handed_over(project)
    project.review("S1-T2", 1, tree)
    github(project, tree)
    project.write("src/model.py", "VALUE = 4\n", tree)
    _, output, _ = task_check(project, tree)
    assert failed(output) == [5, 8], output
    assert "the checkout holds changes after a review with the verdict \"pass\"" in output


def test_5_work_after_a_review_that_asked_for_changes_is_the_next_round(project):
    tree = handed_over(project)
    finding = "Findings:\nF1\nStatement: the seed is not passed on\nEvidence:  src/model.py:1\nAffects:   every run\nWeight:    blocks\n"
    project.review("S1-T2", 1, tree, verdict="changes requested", findings=finding)
    project.work("S1-T2", tree, text="VALUE = 3\n")
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 0, output


def test_6_also_catches_in_progress_branch_behind_default_branch(project):
    project.add_task("S1-T2")
    project.commit("Records: S1-T2 added")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T2")
    project.write("configs/e3.toml", "seed = 3\n")
    project.commit("another task, merged")
    project.git("push", "-q", "origin", "main")
    project.git("fetch", "-q", "origin", cwd=tree)
    github(project, tree)
    _, output, _ = task_check(project, tree)
    only(output, 6)
    assert "the branch is behind origin/main: merge it in before the hand-over" in output
    project.git("merge", "-q", "--no-edit", "origin/main", cwd=tree)
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 0, output


def test_7_a_record_of_the_task_with_an_incomplete_header(project):
    tree = handed_over(project)
    path = "team/tasks/S1-T2/inner-1.md"
    project.write(path, project.read(path, tree).replace("date: 2026-12-03\n", ""), tree)
    project.commit("S1-T2: inner check 1, again", tree)
    github(project, tree)
    _, output, _ = task_check(project, tree)
    only(output, 7)
    assert "inner-1.md: the header has no `date`" in output


def test_7_reads_only_the_records_of_this_task(project):
    tree = handed_over(project)
    project.write("team/tasks/S1-T9/brief.md", "no header\n", tree)
    github(project, tree)
    _, output, _ = task_check(project, tree)
    assert 7 not in failed(output)


def test_8_a_stale_body_before_the_pass_is_a_note(project):
    """The body is what a merge goes on. Before the task has passed, nothing merges, and a stale body misleads nobody."""
    tree = handed_over(project)
    github(project, tree, body=body_of(project, tree).replace("Not done:        none", "Not done:        nothing at all"))
    code, output, _ = task_check(project, tree)
    assert code == 0 and failed(output) == [], output
    assert "note: check 8: the pull request's body is not what `eet check --task S1-T2 --pr-body` prints: refresh it at your " \
           "hand-over" in output


def test_8_a_body_from_before_the_review_is_stale(project):
    """Once the task has passed, the body is what the merge goes on: a stale one fails."""
    tree = handed_over(project)
    github(project, tree)
    project.review("S1-T2", 1, tree)
    _, output, _ = task_check(project, tree)
    only(output, 8)
    assert "refresh it" in output and "note: check 8" not in output


def test_8_github_s_line_ends_and_a_last_empty_line_make_no_difference(project):
    tree = handed_over(project)
    github(project, tree, body=body_of(project, tree).replace("\n", "\r\n") + "\r\n")
    code, output, _ = task_check(project, tree)
    assert code == 0, output


# --- the body of the pull request ---

FORM = spec.fences(spec.section(spec.document("task-workflow.md"), "6. Pull requests"))[0]


def labels(text):
    return [line.split(":")[0] for line in text.split("\n") if re.match(r"[A-Za-z][A-Za-z, ]*:", line)]


def test_the_body_has_the_parts_of_the_design_in_their_order(project):
    tree = handed_over(project)
    project.review("S1-T2", 1, tree)
    body = body_of(project, tree)
    assert labels(body) == labels(FORM)
    assert body.split("\n")[0] == "## S1-T2 · a task"


def test_the_body_at_the_first_push_when_only_the_brief_exists(project):
    project.add_task("S1-T2")
    project.commit("Records: S1-T2 added")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T2")
    body = body_of(project, tree)
    assert "State:           in progress\n" in body
    assert "Records, in team/tasks/S1-T2/:\n  brief.md\n\n" in body
    assert "  [ ] python -m pytest tests   not yet confirmed by the Reviewer" in body
    assert "Not done:        the work is not handed over yet" in body
    assert "team check:      10 of 10 passed" in body


def check_tool():
    """The check tool of this repository, loaded as a module."""
    import importlib.util
    import sys
    sys.path.insert(0, str(spec.ROOT / "tools"))
    found = importlib.util.spec_from_file_location("team_check_tool", spec.ROOT / "tools" / "check.py")
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


def test_a_condition_of_done_when_may_run_over_two_lines(project):
    """Request TR-5 of the fixture experiment: a continuation line was read as a command of its own."""
    check = check_tool()
    body = ("Objective:  build it\n"
            "Done when:\n"
            "  - `python -m pytest tests/unit` passes\n"
            "  - `python -c \"import qubo; print(qubo.Q.shape, qubo.Q.dtype)\"` prints\n"
            "    (8, 8) int64\n"
            "  - the item's status reads one of: checked numerically, sketched,\n"
            "    open\n"
            "Reviewer's checks:\n"
            "  - I will run it\n")
    assert check.commands_of_brief(body) == [
        "python -m pytest tests/unit",
        'python -c "import qubo; print(qubo.Q.shape, qubo.Q.dtype)"',
        "the item's status reads one of: checked numerically, sketched, open"]


def test_a_condition_given_on_the_line_of_the_label_counts(project):
    check = check_tool()
    assert check.commands_of_brief("Done when:  `make test` passes\nMust not: x\n") == ["make test"]


def test_the_body_after_a_hand_over(project):
    tree = handed_over(project)
    project.report("S1-T2", 1, tree, decisions="D-301, D-304")
    body = body_of(project, tree)
    assert "Stage and kind:  stage 1 · code\n" in body
    assert "Plan:            version 1.0, Section 4, stage 1\n" in body
    assert "Owner:           Developer\n" in body
    assert "State:           handed over · round 1\n" in body
    assert "  round 1:  inner-1.md · report-1.md\n" in body
    assert "Log entries:     D-301, D-304\n" in body


def test_the_body_after_changes_were_requested_and_after_the_pass(project):
    tree = handed_over(project)
    findings = ("Findings:\nF1\nStatement: the seed is not passed on\nEvidence:  src/model.py:1\nAffects:   every run\n"
                "Weight:    blocks\nF2\nStatement: a name is unclear\nEvidence:  src/model.py:1\nAffects:   readers\n"
                "Weight:    note\n")
    path = "team/tasks/S1-T2/review-1.md"
    project.review("S1-T2", 1, tree, verdict="changes requested", findings=findings)
    project.write(path, project.read(path, tree).replace("[x] python -m pytest tests", "[ ] python -m pytest tests"), tree)
    body = body_of(project, tree)
    assert "State:           changes requested · round 1\n" in body
    assert "  round 1:  inner-1.md · report-1.md · review-1.md (changes requested)\n" in body
    assert "  [ ] python -m pytest tests   failed\n" in body
    assert "Open findings:   F1 (blocks)\n" in body
    project.commit("S1-T2: review 1", tree)
    project.work("S1-T2", tree, text="VALUE = 3\n")
    project.inner("S1-T2", 2, tree)
    project.report("S1-T2", 2, tree, review_answers="Review 1:\n  F1 fixed in 8a1b2c3\n  F2 fixed in 8a1b2c3\n")
    project.review("S1-T2", 2, tree, commit="8a1b2c3", earlier="Earlier findings:\n  review-1 F1 fixed\n  review-1 F2 fixed\n")
    body = body_of(project, tree)
    assert "State:           passed · round 2\n" in body
    assert "  round 2:  inner-2.md · report-2.md · review-2.md (pass, on commit 8a1b2c3)\n" in body
    assert "  [x] python -m pytest tests   passed\n" in body
    assert "Open findings:   none\n" in body
    assert "team check:      10 of 10 passed" in body


def test_the_body_counts_a_check_that_fails(project):
    tree = handed_over(project)
    project.write("configs/e2.toml", "seed = 2\n", tree)
    assert "team check:      9 of 10 passed" in body_of(project, tree)


def test_pr_body_needs_a_task(project):
    code, _, error = check(project, "--pr-body")
    assert code == 1 and "--pr-body needs --task" in error


def test_an_inner_check_that_lists_no_command_gets_a_note_and_no_failure(project):
    """Issue 58: the form names what the worker ran; a record written before that is noted, not failed."""
    tree = handed_over(project)
    github(project, tree)
    before = task_check(project, tree)[1]
    assert "note: inner-1.md lists no command under `Ran:`" in before
    path = "team/tasks/S1-T2/inner-1.md"
    project.write(path, project.read(path, tree).replace("Findings: none", "Ran: nothing\n\nFindings: none"), tree)
    after = task_check(project, tree)[1]
    assert "lists no command under" not in after and failed(after) == failed(before)


# --- checks 9 and 10 (field hardening: F-3 / #107 and I-3 / #104) ---


def test_9_active_inline_finding_header_and_empty_changes_requested_fail(project):
    tree = handed_over(project)
    project.review("S1-T2", 1, tree, verdict="changes requested")
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 2 and failed(output) == [9], output
    assert 'verdict is "changes requested", but no finding is readable' in output
    inline = "Findings:\nF1 · blocks\nStatement: seed not passed\nEvidence:  src/model.py:1\nAffects:   every run\n"
    project.write("team/tasks/S1-T2/review-1.md",
                  project.read("team/tasks/S1-T2/review-1.md", tree).replace("Findings: none\n", inline), tree)
    project.commit("S1-T2: inline finding header", tree)
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 2 and failed(output) == [9], output
    assert "finding header out of form" in output


FINDING = "Findings:\nF1\nStatement: the model is built again at every step\nEvidence:  src/model.py:1\nAffects:   every run\nWeight:    %s\n"
CARRIED = "to fix. The fix lies outside `May write`, in S1-T9"


def passed_with(project, findings=None, earlier=None, first=None, second=None, before="changes requested", **brief):
    """What `--task` says of a pass: with these findings and entries of `Earlier findings` in its review.

    `first` is the weight of the finding of a round 1 before it, and `second` the weight and the entries of a round 2.
    `before` is the verdict of those rounds.
    """
    tree = handed_over(project, **brief)
    rounds = ([(first, None)] if first else []) + ([second] if second else [])
    for number, (weight, entries) in enumerate(rounds + [(None, earlier)], 1):
        found = FINDING % weight if weight else findings or "Findings: none\n"
        project.review("S1-T2", number, tree, verdict=before if number <= len(rounds) else "pass", findings=found,
                       earlier="Earlier findings:\n%s\n" % entries if entries else "")
        if number <= len(rounds):
            project.work("S1-T2", tree, text="VALUE = %d\n" % (number + 2))
            project.inner("S1-T2", number + 1, tree)
            project.report("S1-T2", number + 1, tree, review_answers="Review %d:\n  F1 disputed: brief.md\n" % number)
    github(project, tree)
    return tree, task_check(project, tree)[1]


@pytest.mark.parametrize("weight, kind, refused", [
    ("blocks", "code", True), ("blocks", "mathematics", True), ("to fix", "code", True), ("to fix. Build it once", "code", True),
    ("to fix", "mathematics", False), ("note", "code", False), ("question", "code", False), (CARRIED, "code", False),
    ("to fix. The fix is in S1-T9", "code", True), ("to fix. The fix lies outside `May write`", "code", True),
    ("to fix. The fix lies outside `May write`, in S1-T2", "code", True), ("blocks. Outside `May write`, in S1-T9", "code", True),
], ids=lambda value: str(value)[:44])
def test_9_what_a_pass_may_not_leave_open(project, weight, kind, refused):
    """D-81: a `blocks` on any task; on code a `to fix`, unless it names another task for a fix outside `May write`."""
    _, output = passed_with(project, findings=FINDING % weight, kind=kind)
    assert ("review-1.md: F1 has the weight" in output) is refused, output
    assert (9 in failed(output)) is refused, output


@pytest.mark.parametrize("first, said, refused", [
    ("to fix", "  review-1 F1 still open", True), ("to fix", "  F1 open: no time", True), ("blocks", "  review-1 F1 open", True),
    ("to fix", "  review-1 F1 fixed, confirmed by running the check again", False),
    ("to fix", "  review-1 F1 withdrawn: brief.md, the first \"done when\"", False), ("note", "  review-1 F1 still open", False),
    ("to fix", "  review-1 F1 open: the fix lies outside `May write`,\n    in S1-T9", False),
    ("to fix", "  F1 deferred: outside `May write`, in S1-T9", False), ("blocks", "  F1 deferred: outside `May write`, in S1-T9", True),
    ("to fix", "  review-1 F1 answered", True), ("to fix", "  review-1 F1 (to fix): fixed", False),
    ("to fix", "  review-1 F1 (to fix): Withdrawn.", True), (CARRIED, "  F1 still open", True),
])
def test_9_the_entry_of_an_earlier_finding_at_a_pass(project, first, said, refused):
    """The entry itself closes the finding or carries it: what the earlier review said of `May write` is not enough."""
    _, output = passed_with(project, first=first, earlier=said)
    assert ("the earlier finding review-1 F1 has the weight" in output) is refused, output
    assert (9 in failed(output)) is refused, output


@pytest.mark.parametrize("first, kind, refused", [
    ("to fix", "code", True), ("blocks", "code", True), ("blocks", "mathematics", True), ("important", "code", True),
    (CARRIED, "code", True), ("to fix", "mathematics", False), ("note", "code", False), ("question", "code", False),
], ids=lambda value: str(value)[:44])
def test_9_an_earlier_finding_that_a_pass_leaves_out(project, first, kind, refused):
    """Silence closes nothing: neither with no `Earlier findings` nor with one that names other findings only."""
    _, output = passed_with(project, first=first, kind=kind)
    assert ("the earlier finding review-1 F1 has" in output and "named by no entry" in output) is refused, output
    assert (9 in failed(output)) is refused, output


def test_9_a_withdrawal_at_a_pass_names_its_evidence(project):
    _, output = passed_with(project, first="to fix", earlier="  review-1 F1 withdrawn")
    assert "withdraws review-1 F1 without naming its evidence" in output and 9 in failed(output), output


@pytest.mark.parametrize("second, said, open_one", [
    (("note", "  review-1 F1 fixed in 8a1b2c3"), None, None),
    (("note", "  review-1 F1 fixed in 8a1b2c3"), "  review-1 F1 open again: the test fails", "review-1 F1"),
    (("to fix", "  review-1 F1 still open"), "  review-1 F1 fixed\n  review-2 F1 fixed", None),
    (("to fix", None), "  F1 fixed", "review-1 F1"),
], ids=["closed in round 2", "closed and open again", "both closed at the pass", "an id that two reviews use"])
def test_9_the_last_entry_on_a_finding_counts_over_the_rounds(project, second, said, open_one):
    """A finding that round 2 closed is not repeated in round 3, and an entry with no review means the newest that holds the id."""
    _, output = passed_with(project, first="to fix", second=second, earlier=said)
    assert output.count("the earlier finding") == (1 if open_one else 0), output
    assert (9 in failed(output)) is bool(open_one), output
    assert open_one is None or "the earlier finding %s has" % open_one in output


@pytest.mark.parametrize("said, refused", [("  review-1 F1 fixed", False), (None, True)])
def test_9_a_pass_that_a_later_pass_replaced(project, said, refused):
    """The newest review is judged, so a pass from before the rule can be put right, and not by leaving its finding out."""
    _, output = passed_with(project, first="to fix", before="pass", earlier=said)
    assert "review-1.md: F1 has the weight" not in output
    assert ("the earlier finding review-1 F1 has the weight" in output) is refused and (9 in failed(output)) is refused, output


def test_9_an_open_entry_that_no_earlier_review_holds(project):
    _, output = passed_with(project, first="to fix", earlier="  review-1 F1 fixed\n  review-1 F7 still open")
    assert "the entry `F7 still open` under `Earlier findings` is open and fits no finding" in output and 9 in failed(output)


@pytest.mark.parametrize("findings", [
    (FINDING % "to fix").replace("Weight:", "Fix:       build it once\nWeight:"), (FINDING % "to fix").replace("Weight:    to fix\n", ""),
    FINDING % "important", (FINDING % "to fix").replace("every run\n", "every run\nof the stage\n")],
    ids=["a line before the weight", "no weight", "an unknown weight", "a wrapped line with no indent"])
def test_9_a_pass_with_a_finding_whose_weight_cannot_be_read(project, findings):
    """The replay of S7-T44 wrote `Fix:` before `Weight:`, and the weight was lost: such a finding is not taken for a note."""
    _, output = passed_with(project, findings=findings)
    assert "review-1.md: F1 has no weight that can be read" in output and 9 in failed(output), output


def test_a_closed_task_that_passed_with_a_to_fix_open_keeps_the_project_s_checks(project):
    """The rule holds from D-81 on: `--task` and the delivery ask it, and the project's checks leave the old records alone."""
    tree, output = passed_with(project, findings=FINDING % "to fix")
    assert 9 in failed(output)
    code, whole, _ = check(project, cwd=tree)
    assert code == 0 and "to fix" not in whole, whole


def test_9_inner_check_answer_form_and_project_checks(project):
    project.add_task("S1-T2")
    project.commit("Records: S1-T2 added")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T2")
    project.work("S1-T2", tree)
    finding = "Findings:\nF1\nStatement: a setting is written in the code\nEvidence:  src/model.py:1\nAffects:   every run\n"
    project.inner("S1-T2", 1, tree, findings=finding)
    project.report("S1-T2", 1, tree, inner_answers="  F1 done\n")
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 2 and failed(output) == [9], output
    assert "begin each line `F<n> fixed in <commit>` or `F<n> open: <why>`" in output
    project.write("team/tasks/S1-T2/report-1.md",
                  project.read("team/tasks/S1-T2/report-1.md", tree).replace("  F1 done\n", "  F1 fixed in 8a1b2c3\n"), tree)
    project.commit("S1-T2: fix inner answer line", tree)
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 0, output
    # A project-level fault (broken link in a file of the task) is caught by check 9 too.
    project.write("team/tasks/S1-T2/report-1.md",
                  project.read("team/tasks/S1-T2/report-1.md", tree) + "\nSee [missing](../../../src/does-not-exist.py).\n", tree)
    project.commit("S1-T2: broken reference", tree)
    github(project, tree)
    code, output, _ = task_check(project, tree)
    assert code == 2 and failed(output) == [9], output
    assert "does-not-exist.py" in output


def test_10_pr_tests_status_and_offline(project):
    tree = handed_over(project)
    head = project.head(tree)
    body = body_of(project, tree)
    project.fake_gh({"pr view": json.dumps({"title": TITLE, "body": body, "headRefOid": head,
                                            "statusCheckRollup": [{"name": "project-tests", "conclusion": "FAILURE"}]})})
    code, output, _ = task_check(project, tree)
    assert code == 2 and failed(output) == [10], output
    assert "the pull request's `project-tests` check failed (failure)" in output
    # Offline mode skips GitHub altogether.
    before_calls = len(project.gh_calls())
    project.fake_gh({})
    code, output, _ = check(project, "--task", "S1-T2", "--offline", cwd=tree)
    assert code == 0 and len(project.gh_calls()) == before_calls, output
    # At a pass, tests must be SUCCESS on the reviewed commit (headRefOid == HEAD^).
    reviewed = project.head(tree)
    project.review("S1-T2", 1, tree)
    body = body_of(project, tree)
    project.fake_gh({"pr view": json.dumps({"title": TITLE, "body": body, "headRefOid": reviewed,
                                            "statusCheckRollup": [{"name": "project-tests", "status": "IN_PROGRESS", "conclusion": ""}]})})
    code, output, _ = task_check(project, tree)
    assert code == 2 and failed(output) == [10], output
    project.fake_gh({"pr view": json.dumps({"title": TITLE, "body": body, "headRefOid": "deadbeef",
                                            "statusCheckRollup": [{"name": "project-tests", "conclusion": "SUCCESS"}]})})
    code, output, _ = task_check(project, tree)
    assert code == 2 and failed(output) == [10], output
    project.fake_gh({"pr view": json.dumps({"title": TITLE, "body": body, "headRefOid": project.head(tree),
                                            "statusCheckRollup": [{"name": "project-tests", "conclusion": "SUCCESS"}]})})
    code, output, _ = task_check(project, tree)
    assert code == 0, output
    # TR-8: a cancelled run superseded by a passing run on the same commit passes check 10.
    project.fake_gh({"pr view": json.dumps({"title": TITLE, "body": body, "headRefOid": project.head(tree),
                                            "statusCheckRollup": [
                                                {"name": "project-tests", "conclusion": "CANCELLED", "completedAt": "2026-12-06T12:00:00Z"},
                                                {"name": "project-tests", "conclusion": "SUCCESS", "completedAt": "2026-12-06T12:05:00Z"},
                                            ]})})
    code, output, _ = task_check(project, tree)
    assert code == 0, output
    project.fake_gh({"pr view": json.dumps({"title": TITLE, "body": body, "headRefOid": project.head(tree),
                                            "statusCheckRollup": [
                                                {"name": "project-tests", "conclusion": "SUCCESS", "completedAt": "2026-12-06T12:00:00Z"},
                                                {"name": "project-tests", "conclusion": "CANCELLED", "completedAt": "2026-12-06T12:01:00Z"},
                                            ]})})
    code, output, _ = task_check(project, tree)
    assert code == 0, output
    # A solitary CANCELLED run or a later FAILURE still fails check 10.
    project.fake_gh({"pr view": json.dumps({"title": TITLE, "body": body, "headRefOid": project.head(tree),
                                            "statusCheckRollup": [{"name": "project-tests", "conclusion": "CANCELLED"}]})})
    code, output, _ = task_check(project, tree)
    assert code == 2 and failed(output) == [10], output
    project.fake_gh({"pr view": json.dumps({"title": TITLE, "body": body, "headRefOid": project.head(tree),
                                            "statusCheckRollup": [
                                                {"name": "project-tests", "conclusion": "SUCCESS", "completedAt": "2026-12-06T12:00:00Z"},
                                                {"name": "project-tests", "conclusion": "FAILURE", "completedAt": "2026-12-06T12:05:00Z"},
                                            ]})})
    code, output, _ = task_check(project, tree)
    assert code == 2 and failed(output) == [10], output
    # A completed SUCCESS followed by an in-progress/queued duplicate (e.g. from gh pr edit) still counts as SUCCESS.
    project.fake_gh({"pr view": json.dumps({"title": TITLE, "body": body, "headRefOid": project.head(tree),
                                            "statusCheckRollup": [
                                                {"name": "project-tests", "conclusion": "SUCCESS", "completedAt": "2026-12-06T12:00:00Z"},
                                                {"name": "project-tests", "status": "QUEUED", "conclusion": "", "startedAt": "2026-12-06T12:01:00Z"},
                                            ]})})
    code, output, _ = task_check(project, tree)
    assert code == 0, output


def test_9_runs_task_verifies_run_commit_and_allows_unrelated_main_merges(project):
    project.add_task("S1-T5", kind="runs", owner="experimenter")
    project.commit("Records: S1-T5")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T5", kind="runs", owner="experimenter", may_write=("configs/**", "runs/**"))
    # Set brief inputs to watch src/model.py specifically
    brief_text = project.read("team/tasks/S1-T5/brief.md", tree).replace("inputs: []", "inputs: [src/model.py]")
    project.write("team/tasks/S1-T5/brief.md", brief_text, tree)
    project.git("commit", "-q", "--amend", "--no-edit", "team/tasks/S1-T5/brief.md", cwd=tree)
    run_sha = project.work("S1-T5", tree, path="configs/e1.toml", text="seed = 7\n")
    project.work("S1-T5", tree, path="runs/SHA256SUMS", text="abc  r-0001.json\n")
    # Missing run_commit fails check 9.
    project.report("S1-T5", 1, tree, owner="experimenter")
    code, output, _ = check(project, "--task", "S1-T5", "--offline", cwd=tree)
    assert code == 2 and failed(output) == [9] and "run_commit" in output, output
    # Recording run_commit passes check 9.
    rep = project.read("team/tasks/S1-T5/report-1.md", tree).replace("status: submitted", "status: submitted\nrun_commit: " + run_sha[:12])
    project.write("team/tasks/S1-T5/report-1.md", rep, tree)
    project.commit("S1-T5: add run_commit", tree)
    code, output, _ = check(project, "--task", "S1-T5", "--offline", cwd=tree)
    assert code == 0, output
    # Merging an unrelated change from main does NOT force a re-run.
    project.write("src/other.py", "OTHER = 1\n")
    project.commit("S1-T6: unrelated baseline (#9)")
    project.git("push", "-q", "origin", "main")
    project.git("merge", "--no-edit", "origin/main", cwd=tree)
    code, output, _ = check(project, "--task", "S1-T5", "--offline", cwd=tree)
    assert code == 0, output
    # Editing config on the branch after run_commit fails check 9.
    project.work("S1-T5", tree, path="configs/e1.toml", text="seed = 99\n")
    code, output, _ = check(project, "--task", "S1-T5", "--offline", cwd=tree)
    assert code == 2 and failed(output) == [9] and "configs/e1.toml" in output, output
    # Re-running updates run_commit; then merging a main change to watched input src/model.py fails check 9.
    new_sha = project.head(tree)
    rep = project.read("team/tasks/S1-T5/report-1.md", tree).replace(run_sha[:12], new_sha)
    project.write("team/tasks/S1-T5/report-1.md", rep, tree)
    project.commit("S1-T5: update run_commit", tree)
    code, output, _ = check(project, "--task", "S1-T5", "--offline", cwd=tree)
    assert code == 0, output
    project.write("src/model.py", "VALUE = 42\n")
    project.commit("S1-T7: change watched model (#10)")
    project.git("push", "-q", "origin", "main")
    project.git("merge", "--no-edit", "origin/main", cwd=tree)
    code, output, _ = check(project, "--task", "S1-T5", "--offline", cwd=tree)
    assert code == 2 and failed(output) == [9] and "src/model.py" in output, output


# --- issue 153: task folder may_write rejection & non-protocol file rejection ---

@pytest.mark.parametrize("bad_entry", ["team/tasks/S1-T3/notes/**", "team/tasks/S1-T3/extra.md", "team/tasks/**"])
def test_brief_may_write_naming_task_folder_fails_task_and_project_checks(project, bad_entry):
    project.add_task("S1-T3")
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T3", may_write=("src/**", bad_entry))
    code, output, _ = check(project, "--task", "S1-T3", "--offline", cwd=tree)
    assert code == 2 and 7 in failed(output) and bad_entry in output, output
    code_all, out_all, _ = check(project, cwd=tree)
    assert code_all == 2 and 1 in failed(out_all) and bad_entry in out_all, out_all


def test_non_protocol_file_committed_inside_task_folder_fails_check_2_and_project_check_5(project):
    project.add_task("S1-T3")
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T3", may_write=("src/**", "team/tasks/S1-T3/notes/**"))
    project.write("team/tasks/S1-T3/notes/a.md", "scratch\n", tree)
    project.commit("S1-T3: stray note inside task folder", tree)
    code, output, _ = check(project, "--task", "S1-T3", "--offline", cwd=tree)
    assert code == 2 and 2 in failed(output) and "team/tasks/S1-T3/notes/a.md" in output, output
    code_all, out_all, _ = check(project, cwd=tree)
    assert code_all == 2 and 5 in failed(out_all) and "team/tasks/S1-T3/notes/a.md" in out_all, out_all


def test_pre_0234_merged_brief_with_task_folder_may_write_is_grandfathered(project):
    project.add_task("S1-T1")
    project.write("team/deploy-lock.json", '{"team_version": "0.1.0"}\n')  # the project held the team's files then, of a release before 0.23.4
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T1", may_write=("src/**", "team/tasks/S1-T1/**"))
    project.work("S1-T1", tree)
    project.report("S1-T1", 1, tree)
    project.review("S1-T1", 1, tree)
    project.merge("S1-T1", tree)
    project.set_state("S1-T1", "closed")
    project.git("rm", "-q", "team/deploy-lock.json")
    project.commit("close S1-T1")
    project.git("push", "-q", "origin", "main")
    code, output, _ = check(project)
    assert failed(output) == [], output


# --- issue 151: post-round-3 brief fails check 4 early; pre-round-3 brief amendments pass ---

def test_4_brief_added_after_round_3_review_fails_early_while_earlier_amendments_pass(project):
    project.add_task("S1-T3")
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T3", may_write=("src/**",))
    # Multiple brief amendments before review-3.md are valid.
    project.write("team/tasks/S1-T3/brief-2.md", project.brief("S1-T3", may_write=("src/**",)), tree)
    project.commit("S1-T3: brief-2", tree)
    project.report("S1-T3", 1, tree)
    project.review("S1-T3", 1, tree, verdict="changes requested", findings="Findings:\n  F1 [blocks] fix it\n")
    project.write("team/tasks/S1-T3/brief-3.md", project.brief("S1-T3", may_write=("src/**",)), tree)
    project.commit("S1-T3: brief-3", tree)
    project.report("S1-T3", 2, tree, review_answers="Review findings: F1 fixed\n")
    project.review("S1-T3", 2, tree, verdict="changes requested", findings="Findings:\n  F2 [blocks] still broken\n")
    project.write("team/tasks/S1-T3/brief-4.md", project.brief("S1-T3", may_write=("src/**",)), tree)
    project.commit("S1-T3: brief-4", tree)
    project.report("S1-T3", 3, tree, review_answers="Review findings: F2 fixed\n")
    project.review("S1-T3", 3, tree, verdict="blocked", findings="Findings:\n  F3 [blocks] blocked\n")
    code, output, _ = check(project, "--task", "S1-T3", "--offline", cwd=tree)
    assert 4 not in failed(output), output
    # Adding brief-5.md AFTER review-3.md immediately fails check 4.
    project.write("team/tasks/S1-T3/brief-5.md", project.brief("S1-T3", may_write=("src/**",)), tree)
    project.commit("S1-T3: brief-5 after round 3", tree)
    code, output, _ = check(project, "--task", "S1-T3", "--offline", cwd=tree)
    assert code == 2 and 4 in failed(output), output
    assert "brief-5.md was added after review-3.md" in output and "dropped.md" in output, output


# --- issue 126: authorlib.check_triad rollup normalization ---

def test_authorlib_check_triad_prefers_terminal_and_active_over_cancelled():
    import sys
    sys.path.insert(0, str(spec.ROOT / "tools"))
    import authorlib  # noqa: E402

    def state_map(rollup):
        return {entry["name"]: entry["state"] for entry in authorlib.check_triad(rollup)}

    # CANCELLED first, SUCCESS second -> passing
    assert state_map([
        {"name": "project-tests", "conclusion": "CANCELLED", "completedAt": "2026-12-06T10:00:00Z"},
        {"name": "project-tests", "conclusion": "SUCCESS", "completedAt": "2026-12-06T10:10:00Z"},
    ])["project-tests"] == "passing"
    # SUCCESS first, CANCELLED second in array order -> still passing
    assert state_map([
        {"name": "project-tests", "conclusion": "SUCCESS", "completedAt": "2026-12-06T10:10:00Z"},
        {"name": "project-tests", "conclusion": "CANCELLED", "completedAt": "2026-12-06T10:00:00Z"},
    ])["project-tests"] == "passing"
    # CANCELLED + newer IN_PROGRESS rerun -> running
    assert state_map([
        {"name": "project-tests", "conclusion": "CANCELLED", "completedAt": "2026-12-06T10:00:00Z"},
        {"name": "project-tests", "status": "IN_PROGRESS", "startedAt": "2026-12-06T10:05:00Z"},
    ])["project-tests"] == "running"
    # Solitary CANCELLED -> failing
    assert state_map([
        {"name": "project-tests", "conclusion": "CANCELLED", "completedAt": "2026-12-06T10:00:00Z"},
    ])["project-tests"] == "failing"


# --- issue 144: report pull-request link optional on single-push hand-over ---

def test_1_report_without_pr_url_passes_and_mismatched_url_emits_note(project):
    tree = handed_over(project)
    report_path = "team/tasks/S1-T2/report-1.md"
    raw = project.read(report_path, tree)
    # Remove the PR URL from the report's first line (single-push hand-over before gh pr create).
    without_url = re.sub(r"^(S1-T2 · handed over) · https://\S+$", r"\1", raw, count=1, flags=re.M)
    assert "https://" not in without_url
    project.write(report_path, without_url, tree)
    project.commit("S1-T2: report without pre-existing PR URL", tree)
    body = body_of(project, tree)
    project.fake_gh({"pr view": json.dumps({
        "title": TITLE,
        "body": body,
        "url": "https://github.com/owner/project/pull/7",
    })})
    code, output, _ = task_check(project, tree)
    assert code == 0 and "10 of 10 passed" in output and "note: check 1:" not in output, output

    # If an older or guessed URL differs from the branch's actual PR URL, check 1 still passes and emits a note.
    wrong_url = without_url.replace("S1-T2 · handed over", "S1-T2 · handed over · https://github.com/owner/project/pull/99", 1)
    project.write(report_path, wrong_url, tree)
    project.commit("S1-T2: report with guessed PR URL", tree)
    project.fake_gh({"pr view": json.dumps({
        "title": TITLE,
        "body": body_of(project, tree),
        "url": "https://github.com/owner/project/pull/7",
    })})
    code, output, _ = task_check(project, tree)
    assert code == 0 and "10 of 10 passed" in output, output
    assert "note: check 1: report-1.md names https://github.com/owner/project/pull/99" in output
    assert "https://github.com/owner/project/pull/7 (resolved from the branch)" in output


# --- issue 143: effective brief inputs and added checksum manifests after run_commit ---

def test_9_runs_task_exempts_newly_added_checksum_manifest_of_unchanged_files(project):
    import hashlib
    project.add_task("S1-T5", kind="runs", owner="experimenter")
    project.commit("Records: S1-T5")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T5", kind="runs", owner="experimenter", may_write=("configs/**", "runs/**", "data/**"))
    # brief.md initially names a non-existent checksum list; brief-2.md replaces inputs cleanly.
    brief1 = project.read("team/tasks/S1-T5/brief.md", tree)
    project.write("team/tasks/S1-T5/brief.md", brief1.replace("inputs: []", "inputs: [data/missing_old.csv]"), tree)
    project.git("commit", "-q", "--amend", "--no-edit", "team/tasks/S1-T5/brief.md", cwd=tree)
    project.write("team/tasks/S1-T5/brief-2.md", brief1.replace("inputs: []", "inputs: [src/model.py, data/split/SHA256SUMS]"), tree)
    project.commit("S1-T5: brief-2 replacing inputs", tree)

    run_sha = project.work("S1-T5", tree, path="configs/e1.toml", text="seed = 7\n")
    project.work("S1-T5", tree, path="runs/S1-T5.sha256", text="%s  r-0001.json\n" % ("a" * 64))

    # Add a new checksum manifest on the branch AFTER run_commit referencing unchanged src/model.py and untracked load.csv.
    model_digest = hashlib.sha256((tree / "src/model.py").read_bytes()).hexdigest()
    manifest_body = "%s  src/model.py\n%s  load.csv\n" % (model_digest, "b" * 64)
    project.work("S1-T5", tree, path="data/split/SHA256SUMS", text=manifest_body)
    project.report("S1-T5", 1, tree, owner="experimenter")
    rep = project.read("team/tasks/S1-T5/report-1.md", tree).replace("status: submitted", "status: submitted\nrun_commit: " + run_sha)
    project.write("team/tasks/S1-T5/report-1.md", rep, tree)
    project.commit("S1-T5: record run_commit", tree)

    code, output, _ = check(project, "--task", "S1-T5", "--offline", cwd=tree)
    assert code == 0, output

    # Also test a newly added `.sha256` manifest arriving via `main` merge under a watched input path.
    project.write("configs/inputs.sha256", "%s  src/model.py\n" % model_digest)
    project.commit("S1-T6: commit configs/inputs.sha256 (#9)")
    project.git("push", "-q", "origin", "main")
    project.git("merge", "--no-edit", "origin/main", cwd=tree)
    code, output, _ = check(project, "--task", "S1-T5", "--offline", cwd=tree)
    assert code == 0, output

    # Failure case 1: wrong digest for an existing file on disk fails check 9!
    project.work("S1-T5", tree, path="data/split/bad_digest.sha256", text="%s  src/model.py\n" % ("0" * 64))
    code, output, _ = check(project, "--task", "S1-T5", "--offline", cwd=tree)
    assert code == 2 and failed(output) == [9] and "bad_digest.sha256" in output, output
    project.git("reset", "--hard", "HEAD~1", cwd=tree)

    # Failure case 2: non-checksum config content inside a newly added `.sha256` file fails check 9!
    project.work("S1-T5", tree, path="configs/sneaky.sha256", text="seed = 999\n")
    code, output, _ = check(project, "--task", "S1-T5", "--offline", cwd=tree)
    assert code == 2 and failed(output) == [9] and "sneaky.sha256" in output, output
    project.git("reset", "--hard", "HEAD~1", cwd=tree)

    # Failure case 3: modifying a `.sha256` manifest that ALREADY existed at `run_commit` fails check 9!
    pre_existing = project.work("S1-T5", tree, path="data/pre.sha256", text="%s  load.csv\n" % ("c" * 64))
    rep2 = project.read("team/tasks/S1-T5/report-1.md", tree).replace("run_commit: " + run_sha, "run_commit: " + pre_existing)
    project.write("team/tasks/S1-T5/report-1.md", rep2, tree)
    project.commit("S1-T5: advance run_commit to include pre.sha256", tree)
    assert check(project, "--task", "S1-T5", "--offline", cwd=tree)[0] == 0
    project.work("S1-T5", tree, path="data/pre.sha256", text="%s  load.csv\n" % ("d" * 64))
    code, output, _ = check(project, "--task", "S1-T5", "--offline", cwd=tree)
    assert code == 2 and failed(output) == [9] and "data/pre.sha256" in output, output


# --- issue 141: Check 10 refuses `pass` while pull request is still a draft ---

def test_10_refuses_passing_verdict_while_pull_request_is_still_draft(project):
    tree = handed_over(project)
    project.review("S1-T2", 1, tree)
    body = body_of(project, tree)
    project.fake_gh({"pr view": json.dumps({
        "title": TITLE,
        "body": body,
        "isDraft": True,
        "headRefOid": project.head(tree),
        "statusCheckRollup": [{"name": "project-tests", "conclusion": "SUCCESS", "completedAt": "2026-12-10T12:00:00Z"}],
    })})
    code, output, _ = task_check(project, tree)
    assert code == 2 and failed(output) == [10] and "still a draft" in output, output

    # Once marked ready (`isDraft: False`), Check 10 passes!
    project.fake_gh({"pr view": json.dumps({
        "title": TITLE,
        "body": body,
        "isDraft": False,
        "headRefOid": project.head(tree),
        "statusCheckRollup": [{"name": "project-tests", "conclusion": "SUCCESS", "completedAt": "2026-12-10T12:01:00Z"}],
    })})
    code, output, _ = task_check(project, tree)
    assert code == 0, output


