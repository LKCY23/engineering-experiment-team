"""What the guards add for the desktop app, where the plugin comes from an environment that the author made (docs/plugin.md, Section 5)."""
import pytest

import fixtures

START = "mcp__ccd_session__start_session"
TEAMS_ON = {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"}


@pytest.fixture
def coordinator(loaded):
    fixtures.hold(loaded.records, "session-1", "coordinator", "records")
    loaded.here = loaded.records
    return loaded


@pytest.mark.parametrize("fields", [{"use_worktree": True}, {}, {"cwd": ""}, {"cwd": None}, {"use_worktree": False}, {"use_worktree": False, "preset": "a study, the team"}])
def test_a_session_that_gets_the_environment_is_started(coordinator, fields):
    assert coordinator.call(START, cwd=coordinator.here, prompt="You are the Reviewer", inputs=fields) == ""


@pytest.mark.parametrize("fields", [{"cwd": "/a/tree"}, {"cwd": "/a/tree", "preset": "a study, the team"}, {"cwd": "/a/tree", "use_worktree": True},
                                    {"cwd": " "}, {"cwd": 0}, {"cwd": ["/a/tree"]}])
def test_no_session_is_started_in_a_named_folder(coordinator, fields):
    """The app itself refuses `preset` beside `cwd`, so the guard never asks for it."""
    said = coordinator.call(START, cwd=coordinator.here, prompt="You are the Reviewer", inputs=fields)
    assert "neither the team's plugin nor its guards" in said and "`use_worktree: true`" in said and "preset" not in said
    assert "`cd <worktree> && eet role set <role> <task>`" in said and "before every later shell command" in said


def test_a_session_that_landed_in_the_coordinator_s_worktree_gets_no_role(coordinator):
    code, said = coordinator.shell("eet role set developer S1-T3", session="session-2", cwd=coordinator.records)
    assert code == 2 and "two sessions never work in one" in said and "not trusted in the app" in said
    assert "S1-T3" not in coordinator.shell("eet role holders", cwd=coordinator.records)[1]


def test_a_role_in_a_worktree_that_was_there_is_set_after_a_cd_and_changes_only_that_one(coordinator):
    """The app starts it in the Coordinator's folder, and sets its shell back there after every command."""
    began = {"session": "session-2", "cwd": coordinator.records, "env": {"CLAUDE_PROJECT_DIR": str(coordinator.records)}}
    there = "cd %s && " % coordinator.own
    assert coordinator.shell(there + "eet role set developer S1-T3", **began)[0] == 0
    line = next(line for line in coordinator.shell("eet role holders", **began)[1].splitlines() if "S1-T3" in line)
    assert str(coordinator.own) in line and "holds it" in line
    assert coordinator.call("Bash", command=there + "git commit --allow-empty -m x", **began) == ""
    assert coordinator.call("Write", file_path=str(coordinator.own / ".scratch" / "a.md"), content="x", **began) == ""
    assert coordinator.call("Bash", command="git commit --allow-empty -m x", **began) != "", "without the `cd` it would be the Coordinator's branch"
    assert coordinator.call("Write", file_path=str(coordinator.records / "notes.md"), content="x", **began) != ""


def test_setup_says_that_the_main_folder_is_trusted_first(tmp_path, monkeypatch):
    import deploy
    import installed
    from types import SimpleNamespace
    monkeypatch.setattr(deploy, "main_folder", lambda root: tmp_path)
    monkeypatch.setattr(installed, "project_place", lambda main: tmp_path / "place")
    said = "\n".join(deploy.how_to_start(SimpleNamespace(root=tmp_path)))
    assert "open %s once and trust it" % tmp_path in said and said.index("trust it") < said.index("CLAUDE_CODE_PLUGIN_DIRS=")


def test_an_ordinary_session_starts_what_it_likes(loaded):
    assert loaded.call(START, prompt="look at the plan", inputs={"cwd": "/a/tree"}) == ""


def test_a_project_that_holds_the_team_s_files_needs_no_environment(project):
    tree = project.worktree("records", "records")
    fixtures.hold(tree, "session-1", "coordinator", "records")
    done = project.hook("session_guard.py", {"tool_name": START, "tool_input": {"cwd": "/a/tree", "prompt": "x"}}, cwd=tree)
    assert done.returncode == 0, done.stderr


# --- Claude Code's own agent teams ---

@pytest.mark.parametrize("tool, fields, env", [
    ("TeamCreate", {"team_name": "x"}, {}), ("TeamDelete", {}, {}), ("TeamDelete", {}, TEAMS_ON),
    ("Agent", {"team_name": "x", "prompt": "p"}, {}), ("Agent", {"name": "ann", "prompt": "p"}, TEAMS_ON),
    ("Task", {"name": "ann", "prompt": "p", "subagent_type": "eet:coordinator"}, TEAMS_ON)])
def test_no_role_uses_agent_teams(coordinator, tool, fields, env):
    assert "Claude Code's own agent teams" in coordinator.call(tool, cwd=coordinator.here, env=env, **fields)


@pytest.mark.parametrize("fields, env", [({"prompt": "p", "subagent_type": "Explore"}, TEAMS_ON), ({"name": "ann", "prompt": "p"}, {}),
                                         ({"name": "ann", "prompt": "p"}, {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "0"})])
def test_a_worker_that_is_no_teammate_is_started(coordinator, fields, env):
    assert coordinator.call("Agent", cwd=coordinator.here, env=env, **fields) == ""


def test_an_ordinary_session_has_its_own_agent_teams(loaded):
    assert loaded.call("TeamCreate", team_name="mine") == "" and loaded.call("Agent", env=TEAMS_ON, name="ann", prompt="p") == ""


# --- a session counts once it holds its slot ---

def test_a_session_that_was_started_counts_only_once_it_holds_its_role(loaded):
    code, said = loaded.shell("eet role holders", cwd=loaded.own)
    assert code == 0 and said == "Nobody holds a role now.\n"
    assert loaded.shell("eet role set developer S1-T3", cwd=loaded.own)[0] == 0
    assert loaded.shell("eet role set coordinator records", session="session-2", cwd=loaded.records)[0] == 0
    lines = loaded.shell("eet role holders", session="session-2", cwd=loaded.records)[1].splitlines()
    assert [line.split()[:4] for line in lines] == [["coordinator", "records", "holds", "it,"], ["developer", "S1-T3", "holds", "it,"]]
    loaded.fire("SessionEnd", cwd=loaded.own, reason="other")
    assert "its session has ended" in loaded.shell("eet role holders", session="session-2", cwd=loaded.records)[1]


def test_without_the_hooks_nobody_becomes_a_holder(loaded):
    """What a session finds that has the program and not the hooks: nothing is recorded, and it is told so."""
    done = fixtures.run(["bash", "-c", "eet role set developer S1-T3"], loaded.own, check=False, env=loaded.env())
    assert done.returncode == 2 and "The role was NOT set" in done.stderr
    assert loaded.shell("eet role holders", cwd=loaded.own)[1] == "Nobody holds a role now.\n"


def test_a_registry_that_cannot_be_read_shows_no_empty_list(loaded):
    import slots
    slots.place(loaded.root).parent.mkdir(exist_ok=True)
    slots.place(loaded.root).write_text("{")
    assert "cannot be read" in loaded.shell("eet role holders", cwd=loaded.own)[1]
