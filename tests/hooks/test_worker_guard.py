"""The worker guard: a session starts workers of its own role's kind only, and a worker starts none (issue 62)."""
import sys

import pytest

import fixtures
import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402


def start(project, kind, tool="Agent", session="session-1", **fields):
    tool_input = {"description": "a piece", "prompt": "do it"}
    if kind is not None:
        tool_input["subagent_type"] = kind
    payload = {"tool_name": tool, "tool_input": tool_input, "session_id": session}
    payload.update(fields)
    return project.hook("worker_guard.py", payload)


def as_role(project, role, task, session="session-1"):
    fixtures.hold(project.root, session, role, task)


def allowed(done):
    assert done.returncode == 0, done.stderr
    return True


def refused(done, *said):
    assert done.returncode == 2, "allowed, but must be refused"
    for words in said:
        assert words in done.stderr, done.stderr
    return True


@pytest.mark.parametrize("kind", ["developer", "Explore", "general-purpose", "Plan", None])
def test_a_session_starts_a_worker_of_its_own_kind_or_of_a_kind_that_is_no_role(project, kind):
    as_role(project, "developer", "S1-T3")
    assert allowed(start(project, kind))


@pytest.mark.parametrize("kind", ["coordinator", "reviewer", "experimenter"])
def test_a_session_starts_no_worker_of_another_role_s_kind(project, kind):
    as_role(project, "developer", "S1-T3")
    for tool in ("Agent", "Task"):
        assert refused(start(project, kind, tool=tool),
                       "this would start a worker of the kind `%s` in the session of the developer" % kind,
                       "its own role's kind only", "the built-in read-only kind")


def test_a_worker_starts_no_worker(project):
    as_role(project, "developer", "S1-T3")
    for kind in ("developer", "Explore", None):
        assert refused(start(project, kind, agent_id="agent-1", agent_type="developer"),
                       "a worker starts no workers", "your role's session decides")


def test_a_session_with_no_role_starts_no_worker_of_a_role_s_kind(project):
    assert refused(start(project, "reviewer"), "a session that has set no role")
    assert allowed(start(project, "Explore"))
    assert allowed(start(project, "general-purpose", agent_id="agent-1", agent_type="general-purpose")), \
        "the author's own sessions are not held to one level"


def test_two_sessions_are_judged_each_by_its_own_role(project):
    as_role(project, "developer", "S1-T3", session="session-D")
    as_role(project, "reviewer", "S1-T3", session="session-R")
    assert allowed(start(project, "reviewer", session="session-R"))
    assert refused(start(project, "reviewer", session="session-D"))


def test_outside_a_project_of_the_team_nothing_is_judged(project, tmp_path):
    done = project.hook("worker_guard.py", {"tool_name": "Agent", "tool_input": {"subagent_type": "reviewer"}},
                        cwd=tmp_path)
    assert allowed(done)
