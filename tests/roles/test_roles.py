"""The seven role files say what the design says of each role (implementation plan, P1-6)."""
import re
import sys

import pytest
import yaml

import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
from deploy import as_tracked  # noqa: E402

AGENTS = spec.ROOT / "agents"
DESIGN = spec.document("DESIGN.md")
ROLES = ("coordinator", "developer", "experimenter", "reviewer", "mathematician", "librarian", "analyst")
POSITIONS = {row[0].strip("*").lower(): row for row in spec.table(spec.section(DESIGN, "3.1 Positioning and boundaries"), "Role")}


def role_file(name):
    text = as_tracked((AGENTS / f"{name}.md").read_text(encoding="utf-8"))
    end = text.index("\n---\n", 4)
    return yaml.safe_load(text[4:end]), text[end + 5:]


def test_exactly_the_seven_roles_exist():
    assert sorted(path.stem for path in AGENTS.iterdir()) == sorted(ROLES)
    assert set(POSITIONS) == set(ROLES)


@pytest.mark.parametrize("name", ROLES)
def test_the_header_gives_tools_skills_and_the_default_effort(name):
    header, _ = role_file(name)
    tools = {tool.strip() for tool in header["tools"].split(",")}
    assert tools == {"Read", "Grep", "Glob", "Edit", "Write", "Bash", "WebSearch", "WebFetch", "Agent", "Skill"}
    skills = [skill.strip() for skill in header["skills"].split(",")]
    assert skills[0] == "team-protocol"
    assert ("team-coordinate" in skills) == (name == "coordinator")
    assert header["effort"] == "high"
    assert "model" not in header and "memory" not in header and "permissionMode" not in header


@pytest.mark.parametrize("name", ROLES)
def test_what_the_role_owns_is_the_row_of_the_design(name):
    _, body = role_file(name)
    _, accountable, receives, hands_over, _ = POSITIONS[name]
    owns = dict(spec.table(spec.section(body, "What you own"), "What"))
    assert owns == {"Accountable for": accountable, "Receives": receives, "Hands over": hands_over}


@pytest.mark.parametrize("name", ROLES)
def test_what_the_role_never_does_is_the_list_of_the_design(name):
    _, body = role_file(name)
    listed = [line[2:] for line in spec.section(body, "What you never do").splitlines() if line.startswith("- ")]
    assert listed == [item[0].upper() + item[1:] for item in POSITIONS[name][4].split("; ")]


@pytest.mark.parametrize("name", ROLES)
def test_the_role_sets_itself_before_anything_else(name):
    _, body = role_file(name)
    steps = spec.table(spec.section(body, "Before you start"), "Step")
    task = "records" if name == "coordinator" else "<task id>"
    assert f"python3 .claude/team/role.py set {name} {task}" in steps[1][1]
    assert "team-protocol" in steps[0][1]


@pytest.mark.parametrize("name", ROLES)
def test_no_role_file_names_a_path_of_a_project(name):
    _, body = role_file(name)
    allowed = re.compile(r"python3 \.claude/team/|team/project\.json$|git push origin HEAD:<branch>$|[a-z]+/$")
    for term in spec.code_terms(body):
        if "/" in term:
            assert allowed.match(term), f"{name}: `{term}`"
    for word in ("ieee", "kaiwu", "qubo", "linux44"):
        assert word not in body.lower()


@pytest.mark.parametrize("name", ROLES)
def test_workers_are_of_the_roles_own_kind_and_one_level_deep(name):
    _, body = role_file(name)
    section = spec.section(body, "Your workers")
    assert "a worker of your own kind" in section and "starts no worker of its own" in section
    assert "Your session does the work itself" in section, "the scheduling rule: the session first"
    assert "Parallel pieces are the exception" in section and "turns it on, under `workers`" in section
    if name == "coordinator":
        assert "have no brief, so you use no writing worker" in section and "inner check" not in section
    elif name == "reviewer":
        assert "own no task and have no brief" in section
        assert "never on a task you review" in section
    else:
        assert "only where your brief turns it on, under `workers`" in section
        assert "check your own work in your session" in section


@pytest.mark.parametrize("name", [role for role in ROLES if role != "coordinator"])
def test_a_class_3_choice_stops_the_task_and_only_the_coordinator_asks(name):
    _, body = role_file(name)
    section = spec.section(body, "Deciding")
    assert "stops that task" in section and "Only the Coordinator asks the author" in section


def test_the_coordinator_never_stretches_a_delegation_and_asks_at_the_gates():
    _, body = role_file("coordinator")
    assert "never stretch a delegation" in spec.section(body, "Deciding")
    assert "A hard limit is never covered by a delegation" in spec.section(body, "Deciding")
    assert "five gates" in body


def test_the_reviewer_loads_the_configuration_for_each_kind_of_work():
    _, body = role_file("reviewer")
    row = next(row for row in spec.table(spec.section(body, "How you work"), "Point") if row[0] == "The configurations")
    assert spec.code_terms(row[1]) == ["team-review-code", "team-review-runs", "team-review-results",
                                       "team-review-math", "team-review-card"]
    assert "contract check" in body.lower() and "git push origin HEAD:<branch>" in body


def test_the_experimenter_pins_and_launches_from_a_snapshot():
    _, body = role_file("experimenter")
    work = dict(spec.table(spec.section(body, "How you work"), "Point"))
    assert "check.py --launch <task id>" in work["The pin"]
    assert "Never from the main folder" in work["The snapshot"]
    assert "same budget" in work["The search for settings"]


def test_the_analysts_work_is_the_table_of_the_design():
    _, body = role_file("analyst")
    design = spec.table(spec.section(DESIGN, "3.2 Three points that shape the boundaries"), "Work")
    assert spec.table(spec.section(body, "How you work"), "Work") == design


def test_the_mathematicians_item_is_the_item_of_the_design():
    _, body = role_file("mathematician")
    contents = next(rows for rows in spec.tables(spec.section(DESIGN, "7.3 Protocol of each record")) if rows[0] == ["Record", "Contains"])
    row = next(row for row in contents if row[0] == "Mathematics item")
    item = dict(spec.table(spec.section(body, "How you work"), "Point"))["An item"]
    for term in ("statement.md", "proof.md", "derivation.md", "checks/", "reference-values.json"):
        assert term in spec.code_terms(row[1]) and term in spec.code_terms(item), term
    assert "math-proof" in body


def test_the_librarian_finds_the_sources_itself():
    _, body = role_file("librarian")
    assert "search, open and download what is public" in body and "keep a copy of each source" in body
    assert "not found" in body
