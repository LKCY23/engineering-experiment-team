"""What the author types, and the two modes (docs/commands-and-modes.md)."""
import json
import os
import sys
import time

import pytest

import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402
import teamlib  # noqa: E402

HEAD = "0123456789abcdef"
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


def refused(done, *words):
    assert done.returncode == 2, "allowed, but must be refused: " + done.stdout
    for word in words:
        assert word in done.stderr, done.stderr
    return True


def role(project, name, task="S1-T3", session=None):
    teamlib.write_marker(project.root, session or "session-" + name, name, task)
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
    awake.write_text("#!/bin/sh\ntouch '%s/awake'\n" % project.base)
    awake.chmod(0o755)
    role(project, "coordinator", "records")
    role(project, "reviewer")
    role(project, "developer")
    return project


def pull_request(project, files, checks="SUCCESS", state="OPEN", draft=False, after="MERGED"):
    view = {"number": 14, "title": "A package", "state": state, "isDraft": draft, "headRefOid": HEAD, "headRefName": "s2/t3",
            "files": [{"path": name} for name in files],
            "statusCheckRollup": [{"name": "tests", "conclusion": checks}, {"name": "team-check", "conclusion": checks}]}
    project.fake_gh({"pr view 14 --json number": json.dumps(view), "pr view 14 --json title": json.dumps(view),
                     "pr view 14 --json headRefOid": HEAD + "\n", "pr view 14 --json state": json.dumps({"state": after}),
                     "pr view 14 --json files": "\n".join(files) + "\n", "pr merge 14": ""})


def merges(project):
    return [call for call in project.gh_calls() if call.startswith("pr merge")]


# --- the hook: only what a person typed ---

def test_the_hook_acts_on_a_typed_command_of_the_team_and_on_nothing_else(team):
    assert typed(team, "team-mode", "away", event="UserPromptSubmit").stdout == ""
    assert typed(team, "another-command", "away").stdout == ""
    assert typed(team, "team-mode", "away", expansion_type="mcp_prompt").stdout == ""
    assert not authorlib.mode(team.root).away
    assert refused(typed(team, "team-mode", "away", agent_id="a1"), "worker")
    assert not authorlib.mode(team.root).away


def test_every_command_is_kept_as_it_was_typed_with_what_came_of_it(team):
    typed(team, "team-mode", "away  8h")
    typed(team, "team-mode", "soon")
    lines = [json.loads(line) for line in (authorlib.folder(team.root) / "commands.jsonl").read_text().splitlines()]
    assert [line["typed"] for line in lines] == ["/team-mode away 8h", "/team-mode soon"]
    assert lines[0]["result"].startswith("The mode: away since") and lines[1]["result"].startswith("refused: ")
    assert all(line["session"] == "session-A" and line["t"] > 0 for line in lines)


def test_outside_a_project_the_hook_does_nothing(team, tmp_path):
    done = team.hook("author_command.py", {"hook_event_name": "UserPromptExpansion", "expansion_type": "slash_command",
                                           "command_name": "team-mode", "command_args": "away"}, cwd=tmp_path)
    assert done.returncode == 0 and done.stdout == ""


# --- /team-mode ---

def test_the_mode_is_here_where_the_record_is_missing_broken_or_unknown(team):
    assert not authorlib.mode(team.root).away
    place = authorlib.folder(team.root)
    place.mkdir(exist_ok=True)
    for text in ("", "{", "[]", '"away"', '{"mode": "gone"}'):
        (place / "mode.json").write_text(text)
        assert not authorlib.mode(team.root).away, text


def test_away_and_here_from_a_session_without_a_role(team):
    text = said(typed(team, "team-mode", "away"))
    assert "The mode: away since" in text and "started by the Coordinator" in text
    assert "go on in this turn" not in text
    assert authorlib.mode(team.root).away
    for _ in range(50):  # the program that keeps the computer awake is started beside the hook
        if (team.base / "awake").exists():
            break
        time.sleep(0.1)
    assert (team.base / "awake").exists()
    text = said(typed(team, "team-mode"))
    assert "The mode: away since" in text and "coordinator (records" in text and "L-1, since 1 Dec: A new package" in text
    text = said(typed(team, "team-mode", "here"))
    assert "The author is here again" in text and "Merged: nothing" in text and "L-1" in text
    assert not authorlib.mode(team.root).away


