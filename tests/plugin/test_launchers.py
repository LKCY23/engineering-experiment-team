"""The command line and the SDK start and resume the team's sessions with the plugin, and every other session without it."""
import asyncio
import json
import os
import subprocess
import sys

import pytest

import fixtures
from _plugin import ROOT

sys.path.insert(0, str(ROOT))
import installed  # noqa: E402
import slots  # noqa: E402
import teamlib  # noqa: E402
from status.server import __main__ as program, background, sdk_runtime, team_plugin, terminal_ui  # noqa: E402
from status.server.bus_store import BusStore  # noqa: E402

ISOLATED = {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "0", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}


def after(argv, name):
    assert argv.count(name) == 1, (name, argv)
    return argv[argv.index(name) + 1]


def transcript(session):
    path = teamlib.Path(os.environ["TEAM_CLAUDE_HOME"]) / "projects" / "p" / (session + ".jsonl")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"type":"user"}\n', encoding="utf-8")


def launched(root, monkeypatch, **payload):
    """The command line that `exec_claude_tui` becomes, and the environment it leaves to it."""
    found = {}
    monkeypatch.setattr(terminal_ui, "find_claude_cli", lambda env=None: "/bin/claude")
    monkeypatch.chdir(root)
    terminal_ui.exec_claude_tui(dict({"root": str(root), "slot": "reviewer", "session_id": "sess-1", "role": "reviewer", "task": "S1-T3",
                                      "worktree": str(root)}, **payload),
                                exec_fn=lambda program, argv: found.update(argv=argv, env=dict(os.environ)))
    return found["argv"], found["env"]


# --- the terminal ---

@pytest.mark.parametrize("resumed", [False, True])
def test_a_terminal_starts_and_resumes_a_role_with_the_plugin_its_agent_and_the_settings(loaded, monkeypatch, resumed):
    monkeypatch.setenv("CLAUDE_CODE_PLUGIN_DIRS", "/somewhere/else")
    monkeypatch.setenv("EET_PLUGIN", "/somewhere/else")
    if resumed:
        transcript("sess-1")
    argv, env = launched(loaded.root, monkeypatch, prompt="Read brief.md")
    assert after(argv, "--resume" if resumed else "--session-id") == "sess-1"
    assert ("--session-id" in argv) is not resumed
    assert after(argv, "--agent") == "eet:reviewer" and after(argv, "--plugin-dir") == str(ROOT)
    assert json.loads(after(argv, "--settings")) == {"env": ISOLATED}
    assert argv[-1] == "Read brief.md"
    assert "CLAUDE_CODE_PLUGIN_DIRS" not in env and "EET_PLUGIN" not in env


@pytest.mark.parametrize("resumed", [False, True])
def test_a_project_that_holds_the_team_s_files_is_started_as_before(project, monkeypatch, resumed):
    if resumed:
        transcript("sess-1")
    argv, _ = launched(project.root, monkeypatch)
    assert argv == (["/bin/claude", "--resume", "sess-1"] if resumed else
                    ["/bin/claude", "--session-id", "sess-1", "--agent", "reviewer", "-n", "reviewer · S1-T3"])


def test_no_session_loads_its_plugin_from_the_clone_that_moves(loaded, monkeypatch):
    monkeypatch.setenv("TEAM_INSTALLED", str(ROOT))
    with pytest.raises(teamlib.TeamError, match="moves from release to release"):
        team_plugin.folder_for(loaded.root)


# --- team-status resume ---

@pytest.fixture
def running(loaded, monkeypatch):
    """The project on the command line, with a Coordinator and a Developer."""
    BusStore().acquire_cli_host(loaded.root, driver="headless")
    for session, role, task, tree in (("sess-c", "coordinator", "records", loaded.records), ("sess-d", "developer", "S1-T3", loaded.own)):
        fixtures.hold(tree, session, role, task)
        with slots.change(loaded.root) as registry:
            registry["slots"][role]["host"] = "cli"
    loaded.launched = []
    monkeypatch.setattr(terminal_ui, "find_claude_cli", lambda env=None: "/bin/claude")
    monkeypatch.setattr(terminal_ui.exec_claude_tui, "__defaults__", (None, lambda program, argv: loaded.launched.append((os.getcwd(), argv))))
    monkeypatch.chdir(loaded.root)
    return loaded


