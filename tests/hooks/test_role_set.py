"""`role.py set` and the role markers (implementation plan, P2-2; task workflow, Section 3)."""
import json
import shutil
import sys

import pytest

import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402

sys.path.insert(0, str(spec.ROOT / "hooks"))
import command_guard  # noqa: E402


def bash(command, **fields):
    payload = {"tool_name": "Bash", "tool_input": {"command": command}}
    payload.update(fields)
    return payload


def set_role(project, role, task, session="session-1", cwd=None, **fields):
    """Set a role from a worktree: by default the session's own, made by the fixture `listed`."""
    command = "python3 .claude/team/role.py set %s %s" % (role, task)
    return project.hook("command_guard.py", bash(command, session_id=session, **fields),
                        cwd=cwd or getattr(project, "own", None))


@pytest.fixture
def listed(project):
    project.add_task("S1-T3")
    project.add_task("S1-T5", kind="runs", owner="experimenter")
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    project.own = project.worktree("own", "worktree-own")
    return project


# --- reading a shell line ---

@pytest.mark.parametrize("line, expected", [
    ("git status", [["git", "status"]]),
    ("git add -A && git commit -m 'S1-T3: the work; more'", [["git", "add", "-A"], ["git", "commit", "-m", "S1-T3: the work; more"]]),
    ("a | b || c; d", [["a"], ["b"], ["c"], ["d"]]),
    ("one\ntwo", [["one"], ["two"]]),
    ("FOO=1 BAR=2 run it", [["run", "it"]]),
    ("sudo env X=1 time run", [["run"]]),
    ("bash -c 'git push && gh auth status'", [[], ["git", "push"], ["gh", "auth", "status"]]),
    ("(cd sub && make)", [["cd", "sub"], ["make"]]),
])
def test_a_shell_line_is_read_command_by_command(line, expected):
    assert [words for words, _ in command_guard.simple_commands(line)] == expected


def test_variables_set_in_front_of_a_command_are_seen():
    found = command_guard.simple_commands("A=1 B='two words' run; export C=3")
    assert found[0] == (["run"], [("A", "1"), ("B", "two words")])
    assert found[1][1] == [("C", "3")]


def test_a_line_with_an_open_quote_is_still_read():
    assert [words for words, _ in command_guard.simple_commands("echo 'open && gh auth login")][-1][:2] == ["gh", "auth"]


# --- setting a role ---

def test_a_role_is_recorded_for_the_session_that_sets_it(listed):
    done = set_role(listed, "developer", "S1-T3")
    assert done.returncode == 0, done.stderr
    marker = teamlib.read_marker(listed.root, "session-1")
    assert (marker["role"], marker["task"]) == ("developer", "S1-T3")


def test_no_role_is_set_in_the_main_folder(listed):
    """docs/protection.md, Section 5: every role works in a worktree of its own, and the main folder is no role's own."""
    done = set_role(listed, "coordinator", "records", cwd=listed.root)
    assert done.returncode == 2 and "this is the project's main folder" in done.stderr
    assert teamlib.read_marker(listed.root, "session-1") is None


LOCKED = ".claude/agents/developer.md"


@pytest.fixture
def deployed(listed):
    """The project with a lock and the team's entries in its settings, the same in the main folder and the worktree."""
    for place in (listed.root, listed.own):
        (place / LOCKED).parent.mkdir(parents=True, exist_ok=True)
        (place / LOCKED).write_text("the developer\n")
        (place / ".claude/settings.json").write_text(json.dumps(SETTINGS))
        (place / teamlib.LOCK_FILE).write_text(json.dumps(LOCK))
    return listed


HOOK = {"matcher": "Bash", "hooks": [{"type": "command", "command": "guard"}]}
SETTINGS = {"sandbox": {"enabled": True}, "permissions": {"deny": ["Edit(./x)"]}, "hooks": {"PreToolUse": [HOOK]}}
LOCK = {"team_version": "0.4.0", "files": {LOCKED: "sha256:x"},
        "settings_entries": {"hooks": [{"event": "PreToolUse", "entry": HOOK}], "deny": ["Edit(./x)"],
                             "settings": {"sandbox": {"enabled": True}}, "created": []}}


def test_a_role_is_set_where_the_main_folder_holds_the_same_team(deployed):
    done = set_role(deployed, "developer", "S1-T3")
    assert done.returncode == 0, done.stderr
    assert deployed.tool("role.py", "set", "developer", "S1-T3", cwd=deployed.own).returncode == 0


