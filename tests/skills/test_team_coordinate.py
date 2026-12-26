"""The skill `team-coordinate` says what the designs say (implementation plan, P1-4)."""
import _skills
import spec

DESIGN = spec.document("DESIGN.md")
WORKFLOW = spec.document("task-workflow.md")
LEARNING = spec.document("learning.md")
MAINTENANCE = spec.document("maintenance.md")
RIGHTS = spec.document("decision-rights.md")
SKILL = _skills.text("team-coordinate")
START = _skills.text("team-coordinate", "reference/stage-start.md")
FLOW = _skills.text("team-coordinate", "reference/task-flow.md")
DECISIONS = _skills.text("team-coordinate", "reference/decisions.md")
LESSONS = _skills.text("team-coordinate", "reference/lessons-and-requests.md")


def first_column(rows):
    return [row[0] for row in rows]


def test_the_coordinator_sets_its_role_first_and_works_on_the_records_branch():
    steps = spec.table(spec.section(SKILL, "1. Start"), "Step")
    assert "eet role set coordinator records" in steps[0][1]
    assert "`records`" in steps[1][1]
    assert "published" in steps[2][1], "no stage starts from a draft plan"


def test_what_the_coordinator_never_does_is_what_the_design_forbids():
    row = next(row for row in spec.table(spec.section(DESIGN, "3.1 Positioning and boundaries"), "Role") if "Coordinator" in row[0])
    never = " ".join(row[1] for row in spec.table(spec.section(SKILL, "2. What you are accountable for"), "You own")).lower()
    for forbidden in ("write code", "launch a run", "review or certify", "merge", "decision that is the author's"):
        assert forbidden in row[4].lower() and forbidden in never, forbidden


def test_the_five_gates_are_those_of_the_design():
    design = spec.table(spec.section(DESIGN, "5.6 When the author is asked"), "Gate")
    built = spec.table(spec.section(SKILL, "3. The gates"), "Gate")
    assert first_column(built) == first_column(design) == ["1", "2", "3", "4", "5"]
    for mine, theirs in zip(built, design):
        assert mine[1] == theirs[1].split(" (")[0]


def test_the_board_has_the_columns_and_the_states_of_the_designs():
    design = spec.table(spec.section(WORKFLOW, "7. The board"), "Column")
    built = spec.table(spec.section(START, "2. The board"), "Column")
    assert first_column(built) == first_column(design)
    states = []
    for row in spec.table(spec.section(DESIGN, "5.2 Life of a task"), "State"):
        states += [state.strip() for state in row[0].split(",")]
    row = next(row for row in built if row[0] == "State")
    assert spec.code_terms(row[1]) == states


def test_a_stage_starts_only_from_an_approved_task_list():
    steps = spec.table(spec.section(START, "1. The task list"), "#")
    assert "gate 1" in steps[-1][1]
    assert "S<stage>-T<number>" in steps[2][1] and "S<stage>-V<number>" not in steps[2][1]
    assert "only then is a brief sent" in spec.section(START, "1. The task list")


def test_the_brief_passes_the_contract_check_before_it_is_sent():
    steps = spec.table(spec.section(START, "3. A brief"), "#")
    assert "contract check" in steps[2][1] and "no command can test" in steps[2][1]


def test_parallel_pieces_are_decided_before_the_reviewer_and_the_author_see_the_task():
    """The Reviewer reads `workers` in the contract check, and the author's part goes with the task list."""
    steps = spec.table(spec.section(START, "3. A brief"), "#")
    assert steps[1][1].startswith("Parallel pieces are the exception.") and "`workers` and `Parallel`" in steps[2][1]
    listing = spec.table(spec.section(START, "1. The task list"), "#")
    decided = [row for row in listing if "parallel pieces" in row[1]]
    assert len(decided) == 1 and "`Asked of you`" in decided[0][1] and "sub-session" in decided[0][1]
    assert listing.index(decided[0]) < len(listing) - 1 and "gate 1" in listing[-1][1], "before the list goes to the author"


def test_the_life_of_a_task_runs_through_the_states_of_the_design():
    states = [row[3] for row in spec.table(spec.section(FLOW, "1. The steps"), "#")]
    assert states[0] == "proposed" and states[-1] == "closed"
    assert "changes requested, or passed" in states and "merged" in states