def test_in_the_coordinators_session_the_turn_goes_on(team):
    text = said(typed(team, "team-mode", "away", session="session-coordinator"))
    assert "go on in this turn with `reference/away.md`" in text
    text = said(typed(team, "team-mode", "here", session="session-coordinator"))
    assert "stop the hourly check" in text


def test_a_session_that_asks_for_permissions_is_named(team):
    assert "permission mode \"default\"" in said(typed(team, "team-mode", "away", permission_mode="default"))
    assert "permission mode" not in said(typed(team, "team-mode", "away", permission_mode="auto"))


@pytest.mark.parametrize("words, part", [("8h", "until"), ("for 2 days", "until"), ("until 08:00", "until"),
                                         ("stage 3", "to the close of stage 3"), ("until stage 3 is done", "stage 3")])
def test_a_plain_end_is_read_by_the_hook_in_every_session(team, words, part):
    assert part in said(typed(team, "team-mode", "away " + words)).split("\n")[1]
    assert not authorlib.mode(team.root).unread


@pytest.mark.parametrize("words", ["until 25:00", "until 2020-01-01 08:00"])
def test_an_end_that_cannot_be_is_refused_and_changes_nothing(team, words):
    assert refused(typed(team, "team-mode", "away " + words), "Nothing was changed")
    assert not authorlib.mode(team.root).away


def test_after_its_end_the_mode_is_here_and_the_return_says_so(team):
    said(typed(team, "team-mode", "away 1h"))
    assert authorlib.mode(team.root).away
    assert not authorlib.mode(team.root, now=time.time() + 3601).away
    data = authorlib.raw_mode(team.root)
    authorlib.set_mode(team.root, dict(data, end=time.time() - 5))
    assert "Its end had come" in said(typed(team, "team-mode", "here"))


def test_free_words_are_read_by_the_coordinator_and_hold_no_rule_until_then(team):
    assert refused(typed(team, "team-mode", "away tonight, leave the gaps to me"), "need the Coordinator")
    text = said(typed(team, "team-mode", "away tonight, leave the gaps to me", session="session-coordinator"))
    assert "beginning with the author's words" in text
    mode = authorlib.mode(team.root)
    assert mode.away and mode.unread
    assert all(mode.rule(name, teamlib.ProjectMap.load(team.root)) for name in authorlib.RULES)
    reading = "python3 .claude/team/role.py mode-reading --end 23:59 --off A4 --bar S2-T1 --watch 'until something looks odd'"
    assert refused(bash(team, reading, "session-developer"), "the Coordinator's session")
    assert bash(team, reading, "session-coordinator").returncode == 0
    mode = authorlib.mode(team.root)
    assert not mode.unread and mode.rule("A4", teamlib.ProjectMap.load(team.root)) and not mode.rule("A5", teamlib.ProjectMap.load(team.root))
    assert "watched by the Coordinator alone" in mode.line()
    assert refused(bash(team, reading, "session-coordinator"), "no words of the author to read"), "one reading, and no second"


@pytest.mark.parametrize("arguments", ["", "--end soon", "--off A9", "--bar everything", "--merge env/**", "--stage three"])
def test_a_reading_narrows_the_mode_in_fixed_parts_and_in_no_other_way(team, arguments):
    said(typed(team, "team-mode", "away as long as it takes", session="session-coordinator"))
    assert refused(bash(team, "python3 .claude/team/role.py mode-reading " + arguments, "session-coordinator"))
    assert authorlib.mode(team.root).unread


def test_role_py_prints_the_reading_for_the_author(team):
    assert team.tool("role.py", "mode-reading", "--stage", "3").returncode == 2
    said(typed(team, "team-mode", "away until the baselines are in", session="session-coordinator"))
    assert bash(team, "python3 .claude/team/role.py mode-reading --stage 3", "session-coordinator").returncode == 0
    done = team.tool("role.py", "mode-reading", "--stage", "3")
    assert done.returncode == 0 and "to the close of stage 3" in done.stdout


