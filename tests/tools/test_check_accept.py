"""`check.py --accept-note`: the one word that the close of a stage changes in a stage note (issue 55;
skills/team-protocol/reference/stage-close.md, Section 3)."""
import pytest

import _sound
from _sound import check, failed
from fixtures import Project

NOTE = "results/stage-1/NOTE.md"
AUDIT = "results/stage-1/AUDIT.md"


def on_main(project, path, old, new, audited=False):
    """Change a file on the default branch; with `audited`, the audit is written again in the same commit."""
    project.write(path, project.read(path).replace(old, new))
    if audited:
        project.write(AUDIT, project.read(AUDIT) + "\nAudited again.\n")
    project.commit("the default branch: %s" % path)
    project.git("push", "-q", "origin", "main")


@pytest.fixture
def closing(tmp_path):
    """A sound project whose note of stage 1 is `submitted`, its audit passed, and the Coordinator's worktree."""
    project = _sound.build(Project(tmp_path))
    on_main(project, NOTE, "status: accepted", "status: submitted", audited=True)
    project.tree = project.worktree("records", "records")
    return project


def accept(project, stage="stage-1", cwd=None):
    return check(project, "--accept-note", stage, cwd=cwd or project.tree)


def test_the_note_is_set_to_accepted_and_nothing_else_changes(closing):
    code, output, error = accept(closing)
    assert code == 0, error
    assert "results/stage-1/NOTE.md: status accepted" in output and "reserved: the author merges it" in output
    changed = [line for line in closing.git("diff", "-U0", cwd=closing.tree).split("\n")
               if line[:1] in "+-" and line[:3] not in ("+++", "---")]
    assert changed == ["-status: submitted", "+status: accepted"]
    assert closing.git("status", "--porcelain", cwd=closing.tree).split() == ["M", NOTE]


def test_a_note_with_other_line_ends_keeps_them(closing):
    path = closing.root / NOTE
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    closing.write(AUDIT, closing.read(AUDIT) + "\nAudited once more.\n")
    closing.git("-c", "core.autocrlf=false", "commit", "-q", "-am", "the note with other line ends, and its audit")
    closing.git("push", "-q", "origin", "main")
    closing.git("merge", "-q", "origin/main", cwd=closing.tree)
    before = (closing.tree / NOTE).read_bytes()
    assert b"\r\n" in before and accept(closing)[0] == 0
    after = (closing.tree / NOTE).read_bytes()
    assert after == before.replace(b"status: submitted\r\n", b"status: accepted\r\n") and after != before


def test_on_records_the_accepted_note_passes_the_checks_of_the_project(closing):
    accept(closing)
    closing.commit("Records: the note of stage 1 accepted", closing.tree)
    code, output, _ = check(closing, cwd=closing.tree)
    assert code == 0 and failed(output) == [], output


def test_any_other_change_of_a_note_on_records_still_fails_check_5(closing):
    accept(closing)
    closing.write(NOTE, closing.read(NOTE, closing.tree).replace("it does, on this instance", "it always does"), closing.tree)
    closing.commit("Records: the note accepted, and reworded", closing.tree)
    output = check(closing, cwd=closing.tree)[1]
    assert failed(output) == [5] and "results/stage-1/NOTE.md is not one of the Coordinator's records" in output


def test_a_note_set_to_accepted_by_hand_without_a_passed_audit_fails_check_3(closing):
    on_main(closing, AUDIT, "verdict: pass", "verdict: changes requested")
    closing.git("merge", "-q", "origin/main", cwd=closing.tree)
    closing.write(NOTE, closing.read(NOTE, closing.tree).replace("status: submitted", "status: accepted"), closing.tree)
    closing.commit("Records: the note accepted by hand", closing.tree)
    assert 3 in failed(check(closing, cwd=closing.tree)[1])


def test_it_is_refused_anywhere_but_on_records(closing):
    code, _, error = accept(closing, cwd=closing.root)
    assert code == 2 and "on the branch `records`" in error and "this checkout is on main" in error
    assert closing.git("status", "--porcelain") == ""


def test_it_is_refused_until_the_audit_has_passed(closing):
    on_main(closing, AUDIT, "verdict: pass", "verdict: changes requested")
    closing.git("merge", "-q", "origin/main", cwd=closing.tree)
    code, _, error = accept(closing)
    assert code == 2 and 'with the verdict "pass"' in error
    assert closing.git("status", "--porcelain", cwd=closing.tree) == ""


def test_it_is_refused_where_the_note_is_not_the_default_branch_s(closing):
    closing.write(NOTE, closing.read(NOTE, closing.tree) + "\nOne more line.\n", closing.tree)
    code, _, error = accept(closing)
    assert code == 2 and "is not as origin/main holds it" in error
    assert "status: submitted" in closing.read(NOTE, closing.tree)


def test_it_is_refused_where_the_default_branch_has_a_newer_note(closing):
    on_main(closing, NOTE, "it does, on this instance", "it does, on these instances")
    code, _, error = accept(closing)
    assert code == 2 and "merge the default branch first" in error


def test_it_is_refused_where_the_note_changed_after_its_audit(closing):
    """From the automated review of pull request 59: a passed audit says nothing of a note that changed after it."""
    on_main(closing, NOTE, "it does, on this instance", "it does, on every instance")
    closing.git("merge", "-q", "origin/main", cwd=closing.tree)
    code, _, error = accept(closing)
    assert code == 2 and "changed on origin/main after its audit" in error
    assert closing.git("status", "--porcelain", cwd=closing.tree) == ""


@pytest.mark.parametrize("status", ["draft", "checked", "superseded"])
def test_only_a_submitted_note_is_accepted(closing, status):
    on_main(closing, NOTE, "status: submitted", "status: " + status)
    closing.git("merge", "-q", "origin/main", cwd=closing.tree)
    code, _, error = accept(closing)
    assert code == 2 and "only a note that is `submitted`" in error


def test_a_second_run_and_a_stage_that_is_not_there_are_refused(closing):
    assert accept(closing)[0] == 0
    code, _, error = accept(closing)
    assert code == 2 and "is accepted already" in error
    code, _, error = accept(closing, "stage-9")
    assert code == 2 and "there is no results/stage-9/NOTE.md" in error
    code, _, error = accept(closing, "../stage-1")
    assert code == 2


def test_the_pull_request_that_carries_an_accepted_note_is_reserved(closing, tmp_path):
    out = tmp_path / "github-output"
    code, output, _ = check(closing, "--reserved-gate", cwd=closing.tree, env={"GITHUB_OUTPUT": str(out)})
    assert code == 0 and "No reserved path is changed" in output and "reserved=false" in out.read_text()
    accept(closing)
    closing.commit("Records: the note of stage 1 accepted", closing.tree)
    code, output, _ = check(closing, "--reserved-gate", cwd=closing.tree, env={"GITHUB_OUTPUT": str(out)})
    assert code == 0 and "**Reserved: the author merges this pull request, or the Coordinator while the author is away.**" in output
    assert "- The acceptance of a stage note: `results/stage-1/NOTE.md`" in output
    assert out.read_text().splitlines()[-1] == "reserved=true"


def test_a_note_changed_on_a_task_s_branch_is_not_reserved_by_this_rule(closing):
    tree = closing.worktree("wt", "s1/t9-note")
    closing.write(NOTE, closing.read(NOTE, tree) + "\nA line of the Analyst.\n", tree)
    closing.commit("S1-T9: the note", tree)
    assert "No reserved path is changed" in check(closing, "--reserved-gate", cwd=tree)[1]