def test_what_the_project_itself_adds_to_the_main_folder_s_settings_does_not_matter(deployed):
    own = dict(SETTINGS, env={"X": "1"}, permissions={"deny": ["Edit(./x)", "Read(./y)"], "allow": ["Bash(make *)"]})
    (deployed.root / ".claude/settings.json").write_text(json.dumps(own))
    assert set_role(deployed, "developer", "S1-T3").returncode == 0


def test_non_claude_difference_does_not_block_role_set(deployed):
    """A difference only in team_version or .github/ workflows does not block role.py set when .claude/ matches."""
    lock = dict(LOCK, team_version="0.1.5", files={**LOCK["files"], ".github/workflows/team-ci.yml": "sha256:old"})
    (deployed.root / teamlib.LOCK_FILE).write_text(json.dumps(lock))
    (deployed.root / ".github/workflows/team-ci.yml").parent.mkdir(parents=True, exist_ok=True)
    (deployed.root / ".github/workflows/team-ci.yml").write_text("old-ci\n")
    (deployed.own / ".github/workflows/team-ci.yml").parent.mkdir(parents=True, exist_ok=True)
    (deployed.own / ".github/workflows/team-ci.yml").write_text("new-ci\n")
    assert set_role(deployed, "developer", "S1-T3").returncode == 0


@pytest.mark.parametrize("path, content", [
    (teamlib.LOCK_FILE, None),
    (LOCKED, "an older developer\n"),
    (".claude/settings.json", json.dumps(dict(SETTINGS, sandbox={"enabled": False}))),
    (".claude/settings.json", json.dumps(dict(SETTINGS, hooks={}))),
    (".claude/settings.json", json.dumps(dict(SETTINGS, permissions={}))),
    (".claude/settings.json", "{"),
    (".claude/settings.json", None),
])
def test_no_role_is_set_while_the_main_folder_holds_another_team(deployed, path, content):
    """Issue 38: a session whose worktree the app makes takes its settings, skills and hooks from the main folder."""
    target = deployed.root / path
    target.unlink() if content is None else target.write_text(content)
    done = set_role(deployed, "developer", "S1-T3")
    assert done.returncode == 2
    assert "no role is set" in done.stderr and path in done.stderr and "git pull --ff-only" in done.stderr
    assert teamlib.read_marker(deployed.root, "session-1") is None


def test_no_role_is_set_where_only_the_worktree_lacks_the_lock(deployed):
    """Issue 43: a lock in one of the two and not in the other is a difference; neither having one is none."""
    (deployed.own / teamlib.LOCK_FILE).unlink()
    done = set_role(deployed, "developer", "S1-T3")
    assert done.returncode == 2 and teamlib.LOCK_FILE in done.stderr and "team none here" in done.stderr
    (deployed.root / teamlib.LOCK_FILE).unlink()
    assert set_role(deployed, "developer", "S1-T3").returncode == 0


def test_role_py_says_so_where_the_main_folder_s_older_guard_recorded_the_role(deployed):
    """The guard that runs is then the main folder's copy, which may not compare the two."""
    assert set_role(deployed, "developer", "S1-T3").returncode == 0
    (deployed.root / teamlib.LOCK_FILE).write_text(json.dumps(dict(LOCK, team_version="0.1.5")))
    (deployed.root / LOCKED).write_text("an older developer\n")
    done = deployed.tool("role.py", "set", "developer", "S1-T3", cwd=deployed.own)
    assert done.returncode == 2
    assert "Do no work as developer" in done.stderr and "team 0.1.5 there, team 0.4.0 here" in done.stderr
    assert "Role set" not in done.stdout


def test_the_role_is_the_session_s_and_a_second_one_needs_a_worktree_of_its_own(listed):
    assert set_role(listed, "experimenter", "S1-T5", session="session-E").returncode == 0
    done = set_role(listed, "developer", "S1-T3", session="session-D")
    assert done.returncode == 2 and "two sessions never work in one" in done.stderr
    assert teamlib.role_of(listed.root, {"session_id": "session-D"}) == (None, None)
    assert set_role(listed, "developer", "S1-T3", session="session-D", cwd=listed.worktree("dev", "s1/t3-work")).returncode == 0
    assert teamlib.role_of(listed.root, {"session_id": "session-E"}) == ("experimenter", "S1-T5")
    assert teamlib.role_of(listed.root, {"session_id": "session-D"}) == ("developer", "S1-T3")


