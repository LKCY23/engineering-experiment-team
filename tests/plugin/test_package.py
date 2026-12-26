"""The team as a plugin: its manifest, its hooks, its command `eet`, and texts that name both (docs/plugin.md)."""
import json
import re
import subprocess
import sys

import pytest

import spec
from _plugin import ROOT, copy_of_the_plugin, fits, hooks_of

ONLY_WITH_THE_PLUGIN = (
    "If the shell does not find `eet`, the team's plugin is not loaded in this session, and none of the team's guards are here "
    "either: stop, change nothing, and tell the author to open the session again through the team, with `team-status resume <slot>` "
    "in a terminal or from the project's team environment in the app.\n\n")
COMMANDS = ("team-mode", "team-approve", "team-worker-parallel", "team-dashboard", "team-update")
TEXTS = sorted((ROOT / "agents").glob("*.md")) + sorted((ROOT / "skills").rglob("*.md"))


def registered():
    """(event, matcher, script) of every hook of the plugin."""
    return [(event, entry.get("matcher"), re.search(r"(\w+\.py)", hook["command"]).group(1))
            for event, entries in hooks_of(ROOT).items() for entry in entries for hook in entry["hooks"]]


def test_the_manifest_names_the_plugin_as_the_guards_read_it():
    import teamlib
    manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == teamlib.PLUGIN == "eet"
    assert manifest["skills"] == ["./author/skills/team-dashboard"], "beside those of `skills/`"
    assert (ROOT / manifest["skills"][0] / "SKILL.md").is_file()
    assert manifest["version"] == (ROOT / "VERSION").read_text(encoding="utf-8").strip()


def test_every_hook_runs_the_plugin_s_own_file_and_says_so():
    for event, entries in hooks_of(ROOT).items():
        for entry in entries:
            for hook in entry["hooks"]:
                match = re.fullmatch(r'EET_PLUGIN="\$\{CLAUDE_PLUGIN_ROOT\}" python3 "\$\{CLAUDE_PLUGIN_ROOT\}/hooks/(\w+\.py)"', hook["command"])
                assert match and (ROOT / "hooks" / match.group(1)).is_file(), (event, hook["command"])


@pytest.mark.parametrize("name", COMMANDS)
def test_the_author_s_commands_are_met_by_both_their_names(name):
    matcher = hooks_of(ROOT)["UserPromptExpansion"][0]["matcher"]
    assert matcher == "^(eet:)?(team-mode|team-approve|team-worker-parallel|team-dashboard|team-update)$"
    assert fits(matcher, name) and fits(matcher, "eet:" + name)
    assert not fits(matcher, "other:" + name) and not fits(matcher, name + "-x") and not fits(matcher, "my-" + name)


def test_each_guard_sees_the_tools_it_must_judge():
    by_script = {script: matcher for event, matcher, script in registered() if event == "PreToolUse" and script != "worker_life.py"}
    assert by_script["write_guard.py"] == "Edit|Write|NotebookEdit" and by_script["command_guard.py"] == "Bash"
    assert by_script["sealed_guard.py"] == "Read|Bash", "the deny rules hold Grep and Glob"
    assert by_script["worker_guard.py"] == "Agent|Task|TeamCreate|TeamDelete", \
        "the tool that starts a worker, under both its names, and those of Claude Code's own agent teams"
    assert by_script["autopilot_guard.py"] == by_script["status_bridge.py"] == "AskUserQuestion|mcp__ccd_turn__wrap_up"
    assert set(by_script["session_guard.py"].split("|")) >= {
        "SendMessage", "CronCreate", "mcp__ccd_session__start_session", "mcp__ccd_session_mgmt__send_message", "mcp__terminal__.*"}
    for entry in (("PermissionRequest", None, "autopilot_guard.py"), ("PermissionRequest", None, "status_bridge.py"),
                  ("UserPromptSubmit", None, "mode_line.py"), ("SessionStart", None, "mode_line.py")):
        assert entry in registered()


