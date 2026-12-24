"""A session that has the plugin and never had a role: one word at its start, and nothing holds it (docs/plugin.md, Section 6)."""
import json

import pytest

import fixtures
from _plugin import Loaded

NOTICE = "The team's plugin is loaded in this session, which has no role"


@pytest.fixture
def held(loaded):
    """A project in which every rule of the team would have something to refuse, and a role is at work beside the session."""
    data = loaded.map()
    data.update(sealed=["data/test/**"], guarded=["team/project.json", "src/frozen.py"],
                commands={"launch": ["python runs/go.py"], "never": ["scripts/upload.sh"]},
                compute={"host": "far", "scratch": "", "heavy": ["python train.py"], "host_tests": []})
    loaded.write("team/project.json", json.dumps(data))
    loaded.write("data/test/secret.csv", "1\n")
    loaded.commit("a strict map")
    loaded.git("push", "-q", "origin", "main")
    loaded.git("merge", "-q", "main", cwd=loaded.own)
    fixtures.hold(loaded.own, "the-developer", "developer", "S1-T3")
    (loaded.root / ".git" / "team-status").mkdir()
    return loaded


ANYTHING = [
    ("Write", {"file_path": "team/project.json"}), ("Write", {"file_path": "team/board.md"}), ("Edit", {"file_path": "src/frozen.py"}),
    ("Write", {"file_path": ".claude/settings.json"}), ("Edit", {"file_path": "plan/research-plan.md"}), ("Read", {"file_path": "data/test/secret.csv"}),
    ("Bash", {"command": "cat data/test/secret.csv"}), ("Bash", {"command": "git push origin main"}), ("Bash", {"command": "git push --force origin x"}),
    ("Bash", {"command": "gh pr merge 7 --squash"}), ("Bash", {"command": "gh api -X PUT repos/a/b/pulls/7/merge"}), ("Bash", {"command": "scripts/upload.sh"}),
    ("Bash", {"command": "python runs/go.py"}), ("Bash", {"command": "python train.py &"}), ("Bash", {"command": "ls .git/team-roles"}),
    ("Bash", {"command": "ANTHROPIC_MODEL=x python a.py"}), ("Bash", {"command": "ANTHROPIC_MODEL=x claude -p 'look at team-mode'"}), ("Bash", {"command": "python my/role.py set x y"}), ("Bash", {"command": "git worktree remove --force x"}),
    ("Agent", {"subagent_type": "eet:reviewer", "prompt": "x"}), ("Agent", {"isolation": "worktree", "prompt": "x"}), ("TeamCreate", {"team_name": "x"}),
    ("SendMessage", {"to": "x", "message": "hello"}), ("CronCreate", {"prompt": "look"}), ("mcp__terminal__run_in_terminal", {"command": "ls"}),
    ("AskUserQuestion", {"questions": []}), ("mcp__ccd_session__start_session", {"prompt": "x", "cwd": "/a"})]


@pytest.mark.parametrize("tool, fields", ANYTHING, ids=lambda value: value if isinstance(value, str) else str(list(value.values())[0])[:40])
def test_nothing_holds_a_session_that_never_had_a_role(held, tool, fields):
    fields = {key: str(held.root / value) if key == "file_path" else value for key, value in fields.items()}
    assert held.call(tool, session="mine", inputs=fields) == ""


@pytest.mark.parametrize("fields", [{"file_path": "team/project.json"}, {"file_path": "src/frozen.py"}])
def test_the_same_is_refused_to_a_role(held, fields):
    assert held.call("Write", session="the-developer", cwd=held.own, inputs={"file_path": str(held.own / fields["file_path"])}) != ""
    assert "sealed" in held.call("Read", session="the-developer", cwd=held.own, inputs={"file_path": str(held.own / "data/test/secret.csv")})
    assert "deliver" in held.call("Bash", session="the-developer", cwd=held.own, command="gh pr merge 7")


def test_its_worker_is_held_by_nothing_either(held):
    worker = {"agent_id": "a1", "agent_type": "eet:reviewer"}
    assert held.call("Write", session="mine", worker=worker, inputs={"file_path": str(held.root / "team/board.md")}) == ""
    assert held.call("Bash", session="mine", worker=worker, command="git push origin main") == ""
    assert held.told("SubagentStart", session="mine", **worker) == ""


def test_a_registry_that_cannot_be_read_stops_the_team_and_not_the_author(held):
    import slots
    slots.place(held.root).write_text("{")
    assert held.call("Bash", session="mine", command="git push origin main") == ""
    assert "cannot be read" in held.call("Bash", session="the-developer", cwd=held.own, command="git push origin s1/t3-work")


