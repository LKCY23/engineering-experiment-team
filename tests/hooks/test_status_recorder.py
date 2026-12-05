"""The status recorder: a hook that writes down what a session does, for the status tool (docs/status.md)."""
import json
import subprocess
import sys

import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402


def status_folder(project, on=True):
    folder = teamlib.common_dir(project.root) / "team-status"
    if on:
        folder.mkdir(exist_ok=True)
    return folder


def record(project, event, cwd=None, **fields):
    done = project.hook("status_recorder.py", dict({"hook_event_name": event}, **fields), cwd=cwd)
    assert done.returncode == 0 and done.stdout == "" and done.stderr == "", (done.stdout, done.stderr)


def events(project):
    path = status_folder(project) / "events.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def test_nothing_is_written_until_the_tool_is_turned_on_for_the_project(project):
    folder = status_folder(project, on=False)
    record(project, "UserPromptSubmit", prompt="a secret plan")
    assert not folder.exists()
    folder.mkdir()
    record(project, "UserPromptSubmit", prompt="a secret plan")
    assert [line["event"] for line in events(project)] == ["UserPromptSubmit"]


def test_a_line_holds_the_time_the_event_the_session_and_little_else(project):
    status_folder(project)
    record(project, "SessionStart", source="startup")
    record(project, "UserPromptSubmit", prompt="the author's words", session_title="Developer · S1-T3")
    record(project, "PermissionRequest", tool_name="Bash", tool_input={"command": "rm -rf build"})
    record(project, "Notification", notification_type="permission_prompt", message="Claude needs your permission to use Bash")
    record(project, "SessionEnd", reason="other")
    first, prompt, request, notice, end = events(project)
    assert first["session"] == "session-1" and first["source"] == "startup" and isinstance(first["at"], float)
    assert prompt["session_title"] == "Developer · S1-T3"
    assert "prompt" not in prompt and "the author's words" not in json.dumps(prompt), "no text of a prompt is kept"
    assert request["tool_name"] == "Bash" and "tool_input" not in request, "nor what a tool was asked to do"
    assert notice["notification_type"] == "permission_prompt" and notice["message"].startswith("Claude needs")
    assert end["reason"] == "other"


def test_the_end_of_a_turn_keeps_the_whole_last_message_and_only_the_newest(project):
    folder = status_folder(project)
    said = "The loader passes its tests.\n\nI have stopped here, and I need your permission to go on."
    record(project, "Stop", last_assistant_message=said, background_tasks=[{"id": "a1"}])
    line, = events(project)
    assert line["text"] == "The loader passes its tests." and line["background"] == 1
    assert (folder / "last" / "session-1.txt").read_text(encoding="utf-8") == said
    record(project, "Stop", last_assistant_message="Done.")
    assert (folder / "last" / "session-1.txt").read_text(encoding="utf-8") == "Done."
    assert sorted(path.name for path in (folder / "last").iterdir()) == ["session-1.txt"]


def test_a_very_long_message_is_cut_and_a_line_stays_short(project):
    folder = status_folder(project)
    record(project, "Stop", last_assistant_message="长" * 60000)
    assert len((folder / "last" / "session-1.txt").read_bytes()) <= 64 * 1024
    record(project, "Notification", notification_type="idle_prompt", message="m" * 9000)
    for raw in (folder / "events.jsonl").read_bytes().splitlines():
        assert len(raw) < 3600, "one append that the system writes in one piece"


def test_a_worker_s_events_name_the_worker(project):
    status_folder(project)
    record(project, "SubagentStart", agent_id="a1", agent_type="developer")
    record(project, "SubagentStop", agent_id="a1", agent_type="developer", last_assistant_message="its report")
    start, stop = events(project)
    assert (start["agent"], start["agent_type"], stop["agent"]) == ("a1", "developer", "a1")
    assert "text" not in stop, "a worker's report is kept by the worker-life hook, not here"


def test_sessions_of_every_worktree_write_into_one_file(project):
    status_folder(project)
    tree = project.worktree("wt-other", "s1/t9-other")
    record(project, "UserPromptSubmit")
    record(project, "UserPromptSubmit", cwd=tree, session_id="session-2")
    assert [line["session"] for line in events(project)] == ["session-1", "session-2"]
    assert not (tree / ".git" / "team-status").exists()


def test_an_event_it_does_not_know_and_a_folder_outside_a_project_write_nothing(project, tmp_path):
    status_folder(project)
    record(project, "PreToolUse", tool_name="Bash")
    assert events(project) == []
    outside = tmp_path / "outside"
    outside.mkdir()
    record(project, "Stop", cwd=outside, last_assistant_message="x")
    assert events(project) == []


def test_it_never_fails_whatever_it_is_given(project):
    status_folder(project)
    assert project.hook("status_recorder.py", {}, cwd=project.root).returncode == 0
    script = spec.ROOT / "hooks" / "status_recorder.py"
    for text in ("this is not JSON", "[1, 2]", ""):
        done = subprocess.run([sys.executable, str(script)], input=text, cwd=project.root, capture_output=True, text=True)
        assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


def test_session_start_records_transcript_path_index(project, tmp_path):
    folder = status_folder(project)
    transcript = tmp_path / "sess-42.jsonl"
    record(project, "SessionStart", session_id="sess-42", source="startup", transcript_path=str(transcript))
    meta_path = folder / "sessions" / "sess-42.json"
    assert meta_path.is_file()
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["session_id"] == "sess-42" and meta["transcript_path"] == str(transcript)
    record(project, "SessionStart", session_id="sess-no-path", source="startup")
    assert not (folder / "sessions" / "sess-no-path.json").exists()
