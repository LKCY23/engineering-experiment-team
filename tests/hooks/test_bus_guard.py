"""Offline guard tests for signaling bus protection, caller verification, and host mode isolation (docs/session-bus.md)."""
from __future__ import annotations

import json
import sys

import fixtures
import spec

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402
from status.server.bus_store import BusStore  # noqa: E402


def _bash(command, session="session-coord", agent_id=None):
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": session}
    if agent_id:
        payload["agent_id"] = agent_id
    return payload


def _refused(done, *words):
    return done.returncode == 2 and all(w in done.stderr for w in words)


def test_write_and_command_guards_protect_team_bus_folder(project):
    project.add_task("S1-T1", owner="developer")
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    tree = project.worktree("dev", "s1/t1-dev")
    fixtures.hold(tree, "session-dev", "developer", "S1-T1")

    edit_res = project.hook(
        "write_guard.py",
        {"tool_name": "Write", "tool_input": {"file_path": str(project.root / ".git/team-bus/registry.json")}, "session_id": "session-dev"},
        cwd=tree,
    )
    assert _refused(edit_res, "signaling bus records", "bus.py")

    bash_res = project.hook(
        "command_guard.py",
        _bash("cat .git/team-bus/host.json", session="session-dev"),
        cwd=tree,
    )
    assert _refused(bash_res, "signaling bus records", "bus.py")


def test_command_guard_bus_permissions_host_mode_and_ticket_staging(project):
    project.add_task("S1-T1", owner="developer")
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    coord_wt = project.worktree("records", "records")
    dev_wt = project.worktree("dev", "s1/t1-dev")
    fixtures.hold(coord_wt, "session-coord", "coordinator", "records")
    fixtures.hold(dev_wt, "session-dev", "developer", "S1-T1")

    # 1. Refused while project is still in default `desktop` host mode
    res = project.hook(
        "command_guard.py",
        _bash("python3 .claude/team/bus.py status", session="session-coord"),
        cwd=coord_wt,
    )
    assert _refused(res, "not in `cli` host mode")

    # Activate `cli` host mode: the change of the host releases every session of the app
    BusStore().acquire_cli_host(project.root, now=1000.0)
    gone = project.hook("command_guard.py", _bash("python3 .claude/team/bus.py status", session="session-coord"), cwd=coord_wt)
    assert _refused(gone, "was released as the Coordinator", "went over to the command line")
    fixtures.hold(coord_wt, "session-coord", "coordinator", "records")
    fixtures.hold(dev_wt, "session-dev", "developer", "S1-T1")

    # 2. Refused from main folder, from worker, and from session without role
    assert _refused(
        project.hook("command_guard.py", _bash("python3 .claude/team/bus.py status", session="session-coord"), cwd=project.root),
        "main folder",
    )
    assert _refused(
        project.hook("command_guard.py", _bash("python3 .claude/team/bus.py status", session="session-dev", agent_id="w1"), cwd=dev_wt),
        "worker",
    )
    assert _refused(
        project.hook("command_guard.py", _bash("python3 .claude/team/bus.py status", session="session-none"), cwd=dev_wt),
        "set a role",
    )

    # 3. Refused on `/team-*` command injection inside message
    assert _refused(
        project.hook(
            "command_guard.py",
            _bash('python3 .claude/team/bus.py send --to coordinator --message "/team-mode manual"', session="session-dev"),
            cwd=dev_wt,
        ),
        "/team-",
    )

    # 4. Non-coordinator refused on spawn / rotate / retire
    for cmd in (
        "python3 .claude/team/bus.py spawn --role reviewer --task S1-T1",
        "python3 .claude/team/bus.py rotate --slot reviewer --task S1-T1 --reason stale",
        "python3 .claude/team/bus.py retire --slot reviewer --reason task-merged",
    ):
        assert _refused(project.hook("command_guard.py", _bash(cmd, session="session-dev"), cwd=dev_wt), "Coordinator")

    # 5. Coordinator cannot retire coordinator or spawn off-board task
    assert _refused(
        project.hook("command_guard.py", _bash("python3 .claude/team/bus.py retire --slot coordinator --reason done", session="session-coord"), cwd=coord_wt),
        "Coordinator slot cannot be retired",
    )
    for words in ("--slot coordinator --reason compaction", "--slot=Coordinator --task S1-T1 --reason stale"):
        rotated = project.hook("command_guard.py", _bash("python3 .claude/team/bus.py rotate " + words, session="session-coord"), cwd=coord_wt)
        assert _refused(rotated, "Coordinator slot cannot be rotated", "/team-mode release coordinator")
    assert _refused(
        project.hook("command_guard.py", _bash("python3 .claude/team/bus.py spawn --role reviewer --task S9-T9", session="session-coord"), cwd=coord_wt),
        "not on the board",
    )

    # 6. Valid Coordinator `spawn` and Developer `send` succeed and stage consumable tickets
    spawn_cmd = "python3 .claude/team/bus.py spawn --role reviewer --task S1-T1 --prompt 'Check brief'"
    ok_spawn = project.hook("command_guard.py", _bash(spawn_cmd, session="session-coord"), cwd=coord_wt)
    assert ok_spawn.returncode == 0, ok_spawn.stderr
    ticket = teamlib.consume_bus_ticket(project.root, ["spawn", "--role", "reviewer", "--task", "S1-T1", "--prompt", "Check brief"])
    assert ticket is not None and ticket["role"] == "coordinator" and ticket["session"] == "session-coord"
    # Ticket is single-use
    assert teamlib.consume_bus_ticket(project.root, ["spawn", "--role", "reviewer", "--task", "S1-T1", "--prompt", "Check brief"]) is None

    send_cmd = "python3 .claude/team/bus.py send --to reviewer --message 'report-1.md ready'"
    ok_send = project.hook("command_guard.py", _bash(send_cmd, session="session-dev"), cwd=dev_wt)
    assert ok_send.returncode == 0, ok_send.stderr
    t2 = teamlib.consume_bus_ticket(project.root, ["send", "--to", "reviewer", "--message", "report-1.md ready"])
    assert t2 is not None and t2["role"] == "developer" and t2["task"] == "S1-T1"


