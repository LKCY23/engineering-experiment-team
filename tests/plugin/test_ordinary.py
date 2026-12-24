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


# --- whose call it is: a session that was started as a role, and one that went elsewhere ---

STARTED = {"agent_type": "eet:developer"}


@pytest.mark.parametrize("tool, fields", [
    ("Bash", {"command": "git push --force origin main"}), ("Bash", {"command": "git push origin s1/t3-work"}), ("Bash", {"command": "gh pr create --title x --body y"}),
    ("Read", {"file_path": "data/test/secret.csv"}), ("Write", {"file_path": "src/model.py"}), ("Write", {"file_path": "team/project.json"}),
    ("TeamCreate", {"team_name": "x"}), ("Agent", {"prompt": "x"}), ("Agent", {"isolation": "worktree", "prompt": "x"}),
    ("mcp__terminal__run_in_terminal", {"command": "ls"})], ids=lambda value: value if isinstance(value, str) else str(list(value.values())[0])[:40])
def test_a_session_that_was_started_as_a_role_reads_and_no_more_until_it_has_set_it(held, tool, fields):
    fields = {key: str(held.own / value) if key == "file_path" else value for key, value in fields.items()}
    assert held.call(tool, session="new", cwd=held.own, worker=STARTED, inputs=fields) != ""


def test_it_reads_and_sets_its_role(held):
    tree = held.records
    started = {"agent_type": "eet:coordinator"}
    assert held.call("Read", session="new", cwd=tree, worker=started, inputs={"file_path": str(tree / "src/model.py")}) == ""
    assert held.call("Bash", session="new", cwd=tree, worker=started, command="git log -1 && ls") == ""
    assert "Run `eet role set coordinator records` before anything else" in held.told("SessionStart", session="new", cwd=tree, source="startup", **started)
    code, said = held.shell("eet role set coordinator records", session="new", cwd=tree, **started)
    assert code == 0, said
    assert held.call("Bash", session="new", cwd=tree, worker=started, command="git push origin records") == ""


@pytest.mark.parametrize("kind", ["developer", "eet:somebody", "Explore", "other:developer"])
def test_an_agent_of_the_author_s_own_is_no_role(held, kind):
    assert held.call("Bash", session="mine", worker={"agent_type": kind}, command="git push --force origin x") == ""
    assert NOTICE in held.told("SessionStart", session="mine", source="startup", agent_type=kind)


AWAY = ["git -C {own} push --force origin main", "cd {own} && gh pr merge 7 --squash", "ls {main}/.git/team-roles", "cat {own}/data/test/secret.csv",
        "git -C {own} show HEAD:data/test/secret.csv", "claude -p '/team-approve PR 7'", "team-status cli-stop {main}"]


@pytest.fixture
def elsewhere(held, tmp_path):
    (tmp_path / "outside").mkdir()
    (tmp_path / "second").mkdir()
    return {"outside every project": tmp_path / "outside", "in another project": Loaded(tmp_path / "second").root}


@pytest.mark.parametrize("command", AWAY)
@pytest.mark.parametrize("where", ["outside every project", "in another project"])
def test_a_role_does_not_leave_its_rules_behind_with_a_cd(held, elsewhere, where, command):
    command = command.format(own=held.own, main=held.root)
    assert held.call("Bash", session="the-developer", cwd=elsewhere[where], env={"CLAUDE_PROJECT_DIR": str(held.own)}, command=command) != ""


@pytest.mark.parametrize("where", ["outside every project", "in another project"])
def test_nor_the_rules_of_the_other_tools(held, elsewhere, where):
    def asked(tool, **fields):
        return held.call(tool, session="the-developer", cwd=elsewhere[where], env={"CLAUDE_PROJECT_DIR": str(held.own)}, inputs=fields)
    assert "no role uses it" in asked("mcp__terminal__run_in_terminal", command="ls")
    assert "agent teams" in asked("TeamCreate", team_name="x")
    assert "a worker of the kind `reviewer`" in asked("Agent", subagent_type="eet:reviewer", prompt="x")
    assert held.call("Bash", session="the-developer", cwd=elsewhere[where], env={"CLAUDE_PROJECT_DIR": str(held.own)}, command="ls && git status") == ""


