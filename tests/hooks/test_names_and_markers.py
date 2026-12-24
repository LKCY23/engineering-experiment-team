"""One name for the team's roles and commands however the team is loaded, and markers that carry a role only when they can.

The plugin `eet` writes its name in front (`eet:reviewer`, `/eet:team-approve`); the files of a project do not. A guard
that knows one of the two names lets the other through, so each is asked about both here.
"""
import json
import os
import sys

import pytest

import fixtures
import spec

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402

WORKER = {"agent_id": "agent-1"}


def bash(project, command, session="session-1", cwd=None, **fields):
    return project.hook("command_guard.py", dict({"tool_name": "Bash", "tool_input": {"command": command}, "session_id": session},
                                                 **fields), cwd=cwd)


def edit(project, path, session="session-1", cwd=None, **fields):
    here = cwd or project.root
    return project.hook("write_guard.py", dict({"tool_name": "Write", "tool_input": {"file_path": str(here / path)},
                                                "session_id": session}, **fields), cwd=cwd)


def same(one, other, *said):
    assert one.returncode == other.returncode and one.stderr == other.stderr, one.stderr + other.stderr
    for words in said:
        assert words in one.stderr
    return one


@pytest.fixture
def listed(project):
    project.add_task("S1-T3")
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    project.own = project.worktree("own", "s1/t3-work")
    return project


# --- names ---

@pytest.mark.parametrize("given, name", [
    ("eet:reviewer", "reviewer"), ("reviewer", "reviewer"), ("/eet:team-mode", "/team-mode"), ("/team-mode", "/team-mode"),
    ("other:reviewer", "other:reviewer"), ("eet:", ""), (None, ""), ("Explore", "Explore"), ("eet:eet:reviewer", "eet:reviewer"),
])
def test_the_plugin_s_name_and_no_other_is_taken_off(given, name):
    assert teamlib.bare(given) == name


@pytest.mark.parametrize("text, is_one", [
    ("/team-approve PR 7", True), ("/eet:team-approve PR 7", True), ("a line\n > `/eet:team-mode manual", True),
    ("the command /eet:team-mode ends it", False), ("/other:team-mode", False), ("/eet:other", False),
])
def test_a_line_that_begins_with_a_command_is_found_by_either_name(text, is_one):
    assert teamlib.begins_with_a_command(text) is is_one


@pytest.mark.parametrize("kind", ["reviewer", "coordinator", "developer"])
def test_a_worker_is_judged_by_its_kind_under_both_names(project, kind):
    fixtures.hold(project.root, "session-1", "developer", "S1-T3")

    def start(name):
        return project.hook("worker_guard.py", {"tool_name": "Agent", "tool_input": {"subagent_type": name, "prompt": "x"}})
    done = same(start(kind), start("eet:" + kind))
    assert done.returncode == (0 if kind == "developer" else 2)
    for guard in (lambda name: bash(project, "git status", agent_type=name, **WORKER),
                  lambda name: edit(project, ".scratch/a.md", agent_type=name, **WORKER)):
        assert same(guard(kind), guard("eet:" + kind)).returncode == done.returncode


def test_a_worker_of_the_plugin_gets_its_lessons_and_its_record(listed):
    form = (spec.ROOT / "skills/team-protocol/reference/records.md").read_text().split("```\n### L-reviewer-3")[1].split("\n```")[0]
    entry = "### L-developer-1" + form.replace("reviewer", "developer") + "\n"
    listed.write("team/lessons/developer.md", listed.read("team/lessons/developer.md").replace(
        "## In effect\n", "## In effect\n\n" + entry))
    listed.commit("a lesson")
    listed.git("push", "-q", "origin", "main")
    fixtures.hold(listed.own, "session-1", "developer", "S1-T3")
    told = []
    for number, name in enumerate(("developer", "eet:developer")):
        fields = {"hook_event_name": "SubagentStart", "agent_id": "agent-%d" % number, "agent_type": name}
        told.append(listed.hook("lessons.py", fields, cwd=listed.own).stdout)
        assert "You are a worker of the developer" in listed.hook("worker_life.py", fields, cwd=listed.own).stdout
        assert teamlib.read_worker(listed.root, "agent-%d" % number)["kind"] == "developer"
    assert "L-developer-1" in told[0] and told[0] == told[1]