def test_a_session_that_set_no_role_has_none(listed):
    set_role(listed, "experimenter", "S1-T5", session="session-E")
    assert teamlib.role_of(listed.root, {"session_id": "the-authors-session"}) == (None, None)


def test_the_role_is_the_same_in_every_worktree_of_the_repository(listed):
    tree = listed.worktree("dev", "s1/t3-work")
    assert set_role(listed, "developer", "S1-T3", cwd=tree).returncode == 0
    assert teamlib.role_of(listed.root, {"session_id": "session-1"}) == ("developer", "S1-T3")


@pytest.mark.parametrize("role, task, said", [
    ("builder", "S1-T3", "not a role of the team"),
    ("developer", "S9-T9", "not on the board"),
    ("developer", "task-3", "not a task id"),
    ("developer", "records", "only the Coordinator"),
    ("coordinator", "S1-T3", "has no task"),
])
def test_an_unknown_role_and_an_unknown_task_are_refused(listed, role, task, said):
    done = set_role(listed, role, task)
    assert done.returncode == 2 and said in done.stderr
    assert teamlib.read_marker(listed.root, "session-1") is None


def test_the_coordinator_sets_records_in_a_tasks_place(listed):
    assert set_role(listed, "coordinator", "records").returncode == 0
    assert teamlib.role_of(listed.root, {"session_id": "session-1"}) == ("coordinator", "records")


def test_a_session_takes_a_new_task_but_never_a_second_role(listed):
    assert set_role(listed, "developer", "S1-T3").returncode == 0
    listed.add_task("S1-T4", cwd=listed.own)
    assert set_role(listed, "developer", "S1-T4").returncode == 0
    assert teamlib.read_marker(listed.root, "session-1")["task"] == "S1-T4"
    done = set_role(listed, "reviewer", "S1-T4")
    assert done.returncode == 2 and "One session holds one role" in done.stderr
    assert teamlib.read_marker(listed.root, "session-1")["role"] == "developer"


def test_a_subagent_sets_no_role(listed):
    assert set_role(listed, "developer", "S1-T3").returncode == 0
    done = set_role(listed, "developer", "S1-T3", agent_id="agent-7", agent_type="developer")
    assert done.returncode == 2 and "has the role of the session that started it and sets none" in done.stderr
    assert "Nothing is wrong: go on with your work" in done.stderr


def test_a_wrong_call_is_refused_and_says_how_to_call(listed):
    done = listed.hook("command_guard.py", bash("python3 .claude/team/role.py set developer"))
    assert done.returncode == 2 and "role.py set <role> <task id>" in done.stderr


def test_the_role_is_set_only_if_the_whole_line_is_allowed(listed):
    done = listed.hook("command_guard.py", bash(
        "python3 .claude/team/role.py set developer S1-T3 && python3 .claude/team/role.py set developer S9-T9"))
    assert done.returncode == 2
    assert teamlib.read_marker(listed.root, "session-1") is None


def test_a_task_listed_only_on_the_records_branch_can_be_taken_up(project):
    records = project.worktree("coordinator", "records")
    project.add_task("S2-T1", cwd=records)
    project.commit("board", records)
    tree = project.worktree("dev", "s2/t1-work")
    assert set_role(project, "developer", "S2-T1", cwd=tree).returncode == 0


