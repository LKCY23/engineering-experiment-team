#!/usr/bin/env python3
"""The team's plugin in the real `claude`, on the command line and through the SDK, with a stand-in for the model.

    uv run --offline python scripts/verify_plugin_cli.py [--plugin <folder of an installed release>] [--bridged] [--keep]

Nothing of this computer's own is used or changed: the home folder, Claude Code's configuration, the team's installation, the
status server's folder and the project lie in a temporary folder, and the only address that is called is a server on this
computer that answers in the model's place. That one does what a prompt says: `RUN: <command>` is a call of the shell, and
`WORKER: <json>` starts a worker. What Claude Code, the plugin's hooks and `eet` make of it is real, and costs nothing.

With `--bridged` the project held the team's files before, and `deploy.py bridge` took them out (docs/plugin.md, Section 7).

It starts Claude Code, so the test suite never runs it (docs/plugin.md, Section 4).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIRECTIVE = re.compile(r"\b(RUN|WORKER): (.+)$", re.M)  # the bus writes its sender in front


def blocks_of(message):
    content = message.get("content")
    return [{"type": "text", "text": content}] if isinstance(content, str) else [block for block in content or [] if isinstance(block, dict)]


def reply_to(body):
    """What the stand-in answers: the call that the newest prompt asks for, once; then what came of it."""
    last = []
    for message in reversed(body.get("messages") or []):  # Claude Code may add messages of its own behind the prompt
        if message.get("role") == "assistant":
            break
        last = blocks_of(message) + last
    if not body.get("tools"):
        return {"type": "text", "text": "TITLE"}
    results = [block for block in last if block.get("type") == "tool_result"]
    if results:
        said = results[-1].get("content")
        said = said if isinstance(said, str) else "\n".join(block.get("text", "") for block in said or [])
        return {"type": "text", "text": "%s %s" % ("REFUSED" if results[-1].get("is_error") else "CAME", said[-3000:])}
    found = DIRECTIVE.findall("\n".join(block.get("text", "") for block in last if block.get("type") == "text"))
    if not found:
        return {"type": "text", "text": "NOTHING TO DO"}
    kind, what = found[-1]
    call = ("Bash", {"command": what, "description": "asked for"}) if kind == "RUN" else ("Agent", json.loads(what))
    return {"type": "tool_use", "id": "toolu_" + uuid.uuid4().hex[:20], "name": call[0], "input": call[1]}


class StandIn(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def answer(self, kind, payload):
        self.send_response(200)
        for name, value in (("Content-Type", kind), ("Content-Length", str(len(payload))), ("Connection", "close")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):  # noqa: N802
        self.answer("application/json", b"{}")

    do_HEAD = do_GET

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if "count_tokens" in self.path:
            return self.answer("application/json", b'{"input_tokens": 10}')
        block, model = reply_to(body), body.get("model") or "claude-sonnet-5-6"
        reason, usage = ("tool_use" if block["type"] == "tool_use" else "end_turn"), {"input_tokens": 10, "output_tokens": 5}
        whole = {"id": "msg_" + uuid.uuid4().hex[:12], "type": "message", "role": "assistant", "model": model}
        if not body.get("stream"):
            return self.answer("application/json", json.dumps(dict(whole, content=[block], stop_reason=reason, usage=usage)).encode())
        empty = dict(block, input={}) if block["type"] == "tool_use" else {"type": "text", "text": ""}
        delta = {"type": "input_json_delta", "partial_json": json.dumps(block["input"])} if block["type"] == "tool_use" else \
            {"type": "text_delta", "text": block["text"]}
        events = [("message_start", {"message": dict(whole, content=[], stop_reason=None, usage=usage)}),
                  ("content_block_start", {"index": 0, "content_block": empty}), ("content_block_delta", {"index": 0, "delta": delta}),
                  ("content_block_stop", {"index": 0}),
                  ("message_delta", {"delta": {"stop_reason": reason, "stop_sequence": None}, "usage": {"output_tokens": 5}}), ("message_stop", {})]
        self.answer("text/event-stream", "".join("event: %s\ndata: %s\n\n" % (name, json.dumps(dict(data, type=name))) for name, data in events).encode())


class Trial:
    def __init__(self, base, plugin, claude, url, bridged=False):
        self.base, self.plugin, self.claude = Path(base), Path(plugin), claude
        sys.path[:0] = [str(self.plugin), str(self.plugin / "tools"), str(ROOT / "tests"), str(ROOT / "tests" / "plugin")]
        from _plugin import Loaded
        # The author's own settings turn agent teams on, as they may: a session of the team has them off all the same.
        config = self.base / "home" / ".claude"
        config.mkdir(parents=True)
        (config / "settings.json").write_text(json.dumps({
            "env": {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"}, "permissions": {"allow": ["Bash", "Agent", "Read", "Edit", "Write"]}}), encoding="utf-8")
        for name in [name for name in os.environ if name.startswith(("CLAUDE", "ANTHROPIC", "TEAM_", "EET_"))]:
            del os.environ[name]
        os.environ.update(HOME=str(self.base / "home"), CLAUDE_CONFIG_DIR=str(config), TEAM_CLAUDE_HOME=str(config), TEAM_INSTALLED=str(self.base / "installed"),
                          TEAM_STATUS_HOME=str(self.base / "status"), TEAM_SKIP_VENV_SYNC="1", TEAM_BUS_NO_AUTOSTART="1",
                          TEAM_DESKTOP_SESSIONS_DIR=str(self.base / "desktop"), ANTHROPIC_BASE_URL=url, ANTHROPIC_API_KEY="sk-ant-a-stand-in",
                          DISABLE_TELEMETRY="1", DISABLE_AUTOUPDATER="1", CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", GIT_CONFIG_GLOBAL="/dev/null")
        os.environ["PATH"] = os.path.dirname(claude) + os.pathsep + os.environ["PATH"]
        self.project = over_the_bridge(self.base) if bridged else Loaded(self.base)
        self.project.add_task("S1-T1")
        self.project.commit("board")
        self.project.git("push", "-q", "origin", "main")
        self.root = self.project.root

    def ordinary(self, prompt, *options, cwd=None, env=None):
        """`claude -p` as the author runs it: (session id, what the stand-in said last)."""
        done = subprocess.run([self.claude, "-p", *options, "--output-format", "json", prompt], cwd=str(cwd or self.root), capture_output=True,
                              text=True, timeout=120, env=dict(os.environ, **(env or {})))
        try:
            data = json.loads(done.stdout)
        except ValueError:
            raise AssertionError("claude said no JSON (%d): %s %s" % (done.returncode, done.stdout[-800:], done.stderr[-800:]))
        return data["session_id"], data["result"]


def over_the_bridge(base):
    """A project that held the team's files, hooks and settings, after the bridge."""
    import deploy
    import teamlib
    from _plugin import Loaded
    from fixtures import Project

    class Held(Loaded):
        copy_deployed_files = Project.copy_deployed_files
    project = Held(base)
    assert teamlib.tracked_installation(project.root) == project.root
    folder = deploy.Project(project.root)
    deploy.carry_out(folder, deploy.plan_bridge(folder, deploy.OwnFiles(), {"tag": "v" + teamlib.loaded_version(), "commit": "0" * 40}))
    assert teamlib.bridged(project.root) and (project.root / ".claude/team/check.py").is_file() and not (project.root / ".claude/hooks").exists()
    project.commit("over the bridge")
    return project


