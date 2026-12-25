"""What the author types, and the two modes (docs/commands-and-modes.md)."""
import json
import os
import re
import shlex
import sys
import time

import pytest

import fixtures
import spec
from github import GREEN, FakeGitHub, rules_on

sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402
import teamlib  # noqa: E402

LIST = "| L-1 | 1 Dec | A new package, PR 14 changes data/ | S2-T3 | /team-approve PR 14 |\n" \
       "| L-2 | 1 Dec | The delegation G-1 | nothing | /team-approve G-1 |\n"
ENTRY = "\n## G-1 · Repeating a failed run\nKind of decision: repeating a run\nBounds: the same code\nStatus: proposed\n"


def typed(project, name, words="", session="session-A", event="UserPromptExpansion", **fields):
    payload = {"hook_event_name": event, "expansion_type": "slash_command", "command_name": name, "command_args": words,
               "command_source": "projectSettings", "session_id": session, "permission_mode": "auto"}
    payload.update(fields)
    return project.hook("author_command.py", payload)


def said(done):
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]


def bash(project, command, session):
    return project.hook("command_guard.py", {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": session})


def run_role(project, command, session):
    """Simulate a Bash call to role.py that passes both the command guard and Claude Code's host permission check."""
    done = bash(project, command, session)
    if done.returncode == 0:
        parts = shlex.split(command)
        done = project.tool("role.py", *parts[2:])
    return done


def refused(done, *words):
    assert done.returncode == 2, "allowed, but must be refused: " + done.stdout
    for word in words:
        assert word in done.stderr, done.stderr
    return True


def role(project, name, task="S1-T3", session=None):
    fixtures.hold(project.root, session or "session-" + name, name, task)
    return session or "session-" + name


@pytest.fixture
def team(project):
    """A project whose board lists two things for the author and whose delegations file proposes one."""
    project.write("team/board.md", project.read("team/board.md") + LIST)
    project.write("team/delegations.md", project.read("team/delegations.md") + ENTRY)
    project.commit("the author's list")
    project.git("push", "-q", "origin", "HEAD:main")
    project.git("fetch", "-q", "origin")
    project.bin.mkdir(exist_ok=True)
    awake = project.bin / "caffeinate"
    awake.write_text("#!/bin/sh\nprintf '%%s\\n' \"$*\" >> '%s/awake'\n" % project.base)
    awake.chmod(0o755)
    role(project, "coordinator", "records")
    role(project, "reviewer")
    role(project, "developer")
    return project


def pull_request(project, files, checks="SUCCESS", state="OPEN", draft=False, branch="feature", title="A package", number=14):
    """A pull request that belongs to no task, open on GitHub with these files; returns its commit."""
    hub = project.hub = FakeGitHub(project) if not hasattr(project, "hub") else project.hub
    project.git("fetch", "-q", "origin")
    tree = project.base / ("proposal-%d" % len(list(project.base.glob("proposal-*"))))
    project.git("worktree", "add", "-q", "--detach", tree, "origin/main")
    for name in files:
        project.write(name, project.read(name, tree) + "\n" if (tree / name).is_file() else "new\n", tree)
    project.commit(title, tree)
    project.git("push", "-q", "-f", "origin", "HEAD:refs/heads/" + branch, cwd=tree)
    head = hub.open(number, branch, title, checks=[dict(check, conclusion=checks) for check in GREEN] if checks else [], draft=draft)
    if state != "OPEN":
        project.git("push", "-q", "origin", "HEAD:refs/pull/%d/head" % number, cwd=tree)
        hub.set(number, state=state)
    return head


def merges(project):
    return project.hub.merges() if hasattr(project, "hub") else []


# --- the hook: only what a person typed ---

def test_the_hook_acts_on_a_typed_command_of_the_team_and_on_nothing_else(team):
    assert typed(team, "team-mode", "autopilot", event="UserPromptSubmit").stdout == ""
    assert typed(team, "another-command", "autopilot").stdout == ""
    assert typed(team, "team-mode", "autopilot", expansion_type="mcp_prompt").stdout == ""
    assert not authorlib.mode(team.root).autopilot
    assert refused(typed(team, "team-mode", "autopilot", agent_id="a1"), "worker")
    assert not authorlib.mode(team.root).autopilot


def test_every_command_is_kept_as_it_was_typed_with_what_came_of_it(team):
    typed(team, "team-mode", "autopilot  8h")
    typed(team, "team-mode", "soon")
    lines = [json.loads(line) for line in (authorlib.folder(team.root) / "commands.jsonl").read_text().splitlines()]
    assert [line["typed"] for line in lines] == ["/team-mode autopilot 8h", "/team-mode soon"]
    assert lines[0]["result"].startswith("The mode: autopilot since") and lines[1]["result"].startswith("refused: ")
    assert all(line["session"] == "session-A" and line["t"] > 0 for line in lines)


def test_outside_a_project_the_hook_does_nothing(team, tmp_path):
    done = team.hook("author_command.py", {"hook_event_name": "UserPromptExpansion", "expansion_type": "slash_command",
                                           "command_name": "team-mode", "command_args": "autopilot"}, cwd=tmp_path)
    assert done.returncode == 0 and done.stdout == ""


# --- /team-mode ---

def test_the_mode_is_manual_where_the_record_is_missing_broken_unknown_or_in_old_words(team):
    assert not authorlib.mode(team.root).autopilot
    place = authorlib.folder(team.root)
    place.mkdir(exist_ok=True)
    for text in ("", "{", "[]", '"autopilot"', '{"mode": "gone"}', '{"mode": "away"}', '{"mode": "here"}'):
        (place / "mode.json").write_text(text)
        assert not authorlib.mode(team.root).autopilot, text


def test_autopilot_and_manual_from_a_session_without_a_role(team):
    text = said(typed(team, "team-mode", "autopilot"))
    assert "The mode: autopilot since" in text and "started by the Coordinator" in text
    assert "go on in this turn" not in text
    assert authorlib.mode(team.root).autopilot
    for _ in range(50):  # the program that keeps the computer awake is started beside the hook
        if (team.base / "awake").exists():
            break
        time.sleep(0.1)
    assert (team.base / "awake").exists()
    text = said(typed(team, "team-mode"))
    assert "The mode: autopilot since" in text and "coordinator (records" in text and "L-1, since 1 Dec: A new package" in text
    text = said(typed(team, "team-mode", "manual"))
    assert "The mode is manual again" in text and "Merged: nothing" in text and "L-1" in text
    assert not authorlib.mode(team.root).autopilot


def test_in_the_coordinators_session_the_turn_goes_on(team):
    text = said(typed(team, "team-mode", "autopilot", session="session-coordinator"))
    assert "go on in this turn with `reference/autopilot.md`" in text
    text = said(typed(team, "team-mode", "manual", session="session-coordinator"))
    assert "stop the hourly check" in text


def test_a_session_that_asks_for_permissions_is_named(team):
    assert "permission mode \"default\"" in said(typed(team, "team-mode", "autopilot", permission_mode="default"))
    assert "permission mode" not in said(typed(team, "team-mode", "autopilot", permission_mode="auto"))


@pytest.mark.parametrize("words, part", [("8h", "until"), ("for 2 days", "until"), ("until 08:00", "until"),
                                         ("stage 3", "to the close of stage 3"), ("until stage 3 is done", "stage 3")])
def test_a_plain_end_is_read_by_the_hook_in_every_session(team, words, part):
    assert part in said(typed(team, "team-mode", "autopilot " + words)).split("\n")[1]
    assert not authorlib.mode(team.root).unread


@pytest.mark.parametrize("words", ["until 25:00", "until 2020-01-01 08:00"])
def test_an_end_that_cannot_be_is_refused_and_changes_nothing(team, words):
    assert refused(typed(team, "team-mode", "autopilot " + words), "Nothing was changed")
    assert not authorlib.mode(team.root).autopilot


@pytest.mark.parametrize("words", ["away", "here", "away 8h"])
def test_the_words_of_older_releases_are_refused_and_change_nothing(team, words):
    assert refused(typed(team, "team-mode", words), "`manual`, or `autopilot`", "Nothing was changed")
    assert not authorlib.mode(team.root).autopilot


def test_the_return_to_manual_does_not_wait_for_github_that_cannot_be_reached(team):
    said(typed(team, "team-mode", "autopilot"))
    assert run_role(team, DECIDED % "A4", "session-coordinator").returncode == 0
    team.git("remote", "set-url", "origin", str(team.base / "nowhere.git"))
    text = said(typed(team, "team-mode", "manual"))
    assert "The mode is manual again" in text and "GitHub could not be reached" in text and "- D-325, A4" in text
    assert not authorlib.mode(team.root).autopilot and authorlib.raw_mode(team.root)["last"]["since"] > 0


def test_the_return_to_manual_gives_up_on_a_fetch_that_hangs(team):
    said(typed(team, "team-mode", "autopilot"))
    team.git("config", "protocol.ext.allow", "always")
    team.git("remote", "set-url", "origin", "ext::sleep 40")
    began = time.time()
    text = said(typed(team, "team-mode", "manual"))
    assert time.time() - began < 35 and "GitHub could not be reached" in text
    assert not authorlib.mode(team.root).autopilot


def test_manual_typed_again_shows_the_report_of_the_last_autopilot(team):
    assert "It was manual before as well" in said(typed(team, "team-mode", "manual"))
    earlier(team, 600)
    said(typed(team, "team-mode", "autopilot"))
    assert run_role(team, DECIDED % "A4", "session-coordinator").returncode == 0
    first = said(typed(team, "team-mode", "manual"))
    again = said(typed(team, "team-mode", "manual"))
    assert "The mode is manual again" in first and "The mode is manual, as it was. The last autopilot began on" in again
    assert "- D-325, A4" in first and "- D-325, A4" in again and "Typed in the author's name" not in again
    assert not authorlib.mode(team.root).autopilot


def test_after_its_end_the_mode_is_manual_and_the_return_says_so(team):
    said(typed(team, "team-mode", "autopilot 1h"))
    assert authorlib.mode(team.root).autopilot
    assert not authorlib.mode(team.root, now=time.time() + 3601).autopilot
    data = authorlib.raw_mode(team.root)
    authorlib.set_mode(team.root, dict(data, end=time.time() - 5))
    assert "Its end had come" in said(typed(team, "team-mode", "manual"))


def test_free_words_are_read_by_the_coordinator_and_hold_no_rule_until_then(team):
    assert refused(typed(team, "team-mode", "autopilot tonight, leave the gaps to me"), "need the Coordinator")
    text = said(typed(team, "team-mode", "autopilot tonight, leave the gaps to me", session="session-coordinator"))
    assert "beginning with the author's words" in text
    mode = authorlib.mode(team.root)
    assert mode.autopilot and mode.unread
    assert all(mode.rule(name, teamlib.ProjectMap.load(team.root)) for name in authorlib.RULES)
    reading = "python3 .claude/team/role.py mode-reading --end 23:59 --off A4 --bar S2-T1 --watch 'until something looks odd'"
    assert refused(bash(team, reading, "session-developer"), "the Coordinator's session")
    assert run_role(team, reading, "session-coordinator").returncode == 0
    mode = authorlib.mode(team.root)
    assert not mode.unread and mode.rule("A4", teamlib.ProjectMap.load(team.root)) and not mode.rule("A5", teamlib.ProjectMap.load(team.root))
    assert "watched by the Coordinator alone" in mode.line()
    assert refused(bash(team, reading, "session-coordinator"), "no words of the author to read"), "one reading, and no second"


@pytest.mark.parametrize("arguments", ["", "--end soon", "--off A9", "--bar everything", "--merge env/**", "--stage three"])
def test_a_reading_narrows_the_mode_in_fixed_parts_and_in_no_other_way(team, arguments):
    said(typed(team, "team-mode", "autopilot as long as it takes", session="session-coordinator"))
    assert refused(bash(team, "python3 .claude/team/role.py mode-reading " + arguments, "session-coordinator"))
    assert authorlib.mode(team.root).unread


def test_role_py_prints_the_reading_for_the_author(team):
    assert team.tool("role.py", "mode-reading", "--stage", "3").returncode == 2
    said(typed(team, "team-mode", "autopilot until the baselines are in", session="session-coordinator"))
    assert bash(team, "python3 .claude/team/role.py mode-reading --stage 3", "session-coordinator").returncode == 0
    done = team.tool("role.py", "mode-reading", "--stage", "3")
    assert done.returncode == 0 and "to the close of stage 3" in done.stdout


def test_a_task_behind_the_end_is_not_taken_up(team):
    team.add_task("S1-T5")
    team.add_task("S4-T1")
    team.commit("tasks")
    team.git("push", "-q", "origin", "HEAD:main")
    team.git("fetch", "-q", "origin")
    tree = team.worktree("dev")
    said(typed(team, "team-mode", "autopilot stage 3"))
    def take(task):
        return team.hook("command_guard.py", {"tool_name": "Bash", "session_id": "session-new", "tool_input": {
            "command": "python3 .claude/team/role.py set developer " + task}}, cwd=tree)
    assert refused(take("S4-T1"), "ends with stage 3")
    assert take("S1-T5").returncode == 0
    said(typed(team, "team-mode", "manual"))
    assert take("S4-T1").returncode == 0


# --- in autopilot no session waits for the author ---

def ask(project, session, event="PreToolUse", tool="AskUserQuestion"):
    return project.hook("autopilot_guard.py", {"hook_event_name": event, "tool_name": tool, "session_id": session, "tool_input": {}})


def test_a_question_waits_for_nobody_in_autopilot(team):
    assert ask(team, "session-coordinator").returncode == 0
    said(typed(team, "team-mode", "autopilot"))
    assert refused(ask(team, "session-coordinator"), "You decide in the author's place", "Only a hard limit")
    assert refused(ask(team, "session-developer"), "The Coordinator decides")
    assert ask(team, "session-of-the-author").returncode == 0, "the author's own session asks as it likes"
    said(typed(team, "team-mode", "manual"))
    assert ask(team, "session-coordinator").returncode == 0


def test_the_coordinator_may_ask_while_the_author_s_words_are_unread(team):
    said(typed(team, "team-mode", "autopilot until it looks good", session="session-coordinator"))
    assert ask(team, "session-coordinator").returncode == 0
    assert refused(ask(team, "session-developer"), "autopilot")


def test_a_permission_question_is_refused_and_does_not_hang(team):
    assert ask(team, "session-developer", "PermissionRequest", "Bash").stdout == ""
    said(typed(team, "team-mode", "autopilot"))
    answer = json.loads(ask(team, "session-developer", "PermissionRequest", "Bash").stdout)["hookSpecificOutput"]
    assert answer["hookEventName"] == "PermissionRequest" and answer["decision"]["behavior"] == "deny"
    assert ask(team, "session-of-the-author", "PermissionRequest", "Bash").stdout == ""
    assert "The Coordinator decides" in answer["decision"]["message"]
    answer = json.loads(ask(team, "session-coordinator", "PermissionRequest", "Bash").stdout)["hookSpecificOutput"]
    assert "You decide in the author's place" in answer["decision"]["message"], "the Coordinator is not sent to itself"


# --- no session types for the author ---

@pytest.mark.parametrize("tool, given", [
    ("SendMessage", {"to": "x", "message": "/team-mode autopilot"}), ("SendMessage", {"message": "Task:\n/team-approve all"}),
    ("mcp__ccd_session__start_session", {"prompt": "  /team-mode autopilot", "background": "x"}),
    ("CronCreate", {"prompt": "> /team-mode autopilot"}), ("mcp__Claude_Browser__computer", {"action": "type", "text": "/team-approve PR 3"}),
    ("mcp__ccd_session_mgmt__send_message", {"parts": [{"text": "`/team-mode manual`"}]}),
])
def test_no_session_sends_schedules_or_types_a_command_of_the_team(team, tool, given):
    for session in ("session-developer", "session-of-the-author"):
        done = team.hook("session_guard.py", {"tool_name": tool, "tool_input": given, "session_id": session})
        assert refused(done, "only a person types those")


def test_a_command_inside_a_sentence_is_only_a_name(team):
    given = {"message": "PR 14 waits: the author settles it with /team-approve PR 14."}
    assert team.hook("session_guard.py", {"tool_name": "SendMessage", "tool_input": given, "session_id": "session-developer"}).returncode == 0


def test_a_role_uses_no_tool_whose_acts_no_guard_reads(team):
    for tool in ("mcp__terminal__run_in_terminal", "mcp__computer-use__app_type"):
        call = {"tool_name": tool, "tool_input": {"command": "ls"}, "session_id": "session-developer"}
        assert refused(team.hook("session_guard.py", call), "acts where no guard of the team reads what is done")
        assert team.hook("session_guard.py", dict(call, session_id="session-of-the-author")).returncode == 0
    call = {"tool_name": "mcp__terminal__read_terminal", "tool_input": {}, "session_id": "session-developer"}
    assert team.hook("session_guard.py", call).returncode == 0


def test_no_program_types_a_command_of_the_team(team):
    assert refused(bash(team, "claude -p '/team-mode autopilot'", "session-developer"), "by no program")
    assert bash(team, "claude -p '/math-proof:solo a statement'", "session-developer").returncode == 0


# --- what the Coordinator decides ---

DECIDED = "python3 .claude/team/role.py decided %s D-325 'the working day before, since no test day is read'"


def test_the_coordinator_decides_and_only_in_autopilot(team):
    assert refused(bash(team, DECIDED % "A4", "session-coordinator"), "the mode is manual")
    said(typed(team, "team-mode", "autopilot"))
    for other in ("session-reviewer", "session-developer", "session-of-the-author"):
        assert refused(bash(team, DECIDED % "A4", other), "the Coordinator's session decides")
    assert bash(team, DECIDED % "A4", "session-coordinator").returncode == 0
    done = team.tool("role.py", "decided", "A4", "D-325", "x")
    assert done.returncode == 0 and "Recorded for the author's review: D-325, A4" in done.stdout
    assert authorlib.was_decided(team.root, "A4", "D-325") and not authorlib.was_decided(team.root, "A6", "D-325")


@pytest.mark.parametrize("sentence, passes", [("取前一个工作日，因为不读取测试日", True), ("取前一个工作日", False)])
def test_a_reason_in_a_language_without_spaces_is_counted_by_its_characters(team, sentence, passes):
    said(typed(team, "team-mode", "autopilot"))
    done = bash(team, "python3 .claude/team/role.py decided A4 D-325 '%s'" % sentence, "session-coordinator")
    assert (done.returncode == 0) == passes, done.stderr


def test_in_autopilot_the_stage_note_stays_submitted(team):
    accept = "python3 .claude/team/check.py --accept-note stage-1"
    said(typed(team, "team-mode", "autopilot"))
    assert refused(bash(team, accept, "session-coordinator"), "the stage note stays submitted", "the author's list")
    said(typed(team, "team-mode", "manual"))
    assert bash(team, accept, "session-coordinator").returncode == 0


def test_role_py_says_when_a_decision_was_not_recorded(team):
    done = team.tool("role.py", "decided", "A4", "D-326", "x")
    assert done.returncode == 2 and "NOT recorded" in done.stderr


@pytest.mark.parametrize("command", [DECIDED % "A9", (DECIDED % "A4").replace("D-325", "325"),
                                     "python3 .claude/team/role.py decided A4 D-325",
                                     "python3 .claude/team/role.py decided A4 D-325 ok"])
def test_a_decision_names_rule_entry_and_reason(team, command):
    said(typed(team, "team-mode", "autopilot"))
    assert refused(bash(team, command, "session-coordinator"))
    assert authorlib.decisions(team.root) == []


def test_by_a_rule_that_is_off_nothing_is_decided(team):
    autopilot_field(team, off=["A4"])
    said(typed(team, "team-mode", "autopilot"))
    assert refused(bash(team, DECIDED % "A4", "session-coordinator"), "the project map switches A4 off")
    assert bash(team, DECIDED % "A6", "session-coordinator").returncode == 0


def test_the_return_lists_what_was_decided_in_the_author_s_place(team):
    said(typed(team, "team-mode", "autopilot"))
    for _ in range(2):  # said twice, it is listed once
        assert run_role(team, DECIDED % "A4", "session-coordinator").returncode == 0
    text = said(typed(team, "team-mode", "manual"))
    assert text.count("- D-325, A4 (the plan: what it leaves open, or a change of it): the working day before") == 1


def earlier(project, seconds):
    """Move what the author's record holds so far back in time, so that the order is not a matter of one second."""
    path = authorlib.folder(project.root) / "commands.jsonl"
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    path.write_text("".join(json.dumps(dict(line, t=line["t"] - seconds)) + "\n" for line in lines), encoding="utf-8")
    authorlib.set_mode(project.root, dict(authorlib.raw_mode(project.root),
                                          since=authorlib.raw_mode(project.root).get("since", 0) - seconds))


def test_the_return_says_nothing_of_the_record_where_nobody_typed_in_between(team):
    typed(team, "team-approve", "PR 14")
    earlier(team, 600)
    said(typed(team, "team-mode", "autopilot 8h"))
    assert "Typed in the author's name" not in said(typed(team, "team-mode", "manual"))


def test_the_return_lists_what_the_record_holds_as_typed_in_autopilot(team):
    typed(team, "team-approve", "PR 14")
    earlier(team, 600)
    said(typed(team, "team-mode", "autopilot 8h"))
    earlier(team, 300)
    authorlib.typed(team.root, "session-developer", "/team-approve PR 22", "The pull request is merged.")
    text = said(typed(team, "team-mode", "manual"))
    assert "Typed in the author's name in autopilot: 1\n" in text and "`/team-approve PR 22`" in text
    assert "`/team-approve PR 14`" not in text


def test_a_new_end_keeps_what_was_decided_since_the_hand_over(team):
    said(typed(team, "team-mode", "autopilot"))
    authorlib.set_mode(team.root, dict(authorlib.raw_mode(team.root), since=int(time.time()) - 600))
    assert run_role(team, DECIDED % "A4", "session-coordinator").returncode == 0
    since = authorlib.raw_mode(team.root)["since"]
    said(typed(team, "team-mode", "autopilot 8h"))
    assert authorlib.raw_mode(team.root)["since"] == since
    assert "D-325" in said(typed(team, "team-mode", "manual"))


# --- a reserved path in autopilot ---

def opened(team, files, **fields):
    """What the Coordinator may deliver of its own, and the sentence that the author reads about it."""
    return rules_on(team, {name: "changed\n" for name in files}, **fields)


def waits(team, files, *words, **fields):
    import delivery
    with pytest.raises(delivery.Refused) as error:
        opened(team, files, **fields)
    for word in words:
        assert word in str(error.value), str(error.value)


def autopilot_field(project, **fields):
    project.set_map(autopilot=dict({"wait": [], "off": []}, **fields))
    project.commit("the field autopilot")
    project.git("push", "-q", "origin", "HEAD:main")
    project.git("fetch", "-q", "origin")


@pytest.mark.parametrize("files", [["plan/research-plan.md"], ["data/list.csv", "src/model.py"], ["data/list.csv", "plan/research-plan.md"]])
def test_a_reserved_pull_request_is_open_to_the_coordinator_in_autopilot(team, files):
    waits(team, files, "reserved", "the mode is manual")
    said(typed(team, "team-mode", "autopilot"))
    assert re.fullmatch(r'"A package" at [0-9a-f]{7}; it changes .*' + re.escape(files[0]) + ".*", opened(team, files))
    assert authorlib.decisions(team.root) == [], "it is listed as it is merged, and not before"
    said(typed(team, "team-mode", "manual"))
    waits(team, files, "the mode is manual")


def test_a_reserved_delivery_in_autopilot_is_on_the_author_s_list(team, monkeypatch):
    """The whole way: records that change the plan, delivered by the Coordinator, and the report when the author is back."""
    import delivery
    monkeypatch.setenv("PATH", str(team.bin) + os.pathsep + os.environ["PATH"])
    head = pull_request(team, ["plan/research-plan.md"], branch="records", title="Records: the plan")
    with pytest.raises(delivery.Refused, match="the mode is manual"):
        delivery.deliver(team.root, 14, head)
    said(typed(team, "team-mode", "autopilot"))
    assert delivery.deliver(team.root, 14, head, session="session-coordinator").certified
    assert "Authority: the Coordinator, by rule A3" in team.git("--git-dir", team.remote, "show", "-s", "--format=%B", "main")
    delivery.deliver(team.root, 14, head)
    text = said(typed(team, "team-mode", "manual"))
    assert text.count("- PR 14, A3 (a pull request on a reserved path): \"Records: the plan\" at %s; it changes plan/research-plan.md" % head[:7]) == 1


def test_the_field_of_the_map_in_older_words_is_not_read(team):
    team.set_map(away={"wait": ["data/**"], "off": ["A3"]})
    team.commit("the field in older words")
    team.git("push", "-q", "origin", "HEAD:main")
    said(typed(team, "team-mode", "autopilot"))
    assert opened(team, ["data/list.csv"])


def test_a_map_written_for_an_older_release_closes_nothing(team):
    autopilot_field(team, merge=["env/**"])
    said(typed(team, "team-mode", "autopilot"))
    assert opened(team, ["plan/research-plan.md"])


@pytest.mark.parametrize("name, group", [("team/models.json", "R1"), (".claude/agents/developer.md", "R1")])
def test_the_teams_own_rules_wait_in_every_mode(team, name, group):
    said(typed(team, "team-mode", "autopilot"))
    waits(team, ["plan/research-plan.md", name], group, "The author merges it in every mode", name)


def test_held_out_data_waits_in_every_mode(team):
    reserved = dict(json.loads(team.read("team/project.json"))["reserved"], R4=["results/final/**"])
    team.set_map(reserved=reserved, sealed=["sealed/**"], autopilot={"wait": [], "off": []})
    team.commit("held out")
    team.git("push", "-q", "origin", "HEAD:main")
    said(typed(team, "team-mode", "autopilot"))
    for name in ("results/final/table.csv", "sealed/days.csv"):
        waits(team, ["plan/research-plan.md", name], "in every mode", name)


def test_what_the_map_keeps_waiting_and_a_rule_that_is_off_wait(team):
    autopilot_field(team, wait=["data/**"])
    said(typed(team, "team-mode", "autopilot"))
    waits(team, ["data/list.csv"], "R5", "The author merges it")
    assert opened(team, ["plan/research-plan.md"])
    autopilot_field(team, off=["A3"])
    waits(team, ["plan/research-plan.md"], "the project map switches A3 off")


# --- the closing box of the app ---

def test_the_closing_box_asks_nothing_in_autopilot(team):
    def box(session, **given):
        return team.hook("autopilot_guard.py", {"hook_event_name": "PreToolUse", "tool_name": "mcp__ccd_turn__wrap_up",
                                           "tool_input": dict({"recap": "Done."}, **given), "session_id": session})
    assert box("session-developer", ask="Go on?").returncode == 0, "the mode is manual"
    said(typed(team, "team-mode", "autopilot"))
    assert box("session-developer").returncode == 0
    assert refused(box("session-developer", ask="Go on?"), "The Coordinator decides", "the recap alone")
    assert refused(box("session-coordinator", ask="Go on?"), "You decide in the author's place")
    assert box("session-of-the-author", ask="Go on?").returncode == 0


# --- /team-approve ---

def test_without_words_the_list_is_shown(team):
    text = said(typed(team, "team-approve"))
    assert "Waiting for the author:" in text and "/team-approve PR 14" in text


@pytest.mark.parametrize("words", ["PR 14", "pr14", "#14", "PR #14"])
def test_a_pull_request_is_merged_at_the_commit_that_is_there(team, words):
    head = pull_request(team, ["data/list.csv"])
    text = said(typed(team, "team-approve", words))
    assert "PR 14 \"A package\" at %s (R5; data/list.csv): merged" % head[:7] in text
    call, = merges(team)
    assert call.startswith("pr merge 14 --squash --match-head-commit " + head) and "--auto" not in call
    assert authorlib.approved_pulls(team.root) == {}


def test_an_approval_before_the_checks_have_passed_is_kept_for_the_coordinator(team, monkeypatch):
    import delivery
    monkeypatch.setenv("PATH", str(team.bin) + os.pathsep + os.environ["PATH"])
    head = pull_request(team, ["data/list.csv"], checks="")
    text = said(typed(team, "team-approve", "PR 14"))
    assert "approved at this commit, and not merged yet" in text and "`tests` is not reported" in text and merges(team) == []
    assert "To deliver: PR 14 is approved by the author at %s" % head[:7] in line(team, "session-coordinator")
    assert "To deliver" not in line(team, "session-developer")
    with pytest.raises(delivery.Pending):
        delivery.deliver(team.root, 14, head)
    team.hub.set(14, statusCheckRollup=GREEN)
    assert delivery.deliver(team.root, 14, head).certified
    assert "To deliver" not in line(team, "session-coordinator")


def test_an_approval_ends_with_a_further_commit(team, monkeypatch):
    import delivery
    monkeypatch.setenv("PATH", str(team.bin) + os.pathsep + os.environ["PATH"])
    pull_request(team, ["data/list.csv"], checks="")
    said(typed(team, "team-approve", "PR 14"))
    head = pull_request(team, ["data/list.csv", "data/more.csv"])
    with pytest.raises(delivery.Refused, match="the author merges it"):
        delivery.deliver(team.root, 14, head)
    assert merges(team) == []


def test_an_approval_of_what_is_refused_is_not_kept(team):
    """The author's word stands for what is reserved, and not for a review that is missing."""
    pull_request(team, ["team/tasks/S1-T3/brief.md"])
    text = said(typed(team, "team-approve", "PR 14"))
    assert "NOT merged: the review does not cover it" in text or "NOT merged: the records of S1-T3" in text, text
    assert merges(team) == [] and authorlib.approved_pulls(team.root) == {}


def test_a_task_that_was_merged_by_hand_is_accepted_by_its_number(team, monkeypatch):
    import delivery
    monkeypatch.setenv("PATH", str(team.bin) + os.pathsep + os.environ["PATH"])
    pull_request(team, ["team/tasks/S1-T3/brief.md", "src/model.py"])
    team.hub.merge_by_hand(14)
    assert list(delivery.audit(team.root)) == ["S1-T3"]
    text = said(typed(team, "team-approve", "PR 14"))
    assert "S1-T3, which landed at" in text and "is accepted as it landed" in text and "logs this" in text
    assert delivery.uncertified(team.root) == {}
    assert "nothing that has landed under this name waits" in said(typed(team, "team-approve", "PR 14"))


@pytest.mark.parametrize("fields, word", [({"draft": True}, "a draft"), ({"state": "CLOSED"}, "closed")])
def test_a_draft_and_a_closed_pull_request_are_not_merged(team, fields, word):
    pull_request(team, ["src/model.py"], **fields)
    assert word in said(typed(team, "team-approve", "PR 14")) and merges(team) == []


def test_a_bare_number_is_refused(team):
    pull_request(team, ["src/model.py"])
    assert refused(typed(team, "team-approve", "14"), "write `PR 14`", "Nothing was approved")
    assert merges(team) == []


def test_a_delegation_is_approved_as_it_stands_and_then_merges_itself(team):
    assert "G-1 is approved as it stands" in said(typed(team, "team-approve", "G-1"))
    text = team.read("team/delegations.md")
    given = teamlib.delegation_text("G-1", teamlib.delegations(text)["G-1"])
    assert authorlib.approved(team.root, given) and not authorlib.approved(team.root, given.replace("the same code", "any code"))
    given = text.replace("Status: proposed\n", "Status: in force\n")
    assert rules_on(team, {"team/delegations.md": given}, branch="records") is None
    import delivery
    with pytest.raises(delivery.Refused, match="G-1 is put in force"):
        rules_on(team, {"team/delegations.md": given.replace("the same code", "any code")}, branch="records")


def test_a_delegation_that_is_not_there_is_not_approved(team):
    assert refused(typed(team, "team-approve", "G-9"), "G-9 is not in the delegations file")


def test_all_takes_what_is_listed_and_green_and_never_the_teams_rules(team):
    pull_request(team, ["data/list.csv"])
    assert "merged" in said(typed(team, "team-approve", "all"))
    pull_request(team, ["data/list.csv"], checks="FAILURE")
    assert "PR 14 is left: a check is not green" in said(typed(team, "team-approve", "all"))
    pull_request(team, ["CLAUDE.md"])
    before = len(merges(team))
    assert "approve it by its number" in said(typed(team, "team-approve", "all")) and len(merges(team)) == before


READ = "python3 .claude/team/role.py approval-reading PR 14 G-1"


def test_free_words_approve_nothing_until_the_author_confirms_the_reading(team):
    head = pull_request(team, ["data/list.csv"])
    assert refused(bash(team, READ, "session-A"), "no words of the author to read")
    text = said(typed(team, "team-approve", "the new package and the delegation"))
    assert "Nothing is approved yet" in text
    assert refused(bash(team, READ, "session-B"), "no words of the author to read"), "another session"
    assert bash(team, READ, "session-A").returncode == 0
    shown = team.tool("role.py", "approval-reading", "PR", "14", "G-1")
    assert shown.returncode == 0 and "PR 14 \"A package\" at commit " + head[:7] + " (R5)" in shown.stdout and "- G-1" in shown.stdout
    assert merges(team) == []
    assert refused(typed(team, "team-approve", "yes", session="session-B"), "no reading to confirm")
    assert refused(typed(team, "team-approve", "yes"), "no reading to confirm"), "the wrong session took it away"
    said(typed(team, "team-approve", "the new package and the delegation"))
    assert run_role(team, READ, "session-A").returncode == 0
    text = said(typed(team, "team-approve", "yes"))
    assert "PR 14" in text and "G-1 is approved" in text and len(merges(team)) == 1


def test_a_reading_is_dropped_by_anything_else_and_by_a_change(team):
    pull_request(team, ["data/list.csv"])
    said(typed(team, "team-approve", "the new package"))
    assert run_role(team, READ, "session-A").returncode == 0
    said(typed(team, "team-approve"))
    assert refused(typed(team, "team-approve", "yes"), "no reading to confirm")
    said(typed(team, "team-approve", "the new package"))
    assert run_role(team, READ, "session-A").returncode == 0
    data = json.loads((authorlib.folder(team.root) / "reading.json").read_text())
    data["items"][0]["at"] = "another"
    (authorlib.folder(team.root) / "reading.json").write_text(json.dumps(data))
    assert refused(typed(team, "team-approve", "yes"), "has changed since it was shown")
    assert merges(team) == []


def test_words_select_from_the_list_alone_and_never_the_teams_rules(team):
    pull_request(team, ["CLAUDE.md"])
    said(typed(team, "team-approve", "everything"))
    assert refused(bash(team, READ, "session-A"), "R1")
    assert refused(bash(team, "python3 .claude/team/role.py approval-reading PR 15", "session-A"), "not on the author's list")
    assert refused(bash(team, "python3 .claude/team/role.py approval-reading G-7", "session-A"), "not on the author's list")
    assert refused(bash(team, "python3 .claude/team/role.py approval-reading everything", "session-A"), "no item")


# --- /team-worker-parallel ---

LIMIT = "\n## G-2 · Parallel writing workers\nKind of decision: how many\nLimit: %d\nStatus: in force\n"


def test_a_typed_limit_holds_at_once_and_asks_nothing_of_the_coordinator(team):
    assert "the team's own" in said(typed(team, "team-worker-parallel"))
    assert refused(typed(team, "team-worker-parallel", "many"), "one whole number")
    for session in ("session-A", "session-coordinator"):
        text = said(typed(team, "team-worker-parallel", "3", session=session))
        assert "holds from the next start of a writing worker" in text and "This session changes nothing" in text
        assert "entry" not in text and "go on in this turn" not in text
    assert teamlib.worker_limit(team.root)[0] == 3
    assert "3 (set by the author on" in said(typed(team, "team-worker-parallel"))
    import delivery
    with pytest.raises(delivery.Refused, match="G-2"):  # a limit entry is no delegation that the typed number approves any more
        rules_on(team, {"team/delegations.md": team.read("team/delegations.md") + LIMIT % 3}, branch="records")


# --- /team-dashboard ---

@pytest.fixture
def page(team):
    """An installed copy of the team with a program in place of the page."""
    home, top = team.base / "home", team.base / "the team"
    (top / "status" / "server").mkdir(parents=True)
    (top / "status" / "__init__.py").write_text("")
    (top / "status" / "server" / "__init__.py").write_text("")
    (top / "author" / "skills" / "team-dashboard").mkdir(parents=True)
    (top / "status" / "ui" / "dist").mkdir(parents=True)
    (top / "status" / "ui" / "dist" / "index.html").write_text("")
    (top / "status" / "server" / "background.py").write_text("")
    (top / "status" / "server" / "__main__.py").write_text(
        "import os, sys\nprint('ran', *sys.argv[1:])\nprint('http://127.0.0.1:8765/?k=secret') if 'start' in sys.argv else None\n"
        "sys.exit(1 if os.environ.get('PAGE_FAILS') in sys.argv else 0)\n")
    (home / ".claude" / "skills").mkdir(parents=True)
    team.page_home, team.page_top = home, top
    return team


def dashboard(project, words="", session="session-developer", **env):
    payload = {"hook_event_name": "UserPromptExpansion", "expansion_type": "slash_command", "command_name": "team-dashboard",
               "command_args": words, "command_source": "userSettings", "session_id": session}
    return project.hook("author_command.py", payload, env=dict({"HOME": str(project.page_home), "TEAM_INSTALLED": str(project.page_top)}, **env))


def test_the_page_is_started_from_the_project_itself_with_or_without_a_role(page):
    project = str(page.root)
    for session in ("session-developer", "session-of-the-author"):
        text = said(dashboard(page, session=session))
        assert "ran add " + project in text and "ran start\n" in text and "http://127.0.0.1:8765/?k=secret" in text
    assert "ran start --reach local" in said(dashboard(page, "local"))
    assert "ran start --reach lan" in said(dashboard(page, '"%s" lan' % project)), "the folder may be named, as outside"
    assert "ran stop" in said(dashboard(page, "stop")) and "ran add" not in said(dashboard(page, "stop"))
    assert "ran forget " + project in said(dashboard(page, "forget"))


def test_the_secret_of_the_page_is_not_kept_in_the_author_s_record(page):
    said(dashboard(page))
    assert "k=secret" not in (authorlib.folder(page.root) / "commands.jsonl").read_text()


@pytest.mark.parametrize("words", ["/another/project", "everywhere", "local stop"])
def test_anything_else_is_refused_and_starts_nothing(page, words):
    assert refused(dashboard(page, words), "Nothing was changed")


def test_what_goes_wrong_with_the_page_is_said(page):
    assert refused(dashboard(page, PAGE_FAILS="start"), "the page was not started")
    assert refused(dashboard(page, PAGE_FAILS="add"), "the project was not connected")
    (page.page_top / "status" / "ui" / "dist" / "index.html").unlink()
    pnpm = page.bin / "pnpm"
    pnpm.write_text("#!/bin/sh\necho no network\nexit 1\n")
    pnpm.chmod(0o755)
    assert refused(dashboard(page), "could not be built (no network)", "Nothing was changed")
    pnpm.write_text("#!/bin/sh\ncase \"$*\" in *build) touch '%s' ;; esac\n" % (page.page_top / "status/ui/dist/index.html"))
    assert "The page was built." in said(dashboard(page))
    assert "The page was built." not in said(dashboard(page)), "it is there now"
    source = page.page_top / "status" / "ui" / "package.json"
    source.write_text("{}")
    later = time.time() + 60
    os.utime(source, (later, later))
    pnpm.write_text("#!/bin/sh\nexit 1\n")
    assert "older than its sources" in said(dashboard(page)) and "ran start" in said(dashboard(page))
    page.fake_gh({"api repos/owner/team/releases/latest": [1, ""]})
    assert refused(dashboard(page, TEAM_INSTALLED=str(page.base / "nowhere")), "the team's release could not be fetched")


# --- the line at the start of a turn ---

def line(project, session):
    done = project.hook("mode_line.py", {"hook_event_name": "UserPromptSubmit", "session_id": session})
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] if done.stdout else ""


def test_a_role_is_told_the_mode_at_each_turn_and_once_that_it_is_manual_again(team):
    assert line(team, "session-developer") == ""
    said(typed(team, "team-mode", "autopilot 8h"))
    assert "autopilot since" in line(team, "session-developer") and "until" in line(team, "session-developer")
    assert line(team, "session-of-the-author") == ""
    said(typed(team, "team-mode", "manual"))
    assert "The mode is manual again" in line(team, "session-developer")
    assert line(team, "session-developer") == ""


def test_the_coordinator_is_told_what_the_author_typed_elsewhere_until_it_is_entered(team):
    assert line(team, "session-coordinator") == ""
    said(typed(team, "team-approve", "G-1"))
    said(typed(team, "team-worker-parallel", "3"))
    text = line(team, "session-coordinator")
    assert "G-1 is approved: set its status to `in force`" in text and "limit of writing workers" not in text
    assert line(team, "session-developer") == ""
    team.write("team/delegations.md", team.read("team/delegations.md").replace("Status: proposed\n", "Status: in force\n"))
    team.commit("entered")
    team.git("push", "-q", "origin", "HEAD:main")
    team.git("fetch", "-q", "origin")
    assert line(team, "session-coordinator") == ""


# --- the log ---

def entry(rule="A4", left="option 2"):
    return ("\n### D-325 · 2026-12-01 · a day · class 3 · decided\nTrigger: x\nDecision: option 1\nNot taken: %s\n"
            "Evidence: the plan\nAutopilot: %s\n" % (left, rule)).replace("Not taken: \n", "")


@pytest.mark.parametrize("text, recorded, why", [
    (entry(), True, None), (entry(), False, "is not on the list for the author's review"),
    (entry(rule="A9"), True, "none of the rules"), (entry(left=""), True, "names nothing under `Not taken`")])
def test_an_entry_of_autopilot_can_be_reviewed(team, text, recorded, why):
    said(typed(team, "team-mode", "autopilot"))
    if recorded:
        assert run_role(team, DECIDED % "A4", "session-coordinator").returncode == 0
    team.write("plan/decision-log.md", team.read("plan/decision-log.md").rstrip("\n") + "\n" + text)
    output = team.tool("check.py").stdout
    if why:
        assert why in output
    else:
        assert "rights check 2" not in output and "await the author's mark" in output and "D-325" in output


# --- H3: natural time phrases, caffeinate timeout refresh, two-phase role commit, manual allow-reserved ---


@pytest.mark.parametrize("words, part", [
    ("work until 1:00", "until"), ("run for 4h", "until"), ("keep going through stage 2", "to the close of stage 2"),
    ("工作到 01:00", "until"), ("继续运行 3 小时", "until"), ("到第2阶段结束", "to the close of stage 2"),
])
def test_natural_leading_verbs_and_chinese_ends_are_read_directly(team, words, part):
    text = said(typed(team, "team-mode", "autopilot " + words))
    assert part in text.split("\n")[1]
    assert not authorlib.mode(team.root).unread


def test_host_refused_role_py_leaves_mode_and_decisions_unchanged(team):
    """Issue 106 (TR-4): command_guard stages pending state; only role.py execution commits it."""
    said(typed(team, "team-mode", "autopilot tonight, stop on blockers", session="session-coordinator"))
    first = "python3 .claude/team/role.py mode-reading --end 23:59 --watch 'wrong reading'"
    assert bash(team, first, "session-coordinator").returncode == 0
    # Host permission prompt refuses the Bash call -> role.py never runs.
    assert authorlib.mode(team.root).unread, "mode must remain unread when role.py never executed"
    corrected = "python3 .claude/team/role.py mode-reading --end 23:59 --watch 'stop on blockers'"
    assert run_role(team, corrected, "session-coordinator").returncode == 0
    mode = authorlib.mode(team.root)
    assert not mode.unread and "stop on blockers" in mode.line() and "wrong reading" not in mode.line()
    for _ in range(50):
        if (team.base / "awake").exists() and "-t " in (team.base / "awake").read_text():
            break
        time.sleep(0.05)
    assert "-t " in (team.base / "awake").read_text(), "mode-reading --end must refresh caffeinate with -t"
    # Same two-phase guarantee for decided:
    assert bash(team, DECIDED % "A4", "session-coordinator").returncode == 0
    assert not authorlib.was_decided(team.root, "A4", "D-325")
    assert team.tool("role.py", "decided", "A4", "D-325", "x").returncode == 0
    assert authorlib.was_decided(team.root, "A4", "D-325")


def test_standing_reserved_merge_word_in_manual_mode(team):
    """Issue 102 (TR-1): /team-mode allow-reserved R2 permits non-records R2 merges in manual mode."""
    assert refused(typed(team, "team-mode", "allow-reserved R1"), "in every mode", "Nothing was changed")
    assert refused(typed(team, "team-mode", "allow-reserved R4"), "in every mode", "Nothing was changed")
    assert refused(typed(team, "team-mode", "allow-reserved R9"), "no reserved class", "Nothing was changed")
    text = said(typed(team, "team-mode", "allow-reserved R2"))
    assert "R2" in text and "reserved merges allowed: R2" in authorlib.mode(team.root).line()
    assert "Standing reserved merge word in manual mode: R2" in line(team, "session-coordinator")
    # An R2 pull request that is no records' one goes in manual mode, and says so in what the author reads:
    assert "(manual allow-reserved)" in opened(team, ["plan/research-plan.md"])
    # Another reserved class still waits, and so do records that change the plan:
    waits(team, ["data/list.csv"], "reserved", "the mode is manual")
    waits(team, ["plan/research-plan.md"], "research plan waits for the author", branch="records")
    # Preserved across autopilot -> manual transition, and cleared cleanly:
    said(typed(team, "team-mode", "autopilot 1h"))
    said(typed(team, "team-mode", "manual"))
    assert authorlib.mode(team.root).allowed_reserved == ["R2"]
    assert "cleared" in said(typed(team, "team-mode", "clear-reserved"))
    assert authorlib.mode(team.root).allowed_reserved == []
    waits(team, ["plan/research-plan.md"], "the mode is manual")