def test_merging_is_the_procedure_of_the_task_workflow():
    design = spec.table(spec.section(WORKFLOW, "13.5 Procedure: merging a pull request"), "#")
    built = spec.table(spec.section(FLOW, "2. Merging"), "#")
    assert [row[1].replace("You", "Coordinator") for row in built] == [row[1] for row in design]
    assert "eet deliver <number> --head <commit>" in built[2][2] and "eet deliver <number> --head <commit>" in design[2][2]
    assert "never merge a reserved pull request" in spec.section(FLOW, "2. Merging")


def test_the_causes_of_a_block_are_those_of_the_design():
    design = spec.table(spec.section(DESIGN, "5.5 When work is blocked"), "Possible cause")
    built = spec.table(spec.section(FLOW, "4. When work is blocked"), "Possible cause")
    assert first_column(built) == first_column(design)
    assert [row[1].split(":")[0] for row in built[:-1]] == [row[1].split(":")[0] for row in design[:-1]]


def test_a_run_is_launched_only_at_the_pinned_commit():
    section = spec.section(FLOW, "5. Runs")
    assert "eet check --launch <task id>" in section
    assert "Never from the main folder" in section


def test_a_class_3_entry_cites_its_authority_and_marks_are_a_new_entry():
    rules = dict(spec.table(spec.section(DECISIONS, "1. An entry sent by a role"), "Rule"))
    assert "`Author`" in rules["A class 3 entry cites its authority"] and "`Delegation`" in rules["A class 3 entry cites its authority"]
    assert "new entry" in rules["The author's marks"] and "`Marks`" in rules["The author's marks"]
    form = spec.fences(DECISIONS)[0]
    design = spec.fences(spec.section(RIGHTS, "8. Records and upkeep"))[0]
    for line in design.splitlines()[1:5]:
        assert line in form, line


def test_the_rules_of_delegations_are_those_of_the_decision_rights():
    design = spec.table(spec.section(RIGHTS, "6. Delegations"), "Rule")
    built = " ".join(" ".join(row) for row in spec.table(spec.section(DECISIONS, "3. Delegations"), "Rule"))
    assert "Only the author gives" in design[0][0] and "Only the author gives one" in built
    assert "never stretched to a neighbouring case" in built
    assert "A hard limit is never covered" in DECISIONS


def test_what_a_lesson_may_be_is_what_the_learning_design_says():
    design = spec.table(spec.section(LEARNING, "4. What a lesson may and may not do"), "Rule")
    built = spec.table(spec.section(LESSONS, "1. What a lesson may be"), "Rule")
    assert first_column(built) == first_column(design)
    events = spec.table(spec.section(LEARNING, "5. Where a lesson may come from"), "Event")
    assert spec.table(spec.section(LESSONS, "1. What a lesson may be"), "Event") == events


def test_the_life_of_a_lesson_has_the_six_steps_and_the_five_statuses():
    design = spec.table(spec.section(LEARNING, "6. The life of a lesson"), "#")
    built = spec.table(spec.section(LESSONS, "2. The life of a lesson"), "#")
    assert [row[1] for row in built] == [row[1] for row in design]
    statuses = first_column(spec.table(spec.section(LEARNING, "6. The life of a lesson"), "Status"))
    row = next(row for row in spec.table(spec.section(LESSONS, "2. The life of a lesson"), "Rule") if row[0] == "The statuses")
    assert [f"`{status}`" for status in spec.code_terms(row[1])] == statuses
    assert "not applied in two stages" in built[5][3], "an unused lesson is flagged, not retired (L3)"
    assert "At most 20 in effect" in spec.section(LESSONS, "2. The life of a lesson")


def test_a_request_to_the_team_follows_the_maintenance_design():
    design = spec.table(spec.section(MAINTENANCE, "3.2 A request from a project, in short"), "#")
    built = spec.table(spec.section(LESSONS, "3. A request to the team"), "#")
    assert [row[1] for row in built] == [row[1] for row in design]
    statuses = spec.table(spec.section(MAINTENANCE, "3.3 The request file"), "Status")
    assert first_column(spec.table(spec.section(LESSONS, "3. A request to the team"), "Status")) == first_column(statuses)
    command = spec.fences(spec.section(MAINTENANCE, "3.5 Filing"))[0]
    assert command in spec.fences(LESSONS)
    assert "once" in spec.section(LESSONS, "3. A request to the team")


def test_an_issue_never_carries_research_content():
    design = spec.table(spec.section(MAINTENANCE, "3.4 What an issue may contain"), "May contain")
    section = spec.section(LESSONS, "3. A request to the team").lower()
    for word in ("data", "results", "numbers from runs", "research question", "repository name"):
        assert word in " ".join(row[1] for row in design).lower() and word in section, word