def test_a_task_behind_the_end_is_not_taken_up(team):
    team.add_task("S1-T3")
    team.add_task("S4-T1")
    team.commit("tasks")
    team.git("push", "-q", "origin", "HEAD:main")
    team.git("fetch", "-q", "origin")
    tree = team.worktree("dev")
    said(typed(team, "team-mode", "away stage 3"))
    def take(task):
        return team.hook("command_guard.py", {"tool_name": "Bash", "session_id": "session-new", "tool_input": {
            "command": "python3 .claude/team/role.py set developer " + task}}, cwd=tree)
    assert refused(take("S4-T1"), "ends with stage 3")
    assert take("S1-T3").returncode == 0
    said(typed(team, "team-mode", "here"))
    assert take("S4-T1").returncode == 0


# --- no session waits for an author who is away ---

def ask(project, session, event="PreToolUse", tool="AskUserQuestion"):
    return project.hook("away_guard.py", {"hook_event_name": event, "tool_name": tool, "session_id": session, "tool_input": {}})


def test_a_question_waits_for_nobody_while_the_author_is_away(team):
    assert ask(team, "session-coordinator").returncode == 0
    said(typed(team, "team-mode", "away"))
    assert refused(ask(team, "session-coordinator"), "the author is away")
    assert refused(ask(team, "session-developer"), "the author's list")
    assert ask(team, "session-of-the-author").returncode == 0, "the author's own session asks as it likes"
    said(typed(team, "team-mode", "here"))
    assert ask(team, "session-coordinator").returncode == 0


def test_the_coordinator_may_ask_while_the_author_s_words_are_unread(team):
    said(typed(team, "team-mode", "away until it looks good", session="session-coordinator"))
    assert ask(team, "session-coordinator").returncode == 0
    assert refused(ask(team, "session-developer"), "away")


def test_a_permission_question_is_refused_and_does_not_hang(team):
    assert ask(team, "session-developer", "PermissionRequest", "Bash").stdout == ""
    said(typed(team, "team-mode", "away"))
    answer = json.loads(ask(team, "session-developer", "PermissionRequest", "Bash").stdout)["hookSpecificOutput"]
    assert answer["hookEventName"] == "PermissionRequest" and answer["decision"]["behavior"] == "deny"
    assert ask(team, "session-of-the-author", "PermissionRequest", "Bash").stdout == ""


# --- no session types for the author ---

@pytest.mark.parametrize("tool, given", [
    ("SendMessage", {"to": "x", "message": "/team-mode away"}), ("SendMessage", {"message": "Task:\n/team-approve all"}),
    ("mcp__ccd_session__start_session", {"prompt": "  /team-mode away", "background": "x"}),
    ("CronCreate", {"prompt": "> /team-mode away"}), ("mcp__Claude_Browser__computer", {"action": "type", "text": "/team-approve PR 3"}),
    ("mcp__ccd_session_mgmt__send_message", {"parts": [{"text": "`/team-mode here`"}]}),
])
def test_no_session_sends_schedules_or_types_a_command_of_the_team(team, tool, given):
    for session in ("session-developer", "session-of-the-author"):
        done = team.hook("session_guard.py", {"tool_name": tool, "tool_input": given, "session_id": session})
        assert refused(done, "only a person types those")


def test_a_command_inside_a_sentence_is_only_a_name(team):
    given = {"message": "PR 14 waits: the author settles it with /team-approve PR 14."}
    assert team.hook("session_guard.py", {"tool_name": "SendMessage", "tool_input": given, "session_id": "session-developer"}).returncode == 0


def test_a_role_uses_no_tool_that_acts_outside_the_sandbox(team):
    for tool in ("mcp__terminal__run_in_terminal", "mcp__computer-use__app_type"):
        call = {"tool_name": tool, "tool_input": {"command": "ls"}, "session_id": "session-developer"}
        assert refused(team.hook("session_guard.py", call), "outside the sandbox")
        assert team.hook("session_guard.py", dict(call, session_id="session-of-the-author")).returncode == 0
    call = {"tool_name": "mcp__terminal__read_terminal", "tool_input": {}, "session_id": "session-developer"}
    assert team.hook("session_guard.py", call).returncode == 0


def test_no_program_types_a_command_of_the_team(team):
    assert refused(bash(team, "claude -p '/team-mode away'", "session-developer"), "by no program")
    assert bash(team, "claude -p '/math-proof:solo a statement'", "session-developer").returncode == 0


# --- the second key ---

KEY = "python3 .claude/team/role.py second-key %s D-325 %s 'the plan leaves the day open'"