def expect(said, *words, refused=False):
    assert said.startswith("REFUSED" if refused else "CAME"), said
    for word in words:
        assert word in said, "%r is not in: %s" % (word, said)


def events_of(trial, session):
    import teamlib
    path = teamlib.common_dir(trial.root) / teamlib.STATUS_FOLDER / "events.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    return [event for event in map(json.loads, lines) if event.get("session") == session]


def plain_sessions(trial):
    import teamlib
    session, said = trial.ordinary("RUN: command -v eet || echo no eet here; printenv CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS")
    expect(said, "no eet here\n1")
    assert teamlib.marker_state(trial.root, session)[0] == "missing" and events_of(trial, session) == []
    print("  a session without the plugin has nothing of the team OK")


def with_the_plugin_and_no_role(trial):
    """A wrong choice at the start: the session is the author's own all the same."""
    import teamlib
    with_it = ("--plugin-dir", str(trial.plugin))
    session, said = trial.ordinary("RUN: command -v eet; git commit -q --allow-empty -m mine; git push -q origin HEAD:main; git status -sb", *with_it)
    expect(said, "bin/eet", "main...origin/main")
    assert teamlib.marker_state(trial.root, session)[0] == "missing" and events_of(trial, session) == []
    trial.ordinary("/team-mode", *with_it)
    typed = teamlib.common_dir(trial.root) / teamlib.AUTHOR_FOLDER / "commands.jsonl"
    assert "/eet:team-mode" in typed.read_text(encoding="utf-8") or "/team-mode" in typed.read_text(encoding="utf-8")
    print("  a session with the plugin and no role is held by nothing, and carries out the author's command OK")