def test_the_recorder_keeps_one_name(project):
    folder = teamlib.common_dir(project.root) / teamlib.STATUS_FOLDER
    folder.mkdir()
    for name in ("developer", "eet:developer"):
        project.hook("status_recorder.py", {"hook_event_name": "SubagentStart", "agent_id": "a", "agent_type": name})
    kinds = [json.loads(line)["agent_type"] for line in (folder / "events.jsonl").read_text().splitlines()]
    assert kinds == ["developer", "developer"]


@pytest.mark.parametrize("name", ["/team-mode manual", "/eet:team-mode manual"])
def test_no_session_types_a_command_by_either_name(project, name):
    sent = project.hook("session_guard.py", {"tool_name": "SendMessage", "tool_input": {"to": "a", "message": "Hello\n" + name}})
    assert sent.returncode == 2 and "only a person types those" in sent.stderr
    assert "typed by a person" in bash(project, "claude -p '%s'" % name).stderr
    from status.server.bus_store import BusStore
    BusStore().acquire_cli_host(project.root)
    tree = project.worktree("dev", "s1/t3-work")
    fixtures.hold(tree, "session-1", "developer", "S1-T3")
    done = bash(project, "python3 .claude/team/bus.py send --to reviewer --message '%s'" % name, cwd=tree)
    assert done.returncode == 2 and "only a person types team commands" in done.stderr


def test_the_author_s_command_runs_under_both_names(project):
    def typed(name):
        done = project.hook("author_command.py", {"hook_event_name": "UserPromptExpansion", "expansion_type": "slash_command",
                                                  "command_name": name, "command_args": "3"})
        return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert typed("eet:team-worker-parallel") == typed("team-worker-parallel")
    assert teamlib.worker_limit(project.root)[0] == 3


@pytest.mark.parametrize("name", ["/team-mode", "/eet:team-mode"])
def test_a_command_inside_a_message_is_pointed_out_by_either_name(project, name):
    done = project.hook("mode_line.py", {"hook_event_name": "UserPromptSubmit", "prompt": "please run %s manual" % name})
    assert "holds %s, and not at its start" % name in done.stdout


def test_a_role_is_set_and_confirmed_under_both_names(listed):
    for session, name in (("session-1", "developer"), ("session-1", "eet:developer")):
        command = "python3 .claude/team/role.py set %s S1-T3" % name
        assert bash(listed, command, session, cwd=listed.own).returncode == 0
        assert teamlib.read_marker(listed.root, session)["role"] == "developer"
        done = listed.tool("role.py", "set", name, "S1-T3", cwd=listed.own)
        assert done.returncode == 0 and "Role set: developer" in done.stdout


def test_the_bus_reads_a_role_under_both_names():
    from status.server.sdk_runtime import parse_bus_argv
    assert parse_bus_argv(["spawn", "--role", "eet:reviewer", "--task", "S1-T1"])["role"] == "reviewer"
    assert parse_bus_argv(["send", "--to", "eet:reviewer", "--message", "x"])["to"] == "reviewer"


# --- markers ---

def marker_file(project, session="session-1"):
    return teamlib.marker_dir(project.root) / (session + ".json")


def written_by_the_server(project):
    """What the status server leaves before a session begins: the slot, and a marker that no hook has seen."""
    fixtures.hold(project.own, "session-1", "developer", "S1-T3")
    marker_file(project).unlink()
    teamlib.write_marker(project.own, "session-1", "developer", "S1-T3", by="server")


def test_an_interrupted_write_keeps_the_marker_that_was_there(project, monkeypatch):
    teamlib.write_marker(project.root, "session-1", "developer", "S1-T3")
    before = marker_file(project).read_text()

    def interrupted(*_):
        raise OSError("the disk is full")
    monkeypatch.setattr(os, "replace", interrupted)
    with pytest.raises(OSError):
        teamlib.write_marker(project.root, "session-1", "developer", "S1-T4")
    assert marker_file(project).read_text() == before
    assert [path.name for path in teamlib.marker_dir(project.root).iterdir()] == ["session-1.json"], "nothing is left behind"


