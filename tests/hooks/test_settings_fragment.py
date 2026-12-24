"""The settings fragment registers the team's hooks as the deployment design says (implementation plan, P1-7)."""
import json
import re

import spec

FRAGMENT = json.loads((spec.ROOT / "hooks" / "settings-fragment.json").read_text(encoding="utf-8"))
DEPLOYMENT = spec.document("deployment.md")


def commands():
    return [(event, entry.get("matcher"), hook["command"])
            for event, entries in FRAGMENT["hooks"].items() for entry in entries for hook in entry["hooks"]]


def scripts():
    """The same, with the name of the hook's script in place of its command."""
    return [(event, matcher, re.search(r"(\w+\.py)", command).group(1)) for event, matcher, command in commands()]


def test_the_fragment_equals_the_fragment_of_the_deployment_design():
    design = next(block for block in spec.fences(spec.section(DEPLOYMENT, "6. The shared files")) if '"PreToolUse"' in block)
    assert FRAGMENT == json.loads(design)


def test_auto_memory_is_turned_off():
    assert FRAGMENT["autoMemoryEnabled"] is False


def test_every_hook_is_a_script_that_the_team_deploys():
    tree = spec.fences(spec.section(DEPLOYMENT, "2. What is deployed"))[0]
    deployed = set(re.findall(r"\b(\w+\.py)\b", tree.split("hooks/")[1].split("ci/")[0]))
    used = set()
    for _, _, command in commands():
        match = re.fullmatch(r'H="\$CLAUDE_PROJECT_DIR"/\.claude/hooks/team/(\w+\.py); \[ -f "\$H" \] \|\| '
                             r'H=<main folder>/\.claude/hooks/team/\1; python3 "\$H"', command)
        assert match, command
        used.add(match.group(1))
    assert used == deployed == {"write_guard.py", "sealed_guard.py", "command_guard.py", "worker_guard.py", "worker_life.py",
                                "lessons.py", "status_recorder.py", "status_bridge.py", "author_command.py", "autopilot_guard.py",
                                "session_guard.py", "mode_line.py"}


def test_each_guard_sees_the_tools_it_must_judge():
    by_script = {script: (event, matcher) for event, matcher, script in scripts()
                 if event == "PreToolUse" and script != "worker_life.py"}
    assert by_script["autopilot_guard.py"] == ("PreToolUse", "AskUserQuestion|mcp__ccd_turn__wrap_up")
    assert by_script["status_bridge.py"] == ("PreToolUse", "AskUserQuestion|mcp__ccd_turn__wrap_up")
    assert set(by_script["session_guard.py"][1].split("|")) >= {
        "SendMessage", "CronCreate", "mcp__ccd_session__start_session", "mcp__ccd_session_mgmt__send_message", "mcp__terminal__.*"}
    assert ("UserPromptExpansion", "team-mode|team-approve|team-worker-parallel|team-dashboard|team-update", "author_command.py") in scripts()
    assert ("PermissionRequest", None, "autopilot_guard.py") in scripts() and ("PermissionRequest", None, "status_bridge.py") in scripts()
    assert ("UserPromptSubmit", None, "mode_line.py") in scripts()
    assert ("SessionStart", None, "mode_line.py") in scripts()
    assert by_script["write_guard.py"] == ("PreToolUse", "Edit|Write|NotebookEdit")
    assert by_script["sealed_guard.py"] == ("PreToolUse", "Read|Bash"), "the deny rules hold Grep and Glob"
    assert by_script["command_guard.py"] == ("PreToolUse", "Bash")
    assert by_script["worker_guard.py"] == ("PreToolUse", "Agent|Task|TeamCreate|TeamDelete"), \
        "the tool that starts a worker, under both its names, and those of Claude Code's own agent teams"


def test_a_matcher_is_a_list_of_exact_tool_names():
    # Letters, `_` and `|` only: Claude Code then reads it as exact names, not as a pattern.
    for event, matcher, script in scripts():
        if matcher is not None and script not in ("session_guard.py", "author_command.py"):
            assert re.fullmatch(r"[A-Za-z_]+(\|[A-Za-z_]+)*", matcher), matcher


def test_the_lessons_hook_runs_after_compaction_and_resume_and_for_every_worker():
    lessons = [(event, matcher) for event, matcher, script in scripts() if script == "lessons.py"]
    assert ("SessionStart", "resume|compact") in lessons
    assert ("SubagentStart", None) in lessons
    assert len(lessons) == 2


def test_the_fragment_holds_no_permission_rule_and_sets_no_model_or_effort():
    assert set(FRAGMENT) == {"autoMemoryEnabled", "env", "hooks"}
    text = json.dumps(FRAGMENT)
    for word in ("model", "effort"):
        assert word not in text


def test_the_fragment_turns_agent_teams_off_and_sets_no_other_variable():
    """With agent teams on, a worker started by name in a terminal session would be a teammate, with no role file's skills."""
    assert FRAGMENT["env"] == {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "0"}


def test_the_worker_life_hook_runs_at_the_start_and_at_the_end_of_every_worker():
    life = [(event, matcher) for event, matcher, script in scripts() if script == "worker_life.py"]
    assert life == [("PreToolUse", "SubagentHandback"), ("SubagentStart", None), ("SubagentStop", None)], \
        "in the desktop app a worker's run ends with its hand-back, and SubagentStop comes after it"