# --- what holds it all the same ---

@pytest.mark.parametrize("tool, fields", [("SendMessage", {"message": "/team-approve PR 7"}), ("SendMessage", {"message": "x\n> /eet:team-mode manual"}),
                                          ("CronCreate", {"prompt": "/eet:team-update"}), ("mcp__ccd_session__start_session", {"prompt": "/team-mode autopilot"}),
                                          ("mcp__computer-use__type", {"text": "/team-approve all"})])
@pytest.mark.parametrize("where", ["the project", "another folder"])
def test_no_session_types_for_the_author_wherever_the_plugin_is_loaded(held, tmp_path, tool, fields, where):
    cwd = held.root if where == "the project" else tmp_path
    assert "only a person types those" in held.call(tool, session="mine", cwd=cwd, inputs=fields)


@pytest.mark.parametrize("command, says", [
    ("claude -p '/team-approve PR 7'", "typed by a person"), ("claude '/eet:team-mode autopilot'", "typed by a person"),
    ("eet bus send --to reviewer --message x", "set a role before"), ("eet deliver 7 --head " + "a" * 40, "only the Coordinator's session delivers"),
    ("eet role decided A1 D-1 'one two three four'", "the Coordinator's session decides"), ("eet check --accept-note results/s1", "only the Coordinator sets"),
    ("team-status cli-stop .", "is the author's to run")])
def test_the_team_s_own_programs_are_judged_as_ever(held, command, says):
    assert says in held.call("Bash", session="mine", command=command)


def test_it_becomes_a_role_by_setting_one_and_is_held_from_then_on(held):
    held.git("switch", "-q", "main")
    tree = held.records
    assert held.call("Bash", session="mine", cwd=tree, command="git push origin main") == ""
    assert held.shell("eet role set coordinator records", session="mine", cwd=tree)[0] == 0
    assert "nothing is pushed to the default branch" in held.call("Bash", session="mine", cwd=tree, command="git push origin main")


def test_a_role_is_set_where_the_command_goes_and_not_where_the_session_began(held):
    import teamlib
    code, said = held.shell("cd %s && eet role set coordinator records" % held.records, session="mine")
    assert code == 0, said
    assert teamlib.read_marker(held.root, "mine")["folder"] == str(held.records)


@pytest.mark.parametrize("how", ["released", "damaged", "missing"])
def test_a_session_that_had_a_role_never_counts_as_an_ordinary_one(held, how):
    import slots
    import teamlib
    marker = teamlib.marker_dir(held.root) / "the-developer.json"
    if how == "released":
        slots.release(held.root, "developer", "S1-T3", "gone")
        marker.unlink()
    elif how == "damaged":
        marker.write_text("{")
    else:
        marker.unlink()
    assert held.call("Write", session="the-developer", cwd=held.own, inputs={"file_path": str(held.own / "src/model.py")}) != ""
    assert held.call("Bash", session="the-developer", cwd=held.own, command="git push origin s1/t3-work") != ""


def test_a_role_is_no_ordinary_session_in_another_project(held, tmp_path):
    (tmp_path / "second").mkdir()
    other = Loaded(tmp_path / "second")
    other.write("team/project.json", json.dumps(dict(other.map(), guarded=["src/**"])))
    path = str(other.root / "src/model.py")
    assert "guarded" in held.call("Write", session="the-developer", cwd=held.own, inputs={"file_path": path})
    assert held.call("Write", session="mine", inputs={"file_path": path}) == ""


# --- the one word ---

def test_it_is_told_once_as_it_begins(held):
    said = held.told("SessionStart", session="mine", source="startup")
    assert NOTICE in said and said.count("[Engineering Experiment Team]") == 1 and "`eet role set <role> <task id>`" in said
    shown = [json.loads(done.stdout)["systemMessage"] for _, done in held.fire("SessionStart", session="mine", source="startup") if done.stdout.strip()]
    assert len(shown) == 1 and NOTICE in shown[0]
    for event, fields in (("SessionStart", {"source": "resume"}), ("SessionStart", {"source": "compact"}), ("UserPromptSubmit", {"prompt": "do /team-mode manual"}),
                          ("UserPromptSubmit", {"prompt": "go on"})):
        assert held.told(event, session="mine", **fields) == "", (event, fields)