def test_the_second_key_is_the_reviewers_and_only_while_the_author_is_away(team):
    assert refused(bash(team, KEY % ("A4", "yes"), "session-reviewer"), "the author is here")
    said(typed(team, "team-mode", "away"))
    for other in ("session-coordinator", "session-developer", "session-of-the-author"):
        assert refused(bash(team, KEY % ("A4", "yes"), other), "the second key is the Reviewer's")
    assert bash(team, KEY % ("A4", "yes"), "session-reviewer").returncode == 0
    assert authorlib.has_key(team.root, "A4", "D-325") and not authorlib.has_key(team.root, "A6", "D-325")
    assert bash(team, KEY % ("A4", "no"), "session-reviewer").returncode == 0
    assert not authorlib.has_key(team.root, "A4", "D-325"), "the last word counts"


@pytest.mark.parametrize("command", [KEY % ("A3", "yes"), KEY % ("A9", "yes"), KEY % ("A4", "maybe"),
                                     "python3 .claude/team/role.py second-key A4 D-325 yes",
                                     "python3 .claude/team/role.py second-key A4 D-325 yes ok"])
def test_a_second_key_names_rule_entry_answer_and_reason(team, command):
    said(typed(team, "team-mode", "away"))
    assert refused(bash(team, command, "session-reviewer"))
    assert authorlib.keys(team.root) == []


def test_a_rule_that_is_off_gets_no_second_key(team):
    team.set_map(away={"merge": [], "off": ["A4"]})
    team.commit("A4 off")
    team.git("push", "-q", "origin", "HEAD:main")
    team.git("fetch", "-q", "origin")
    said(typed(team, "team-mode", "away"))
    assert refused(bash(team, KEY % ("A4", "yes"), "session-reviewer"), "the project map switches A4 off")
    assert bash(team, KEY % ("A6", "yes"), "session-reviewer").returncode == 0


def test_the_return_lists_what_was_decided_in_the_author_s_place(team):
    said(typed(team, "team-mode", "away"))
    bash(team, KEY % ("A4", "yes"), "session-reviewer")
    text = said(typed(team, "team-mode", "here"))
    assert "- D-325, A4 (a gap in the plan): the Reviewer: \"the plan leaves the day open\"" in text


def test_a_new_end_keeps_what_was_decided_since_the_hand_over(team):
    said(typed(team, "team-mode", "away"))
    authorlib.set_mode(team.root, dict(authorlib.raw_mode(team.root), since=int(time.time()) - 600))
    bash(team, KEY % ("A4", "yes"), "session-reviewer")
    since = authorlib.raw_mode(team.root)["since"]
    said(typed(team, "team-mode", "away 8h"))
    assert authorlib.raw_mode(team.root)["since"] == since
    assert "D-325" in said(typed(team, "team-mode", "here"))


# --- a reserved path while the author is away ---

MERGE = "gh pr merge 14 --auto --squash --match-head-commit " + HEAD


def open_for_away(project, *patterns):
    project.set_map(away={"merge": list(patterns), "off": []})
    project.commit("open for away")
    project.git("push", "-q", "origin", "HEAD:main")
    project.git("fetch", "-q", "origin")


def test_a_reserved_path_that_the_map_opens_merges_while_the_author_is_away(team):
    open_for_away(team, "data/**")
    pull_request(team, ["data/list.csv", "src/model.py"])
    assert refused(bash(team, MERGE, "session-coordinator"), "reserved"), "the author is here"
    said(typed(team, "team-mode", "away"))
    assert refused(bash(team, "gh pr merge 14 --auto --squash", "session-coordinator"), "--match-head-commit " + HEAD)
    assert refused(bash(team, MERGE[:-1] + "0", "session-coordinator"), "for exactly the commit")
    assert bash(team, MERGE, "session-coordinator").returncode == 0
    assert refused(bash(team, MERGE, "session-developer"), "No role merges a pull request")


@pytest.mark.parametrize("files", [["plan/research-plan.md"], ["data/list.csv", "plan/research-plan.md"]])
def test_a_reserved_path_that_the_map_does_not_open_waits(team, files):
    open_for_away(team, "data/**")
    pull_request(team, files)
    said(typed(team, "team-mode", "away"))
    assert refused(bash(team, MERGE, "session-coordinator"), "R2", "The author merges it")