def on_the_command_line(trial):
    """The very command lines that the terminal's panes get, with `-p` so that they end."""
    import slots
    import teamlib
    from status.server import team_plugin, terminal_ui
    session, tree = str(uuid.uuid4()), trial.project.worktree("wt-dev", "s1/t1-work")

    def turn(prompt, cwd=tree):
        argv = terminal_ui.build_claude_tui_argv(trial.claude, trial.root, session, "developer", "developer · S1-T1", prompt=prompt,
                                                 plugin=team_plugin.options_for(trial.root, "developer"))
        done = subprocess.run(argv[:1] + ["-p", "--output-format", "json"] + argv[1:], cwd=str(cwd), capture_output=True, text=True, timeout=120)
        data = json.loads(done.stdout)
        assert data["session_id"] == session, "the session kept its id"
        return argv, data["result"]
    argv, said = turn("RUN: eet role set developer S1-T1")
    assert "--session-id" in argv, argv
    expect(said, "Role set: developer · task S1-T1")
    assert teamlib.read_marker(trial.root, session)["team"] == teamlib.loaded_version()
    argv, said = turn("RUN: git push --force origin s1/t1-work")
    assert "--resume" in argv and "--agent" in argv, argv
    expect(said, "nothing is force-pushed", refused=True)
    print("  start and resume keep the id, the role and the hooks OK")
    expect(turn("RUN: printenv CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS; printenv CLAUDE_CODE_DISABLE_AUTO_MEMORY; printenv CLAUDE_CODE_PLUGIN_DIRS || echo none")[1],
           "0\n1\nnone")
    print("  agent teams and auto memory are off, over the author's own settings OK")
    for command in ("team-status cli-stop .", "python3 -m status.server cli-stop ."):
        expect(turn("RUN: " + command)[1], "is the author's to run", refused=True)
    print("  an agent stops no host OK")
    worker = {"subagent_type": "eet:reviewer", "description": "x", "prompt": "RUN: ls"}
    expect(turn("WORKER: " + json.dumps(worker))[1], "a worker of the kind `reviewer`", refused=True)
    trial.project.write("team/tasks/S1-T1/brief.md", trial.project.brief("S1-T1").replace("inputs: []", "inputs: []\nworkers: 1"), tree)
    trial.project.commit("S1-T1: brief", tree)
    worker = {"subagent_type": "eet:developer", "description": "a piece", "isolation": "worktree", "prompt": "RUN: command -v eet; git push origin HEAD:x"}
    turn("WORKER: " + json.dumps(worker))
    end = time.monotonic() + 30
    while time.monotonic() < end and not any(record.get("ended") for record in teamlib.workers_of(tree)):
        time.sleep(0.5)
    record, = teamlib.workers_of(tree)
    assert record["worktree"] and record["branch"] == "s1/t1-work-w1", record
    report = teamlib.worker_report(trial.root, record["agent"])
    said = report.read_text(encoding="utf-8") if report.is_file() else ""
    assert "pushes nothing" in said, (record, said)
    print("  a worker in a worktree of its own is guarded OK")
    slots.release(trial.root, "developer", "S1-T1", "the trial goes on")
    expect(turn("RUN: git push origin s1/t1-work")[1], "was released as the developer on S1-T1", refused=True)
    print("  a released session that is resumed changes nothing OK")
    # What the role text is for: without the plugin nothing of the team is there to hold the session.
    _, said = trial.ordinary("RUN: command -v eet || echo no eet here", "--resume", session, cwd=tree)
    expect(said, "no eet here")
    print("  resumed without the plugin it finds no `eet` OK")