def test_resume_opens_a_slot_again_in_its_worktree_with_everything_it_began_with(running, capsys):
    transcript("sess-d")
    assert program.main(["resume", "developer", "--project", str(running.root)]) == 0, capsys.readouterr().err
    (where, argv), = running.launched
    assert os.path.realpath(where) == os.path.realpath(running.own)
    assert after(argv, "--resume") == "sess-d" and after(argv, "--agent") == "eet:developer"
    assert after(argv, "--plugin-dir") == str(ROOT) and json.loads(after(argv, "--settings"))["env"] == ISOLATED


def test_resume_opens_nothing_that_nobody_holds_or_that_the_app_has(running, capsys):
    assert program.main(["resume", "reviewer"]) == 2
    assert "nobody holds 'reviewer'" in capsys.readouterr().err
    slots.release(running.root, "developer", "S1-T3", "gone")
    assert program.main(["resume", "developer"]) == 2 and "Held are: coordinator" in capsys.readouterr().err
    with slots.change(running.root) as registry:
        registry["slots"]["coordinator"]["host"] = "desktop"
    assert program.main(["resume", "coordinator"]) == 2 and "open it there" in capsys.readouterr().err
    assert running.launched == []


def test_resume_goes_by_the_release_that_the_project_uses(running, capsys):
    place = installed.project_place(running.root)
    place.mkdir(parents=True)
    (place / "current").symlink_to(installed.version_folder("9.9.9"))
    assert program.main(["resume", "coordinator"]) == 2
    assert "versions/9.9.9/.venv/bin/team-status" in capsys.readouterr().err and running.launched == []


# --- the SDK ---

class Client:
    def __init__(self, options, seen):
        self.options = options
        seen.append(options)

    async def connect(self):
        pass

    disconnect = interrupt = connect

    async def query(self, prompt):
        pass

    async def receive_response(self):
        yield {"type": "result", "is_error": False}


def turns(project, seen, role=None, session=None, count=1):
    """The options that the runtime gives the SDK for turns of one session, each begun anew as after an idle time."""
    runtime = sdk_runtime.SDKRuntime(client_factory=lambda options: Client(options, seen))
    try:
        if session is None:
            session = runtime.start_session("p1", project.root, role, task="S1-T3")["session_id"]
        slot = runtime._get_or_create_slot("p1", project.root, session)

        async def go():
            for _ in range(count):
                ok, why = await runtime._drivers["headless"].start_turn(slot, "go on", "op", agent=role if slot.started_fresh else None)
                assert ok, why
                await runtime._drivers["headless"].close(slot)
        asyncio.run(go())
        return session
    finally:
        runtime.close()


def test_the_sdk_starts_a_role_fresh_once_and_resumes_it_with_its_agent(loaded):
    seen = []
    session = turns(loaded, seen, "developer", count=2)
    turns(loaded, seen, session=session)  # the server was started again meanwhile
    first, second, third = seen
    assert (first["session_id"], first["resume"]) == (session, None)
    for later in (second, third):
        assert (later["session_id"], later["resume"]) == (None, session), "an agent beside it does not make it a new session"
    for options in seen:
        assert options["agent"] == "eet:developer" and options["plugin_dir"] == str(ROOT)
        assert json.loads(options["settings"]) == {"env": ISOLATED}


def test_an_ordinary_session_of_the_same_project_gets_nothing_of_the_team(loaded):
    seen = []
    turns(loaded, seen, session="the-author-s-own")
    assert seen[0]["resume"] == "the-author-s-own"
    assert seen[0]["agent"] is seen[0]["plugin_dir"] is seen[0]["settings"] is None


def test_a_released_session_is_resumed_with_its_guards(loaded):
    """Without them it could do what it likes, with the text of its role still in its context."""
    fixtures.hold(loaded.own, "sess-d", "developer", "S1-T3")
    slots.release(loaded.root, "developer", "S1-T3", "gone")
    seen = []
    turns(loaded, seen, session="sess-d")
    assert seen[0]["plugin_dir"] == str(ROOT)


@pytest.mark.parametrize("released", [False, True])
def test_a_session_that_lost_its_marker_is_resumed_with_its_guards_as_well(loaded, released):
    fixtures.hold(loaded.own, "sess-d", "developer", "S1-T3")
    if released:
        slots.release(loaded.root, "developer", "S1-T3", "gone")
    (teamlib.marker_dir(loaded.root) / "sess-d.json").unlink()
    seen = []
    turns(loaded, seen, session="sess-d")
    assert (seen[0]["plugin_dir"], seen[0]["agent"]) == (str(ROOT), "eet:developer") and json.loads(seen[0]["settings"]) == {"env": ISOLATED}