def test_a_matcher_of_tools_is_a_list_of_exact_names():
    """Letters, `_` and `|` only: Claude Code then reads it as exact names, not as a pattern."""
    for _, matcher, script in registered():
        if matcher is not None and script not in ("session_guard.py", "author_command.py"):
            assert re.fullmatch(r"[A-Za-z_]+(\|[A-Za-z_]+)*", matcher), matcher


def test_the_lessons_come_after_a_compaction_and_a_resume_and_for_every_worker():
    assert [(event, matcher) for event, matcher, script in registered() if script == "lessons.py"] == [("SessionStart", "resume|compact"), ("SubagentStart", None)]


def test_the_life_of_a_worker_is_seen_at_its_start_and_at_its_end():
    assert [(event, matcher) for event, matcher, script in registered() if script == "worker_life.py"] == [
        ("PreToolUse", "SubagentHandback"), ("SubagentStart", None), ("SubagentStop", None)], \
        "in the desktop app a worker's run ends with its hand-back, and SubagentStop comes after it"


# --- the hooks, as they run in a session ---

def test_every_hook_of_the_plugin_runs_in_a_role_s_session(loaded):
    """Each event reaches its scripts, and none of them fails: a hook that cannot load its library says so on standard error."""
    assert loaded.shell("eet role set developer S1-T3", cwd=loaded.own)[0] == 0
    events = {
        "PreToolUse": [{"tool_name": "Write", "tool_input": {"file_path": str(loaded.own / "src/model.py")}},
                       {"tool_name": "Read", "tool_input": {"file_path": str(loaded.own / "src/model.py")}},
                       {"tool_name": "Bash", "tool_input": {"command": "ls"}},
                       {"tool_name": "Agent", "tool_input": {"subagent_type": "Explore", "prompt": "look"}},
                       {"tool_name": "AskUserQuestion", "tool_input": {"questions": []}},
                       {"tool_name": "SendMessage", "tool_input": {"to": "x", "message": "report-1.md is there"}},
                       {"tool_name": "SubagentHandback", "tool_input": {"message": "done"}, "agent_id": "a1", "agent_type": "eet:developer"}],
        "SessionStart": [{"source": "startup"}, {"source": "resume"}, {"source": "compact"}],
        "SubagentStart": [{"agent_id": "a1", "agent_type": "eet:developer"}],
        "SubagentStop": [{"agent_id": "a1", "agent_type": "eet:developer", "last_assistant_message": "done"}],
        "UserPromptExpansion": [{"command_name": "eet:team-mode", "command_args": "", "expansion_type": "slash_command"}],
        "UserPromptSubmit": [{"prompt": "go on"}], "PostToolBatch": [{}], "PermissionRequest": [{"tool_name": "Bash", "tool_input": {}}],
        "Notification": [{"message": "x"}], "Stop": [{"last_assistant_message": "x"}], "StopFailure": [{}], "SessionEnd": [{"reason": "other"}]}
    assert set(events) == set(hooks_of(ROOT)), "an event that this test does not know"
    ran = set()
    for event, inputs in events.items():
        for fields in inputs:
            for script, done in loaded.fire(event, cwd=loaded.own, **fields):
                assert done.returncode == 0 and done.stderr == "", (event, script, done.stderr)
                ran.add(script)
    assert ran == {path.stem for path in (ROOT / "hooks").glob("*.py")}


def test_a_role_is_set_and_held_with_the_plugin_alone(loaded):
    code, said = loaded.shell("eet role set developer S1-T3", cwd=loaded.own)
    assert code == 0 and "Role set: developer · task S1-T3" in said
    assert "Your role file: %s" % (ROOT / "agents" / "developer.md") in said, "a session in the app has no role file in its context"
    assert "is outside what the developer may write" in loaded.call("Write", cwd=loaded.own, file_path=str(loaded.own / "plan/research-plan.md"))
    assert loaded.call("Write", cwd=loaded.own, file_path=str(loaded.own / "src/model.py")) == ""
    assert "another session is the developer on S1-T3 already" in loaded.shell(
        "eet role set developer S1-T3", session="session-2", cwd=loaded.records)[1]