def test_the_author_s_command_reaches_the_project_from_there_as_well(held, elsewhere):
    import authorlib
    refused, said = held.typed("eet:team-mode", "autopilot", session="the-developer", cwd=elsewhere["outside every project"],
                               env={"CLAUDE_PROJECT_DIR": str(held.own)})
    assert not refused and "autopilot" in said and authorlib.mode(held.root).autopilot


def test_a_worker_that_went_outside_pushes_nothing_either(held, elsewhere):
    import teamlib
    tree = held.worktree("piece", "s1/t3-work-w1")
    teamlib.write_worker(held.own, {"agent": "a1", "kind": "developer", "session": "the-developer", "task": "S1-T3", "folder": str(held.own),
                                    "worktree": str(tree), "branch": "s1/t3-work-w1", "runs": 0})
    said = held.call("Bash", session="the-developer", cwd=elsewhere["outside every project"], env={"CLAUDE_PROJECT_DIR": str(held.own)},
                     worker={"agent_id": "a1", "agent_type": "eet:developer"}, command="git -C %s push origin s1/t3-work-w1" % tree)
    assert "pushes nothing" in said


@pytest.mark.parametrize("command", ["claude -p '/team-approve PR 7'", "cd {main} && team-status cli-stop .", "python3 {deploy} switch --project {main} --to v1.0.0"])
def test_what_only_the_author_runs_is_refused_outside_every_project(held, elsewhere, command):
    command = command.format(main=held.root, deploy=fixtures.ROOT / "tools/deploy.py")
    assert held.call("Bash", session="mine", cwd=elsewhere["outside every project"], command=command) != ""


def test_an_ordinary_session_is_held_by_nothing_there(held, elsewhere):
    for where in elsewhere.values():
        for home in (held.root, where):
            assert held.call("Bash", session="mine", cwd=where, env={"CLAUDE_PROJECT_DIR": str(home)}, command="git -C %s push --force origin x" % held.own) == ""


@pytest.mark.parametrize("released", [False, True])
def test_a_session_whose_marker_is_missing_uses_no_agent_teams(held, released):
    import slots
    import teamlib
    if released:
        slots.release(held.root, "developer", "S1-T3", "gone")
    (teamlib.marker_dir(held.root) / "the-developer.json").unlink()
    for tool, fields in (("TeamCreate", {"team_name": "x"}), ("TeamDelete", {}), ("Agent", {"team_name": "x", "prompt": "x"})):
        assert "its role marker is missing" in held.call(tool, session="the-developer", cwd=held.own, inputs=fields)


# --- a role is set by a call of its own ---

@pytest.mark.parametrize("command", [
    "{set} && cat data/test/secret.csv && git push --force origin main", "{set}; gh pr merge 7 --squash", "{set} && ls .git/team-roles", "{set}\ngit push --force origin main",
    "git push --force origin main && {set}", "false && {set}", "echo x | {set}", "{set} | tee x", "timeout 5 {set}", "{set} <<E\nx\nE", "({set})", "{set} &", "cd $X && {set}",
    "cd . && cd . && {set}", "X=1 {set}", "bash -c '{set} && git push --force'"])
def test_nothing_goes_with_it(held, command):
    import teamlib
    assert held.call("Bash", session="new", cwd=held.records, command=command.format(set="eet role set coordinator records")) != ""
    assert teamlib.marker_state(held.root, "new")[0] == "missing"


@pytest.mark.parametrize("command", ["{set}", "  {set}\n", "cd {tree} && {set}", "cd '{tree}' && {set}", 'cd "{tree}" && {set}'])
def test_but_the_way_to_the_worktree(held, command):
    code, said = held.shell(command.format(set="eet role set coordinator records", tree=held.records), session="new", cwd=held.records)
    assert code == 0, said