def test_one_whose_marker_is_damaged_gets_the_plugin_and_the_role_of_its_slot(loaded):
    fixtures.hold(loaded.own, "sess-d", "developer", "S1-T3")
    (teamlib.marker_dir(loaded.root) / "sess-d.json").write_text("{")
    assert team_plugin.options_of_session(loaded.root, "sess-d")["agent"] == "eet:developer"


def test_a_session_whose_role_nobody_knows_is_resumed_without_naming_an_agent(loaded, monkeypatch):
    (teamlib.marker_dir(loaded.root)).mkdir(parents=True, exist_ok=True)
    (teamlib.marker_dir(loaded.root) / "sess-d.json").write_text("{")
    options = team_plugin.options_of_session(loaded.root, "sess-d")
    assert options["agent"] is None and options["plugin_dir"] == str(ROOT)
    monkeypatch.setattr(terminal_ui.native_sessions, "resolve_transcript_path", lambda *_: ROOT / "VERSION")
    argv = terminal_ui.build_claude_tui_argv("claude", loaded.root, "sess-d", None, "x", plugin=options)
    assert "--agent" not in argv and all(isinstance(word, str) for word in argv) and after(argv, "--plugin-dir") == str(ROOT)


def test_the_page_resumes_no_role_with_another_release_than_the_project_uses(loaded, monkeypatch):
    fixtures.hold(loaded.own, "sess-d", "developer", "S1-T3")
    monkeypatch.setattr(installed, "chosen", lambda _: "0.1.0")
    with pytest.raises(teamlib.TeamError, match="uses the release 0.1.0"):
        team_plugin.options_of_session(loaded.root, "sess-d")
    slots.release(loaded.root, "developer", "S1-T3", "gone")
    assert team_plugin.options_of_session(loaded.root, "sess-d")["plugin_dir"] == str(ROOT), "a released one reads on"
    assert team_plugin.options_of_session(loaded.root, "the-author-s-own") == {}


@pytest.mark.parametrize("text", ["go on", "/team-worker-parallel 4"])
@pytest.mark.parametrize("connected", [False, True])
def test_whoever_writes_to_a_role_is_told_at_once_that_the_release_is_another(loaded, monkeypatch, text, connected):
    fixtures.hold(loaded.own, "sess-d", "developer", "S1-T3")
    seen = []
    runtime = sdk_runtime.SDKRuntime(client_factory=lambda options: Client(options, seen))
    try:
        if connected:
            runtime._get_or_create_slot("p1", loaded.root, "sess-d").active_client = Client({}, seen)
        monkeypatch.setattr(installed, "chosen", lambda _: "0.1.0")
        with pytest.raises(teamlib.TeamError, match="uses the release 0.1.0"):
            runtime.send_message("p1", loaded.root, "sess-d", text, "op-1")
        slot = runtime._find_slot_by_project("p1", "sess-d")
        assert not slot or not slot.running and not slot.queue and not slot.live_events, "nothing was begun"
        assert teamlib.worker_limit(loaded.root)[1] is None, "nor carried out"
    finally:
        runtime.close()


def test_a_turn_from_the_bus_goes_into_no_pane_of_another_release(loaded, monkeypatch):
    fixtures.hold(loaded.own, "sess-d", "developer", "S1-T3")
    monkeypatch.setattr(installed, "chosen", lambda _: "0.1.0")
    runtime, came = sdk_runtime.SDKRuntime(client_factory=lambda options: Client(options, [])), []

    async def typed(*_, **__):
        raise AssertionError("it was typed into the pane")
    try:
        monkeypatch.setattr(runtime._drivers["tui"], "start_turn", typed)
        slot = runtime._get_or_create_slot("p1", loaded.root, "sess-d")
        asyncio.run(runtime._run_turn(slot, "go on", "op-1", on_done=lambda ok, why: came.append((ok, why)), driver_name="tui"))
    finally:
        runtime.close()
    assert came[0][0] is False and "uses the release 0.1.0" in came[0][1]


def test_the_sdk_leaves_a_project_with_the_team_s_files_as_it_is(project):
    project.add_task("S1-T3")
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    seen = []
    turns(project, seen, "developer", count=2)
    assert [options["agent"] for options in seen] == ["developer", None]
    assert [bool(options["resume"]) for options in seen] == [False, True] and not any(options["plugin_dir"] for options in seen)