def test_outside_a_project_of_the_team_the_guard_stays_out_of_the_way(project, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    done = project.hook("command_guard.py", bash("python3 role.py set developer S1-T3"), cwd=elsewhere)
    assert done.returncode == 0


# --- role.py itself ---

def test_role_py_confirms_the_role_and_prints_the_lessons(listed):
    lesson = (spec.ROOT / "skills/team-protocol/reference/records.md").read_text().split("```\n### L-reviewer-3")[1].split("\n```")[0]
    text = listed.read("team/lessons/developer.md").replace("## In effect\n", "## In effect\n\n### L-developer-1" + lesson.replace("reviewer", "developer") + "\n")
    listed.write("team/lessons/developer.md", text)
    listed.commit("a lesson")
    listed.git("push", "-q", "origin", "main")
    assert set_role(listed, "developer", "S1-T3").returncode == 0
    done = listed.tool("role.py", "set", "developer", "S1-T3", cwd=listed.own)
    assert done.returncode == 0, done.stderr
    assert "Role set: developer · task S1-T3" in done.stdout
    assert "L-developer-1" in done.stdout and "build one day by hand" in done.stdout


def test_role_py_says_so_when_there_is_no_lesson(listed):
    set_role(listed, "developer", "S1-T3")
    done = listed.tool("role.py", "set", "developer", "S1-T3", cwd=listed.own)
    assert done.returncode == 0 and "No lessons in effect for this role." in done.stdout


def test_role_py_says_plainly_when_the_guard_did_not_record_the_role(listed):
    done = listed.tool("role.py", "set", "developer", "S1-T3", cwd=listed.own)
    assert done.returncode == 2
    assert "The role was NOT set" in done.stderr and "hooks are not active" in done.stderr


def test_role_py_does_not_confirm_another_role_or_an_old_record(listed):
    set_role(listed, "developer", "S1-T3")
    assert listed.tool("role.py", "set", "reviewer", "S1-T3", cwd=listed.own).returncode == 2
    assert listed.tool("role.py", "set", "developer", "S1-T5", cwd=listed.own).returncode == 2
    marker = teamlib.marker_dir(listed.root) / "session-1.json"
    data = json.loads(marker.read_text())
    data["set"] -= 3600
    marker.write_text(json.dumps(data))
    assert listed.tool("role.py", "set", "developer", "S1-T3", cwd=listed.own).returncode == 2


def test_role_py_confirms_each_of_two_sessions_that_set_a_role_at_the_same_moment(listed):
    """Each is told of its own record: the one that set its role first is not told that it has none."""
    other = listed.worktree("other", "worktree-other")
    assert set_role(listed, "experimenter", "S1-T5", session="session-E", cwd=other).returncode == 0
    assert set_role(listed, "developer", "S1-T3", session="session-D").returncode == 0
    first = listed.tool("role.py", "set", "experimenter", "S1-T5", cwd=other)
    assert first.returncode == 0 and "Role set: experimenter · task S1-T5" in first.stdout, first.stderr
    second = listed.tool("role.py", "set", "developer", "S1-T3", cwd=listed.own)
    assert second.returncode == 0 and "Role set: developer · task S1-T3" in second.stdout, second.stderr


def test_role_py_does_not_confirm_a_role_from_the_record_of_a_session_in_another_worktree(listed):
    other = listed.worktree("other", "worktree-other")
    assert set_role(listed, "developer", "S1-T3", session="session-D", cwd=other).returncode == 0
    done = listed.tool("role.py", "set", "developer", "S1-T3", cwd=listed.own)
    assert done.returncode == 2 and "The role was NOT set" in done.stderr


def test_no_record_is_shared_by_the_sessions(listed):
    set_role(listed, "developer", "S1-T3")
    assert sorted(path.name for path in teamlib.marker_dir(listed.root).glob("*.json")) == ["session-1.json"]


def test_a_reviewer_v_task_id_is_refused(listed):
    done = set_role(listed, "reviewer", "S1-V1")
    assert done.returncode == 2 and "S<stage>-V<number>" in done.stderr and "not used" in done.stderr


@pytest.mark.parametrize("arguments", [[], ["set"], ["set", "developer"], ["get", "developer", "S1-T3"], ["set", "builder", "S1-T3"]])
def test_role_py_refuses_a_wrong_call(listed, arguments):
    done = listed.tool("role.py", *arguments)
    assert done.returncode == 1 and done.stderr


def test_the_deployed_copies_work_from_where_deployment_puts_them(listed):
    done = listed.hook("command_guard.py", bash("python3 .claude/team/role.py set developer S1-T3"), deployed=True,
                       cwd=listed.own)
    assert done.returncode == 0, done.stderr
    done = listed.tool("role.py", "set", "developer", "S1-T3", deployed=True, cwd=listed.own)
    assert done.returncode == 0 and "Role set" in done.stdout


def test_an_older_python_is_told_what_is_needed_and_the_call_is_refused(listed):
    old = shutil.which("python3.9") or "/usr/bin/python3"
    version = __import__("subprocess").run([old, "-c", "import sys; print(sys.version_info >= (3, 12))"],
                                           capture_output=True, text=True).stdout.strip()
    if version != "False":
        pytest.skip("no Python older than 3.12 on this machine")
    done = listed.hook("command_guard.py", bash("git status"), python=old)
    assert done.returncode == 2 and "needs Python 3.12 or later" in done.stderr