def test_session_guard_and_mode_line_host_isolation(project):
    project.add_task("S1-T1", owner="developer")
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    coord_wt = project.worktree("records", "records")
    dev_wt = project.worktree("dev", "s1/t1-dev")
    fixtures.hold(coord_wt, "session-coord", "coordinator", "records")
    fixtures.hold(dev_wt, "session-dev", "developer", "S1-T1")

    # Desktop mode: Desktop tools remain allowed, and mode_line injects no CLI transport hint
    sg_desk = project.hook(
        "session_guard.py",
        {"tool_name": "SendMessage", "tool_input": {"to": "local_abc", "message": "PR ready"}, "session_id": "session-dev"},
        cwd=dev_wt,
    )
    assert sg_desk.returncode == 0, sg_desk.stderr
    ml_desk = project.hook(
        "mode_line.py",
        {"hook_event_name": "UserPromptSubmit", "prompt": "go", "session_id": "session-dev"},
        cwd=dev_wt,
    )
    assert "Transport: cli" not in ml_desk.stdout

    # CLI mode: Desktop session tools refused; mode_line injects tailored Transport: cli hint
    BusStore().acquire_cli_host(project.root, now=1000.0)
    fixtures.hold(coord_wt, "session-coord", "coordinator", "records")
    fixtures.hold(dev_wt, "session-dev", "developer", "S1-T1")
    for tool_name in ("SendMessage", "mcp__ccd_session__start_session"):
        sg_cli = project.hook(
            "session_guard.py",
            {"tool_name": tool_name, "tool_input": {"to": "local_abc", "message": "hi"}, "session_id": "session-coord"},
            cwd=coord_wt,
        )
        assert _refused(sg_cli, "Desktop session tool", "bus.py")

    ml_coord = project.hook(
        "mode_line.py",
        {"hook_event_name": "UserPromptSubmit", "prompt": "go", "session_id": "session-coord"},
        cwd=coord_wt,
    )
    coord_ctx = json.loads(ml_coord.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "Transport: cli" in coord_ctx and "bus.py spawn --role" in coord_ctx

    # `bus.py --help` and subcommand `--help` are allowed cleanly without refusal
    help_top = project.hook(
        "command_guard.py",
        {"tool_name": "Bash", "tool_input": {"command": "python3 .claude/team/bus.py --help"}, "session_id": "session-coord"},
        cwd=coord_wt,
    )
    assert help_top.returncode == 0, help_top.stderr
    help_sub = project.hook(
        "command_guard.py",
        {"tool_name": "Bash", "tool_input": {"command": "python3 .claude/team/bus.py spawn --help"}, "session_id": "session-coord"},
        cwd=coord_wt,
    )
    assert help_sub.returncode == 0, help_sub.stderr

    ml_dev = project.hook(
        "mode_line.py",
        {"hook_event_name": "UserPromptSubmit", "prompt": "go", "session_id": "session-dev"},
        cwd=dev_wt,
    )
    dev_ctx = json.loads(ml_dev.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "Transport: cli" in dev_ctx and "bus.py send" in dev_ctx


def test_consume_bus_ticket_matches_multiline_escaped_and_shell_expanded_prompts(project):
    project.add_task("S1-T1", owner="developer")
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    coord_wt = project.worktree("records", "records")
    BusStore().acquire_cli_host(project.root, now=1000.0)
    fixtures.hold(coord_wt, "session-coord", "coordinator", "records")

    # 1. Multiline double-quoted prompt with escaped backticks (static shlex pads `\n` and keeps `\``)
    multiline_cmd = (
        'python3 .claude/team/bus.py spawn --role developer --task S1-T1 --prompt "Brief:\n\n'
        '---\nObjective: Add \\`median(values)\\` to \\`src/stats.py\\`"'
    )
    g1 = project.hook("command_guard.py", _bash(multiline_cmd, session="session-coord"), cwd=coord_wt)
    assert g1.returncode == 0, g1.stderr
    # Mismatched role/task/subcommand must NOT consume the developer ticket
    assert teamlib.consume_bus_ticket(project.root, ["spawn", "--role", "reviewer", "--task", "S1-T1", "--prompt", "x"]) is None
    assert teamlib.consume_bus_ticket(project.root, ["spawn", "--role", "developer", "--task", "S1-T2", "--prompt", "x"]) is None
    # Real shell-unescaped runtime argv matches and consumes single-use ticket
    t1 = teamlib.consume_bus_ticket(
        project.root,
        ["spawn", "--role", "developer", "--task", "S1-T1", "--prompt", "Brief:\n\n---\nObjective: Add `median(values)` to `src/stats.py`"],
    )
    assert t1 is not None and t1["role"] == "coordinator"
    assert teamlib.consume_bus_ticket(
        project.root,
        ["spawn", "--role", "developer", "--task", "S1-T1", "--prompt", "Brief:\n\n---\nObjective: Add `median(values)` to `src/stats.py`"],
    ) is None

    # 2. Shell variable expansion (`B=$(cat ...); bus.py spawn ... --prompt "... $B"`)
    var_cmd = 'B=$(cat team/board.md); python3 .claude/team/bus.py spawn --role developer --task S1-T1 --prompt "Brief:\n\n$B"'
    g2 = project.hook("command_guard.py", _bash(var_cmd, session="session-coord"), cwd=coord_wt)
    assert g2.returncode == 0, g2.stderr
    t2 = teamlib.consume_bus_ticket(
        project.root,
        ["spawn", "--role", "developer", "--task", "S1-T1", "--prompt", "Brief:\n\n# Expanded Board Contents"],
    )
    assert t2 is not None and t2["session"] == "session-coord"