def test_the_teams_own_rules_are_never_open_whatever_the_map_says(team):
    open_for_away(team, "**")
    pull_request(team, ["team/project.json"])
    said(typed(team, "team-mode", "away"))
    assert refused(bash(team, MERGE, "session-coordinator"), "R1", "The author merges it")


# --- /team-approve ---

def test_without_words_the_list_is_shown(team):
    text = said(typed(team, "team-approve"))
    assert "Waiting for the author:" in text and "/team-approve PR 14" in text


@pytest.mark.parametrize("words", ["PR 14", "pr14", "#14", "PR #14"])
def test_a_pull_request_is_merged_at_the_commit_that_is_there(team, words):
    pull_request(team, ["data/list.csv"])
    text = said(typed(team, "team-approve", words))
    assert "PR 14 \"A package\" at 0123456 (R5; data/list.csv): merged" in text
    assert merges(team) == ["pr merge 14 --squash --auto --match-head-commit " + HEAD]


def test_an_approval_before_the_checks_are_green_waits_for_github(team):
    pull_request(team, ["data/list.csv"], checks="", after="OPEN")
    assert "GitHub merges it once its checks are green, and a check is not green yet" in said(typed(team, "team-approve", "PR 14"))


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
    team.fake_gh({"pr view 12 --json headRefOid": HEAD, "pr view": "team/delegations.md\n",
                  "api repos/{owner}/{repo}/contents/team/delegations.md?ref=" + HEAD: text.replace("Status: proposed\n", "Status: in force\n")})
    assert bash(team, "gh pr merge 12 --auto --squash", "session-coordinator").returncode == 0
    team.fake_gh({"pr view 12 --json headRefOid": HEAD, "pr view": "team/delegations.md\n",
                  "api repos/{owner}/{repo}/contents/team/delegations.md?ref=" + HEAD:
                      text.replace("Status: proposed\n", "Status: in force\n").replace("the same code", "any code")})
    assert refused(bash(team, "gh pr merge 12 --auto --squash", "session-coordinator"), "G-1 is put in force")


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
    pull_request(team, ["data/list.csv"])
    assert refused(bash(team, READ, "session-A"), "no words of the author to read")
    text = said(typed(team, "team-approve", "the new package and the delegation"))
    assert "Nothing is approved yet" in text
    assert refused(bash(team, READ, "session-B"), "no words of the author to read"), "another session"
    assert bash(team, READ, "session-A").returncode == 0
    shown = team.tool("role.py", "approval-reading", "PR", "14", "G-1")
    assert shown.returncode == 0 and "PR 14 \"A package\" at commit 0123456 (R5)" in shown.stdout and "- G-1" in shown.stdout
    assert merges(team) == []
    assert refused(typed(team, "team-approve", "yes", session="session-B"), "no reading to confirm")
    assert refused(typed(team, "team-approve", "yes"), "no reading to confirm"), "the wrong session took it away"
    said(typed(team, "team-approve", "the new package and the delegation"))
    bash(team, READ, "session-A")
    text = said(typed(team, "team-approve", "yes"))
    assert "PR 14" in text and "G-1 is approved" in text and len(merges(team)) == 1


def test_a_reading_is_dropped_by_anything_else_and_by_a_change(team):
    pull_request(team, ["data/list.csv"])
    said(typed(team, "team-approve", "the new package"))
    bash(team, READ, "session-A")
    said(typed(team, "team-approve"))
    assert refused(typed(team, "team-approve", "yes"), "no reading to confirm")
    said(typed(team, "team-approve", "the new package"))
    bash(team, READ, "session-A")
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


def test_the_limit_that_was_typed_merges_itself_and_no_other(team):
    assert "the team's own" in said(typed(team, "team-worker-parallel"))
    assert refused(typed(team, "team-worker-parallel", "many"), "one whole number")
    assert "The Coordinator is told at its next turn" in said(typed(team, "team-worker-parallel", "3"))
    assert "write the entry now" in said(typed(team, "team-worker-parallel", "3", session="session-coordinator"))
    text = team.read("team/delegations.md")
    for number, wanted in ((3, 0), (4, 2)):
        team.fake_gh({"pr view 12 --json headRefOid": HEAD, "pr view": "team/delegations.md\n",
                      "api repos/{owner}/{repo}/contents/team/delegations.md?ref=" + HEAD: text + LIMIT % number})
        assert bash(team, "gh pr merge 12 --auto --squash", "session-coordinator").returncode == wanted, number


