"""The lessons hook and `check.py --lessons` (implementation plan, P2-6; learning design, Sections 8 and 9)."""
import json
import sys

import pytest

import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402

ENTRY = next(block for block in spec.fences((spec.ROOT / "skills/team-protocol/reference/records.md").read_text())
             if block.startswith("### L-reviewer-3"))


def lesson(role, number, status="provisional", do="build one day by hand"):
    text = ENTRY.replace("L-reviewer-3", "L-%s-%d" % (role, number)).replace("Status:    provisional", "Status:    " + status)
    return text.replace("build one day by hand", do)


@pytest.fixture
def learned(project):
    """Lessons for the Reviewer, for the Developer and for every role, on the default branch."""
    def add(name, *entries, later=()):
        text = project.read("team/lessons/%s.md" % name)
        text = text.replace("## In effect\n", "## In effect\n\n" + "\n\n".join(entries) + "\n")
        project.write("team/lessons/%s.md" % name, text + "\n" + "\n\n".join(later) + "\n")

    add("reviewer", lesson("reviewer", 3), lesson("reviewer", 4, status="active", do="run it twice with one seed"),
        later=[lesson("reviewer", 1, status="retired 2026-12-15, superseded by L-reviewer-3", do="an old way"),
               lesson("reviewer", 2, status="rejected 2026-12-16, too narrow", do="a rejected way"),
               lesson("reviewer", 5, status="promoted 0.2.0", do="a promoted way")])
    add("developer", lesson("developer", 1, do="read the specification first"))
    add("all", lesson("all", 1, status="active", do="fetch before you start"))
    project.commit("Records: lessons (#9)")
    project.git("push", "-q", "origin", "main")
    return project


def session_start(project, source="compact", session="session-1", cwd=None, **fields):
    payload = {"hook_event_name": "SessionStart", "source": source, "session_id": session}
    payload.update(fields)
    return project.hook("lessons.py", payload, cwd=cwd)


def subagent_start(project, agent_type, cwd=None):
    payload = {"hook_event_name": "SubagentStart", "agent_id": "agent-1", "agent_type": agent_type}
    return project.hook("lessons.py", payload, cwd=cwd)


# --- a session, after compaction and when it resumes ---

@pytest.mark.parametrize("source", ["compact", "resume"])
def test_a_session_gets_the_lessons_of_its_role_and_those_for_every_role(learned, source):
    teamlib.write_marker(learned.root, "session-1", "reviewer", "S1-T3")
    done = session_start(learned, source=source)
    assert done.returncode == 0, done.stderr
    assert "You work in this session as the reviewer, on the task S1-T3" in done.stdout
    for present in ("L-reviewer-3", "L-reviewer-4", "L-all-1", "run it twice with one seed", "fetch before you start"):
        assert present in done.stdout, present
    for absent in ("L-reviewer-1", "L-reviewer-2", "L-reviewer-5", "an old way", "a promoted way", "L-developer-1"):
        assert absent not in done.stdout, absent


def test_the_printed_lessons_are_whole_entries_with_every_field(learned):
    teamlib.write_marker(learned.root, "session-1", "developer", "S1-T3")
    printed = session_start(learned).stdout
    entry = lesson("developer", 1, do="read the specification first")
    assert entry in printed
    assert "A lesson only adds to the rules" in printed


def test_a_session_without_a_role_is_told_so_and_gets_no_lessons(learned):
    done = session_start(learned, session="the-authors-session")
    assert done.returncode == 0
    assert "has set no team role" in done.stdout and "right for the author's own sessions" in done.stdout
    assert "L-" not in done.stdout


def test_the_lessons_come_from_the_default_branch_not_from_the_sessions_worktree(learned):
    tree = learned.worktree("old", "s1/t3-work", start="origin/main~1")
    assert "L-reviewer-3" not in learned.read("team/lessons/reviewer.md", tree), "this worktree was cut earlier"
    teamlib.write_marker(tree, "session-1", "reviewer", "S1-T3")
    assert "L-reviewer-3" in session_start(learned, cwd=tree).stdout


def test_a_lesson_that_is_only_in_a_worktree_is_not_yet_in_effect(learned):
    text = learned.read("team/lessons/reviewer.md").replace("## In effect\n", "## In effect\n\n" + lesson("reviewer", 9, do="not merged yet") + "\n")
    learned.write("team/lessons/reviewer.md", text)
    teamlib.write_marker(learned.root, "session-1", "reviewer", "S1-T3")
    assert "L-reviewer-9" not in session_start(learned).stdout