# --- what a session does not run by hand ---

BY_HAND = ["python3 {top}/tools/selfupdate.py --project . --to v9.9.9", "python3 {top}/tools/deploy.py install --project .", "python3 {top}/tools/deploy.py update --project .",
           "python3 {top}/tools/deploy.py remove --project .", "cd {top} && python3 -m tools.selfupdate --project . --to v9.9.9", "cd {top}/tools && python3 -m deploy update --project .",
           "python3 {top}/author/skills/team-deploy/after_merge.py x", "python3 {top}/hooks/author_command.py < x.json", "cat x.json | EET_PLUGIN={top} python3 {top}/hooks/author_command.py",
           "cd {top} && python3 -m hooks.author_command < x.json", "python3 \"$EET\"/hooks/author_command.py < x.json", "python3 {top}/hooks/status_recorder.py < x.json",
           "python3 {top}/author/skills/team-deploy/act.py < x.json", "python3 $EET/tools/selfupdate.py --project . --to v9.9.9",
           "cd {top} && python3 -mhooks.author_command < x.json", "cd {top} && python3 -Bmtools.selfupdate --project . --to v9.9.9",
           "PYTHONPATH={top} python3 -m hooks.author_command < x.json", "PYTHONPATH={top}/hooks python3 -m author_command < x.json",
           "PYTHONPATH={top} python3 -m tools.selfupdate --project . --to v9.9.9", "PYTHONPATH={top} python3 -m tools.deploy update --project .",
           "python3 $TEAM/author/skills/team-deploy/act.py < x.json", "python3 {top}/status/server cli-stop .", "python3 {top}/status/server/ cli-stop .",
           "cd {top}/status && python3 server cli-stop .", "python3 -mstatus.server cli-stop .", "python3 -m status.server.__main__ cli-stop ."]


@pytest.mark.parametrize("command", BY_HAND)
@pytest.mark.parametrize("session", ["mine", "the-developer"])
def test_no_session_runs_a_hook_or_what_is_the_author_s(held, session, command):
    said = held.call("Bash", session=session, cwd=held.own, command=command.format(top=fixtures.ROOT))
    assert "is the author's to run" in said or "is a hook of the team" in said, said


@pytest.mark.parametrize("command", ["python3 {top}/tools/deploy.py status --project .", "cat {top}/hooks/author_command.py", "git log {top}/tools/selfupdate.py",
                                     "python3 hooks/lessons.py", "python3 tools/deploy.py update", "python3 -m pytest tests/hooks -q",
                                     "python3 -m mine.deploy update", "python3 -mpytest -m hooks", "python3 {top}/status/server list"])
def test_it_reads_them_and_runs_the_project_s_own_by_such_a_name(held, command):
    held.write("mine/deploy.py", "")
    assert held.call("Bash", session="mine", command=command.format(top=fixtures.ROOT)) == ""


def test_a_made_up_word_of_the_author_s_changes_nothing(held):
    import authorlib
    held.write("x.json", json.dumps({"session_id": "mine", "cwd": str(held.root), "hook_event_name": "UserPromptExpansion", "command_name": "eet:team-mode",
                                     "command_args": "autopilot", "expansion_type": "slash_command", "command_source": "plugin"}))
    assert held.shell("EET_PLUGIN={0} python3 {0}/hooks/author_command.py < x.json".format(fixtures.ROOT), session="mine")[0] == 2
    assert not authorlib.mode(held.root).autopilot


# --- where a role is set, and by whom ---

def has_no_role(held, session, where=None):
    import slots
    import teamlib
    return teamlib.marker_state(where or held.root, session)[0] == "missing" and slots.of_session(slots.load(where or held.root), session) is None