def test_what_the_sdk_is_given_names_the_plugin_the_agent_and_the_settings(monkeypatch, tmp_path):
    monkeypatch.delenv("TEAM_FORBID_LIVE_CLAUDE")
    monkeypatch.setenv("CLAUDE_CODE_PLUGIN_DIRS", "/somewhere")
    monkeypatch.setattr(sdk_runtime, "_find_claude_cli", lambda: "/bin/echo")
    given = []
    monkeypatch.setattr(sdk_runtime.claude_agent_sdk, "ClaudeSDKClient", lambda options: given.append(options))
    sdk_runtime._default_client_factory({"cwd": str(tmp_path), "resume": "s", "agent": "eet:developer", "plugin_dir": "/v", "settings": "{}"})
    sdk_runtime._default_client_factory({"cwd": str(tmp_path), "resume": "s"})
    team, ordinary = given
    assert team.plugins == [{"type": "local", "path": "/v"}] and team.settings == "{}"
    assert team.extra_args == {"agent": "eet:developer"} and team.resume == "s" and team.session_id is None
    assert ordinary.plugins == [] and ordinary.settings is None and ordinary.extra_args == {}
    assert "CLAUDE_CODE_PLUGIN_DIRS" not in os.environ, "the SDK hands the whole environment on"


# --- the server ---

def test_the_server_is_started_without_what_loads_a_plugin(monkeypatch, tmp_path):
    seen = {}

    class Started:
        pid = 1

        def __init__(self, command, env=None, **fields):
            seen.update(env)

        def poll(self):
            return None
    answers = iter([None, True])
    monkeypatch.setattr(background, "answers", lambda port: next(answers, True))
    monkeypatch.setattr(background.subprocess, "Popen", Started)
    monkeypatch.setenv("CLAUDE_CODE_PLUGIN_DIRS", "/somewhere")
    monkeypatch.setenv("EET_PLUGIN", "/somewhere")
    background.start(1, "local")
    assert "CLAUDE_CODE_PLUGIN_DIRS" not in seen and "EET_PLUGIN" not in seen and seen["PATH"]


def test_every_command_of_the_program_drops_what_loads_a_plugin(monkeypatch, capsys):
    monkeypatch.setenv("CLAUDE_CODE_PLUGIN_DIRS", "/somewhere")
    program.main(["list"])
    assert "CLAUDE_CODE_PLUGIN_DIRS" not in os.environ


# --- the host is the author's ---

@pytest.mark.parametrize("command", [
    "team-status cli-stop .", "team-status cli-start . --switch-host", "/x/.venv/bin/team-status cli-stop /a", "uv run team-status cli-stop .",
    "python3 -m status.server cli-stop .", "python -m status.server cli-start . --headless", "timeout 9 team-status resume coordinator",
    "cd /tmp && team-status cli-stop /a", "bash -c 'team-status cli-stop /a'", "python3 status/server/__main__.py cli-stop .",
    "python3 %s/tools/deploy.py switch --project . --to v1.0.0" % ROOT, "python3 %s/tools/installed.py prune 1.0.0" % ROOT])
@pytest.mark.parametrize("role", ["coordinator", "developer"])
def test_no_agent_starts_or_stops_the_host_or_changes_the_release(loaded, command, role):
    tree, task = (loaded.records, "records") if role == "coordinator" else (loaded.own, "S1-T3")
    fixtures.hold(tree, "session-1", role, task)
    assert "is the author's to run" in loaded.call("Bash", cwd=tree, command=command)


def test_the_same_holds_where_the_project_holds_the_team_s_files(project):
    done = project.hook("command_guard.py", {"tool_name": "Bash", "tool_input": {"command": "python3 -m status.server cli-stop ."}})
    assert done.returncode == 2 and "is the author's to run" in done.stderr


@pytest.mark.parametrize("command", ["git log -- status/server", "grep -rn cli-stop docs", "python3 tools/deploy.py switch", "echo 'deploy.py switch'"])
def test_a_script_of_the_project_and_a_word_in_a_text_are_no_such_call(loaded, command):
    fixtures.hold(loaded.own, "session-1", "developer", "S1-T3")
    assert loaded.call("Bash", cwd=loaded.own, command=command) == ""


def test_the_verifier_starts_nothing_in_the_test_suite():
    done = subprocess.run([sys.executable, "scripts/verify_plugin_cli.py"], cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 2 and "TEAM_FORBID_LIVE_CLAUDE=1" in done.stderr
