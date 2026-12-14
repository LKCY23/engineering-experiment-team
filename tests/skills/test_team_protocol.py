"""The skill `team-protocol` says what the designs say (implementation plan, P1-3)."""
import re

import _skills
import spec

DESIGN = spec.document("DESIGN.md")
WORKFLOW = spec.document("task-workflow.md")
CHECKING = spec.document("checking-protocol.md")
HANDOVER = _skills.text("team-protocol", "reference/handover.md")
RECORDS = _skills.text("team-protocol", "reference/records.md")
PULLS = _skills.text("team-protocol", "reference/pull-requests.md")
SKILL = _skills.text("team-protocol")

TYPES = spec.fences(spec.section(DESIGN, "7.2 The common header"))[0].split("type: ")[1].split("\n")[0].split(" | ")
STATUSES = spec.fences(spec.section(DESIGN, "7.2 The common header"))[0].split("status: ")[1].split("\n")[0].split(" | ")


def test_the_six_reference_files_of_the_design_exist():
    folder = _skills.SKILLS / "team-protocol" / "reference"
    assert sorted(path.name for path in folder.iterdir()) == [
        "closing-worktrees.md", "handover.md", "plan-change.md", "pull-requests.md", "records.md", "stage-close.md"]


# --- every example record has a complete header ---

def examples():
    found = []
    for file in ("reference/handover.md", "reference/records.md", "reference/plan-change.md"):
        found += [(file, header, body) for header, body in _skills.records(_skills.text("team-protocol", file))]
    return found


def test_every_example_record_has_the_common_header():
    assert len(examples()) >= 8
    for file, header, _ in examples():
        if header["type"] in ("lessons", "request"):
            continue  # these two have their own headers, given by their designs
        for field in ("type", "id", "role", "date", "status", "inputs", "ai-drafted"):
            assert field in header, f"{file}: {header.get('type')} has no {field}"
        assert header["type"] in TYPES and header["status"] in STATUSES
        assert header["ai-drafted"] is True


def test_there_is_an_example_of_each_record_of_a_task():
    kinds = [header["type"] for _, header, _ in examples()]
    for kind in ("brief", "inner", "report", "review", "audit", "note", "change", "request"):
        assert kind in kinds, kind


def example(kind):
    return next((header, body) for _, header, body in examples() if header["type"] == kind)


def test_the_brief_carries_what_the_tools_read_and_what_the_design_lists():
    header, body = example("brief")
    for field in ("title", "owner", "kind", "stage", "branch", "plan", "may_write"):
        assert field in header, field
    assert header["kind"] in ("code", "runs", "results", "mathematics", "card")
    assert isinstance(header["may_write"], list)
    design = spec.fences(spec.section(DESIGN, "5.3 The three hand-over documents"))[0]
    for label in _skills.labels(design):
        assert label in _skills.labels(body), label
    assert "Reviewer's checks" in _skills.labels(body), "the contract check adds the Reviewer's checks"


def test_the_report_holds_the_facts_the_design_lists_and_nothing_to_argue_with():
    header, body = example("report")
    assert header["round"] == 2
    design = spec.fences(spec.section(DESIGN, "5.3 The three hand-over documents"))[1]
    for label in _skills.labels(design):
        if label != "First line":
            assert label in _skills.labels(body), label
    assert re.match(r"\nS1-T3 · handed over(?: · https://|\n)", body)
    assert "Models" in _skills.labels(body), "the models design asks every report to name model and effort"
    assert re.search(r"^Review 1:$", body, re.M), "from round 2 on, the last review's findings are answered"
    for answer in ("fixed in", "disputed:", "answer:"):
        assert answer in body


def test_the_review_names_its_verdict_and_its_commit():
    header, body = example("review")
    assert header["verdict"] in ("pass", "changes requested", "blocked")
    assert re.fullmatch(r"[0-9a-f]{7,40}", str(header["commit"]))
    assert body.lstrip().startswith(f"{header['id']} · {header['verdict']}")
    design = spec.fences(spec.section(DESIGN, "5.3 The three hand-over documents"))[2]
    for label in _skills.labels(design):
        if label != "First line":
            assert label in _skills.labels(body), label
    assert "withdrawn:" in body, "a withdrawn finding names its evidence"


def test_a_finding_has_the_form_of_the_checking_protocol():
    design = spec.fences(spec.section(CHECKING, "6. Findings, the verdict and rounds"))[0]
    built = next(block for block in spec.fences(HANDOVER) if block.startswith("F3\n"))
    assert _skills.labels(built) == _skills.labels(design) == ["Statement", "Evidence", "Affects", "Weight"]
    assert "blocks | to fix | note | question" in built


def test_the_baton_is_the_baton_of_the_task_workflow():
    design = spec.table(spec.section(WORKFLOW, "4. The baton"), "The folder's newest record is...")
    built = spec.table(spec.section(HANDOVER, "2. The baton"), "The folder's newest record is")
    assert len(built) == len(design) == 3
    assert [row[1].split(".")[0] for row in built] == ["The owner", "The Reviewer", "Nobody"]


# --- the pull requests ---

def test_the_bodies_of_records_and_deployment_pull_requests_equal_the_task_workflow():
    design = spec.fences(spec.section(WORKFLOW, "6. Pull requests"))
    built = spec.fences(PULLS)
    for start in ("## Records ·", "## Team ·"):
        assert next(b for b in built if b.startswith(start)) == next(d for d in design if d.startswith(start))