def test_what_the_plugin_says_names_eet_and_no_file_of_the_project(loaded):
    assert loaded.shell("eet role set developer S1-T3", cwd=loaded.own)[0] == 0
    code, said = loaded.shell("eet bus status", cwd=loaded.own)
    assert code == 2 and ".claude/" not in said
    told = loaded.shell("gh pr merge 7", cwd=loaded.own)[1] + loaded.shell("eet deliver 7", cwd=loaded.own)[1]
    assert "`eet deliver <number> --head <commit>`" in told
    assert ".claude/" not in told


def test_a_worker_in_a_worktree_of_its_own_stays_guarded(loaded):
    """Claude Code runs the plugin's hooks for a worker too, with the worker's own folder: no file of the team is there."""
    assert loaded.shell("eet role set developer S1-T3", cwd=loaded.own)[0] == 0
    tree = loaded.own / ".claude" / "worktrees" / "agent-1"
    loaded.git("worktree", "add", "-q", "-b", "worktree-agent-1", tree, "s1/t3-work")
    worker = {"agent_id": "agent-1", "agent_type": "eet:developer"}
    told = loaded.told("SubagentStart", cwd=tree, **worker)
    assert "You are a worker of the developer" in told and "`s1/t3-work-w1`" in told
    assert loaded.call("Write", cwd=tree, worker=worker, file_path=str(tree / "src/model.py")) == ""
    assert "a worker changes no file of the project in its session's folder" in loaded.call("Write", cwd=tree, worker=worker, file_path=str(loaded.own / "src/model.py"))
    assert "pushes nothing" in loaded.shell("git push origin s1/t3-work-w1", cwd=tree, worker=worker)[1]
    assert "a worker has the role of the session" in loaded.shell("eet role set reviewer S1-T3", cwd=tree, worker=worker)[1]
    assert "starts no workers" in loaded.call("Agent", cwd=tree, worker=worker, subagent_type="eet:developer", prompt="x")
    other = dict(worker, agent_type="eet:reviewer")
    assert "a worker of the kind `reviewer`" in loaded.call("Write", cwd=tree, worker=other, file_path=str(tree / "src/model.py"))


@pytest.mark.parametrize("command", [
    "eet role set developer S1-T3", "command eet role set developer S1-T3", "%s role set developer S1-T3" % (ROOT / "bin/eet"),
    "cd . && eet role set eet:developer S1-T3"])
def test_the_guard_reads_eet_however_it_is_called(loaded, command):
    assert loaded.shell(command, cwd=loaded.own)[0] == 0
    assert "Role set: developer" in loaded.shell("eet role set developer S1-T3", cwd=loaded.own)[1]


@pytest.mark.parametrize("command", ["eet deliver 7 --head $SHA", "eet deliver 7 --head %s; ls" % ("a" * 40), "timeout 9 eet deliver 7",
                                     "python3 %s/tools/deliver.py 7 --head %s" % (ROOT, "a" * 40)])
def test_a_delivery_stands_alone_by_either_name(loaded, command):
    loaded.shell("eet role set coordinator records", cwd=loaded.records)
    assert "a delivery is a call of its own" in loaded.shell(command, cwd=loaded.records)[1]


def test_only_the_coordinator_gets_a_ticket_for_eet_deliver(loaded):
    loaded.shell("eet role set developer S1-T3", cwd=loaded.own)
    assert "only the Coordinator's session delivers" in loaded.shell("eet deliver 7 --head " + "a" * 40, cwd=loaded.own)[1]


# --- the command itself ---