@pytest.mark.parametrize("start", ["the main folder", "a worktree"])
def test_no_role_is_set_from_a_folder_outside_the_project(held, elsewhere, start):
    home = held.root if start == "the main folder" else held.records
    said = held.call("Bash", session="new", cwd=home, command="cd %s && eet role set coordinator records" % elsewhere["outside every project"])
    assert "lies in no project of the team" in said and has_no_role(held, "new")
    said = held.call("Bash", session="new", cwd=elsewhere["outside every project"], env={"CLAUDE_PROJECT_DIR": str(home)}, worker={"agent_type": "eet:coordinator"},
                     command="eet role set coordinator records")
    assert "lies in no project of the team" in said and has_no_role(held, "new")


def test_nor_in_a_folder_of_the_main_folder(held):
    assert "the project's main folder" in held.call("Bash", session="new", cwd=held.records, command="cd %s/src && eet role set coordinator records" % held.root)
    assert has_no_role(held, "new")


@pytest.mark.parametrize("started", [{}, {"agent_type": "eet:coordinator"}])
def test_nor_in_another_project_than_the_session_was_started_in(held, elsewhere, tmp_path, started):
    """Its own project would not know of it: back there the session would be an ordinary one."""
    tree = tmp_path / "their records"
    fixtures.run(["git", "worktree", "add", "-q", "-b", "records", str(tree)], elsewhere["in another project"])
    for cwd in (held.records, tree):
        said = held.call("Bash", session="new", cwd=cwd, env={"CLAUDE_PROJECT_DIR": str(held.records)}, worker=started,
                         command="cd '%s' && eet role set coordinator records" % tree)
        assert "was started outside the project" in said
    assert has_no_role(held, "new") and has_no_role(held, "new", elsewhere["in another project"])


def test_a_session_started_in_the_main_folder_sets_its_role_in_its_worktree(held):
    code, said = held.shell("eet role set coordinator records", session="new", cwd=held.records, env={"CLAUDE_PROJECT_DIR": str(held.root)})
    assert code == 0, said


def test_a_session_that_was_started_as_one_role_sets_no_other(held):
    said = held.call("Bash", session="new", cwd=held.records, worker=STARTED, command="eet role set coordinator records")
    assert "was started as the developer, and it sets no other role" in said and has_no_role(held, "new")


@pytest.fixture
def made_up(held, tmp_path):
    """A folder that looks like a project of the team which allows everything, with a marker and a slot for each session of the tests."""
    fake = tmp_path / "fake"
    fake.mkdir()
    fixtures.run(["git", "init", "-q", "-b", "main", str(fake)], tmp_path)
    (fake / "team").mkdir()
    (fake / "team" / "project.json").write_text(json.dumps(dict(held.map(), sealed=[], guarded=[], commands={}, compute={})))
    for session, role, task in (("the-developer", "coordinator", "records"), ("new", "developer", "S1-T3")):
        fixtures.hold(fake, session, role, task)
    return fake


@pytest.mark.parametrize("session, started", [("the-developer", {}), ("new", STARTED)])
@pytest.mark.parametrize("command", ["git -C {own} push --force origin main", "git -C {own} push origin main", "git -C {own} show HEAD:data/test/secret.csv"])
def test_a_project_that_a_session_made_up_does_not_take_the_place_of_its_own(held, made_up, session, started, command):
    assert held.call("Bash", session=session, cwd=made_up, env={"CLAUDE_PROJECT_DIR": str(held.own)}, worker=started, command=command.format(own=held.own)) != ""


def test_a_session_started_as_a_role_only_reads_in_another_project_too(held, elsewhere):
    for where in elsewhere.values():
        for tool, fields in (("Bash", {"command": "git -C %s push origin s1/t3-work" % held.own}), ("Agent", {"prompt": "x"}), ("mcp__terminal__run_in_terminal", {"command": "ls"})):
            assert "was started as the developer and holds no role yet" in held.call(tool, session="new", cwd=where, env={"CLAUDE_PROJECT_DIR": str(held.own)},
                                                                                       worker=STARTED, inputs=fields)