def test_the_commands_of_owner_and_reviewer_are_those_of_the_task_workflow():
    design = spec.fences(spec.section(WORKFLOW, "15. One example, and the decisions"))
    built = spec.fences(PULLS)
    owner, reviewer = built[0], built[1]
    commands = {command for line in (owner + "\n" + reviewer).splitlines() for command in line.split(" && ")}
    for line in design[0].splitlines() + design[1].splitlines():
        if line.startswith("#"):
            continue
        for command in line.split(" && "):
            assert command in commands, command
    assert owner.splitlines()[0].startswith("python3 .claude/team/role.py set"), "the role is set first"
    assert reviewer.splitlines()[0].startswith("python3 .claude/team/role.py set")


# --- closing worktrees ---

def test_the_leave_check_is_the_leave_check_of_the_task_workflow():
    design = spec.table(spec.section(WORKFLOW, "12.6 The leave check"), "#")
    built = spec.table(spec.section(_skills.text("team-protocol", "reference/closing-worktrees.md"), "5. The leave check"), "#")
    assert built == design


def test_the_four_groups_that_are_kept_are_those_of_the_task_workflow():
    design = spec.table(spec.section(WORKFLOW, "12.4 What is kept before a worktree goes"), "Group")
    built = spec.table(_skills.text("team-protocol", "reference/closing-worktrees.md"), "Group")
    assert [row[0] for row in built] == [row[0] for row in design]


# --- SKILL.md itself ---

def test_the_three_classes_and_the_four_hard_limits_are_given():
    rights = spec.document("decision-rights.md")
    limits = [row[1] for row in spec.table(spec.section(rights, "4. Four hard limits"), "#")]
    section = spec.section(SKILL, "3. Sorting a choice")
    assert [row[0] for row in spec.table(section, "Limit")] == limits
    assert [row[1] for row in spec.table(section, "Question")] == ["3", "2", "1"]


def test_the_three_checks_are_those_of_the_checking_protocol():
    design = spec.table(spec.section(CHECKING, "2. The three checks"), "Check")
    built = spec.table(spec.section(SKILL, "4. The three checks"), "Check")
    assert [row[0] for row in built] == [row[0] for row in design]
    assert "at most three rounds" in spec.section(SKILL, "4. The three checks")


def test_the_escalation_rules_are_those_of_the_models_design():
    design = spec.table(spec.section(spec.document("models.md"), "5. Escalation rules"), "#")
    built = spec.table(spec.section(SKILL, "6. Model and effort"), "Rule")
    assert [row[0] for row in built] == [row[0] for row in design] == ["E1", "E2", "E3", "E4", "E5"]
    for mine, theirs in zip(built, design):
        assert mine[2] == theirs[2], "what is raised"


def test_the_types_of_record_are_those_of_the_design():
    row = next(row for row in spec.table(spec.section(RECORDS, "2. The common header"), "Field") if row[0] == "`type`")
    assert spec.code_terms(row[1]) == TYPES
    row = next(row for row in spec.table(spec.section(RECORDS, "2. The common header"), "Field") if row[0] == "`status`")
    assert spec.code_terms(row[1]) == STATUSES


def test_the_request_and_the_lesson_have_the_forms_of_their_designs():
    request = next(b for b in spec.fences(spec.section(spec.document("maintenance.md"), "3.3 The request file")) if b.startswith("---"))
    assert request in spec.fences(RECORDS)
    lesson = spec.fences(spec.section(spec.document("learning.md"), "9. Records and enforcement"))[0]
    entry = lesson[lesson.index("### L-reviewer-3"):lesson.index("\n\n## Promoted")]
    assert entry in spec.fences(RECORDS)


def test_a_role_starts_every_task_by_setting_its_role():
    first = spec.table(spec.section(SKILL, "1. Before anything else"), "Step")[0]
    assert "role.py set <role> <task id>" in first[1]


def test_the_decision_request_and_the_change_request_have_the_forms_of_their_designs():
    plan_change = _skills.text("team-protocol", "reference/plan-change.md")
    design = spec.fences(spec.section(spec.document("decision-rights.md"), "5. Bringing a decision to the author"))[0]
    assert design in spec.fences(plan_change)
    header, body = example("change")
    row = next(row for row in spec.table(spec.section(DESIGN, "6.3 Publishing and changing"), "Step") if row[0] == "Change request")
    for part, label in (("the problem", "Problem"), ("the evidence", "Evidence"), ("the cause", "Cause"),
                        ("the options", "Options"), ("a recommendation", "Recommendation"), ("what is not affected", "Not affected")):
        assert part in row[1] and label in _skills.labels(body), label


def test_the_reserved_classes_are_those_of_the_task_workflow():
    """Issue 50: a role reads what each class covers in a file that is deployed, in the design's words."""
    design = spec.table(spec.section(spec.document("task-workflow.md"), "13.2 The reserved paths"), "Class")
    built = spec.table(_skills.text("team-protocol", "reference/pull-requests.md"), "Class")
    assert len(built) == 6 and [row[:2] for row in built] == [row[:2] for row in design]


def test_the_causes_of_a_block_are_those_of_the_design():
    design = spec.table(spec.section(DESIGN, "5.5 When work is blocked"), "Possible cause")
    built = spec.table(_skills.text("team-protocol", "reference/plan-change.md"), "Possible cause")
    assert built == design