# --- /team-dashboard ---

@pytest.fixture
def page(team):
    """A team repository with a program in place of the page, reached through the author's own command."""
    home, top = team.base / "home", team.base / "the team"
    (top / "status" / "server").mkdir(parents=True)
    (top / "author" / "skills" / "team-dashboard").mkdir(parents=True)
    (top / "status" / "ui" / "dist").mkdir(parents=True)
    (top / "status" / "ui" / "dist" / "index.html").write_text("")
    (top / "status" / "server" / "background.py").write_text("")
    (top / "status" / "server" / "__main__.py").write_text(
        "import os, sys\nprint('ran', *sys.argv[1:])\nprint('http://127.0.0.1:8765/?k=secret') if 'start' in sys.argv else None\n"
        "sys.exit(1 if os.environ.get('PAGE_FAILS') in sys.argv else 0)\n")
    (home / ".claude" / "skills").mkdir(parents=True)
    (home / ".claude" / "skills" / "team-dashboard").symlink_to(top / "author" / "skills" / "team-dashboard")
    team.page_home, team.page_top = home, top
    return team


def dashboard(project, words="", session="session-developer", **env):
    payload = {"hook_event_name": "UserPromptExpansion", "expansion_type": "slash_command", "command_name": "team-dashboard",
               "command_args": words, "command_source": "userSettings", "session_id": session}
    return project.hook("author_command.py", payload, env=dict({"HOME": str(project.page_home)}, **env))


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
    (page.page_home / ".claude" / "skills" / "team-dashboard").unlink()
    assert refused(dashboard(page), "no link into the team repository")


# --- the line at the start of a turn ---

def line(project, session):
    done = project.hook("mode_line.py", {"hook_event_name": "UserPromptSubmit", "session_id": session})
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] if done.stdout else ""


def test_a_role_is_told_the_mode_at_each_turn_and_once_that_the_author_is_back(team):
    assert line(team, "session-developer") == ""
    said(typed(team, "team-mode", "away 8h"))
    assert "away since" in line(team, "session-developer") and "until" in line(team, "session-developer")
    assert line(team, "session-of-the-author") == ""
    said(typed(team, "team-mode", "here"))
    assert "The author is here again" in line(team, "session-developer")
    assert line(team, "session-developer") == ""


def test_the_coordinator_is_told_what_the_author_typed_elsewhere_until_it_is_entered(team):
    assert line(team, "session-coordinator") == ""
    said(typed(team, "team-approve", "G-1"))
    said(typed(team, "team-worker-parallel", "3"))
    text = line(team, "session-coordinator")
    assert "G-1 is approved: set its status to `in force`" in text and "limit of writing workers to 3" in text
    assert line(team, "session-developer") == ""
    team.write("team/delegations.md", team.read("team/delegations.md").replace("Status: proposed\n", "Status: in force\n") + LIMIT % 3)
    team.commit("entered")
    team.git("push", "-q", "origin", "HEAD:main")
    team.git("fetch", "-q", "origin")
    assert line(team, "session-coordinator") == ""


# --- the log ---

def entry(away="A4", key="Reviewer, yes: \"it is open\""):
    return ("\n### D-325 · 2026-12-01 · a day · class 3 · provisional\nTrigger: x\nDecision: option 1\nNot taken: option 2\n"
            "Evidence: the plan\nAway: %s\nSecond key: %s\n" % (away, key)).replace("Second key: \n", "")


@pytest.mark.parametrize("text, given, why", [
    (entry(), True, None), (entry(), False, "the Reviewer gave none for A4"), (entry(away="A3"), True, "none of the rules"),
    (entry(key=""), True, "names no second key")])
def test_an_entry_of_the_away_mode_rests_on_a_second_key_that_was_given(team, text, given, why):
    said(typed(team, "team-mode", "away"))
    if given:
        bash(team, KEY % ("A4", "yes"), "session-reviewer")
    team.write("plan/decision-log.md", team.read("plan/decision-log.md").rstrip("\n") + "\n" + text)
    output = team.tool("check.py").stdout
    if why:
        assert why in output
    else:
        assert "rights check 2" not in output and "await the author's mark" in output and "D-325" in output