@pytest.mark.parametrize("text", ["", "{", "[]", '{"role": "developer"}', '{"role": "king", "task": "S1-T3"}', "\udcff"])
def test_a_damaged_marker_is_not_a_missing_one(project, text):
    assert teamlib.marker_state(project.root, "session-1") == ("missing", None)
    teamlib.write_marker(project.root, "session-1", "developer", "S1-T3")
    assert teamlib.marker_state(project.root, "session-1")[0] == "whole"
    marker_file(project).write_bytes(text.encode("utf-8", "surrogateescape"))
    assert teamlib.marker_state(project.root, "session-1") == ("damaged", None)


def test_a_session_with_a_damaged_marker_does_nothing_for_the_team_and_still_reads(listed):
    teamlib.write_marker(listed.own, "session-1", "reviewer", "S1-T3")
    marker_file(listed).write_text("{")
    said = "the role marker of this session is damaged"
    for path in ("src/model.py", "plan/research-plan.md"):
        assert said in edit(listed, path, cwd=listed.own).stderr
    for command in ("git commit -m x", "git push origin s1/t3-work", "git switch main", "gh pr create --draft", "gh pr merge 7",
                    "python3 .claude/team/bus.py status", "python3 .claude/team/role.py set reviewer S1-T3",
                    "python3 .claude/team/role.py set coordinator records", "python3 .claude/team/check.py --accept-note stage-1"):
        done = bash(listed, command, cwd=listed.own)
        assert done.returncode == 2 and said in done.stderr, command
    for tool in ("SendMessage", "mcp__ccd_session__start_session"):
        assert said in listed.hook("session_guard.py", {"tool_name": tool, "tool_input": {}}, cwd=listed.own).stderr
    assert said in listed.hook("worker_guard.py", {"tool_name": "Agent", "tool_input": {"subagent_type": "Explore"}}, cwd=listed.own).stderr
    for command in ("git status", "git log -1", "gh pr view 7", "ls"):
        assert bash(listed, command, cwd=listed.own).returncode == 0, command
    told = listed.hook("mode_line.py", {"hook_event_name": "UserPromptSubmit", "prompt": "go"}, cwd=listed.own)
    assert said in told.stdout, "the session is told, not only refused"


HOW = ("released", "missing", "damaged", "unstamped")


def that_may_only_read(project, how):
    """A session of the team whose own state does not carry it any more."""
    import slots
    fixtures.hold(project.own, "session-1", "developer", "S1-T3")
    if how == "released":
        slots.release(project.root, "developer", "S1-T3", "a test")
    elif how == "missing":
        marker_file(project).unlink()
    elif how == "damaged":
        marker_file(project).write_text("{")
    else:
        teamlib.drop_marker(project.root, "session-1")
        teamlib.write_marker(project.own, "session-1", "developer", "S1-T3", by="server")
    return project


CHANGING = ("git commit -m x", "git push origin s1/t3-work", "git stash", "git stash pop", "git stash drop", "git branch -D x", "git branch -m a b",
            "git branch new", "git tag v9", "git tag -d v1", "git update-ref refs/heads/x HEAD", "git worktree add ../zz", "git worktree remove ../zz",
            "git worktree remove --force ../zz", "git worktree move a b", "git fetch origin main:x", "git fetch origin +main", "git config user.name x",
            "git symbolic-ref HEAD refs/heads/x", "git reflog expire --all", "git diff --output=src/model.py", "git remote add x y", "git -C . gc",
            "git some-command-of-tomorrow")
READING = ("git status", "git log -3 --stat", "git diff origin/main", "git show HEAD", "git branch", "git branch -a", "git stash list", "git worktree list",
           "git fetch origin", "git fetch --prune origin main", "git tag", "git tag -l 'v*'", "git remote -v", "git config --get user.name", "git reflog",
           "git rev-parse HEAD", "git -C . blame src/model.py", "git --version")


@pytest.mark.parametrize("how", HOW)
def test_a_session_that_may_only_read_changes_nothing_through_git(listed, how):
    that_may_only_read(listed, how)
    for command in CHANGING:
        assert bash(listed, command, cwd=listed.own).returncode == 2, command
    for command in READING:
        done = bash(listed, command, cwd=listed.own)
        assert done.returncode == 0, "%s: %s" % (command, done.stderr)
    assert bash(listed, "gh -R owner/project pr view 7", cwd=listed.own).returncode == 0
    assert bash(listed, "gh -R owner/project pr ready 7", cwd=listed.own).returncode == 2