def in_one_session(trial, *prompts, cwd, options):
    """Several prompts to one session of `claude -p`, one after another, so that the shell's folder stays where a `cd` took it."""
    process = subprocess.Popen([trial.claude, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", *options],
                               cwd=str(cwd), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    late = threading.Timer(100, process.kill)
    late.start()
    said = []
    try:
        for prompt in prompts:
            process.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": prompt}}) + "\n")
            process.stdin.flush()
            said.append(next((data["result"] for data in map(json.loads, process.stdout) if data.get("type") == "result"), "it ended without an answer"))
        process.stdin.close()
        process.wait(30)
    finally:
        late.cancel()
        process.kill()
    return said


def whose_call_it_is(trial):
    """A session that was started as a role and has not set it, and one that left its project with a `cd`."""
    import slots
    tree, outside = trial.project.worktree("wt-start", "s1/t1-start"), trial.base / "outside"
    outside.mkdir()
    options = ("--plugin-dir", str(trial.plugin), "--agent", "eet:developer", "--add-dir", str(outside))
    session = str(uuid.uuid4())
    push = "RUN: git -C %s push --force origin HEAD:s1/t1-start" % tree
    early, reads, chained, role = in_one_session(trial, push, "RUN: git log -1 --format=format:read", "RUN: eet role set developer S1-T1 && git push --force origin HEAD:x",
                                                 "RUN: eet role set developer S1-T1", cwd=tree, options=(*options, "--session-id", session))
    expect(early, "was started as the developer and holds no role yet", refused=True)
    expect(reads, "read")
    expect(chained, "by a call of its own", refused=True)
    expect(role, "Role set: developer")
    print("  a session started with `--agent eet:developer` reads, sets its role alone, and does nothing before OK")
    inside, away, there, forged = in_one_session(
        trial, push, "RUN: cd %s" % outside, "RUN: pwd; git -C %s push --force origin HEAD:s1/t1-start" % tree,
        "RUN: echo {} | python3 %s/hooks/author_command.py" % trial.plugin, cwd=tree, options=(*options, "--resume", session))
    expect(inside, "nothing is force-pushed", refused=True)
    expect(away)
    expect(there, "nothing is force-pushed", refused=True)
    expect(forged, "is a hook of the team", refused=True)
    assert not trial.project.git("ls-remote", "origin", "s1/t1-start", "x"), "nothing reached the remote"
    here, = in_one_session(trial, "RUN: pwd", cwd=outside, options=("--plugin-dir", str(trial.plugin)))
    expect(here, str(outside))
    print("  a role keeps its rules after a `cd` to a folder outside the project OK")
    slots.release(trial.root, "developer", "S1-T1", "the trial goes on")


def through_the_server(trial):
    from status.server import background, web
    from status.server.broker import ApprovalBroker
    from status.server.sdk_runtime import SDKRuntime
    import teamlib
    page = trial.base / "page"
    page.mkdir()
    (page / "index.html").write_text("<!doctype html>\n", encoding="utf-8")
    web.Projects().add(trial.root)
    broker = ApprovalBroker()
    runtime = SDKRuntime(broker=broker)
    server = web.serve(port=0, token="a-token", ask_github=False, page=page, reach="local", broker=broker, runtime=runtime)
    port = server.server_address[1]
    web.bridge_secret()
    (trial.base / "status" / "server.json").write_text(json.dumps({"pid": os.getpid(), "port": port, "reach": "local", "version": background.version()}))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def text_after(session, since, words):
        end = time.monotonic() + 90
        while time.monotonic() < end:
            slot = runtime._find_slot_by_project("p1", session)
            events = [event for event in (slot.live_events if slot else []) if event["seq"] > since]
            said = "".join(event.get("text", "") for event in events if event["type"] == "text_delta")
            if any(event["type"] == "turn_done" for event in events):
                assert words in said, (words, events)
                return max(event["seq"] for event in events)
            time.sleep(0.2)
        raise AssertionError("no turn ended in %s" % session)
    try:
        started = runtime.start_cli_host("p1", trial.root, port=port, driver="headless", prompt="RUN: eet role set coordinator records")
        coordinator = started["coordinator"]["session_id"]
        at = text_after(coordinator, 0, "Role set: coordinator")
        assert teamlib.read_marker(trial.root, coordinator)["seen"], "the plugin's own hook saw the session start"
        print("  the server starts the Coordinator with the plugin OK (%s)" % coordinator)

        def coordinator_runs(command, words):
            slot = runtime._find_slot_by_project("p1", coordinator)
            runtime.interrupt("p1", coordinator)  # its process ends: the next turn resumes the session
            time.sleep(1)
            since = slot.seq
            runtime.send_message("p1", trial.root, coordinator, "RUN: " + command)
            return text_after(coordinator, since, words)
        coordinator_runs("eet bus rotate --slot coordinator --reason compaction", "cannot be rotated")
        coordinator_runs("eet bus spawn --role reviewer --task S1-T1 --prompt 'RUN: eet bus status'", "Spawned slot reviewer")
        reviewer = next(slot for slot in runtime.bus.status_snapshot(trial.root)["slots"] if slot["slot"] == "reviewer")
        text_after(reviewer["session_id"], 0, "Host mode: cli")
        assert at and {event.get("source") for event in events_of(trial, coordinator) if event["event"] == "SessionStart"} >= {"resume"}
        print("  the SDK resumes it with its hooks, and it starts a Reviewer through `eet bus` OK")
        runtime.send_message("p1", trial.root, trial.plain, "RUN: command -v eet || echo no eet here")
        text_after(trial.plain, 0, "no eet here")
        print("  the page writes to an ordinary session without the plugin OK")
        runtime.stop_cli_host("p1", trial.root)
    finally:
        broker.close()
        runtime.close()
        server.shutdown()
        server.server_close()


def main(argv=None):
    parse = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parse.add_argument("--plugin", default=str(ROOT), help="the folder of the plugin; this repository otherwise")
    parse.add_argument("--bridged", action="store_true", help="in a project that held the team's files before")
    parse.add_argument("--keep", action="store_true", help="leave the temporary folder")
    args = parse.parse_args(argv)
    if os.environ.get("TEAM_FORBID_LIVE_CLAUDE") == "1":
        sys.stderr.write("Refused: TEAM_FORBID_LIVE_CLAUDE=1 is set.\n")
        return 2
    claude = shutil.which("claude")
    if not claude:
        sys.stderr.write("Refused: `claude` is not on the PATH.\n")
        return 2
    stand_in = ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
    stand_in.daemon_threads = True
    threading.Thread(target=stand_in.serve_forever, daemon=True).start()
    base = Path(tempfile.mkdtemp(prefix="eet-plugin-")).resolve()
    try:
        trial = Trial(base, Path(args.plugin).resolve(), claude, "http://127.0.0.1:%d" % stand_in.server_address[1], args.bridged)
        import teamlib
        (teamlib.common_dir(trial.root) / teamlib.STATUS_FOLDER).mkdir()
        print("[plugin] %s, %s, plugin %s" % (subprocess.run([claude, "--version"], capture_output=True, text=True).stdout.strip(), base, args.plugin))
        plain_sessions(trial)
        with_the_plugin_and_no_role(trial)
        trial.plain, _ = trial.ordinary("RUN: echo mine")
        whose_call_it_is(trial)
        on_the_command_line(trial)
        through_the_server(trial)
        print("[plugin] PASS")
        return 0
    finally:
        stand_in.shutdown()
        if args.keep:
            print("left in %s" % base)
        else:
            shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