def eet(*words, at=ROOT, cwd=None):
    return subprocess.run([str(at / "bin" / "eet"), *words], capture_output=True, text=True, cwd=cwd)


def test_eet_runs_the_four_tools_and_nothing_else(tmp_path):
    for words in ((), ("installed",), ("../hooks/lessons",), ("role.py",)):
        done = eet(*words)
        assert done.returncode == 1 and "usage: eet role | bus | check | deliver" in done.stderr
    assert "usage: eet role set" in eet("role").stderr
    assert "usage: eet deliver" in eet("deliver", cwd=copied_project(tmp_path)).stderr


def copied_project(tmp_path):
    (tmp_path / "team").mkdir()
    (tmp_path / "team" / "project.json").write_text("{}", encoding="utf-8")
    return tmp_path


def test_eet_runs_the_copy_that_it_was_found_in_and_through_a_link(tmp_path):
    copy_of_the_plugin(tmp_path / "versions" / "9.9.9", "9.9.9")
    (tmp_path / "current").symlink_to(tmp_path / "versions" / "9.9.9")
    probe = tmp_path / "versions" / "9.9.9" / "tools" / "role.py"
    probe.write_text("import os, sys\nprint(os.environ['EET_PLUGIN'], sys.argv[0], sys.argv[1:])\n", encoding="utf-8")
    said = eet("role", "set", "a b", at=tmp_path / "current").stdout
    assert said.strip() == "%s %s/tools/role.py ['set', 'a b']" % (tmp_path / "current", tmp_path / "current")


def test_the_plugin_is_told_apart_from_a_copy_that_a_project_holds(tmp_path):
    say = "import sys; sys.path.insert(0, %r); import teamlib; print(teamlib.as_plugin(), teamlib.loaded_version())"
    copy_of_the_plugin(tmp_path / "one", "1.2.3")
    for named, expected in ((str(tmp_path / "one"), "True 1.2.3"), (str(tmp_path), "False 1.2.3"), ("", "False 1.2.3")):
        done = subprocess.run([sys.executable, "-c", say % str(tmp_path / "one" / "tools")], capture_output=True, text=True,
                              env={"PATH": "/usr/bin:/bin", "EET_PLUGIN": named})
        assert done.stdout.strip() == expected


# --- the texts ---

@pytest.mark.parametrize("path", TEXTS, ids=lambda path: path.relative_to(ROOT).as_posix())
def test_the_texts_name_the_plugin_s_tools_and_skills(path):
    text = path.read_text(encoding="utf-8")
    assert ".claude/team/" not in text and ".claude/agents" not in text and ".claude/skills" not in text
    assert not re.search(r"`team-(protocol|coordinate|review-[a-z]+)`", text), "a skill of the plugin is loaded by its whole name"


@pytest.mark.parametrize("path", [path for path in TEXTS if path.parent.name == "agents"] + [
    ROOT / "skills/team-protocol/SKILL.md", ROOT / "skills/team-coordinate/SKILL.md"], ids=lambda path: path.parent.name + "/" + path.name)
def test_a_session_without_the_plugin_is_told_to_stop(path):
    text = path.read_text(encoding="utf-8")
    assert ONLY_WITH_THE_PLUGIN in text
    assert text.index(ONLY_WITH_THE_PLUGIN) < text.index("eet role set"), "before the first command"


@pytest.mark.parametrize("name", [path.stem for path in (ROOT / "agents").glob("*.md")])
def test_a_role_file_loads_the_protocol_by_the_plugin_s_name(name):
    text = (ROOT / "agents" / (name + ".md")).read_text(encoding="utf-8")
    assert re.search(r"^skills: eet:team-protocol(, eet:team-coordinate)?$", text, re.M), "a worker gets it before it starts"
    steps = spec.table(spec.section(text, "Before you start"), "Step")
    assert "`eet:team-protocol`" in steps[0][1], "a session gets none by itself, and loads it"
