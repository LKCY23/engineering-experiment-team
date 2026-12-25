"""The templates hold what their designs specify (implementation plan, P1-2)."""
import json
import sys

import pytest

import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402

TEMPLATES = spec.ROOT / "templates"
DEPLOYMENT = spec.document("deployment.md")


def template(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


def test_exactly_these_templates_exist():
    assert sorted(path.name for path in TEMPLATES.iterdir()) == sorted([
        "project.json", "board.md", "delegations.md", "research-plan.md", "decision-log.md",
        "experiment-log.md", "lessons.md", "models.json", "CLAUDE.block.md", "CODEOWNERS.block", "project-ci"])


def test_the_source_tree_of_the_deployment_design_names_the_same_templates():
    tree = spec.fences(spec.section(DEPLOYMENT, "2. What is deployed"))[0]
    listed = tree.split("templates/")[1].split("VERSION")[0].split()
    assert sorted(listed) == sorted(path.name for path in TEMPLATES.iterdir())


# --- the project map ---

# Fields that only the author can fill; `status` reports each one until it is filled.
TO_FILL = {"author_account", "ci_tests", "team_repository", "project_label"}


def project_map():
    return json.loads(template("project.json"))


def example_map():
    return json.loads(next(block for block in spec.fences(spec.section(DEPLOYMENT, "4. The project map"))
                           if block.lstrip().startswith("{")))


def test_the_project_map_has_every_field_of_the_design():
    fields = set()
    for row in spec.table(spec.section(DEPLOYMENT, "4. The project map"), "Field"):
        fields.update(spec.code_terms(row[0]))
    assert set(project_map()) == fields


def test_the_project_map_equals_the_example_except_where_the_author_must_fill_it():
    built, example = project_map(), example_map()
    assert list(built) == list(example), "the same fields, in the same order"
    for field in built:
        if field in TO_FILL:
            assert built[field] == "TODO" and example[field] == ""
        else:
            assert built[field] == example[field], field


def test_the_project_map_names_a_path_for_every_record():
    row = next(row for row in spec.table(spec.section(DEPLOYMENT, "4. The project map"), "Field")
               if row[0] == "`paths`")
    assert set(project_map()["paths"]) == set(spec.code_terms(row[1]))


def test_every_role_has_its_folders_and_no_two_roles_share_one():
    writes = project_map()["writes"]
    assert set(writes) == {"coordinator", "developer", "experimenter", "reviewer",
                           "mathematician", "librarian", "analyst"}
    patterns = [pattern for role in writes.values() for pattern in role]
    assert len(patterns) == len(set(patterns))


def test_the_reserved_classes_are_r1_to_r6_and_r1_holds_the_teams_rules():
    reserved = project_map()["reserved"]
    assert list(reserved) == ["R1", "R2", "R3", "R4", "R5", "R6"]
    assert {".claude/**", ".github/**", "CLAUDE.md", "team/project.json",
            "team/models.json"} <= set(reserved["R1"])
    assert "team/delegations.md" not in reserved["R1"], "judged by what is changed in it (docs/commands-and-modes.md)"


# --- the model policy ---

def test_the_model_policy_equals_the_starting_policy_of_the_models_design():
    design = json.loads(spec.fences(spec.section(spec.document("models.md"), "4. The policy file"))[0])
    built = json.loads(template("models.json"))
    assert built == design
    assert built["defaults"]["*"]["effort"] == "high"
    assert built["ceiling"] == {"model": "opus", "effort": "xhigh"}


# --- the shared files ---

def test_the_claude_block_equals_the_block_of_the_deployment_design():
    block = next(block for block in spec.fences(spec.section(DEPLOYMENT, "6. The shared files"))
                 if block.startswith("<!-- engineering-experiment-team: begin"))
    assert template("CLAUDE.block.md") == block + "\n"


def test_the_claude_block_is_marked_at_both_ends():
    lines = template("CLAUDE.block.md").splitlines()
    assert lines[0].startswith("<!-- engineering-experiment-team: begin")
    assert lines[-1] == "<!-- engineering-experiment-team: end -->"


def test_the_codeowners_block_is_marked_and_takes_its_entries():
    lines = template("CODEOWNERS.block").splitlines()
    assert lines[0].startswith("# engineering-experiment-team: begin")
    assert lines[1] == "{entries}"
    assert lines[2] == "# engineering-experiment-team: end"


# --- the records ---

def test_the_lessons_template_follows_the_learning_design():
    design = spec.fences(spec.section(spec.document("learning.md"), "9. Records and enforcement"))[0]
    built = template("lessons.md")
    assert built.startswith("---\ntype: lessons\nrole: {role}\nupdated: {date}\n---\n")
    intro = design.split("# Lessons: Reviewer\n\n")[1].split("\n\n## In effect")[0]
    assert intro in built, "the same instruction to the reader as in the design"
    assert "## In effect" in built and "## Promoted, retired and rejected" in built
    assert built.index("## In effect") < built.index("## Promoted, retired and rejected")
    assert "### L-" not in built, "a new lessons file holds no lesson"


def test_the_board_has_the_columns_of_the_task_workflow():
    columns = []
    for row in spec.table(spec.section(spec.document("task-workflow.md"), "7. The board"), "Column"):
        columns += [name.strip() for name in row[0].split(",")]
    header = spec.tables(template("board.md"))[0][0]
    assert header == columns
    assert len(spec.tables(template("board.md"))[0]) == 1, "a new board holds no task"


def test_the_board_ends_with_the_author_s_list():
    tables = spec.tables(template("board.md"))
    assert [header for header, *_ in tables][1] == ["No.", "Since", "What", "Blocks", "Settle it with"]
    assert teamlib.author_list(template("board.md")) == []
    assert teamlib.author_list("# Task board\n") is None, "a board of an earlier release has no list"
    filled = template("board.md") + "| L-1 | 1 Dec | PR 14 changes env/ | S2-T3 | /team-approve PR 14 |\n"
    assert teamlib.author_list(filled) == [{"No.": "L-1", "Since": "1 Dec", "What": "PR 14 changes env/", "Blocks": "S2-T3",
                                            "Settle it with": "/team-approve PR 14"}]
    assert teamlib.board_tasks(filled) == {}, "a row of the list is no task"


def test_the_delegations_template_names_every_field_of_the_decision_rights():
    rows = spec.table(spec.section(spec.document("decision-rights.md"), "6. Delegations"), "Field")
    form = spec.fences(template("delegations.md"))[0]
    assert form.startswith("## G-1 · ")
    for field in [row[0] for row in rows if row[0] != "Number"]:
        assert f"\n{field}:" in form, field
    assert "proposed | in force | withdrawn on <date>" in form
    assert template("delegations.md").rstrip().endswith("## Entries"), "a new file holds no delegation"


def test_the_decision_log_template_carries_the_entry_form_of_the_decision_rights():
    design = spec.fences(spec.section(spec.document("decision-rights.md"), "8. Records and upkeep"))[0]
    form = spec.fences(template("decision-log.md"))[0]
    for line in design.splitlines()[1:]:
        assert line.split(":")[0] + ":" in form, line
    assert form.splitlines()[0].startswith("### D-1 · ")
    assert " · class 2 · " in form.splitlines()[0]
    assert "\nMarks:" in form and "\nAuthor:" in form
    assert "\nEvent:      defect after pass, S1-T3" in form, "the learning report counts these lines"
    assert template("decision-log.md").rstrip().endswith("## Entries")


def test_the_research_plan_template_has_every_part_the_design_requires():
    parts = [row[0] for row in spec.table(spec.section(spec.document("DESIGN.md"), "6.1 What a plan must contain"), "Part")]
    built = template("research-plan.md")
    assert parts[0] == "Header"
    for field in ("Version:", "Date:", "Status:  draft", "Authors:"):
        assert field in built.split("## 1.")[0], field
    headings = [line.split(". ", 1)[1] for line in built.splitlines() if line.startswith("## ")]
    assert headings == parts[1:]


def test_the_experiment_log_template_opens_a_section_before_runs_and_has_a_row_for_each():
    built = template("experiment-log.md")
    form = spec.fences(built)[0]
    assert form.startswith("## E-1 · ")
    for field in ("Plan:", "Hypotheses:", "Opened:", "Results:", "Problems:"):
        assert f"\n{field}" in form, field
    assert "| Run | Configuration | Seed | Started | Ended | Outcome |" in form
    assert built.rstrip().endswith("## Experiments")


@pytest.mark.parametrize("name", ["board.md", "delegations.md", "research-plan.md", "decision-log.md",
                                  "experiment-log.md", "lessons.md"])
def test_no_template_names_a_project(name):
    text = template(name).lower()
    for word in ("ieee", "kaiwu", "qagent", "qubo"):
        assert word not in text