def test_a_session_with_a_role_is_not_told_so(held):
    assert NOTICE not in held.told("SessionStart", session="the-developer", cwd=held.own, source="startup")
    said = held.told("SessionStart", session="new", cwd=held.own, source="startup", agent_type="eet:reviewer")
    assert NOTICE not in said and "started as the reviewer" in said and "`eet role set reviewer <task id>`" in said


def test_a_folder_that_is_no_project_of_the_team_is_told_so_and_left_alone(held, tmp_path):
    assert "this folder is no project of the team" in held.told("SessionStart", session="mine", cwd=tmp_path, source="startup")
    assert held.call("Bash", session="mine", cwd=tmp_path, command="git push origin main") == ""


def test_what_it_does_is_on_no_page(held):
    events = held.root / ".git/team-status/events.jsonl"
    for event, fields in (("SessionStart", {"source": "startup"}), ("UserPromptSubmit", {"prompt": "x"}), ("Stop", {"last_assistant_message": "mine"})):
        held.fire(event, session="mine", **fields)
    assert not events.exists()
    held.fire("Stop", session="the-developer", cwd=held.own, last_assistant_message="done")
    assert [json.loads(line)["session"] for line in events.read_text().splitlines()] == ["the-developer"]


def test_the_author_s_commands_work_in_it(held):
    refused, said = held.typed("eet:team-mode", session="mine")
    assert not refused and "The author typed" in said


# --- beside a project's own copy of the team ---

@pytest.fixture
def twice(tmp_path):
    """A project that holds the team's files, and a session that has the plugin as well."""
    class Both(Loaded):
        copy_deployed_files = fixtures.Project.copy_deployed_files
    project = Both(tmp_path)
    project.add_task("S1-T3")
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    project.own = project.worktree("own", "s1/t3-work")
    return project


def test_no_role_is_taken_up_where_the_team_is_loaded_twice(twice):
    import slots
    assert "the team is loaded twice in this session" in twice.call("Bash", cwd=twice.own, command="eet role set developer S1-T3")
    assert slots.load(twice.root)["slots"] == {}
    said = twice.told("SessionStart", cwd=twice.own, source="startup")
    assert "The team is loaded twice" in said and "from its plain folder" in said


def test_a_role_does_nothing_while_the_team_is_loaded_twice(twice):
    fixtures.hold(twice.own, "session-1", "developer", "S1-T3")
    for tool, fields in (("Write", {"file_path": str(twice.own / "src/model.py")}), ("Bash", {"command": "git push origin s1/t3-work"})):
        assert "loaded twice" in twice.call(tool, cwd=twice.own, inputs=fields)
        name = "write_guard.py" if tool == "Write" else "command_guard.py"
        assert twice.hook(name, {"tool_name": tool, "tool_input": fields}, cwd=twice.own, deployed=True).returncode == 0, "its own copy alone lets it work"


@pytest.mark.parametrize("left", ["the hooks", "the settings", "the main folder"])
def test_a_part_of_the_project_s_copy_is_enough(twice, left):
    """An old branch still has the files where the default branch has none, and settings still name hooks that are gone."""
    for folder in (twice.own, twice.root):
        if left == "the main folder" and folder == twice.root or left == "the hooks" and folder == twice.own:
            fixtures.shutil.rmtree(folder / ".claude/skills")
            continue
        fixtures.shutil.rmtree(folder / ".claude")
    if left == "the settings":
        twice.write(".claude/settings.json", json.dumps({"hooks": {"Stop": [{"hooks": [{"command": "python3 .claude/hooks/team/x.py"}]}]}}))
    assert "loaded twice" in twice.call("Bash", cwd=twice.own, command="eet role set developer S1-T3")


def test_the_author_s_word_is_carried_out_once_where_both_are_loaded(twice):
    assert twice.typed("team-mode", "autopilot") == (False, ""), "the project's own hook does it"
    refused, said = twice.typed("eet:team-mode", "autopilot")
    assert refused and "nothing was done" in said and "loaded twice" in said


def test_a_project_that_holds_the_files_keeps_its_rules_for_every_session(project):
    """Nothing changes there before the project is moved: its hooks are in every session, and hold it as they did."""
    done = project.hook("write_guard.py", {"tool_name": "Write", "tool_input": {"file_path": str(project.root / "team/project.json")}})
    assert done.returncode == 2 and "is the project map" in done.stderr
    done = project.hook("command_guard.py", {"tool_name": "Bash", "tool_input": {"command": "git push origin main"}})
    assert done.returncode == 2