def test_with_learning_off_nothing_is_printed_but_the_role(learned):
    learned.set_map(learning="off")
    teamlib.write_marker(learned.root, "session-1", "reviewer", "S1-T3")
    done = session_start(learned)
    assert "as the reviewer" in done.stdout and "L-" not in done.stdout


def test_a_role_without_lessons_gets_only_its_role_and_those_for_every_role(learned):
    teamlib.write_marker(learned.root, "session-1", "analyst", "S1-T3")
    printed = session_start(learned).stdout
    assert "as the analyst" in printed and "L-all-1" in printed and "L-reviewer" not in printed


def test_the_coordinator_is_told_its_role_without_a_task(learned):
    teamlib.write_marker(learned.root, "session-1", "coordinator", "records")
    printed = session_start(learned).stdout
    assert "as the coordinator." in printed and "records" not in printed.split("\n")[0]


# --- a worker, at its start ---

def test_a_worker_gets_the_lessons_of_its_type_as_added_context(learned):
    done = subagent_start(learned, "reviewer")
    assert done.returncode == 0, done.stderr
    output = json.loads(done.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "SubagentStart"
    assert "L-reviewer-3" in output["additionalContext"] and "L-all-1" in output["additionalContext"]
    assert "L-developer-1" not in output["additionalContext"]


@pytest.mark.parametrize("agent_type", ["Explore", "general-purpose", "Plan", "my-plugin:reviewer"])
def test_a_worker_that_is_no_role_gets_nothing(learned, agent_type):
    done = subagent_start(learned, agent_type)
    assert done.returncode == 0 and done.stdout == ""


def test_a_worker_gets_nothing_with_learning_off_or_without_lessons(learned):
    assert subagent_start(learned, "mathematician").stdout != "", "the lessons for every role still reach it"
    learned.set_map(learning="off")
    assert subagent_start(learned, "reviewer").stdout == ""


# --- the hook never stands in the way ---

def test_whatever_goes_wrong_the_hook_prints_nothing_and_ends_with_zero(learned, tmp_path):
    learned.write("team/project.json", "{ not json")
    done = session_start(learned)
    assert done.returncode == 0 and done.stdout == "" and "no lessons were printed" in done.stderr
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    done = session_start(learned, cwd=outside)
    assert done.returncode == 0 and done.stdout == ""
    done = learned.hook("lessons.py", {"hook_event_name": "SessionStart"}, cwd=outside)
    assert done.returncode == 0


def test_the_deployed_copy_works_from_where_deployment_puts_it(learned):
    teamlib.write_marker(learned.root, "session-1", "reviewer", "S1-T3")
    payload = {"hook_event_name": "SessionStart", "source": "compact", "session_id": "session-1"}
    assert "L-reviewer-3" in learned.hook("lessons.py", payload, deployed=True).stdout


# --- check.py --lessons ---

def test_check_py_prints_the_lessons_in_effect_for_a_role(learned):
    done = learned.tool("check.py", "--lessons", "reviewer")
    assert done.returncode == 0, done.stderr
    assert "L-reviewer-3" in done.stdout and "L-reviewer-1" not in done.stdout and "L-all-1" in done.stdout


def test_check_py_prints_nothing_with_learning_off_and_for_a_role_without_lessons(learned):
    assert learned.tool("check.py", "--lessons", "analyst").stdout.count("### L-") == 1
    learned.set_map(learning="off")
    done = learned.tool("check.py", "--lessons", "reviewer")
    assert done.returncode == 0 and done.stdout == ""


def test_check_py_refuses_a_role_that_is_not_one(learned):
    done = learned.tool("check.py", "--lessons", "builder")
    assert done.returncode == 1 and "not a role of the team" in done.stderr


def test_role_py_and_the_hook_print_the_same_lessons(learned):
    teamlib.write_marker(learned.root, "session-1", "reviewer", "S1-T3")
    from_tool = learned.tool("check.py", "--lessons", "reviewer").stdout
    assert from_tool.strip() in session_start(learned).stdout
    assert from_tool.strip() in learned.tool("role.py", "set", "reviewer", "S1-T3").stdout
