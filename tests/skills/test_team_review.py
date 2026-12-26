"""The Reviewer's five configurations hold the checks of the checking protocol (implementation plan, P1-5)."""
import pytest

import _skills
import spec

CHECKING = spec.document("checking-protocol.md")
WORKFLOW = spec.document("task-workflow.md")
CONFIGURATIONS = spec.table(spec.section(CHECKING, "5. The outer check"), "Configuration")
SKILLS = [spec.code_terms(row[1])[0] for row in CONFIGURATIONS]


def sentences(text: str) -> list[str]:
    return [sentence.strip().rstrip(".") for sentence in text.split(". ") if sentence.strip()]


def test_there_is_one_configuration_for_each_kind_of_work():
    assert SKILLS == ["team-review-code", "team-review-runs", "team-review-results", "team-review-math", "team-review-card"]
    assert set(SKILLS) <= set(_skills.built())


@pytest.mark.parametrize("row", [row for row in CONFIGURATIONS if row[3] != "Section 7"], ids=lambda row: row[0])
def test_the_standing_list_holds_every_check_of_its_working_method(row):
    skill = spec.code_terms(row[1])[0]
    text = _skills.text(skill)
    for sentence in sentences(row[3]):
        if sentence.startswith("Where the diff touches "):  # a triggered check of code: the trigger and the check are one row
            trigger, check = sentence[len("Where the diff touches "):].split(", confirms ")
            rows = {cells[0].lower(): cells[1] for cells in spec.table(text, "The diff touches")}
            assert rows[trigger].startswith("Confirms " + check), sentence
            continue
        for check in sentence.replace(", and ", ", ").split(", ") if skill == "team-review-runs" else [sentence]:
            check = check if check.startswith("Confirms") else ("Confirms " + check if skill == "team-review-runs" else check)
            assert check in text, f"{skill}: {check}"


def test_the_mathematics_configuration_holds_the_outer_check_of_section_7():
    row = next(row for row in spec.table(spec.section(CHECKING, "7. Mathematics"), "Check") if row[0] == "Outer")
    text = _skills.text("team-review-math")
    for sentence in sentences(row[2]):
        assert sentence in text, sentence


def test_math_proof_is_run_as_a_separate_process_with_the_statement_only():
    text = _skills.text("team-review-math")
    assert ('claude -p "/math-proof:solo DIR=.scratch/math-proof-<task id> <statement file>" --plugin-dir <plugin folder>'
            in spec.fences(text)), "with a run folder that git ignores (issue 75)"
    assert "never the Mathematician's proof" in text
    assert "Use only the short form, `solo`" in text


@pytest.mark.parametrize("skill", SKILLS)
def test_a_configuration_gives_no_tool_to_edit_and_never_the_owners_conversation(skill):
    given = spec.table(spec.section(_skills.text(skill), "What you are given"), "Given")
    assert given[-1] == ["The owner's conversation", "Never"]
    assert any(row[0].startswith("A tool to edit") and row[1].startswith("No") for row in given)


@pytest.mark.parametrize("skill", SKILLS)
def test_a_configuration_states_the_three_conditions_of_a_pass(skill):
    text = _skills.text(skill)
    ran = ("every command of the contract has passed, by your run or by evidence you may accept" if skill == "team-review-code"
           else "every command of the contract passed when you ran it")
    for condition in (ran, "no finding of the weight `blocks` is open",
                      "the list of what you could not check is empty or the Coordinator has accepted it in writing"):
        assert condition in text, condition
    assert "`blocks`, `to fix`, `note` or `question`" in text


@pytest.mark.parametrize("skill", SKILLS)
def test_a_configuration_writes_the_review_in_the_form_of_the_protocol(skill):
    assert "`reference/handover.md` of the skill `team-protocol`" in _skills.text(skill)


def test_only_code_holds_a_pass_for_an_open_to_fix():
    """Issue 162: `to fix` had no effect on a verdict. It has one on code; the other four kinds stay as they were."""
    words = "every `to fix` is fixed, or the finding says that its fix lies outside `May write` and names the Coordinator's task"
    assert [skill for skill in SKILLS if words in _skills.text(skill)] == ["team-review-code"]


def test_the_code_configuration_asks_the_five_questions():
    rows = spec.table(spec.section(_skills.text("team-review-code"), "The standing list"), "Question")
    assert [row[0] for row in rows] == ["1. Is it right?", "2. Does it fit together?", "3. Does it work at real size?",
                                        "4. Does it fail safely?", "5. Is it worth keeping?"]


def test_the_runs_configuration_proves_what_ran():
    text = spec.section(_skills.text("team-review-runs"), "The standing list")
    row = next(row for row in spec.table(spec.section(WORKFLOW, "10. The kinds of work"), "Part") if row[0] == "Prove")
    assert "computes the hash again from the commit's files and compares" in row[1]
    assert "Compute the hash again from the files of that commit and compare" in text
    assert "failed and repeated runs included" in text


def test_the_results_configuration_writes_the_audit():
    text = _skills.text("team-review-results")
    assert "`AUDIT.md`" in text and "`reference/records.md`" in text
    assert "What they mean for the plan is the Coordinator's to decide" in text