def test_a_session_outside_the_team_is_not_held_by_that_list(listed):
    for command in CHANGING:
        if not command.startswith(("git push", "git some")):
            assert bash(listed, command, cwd=listed.root, session_id="nobody").returncode == 0, command


@pytest.mark.parametrize("how", HOW)
def test_a_session_that_may_only_read_acts_nowhere_and_starts_no_role(listed, how):
    that_may_only_read(listed, how)

    def use(tool):
        return listed.hook("session_guard.py", {"tool_name": tool, "tool_input": {"text": "hello"}}, cwd=listed.own).returncode

    def start(**fields):
        return listed.hook("worker_guard.py", {"tool_name": "Agent", "tool_input": fields}, cwd=listed.own).returncode
    for tool in ("mcp__terminal__run_in_terminal", "mcp__computer-use__left_click", "CronCreate", "ScheduleWakeup", "RemoteTrigger",
                 "mcp__scheduled-tasks__create", "SendMessage"):
        assert use(tool) == 2, tool
    assert use("mcp__terminal__read_terminal") == 0
    for fields in ({"subagent_type": "developer"}, {"subagent_type": "eet:developer"}, {"subagent_type": "general-purpose", "isolation": "worktree"}):
        assert start(**fields) == 2, fields
    assert start(subagent_type="Explore") == (2 if how == "damaged" else 0)


def test_a_session_outside_the_team_schedules_and_starts_what_it_likes(listed):
    for tool in ("CronCreate", "ScheduleWakeup", "mcp__terminal__run_in_terminal"):
        assert listed.hook("session_guard.py", {"tool_name": tool, "tool_input": {}, "session_id": "nobody"}).returncode == 0
    assert listed.hook("worker_guard.py", {"tool_name": "Agent", "session_id": "nobody",
                                           "tool_input": {"subagent_type": "general-purpose", "isolation": "worktree"}}).returncode == 0


def test_a_session_without_a_marker_is_the_author_s_own_as_before(listed):
    assert edit(listed, "src/model.py").returncode == 0
    assert bash(listed, "git commit -m x").returncode == 0


def test_a_marker_of_the_server_counts_only_once_a_hook_of_the_session_saw_it(listed):
    written_by_the_server(listed)
    confirm = listed.tool("role.py", "set", "developer", "S1-T3", cwd=listed.own)
    assert confirm.returncode == 2 and "hooks are not active" in confirm.stderr, "no hook ran, so the role is not confirmed"
    said = "have not seen the start of this session"
    assert said in edit(listed, "src/model.py", cwd=listed.own).stderr
    assert said in bash(listed, "git push origin s1/t3-work", cwd=listed.own).stderr
    done = listed.hook("mode_line.py", {"hook_event_name": "SessionStart", "source": "startup"}, cwd=listed.own)
    assert done.returncode == 0 and said not in done.stdout
    marker = teamlib.read_marker(listed.root, "session-1")
    assert marker["by"] == "server" and marker["seen"] > 0
    assert edit(listed, "src/model.py", cwd=listed.own).returncode == 0
    assert listed.tool("role.py", "set", "developer", "S1-T3", cwd=listed.own).returncode == 0


def test_role_set_through_the_guard_is_itself_the_evidence(listed):
    written_by_the_server(listed)
    assert bash(listed, "python3 .claude/team/role.py set developer S1-T3", cwd=listed.own).returncode == 0
    assert listed.tool("role.py", "set", "developer", "S1-T3", cwd=listed.own).returncode == 0
    assert edit(listed, "src/model.py", cwd=listed.own).returncode == 0


def test_a_marker_of_an_older_release_counts_as_before(listed):
    fixtures.hold(listed.own, "session-1", "developer", "S1-T3")
    data = json.loads(marker_file(listed).read_text())
    del data["by"], data["seen"]
    marker_file(listed).write_text(json.dumps(data))
    assert edit(listed, "src/model.py", cwd=listed.own).returncode == 0
