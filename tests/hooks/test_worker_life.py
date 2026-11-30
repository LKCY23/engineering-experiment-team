"""The life of a worker (design, Section 5.7; D-42 and D-43).

The scheduling rule at the start of a writing worker, the record and the rules at its birth, the
check at its end, the list of a session's workers, and the leave check that reads the records.
"""
import json
import sys

import pytest

import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402

BRANCH = "s1/t3-work"


def working(project, workers=None, decision=None, owner="developer"):
    """A task in work: the owner's worktree on the task's branch, the brief committed, the role set."""
    project.add_task("S1-T3", owner=owner)
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    tree = project.worktree("wt-s1-t3", project.branch_of("S1-T3"))
    text = project.brief("S1-T3", owner=owner)
    for field, value in (("workers", workers), ("workers_decision", decision)):
        if value is not None:
            text = text.replace("\nmay_write:", "\n%s: %s\nmay_write:" % (field, value), 1)
    project.write("team/tasks/S1-T3/brief.md", text, tree)
    project.commit("S1-T3: brief", tree)
    teamlib.write_marker(tree, "session-1", "developer", "S1-T3")
    return tree


def start(project, tree, isolation="worktree", kind="developer", **fields):
    tool_input = {"description": "a piece", "prompt": "do it", "subagent_type": kind}
    if isolation:
        tool_input["isolation"] = isolation
    return project.hook("worker_guard.py", dict({"tool_name": "Agent", "tool_input": tool_input}, **fields), cwd=tree)


def life(project, event, folder, agent="a1", kind="developer", **fields):
    payload = dict({"hook_event_name": event, "agent_id": agent, "agent_type": kind}, **fields)
    return project.hook("worker_life.py", payload, cwd=folder)


def made_by_claude_code(project, agent="a1"):
    """The worktree Claude Code makes for a worker: beside the session's, on its own branch, from the default branch."""
    return project.worktree("agent-" + agent, "worktree-agent-" + agent)


def born(project, tree, agent="a1"):
    own = made_by_claude_code(project, agent)
    done = life(project, "SubagentStart", own, agent)
    assert done.returncode == 0, done.stderr
    return own, json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]


def allowed(done):
    assert done.returncode == 0, done.stderr
    return True


def refused(done, *said):
    assert done.returncode == 2, "allowed, but must be refused"
    for words in said:
        assert words in done.stderr, done.stderr
    return True


# --- the scheduling rule: no parallel work unless the brief turns it on ---

def test_a_writing_worker_is_refused_where_the_brief_allows_none(project):
    tree = working(project)
    assert refused(start(project, tree), "a writing worker", "the brief of S1-T3 allows no writing worker",
                   "Do the piece in your session", "tell the Coordinator")
    assert allowed(start(project, tree, isolation=None)), "a worker that reads or checks is not parallel work"
    assert allowed(start(project, tree, isolation=None, kind="Explore"))


def test_the_brief_turns_writing_workers_on_and_counts_them(project):
    tree = working(project, workers=1)
    assert allowed(start(project, tree))
    own, _ = born(project, tree)
    assert refused(start(project, tree), "allows 1 writing worker, and 1 is not ended", "check.py --workers")
    project.write("src/piece.py", "P = 1\n", own)
    project.commit("S1-T3: a piece", own)
    assert life(project, "SubagentStop", own, last_assistant_message="done").stdout == ""
    assert allowed(start(project, tree)), "the first has ended"


def test_a_writing_worker_starts_from_committed_work(project):
    tree = working(project, workers=1)
    project.write("src/model.py", "VALUE = 9\n", tree)
    assert refused(start(project, tree), "uncommitted changes", "Commit your work first", "src/model.py")
    project.write(".scratch/try.txt", "x\n", tree)
    project.commit("S1-T3: work", tree)
    assert allowed(start(project, tree)), "what git ignores is no change of the task"


def test_a_file_that_git_does_not_track_yet_is_uncommitted_work(project):
    tree = working(project, workers=1)
    project.write("src/new_piece.py", "NEW = 1\n", tree)
    assert refused(start(project, tree), "uncommitted changes", "new files as well", "?? src/new_piece.py")
    project.commit("S1-T3: a new piece", tree)
    project.write(".claude/worktrees/agent-x/src/model.py", "VALUE = 1\n", tree)
    assert allowed(start(project, tree)), "a worker's worktree is no work of the session, ignored by git or not"


def test_two_starts_at_once_do_not_both_take_the_last_place(project):
    """A session may start several workers in one step: each start is counted before its worker is recorded."""
    tree = working(project, workers=1)
    assert allowed(start(project, tree))
    assert refused(start(project, tree), "allows 1 writing worker, and 1 is not ended, 1 of them just being started")
    own, _ = born(project, tree)
    assert not teamlib.starts_passed(tree, "S1-T3"), "the start that was passed is this worker now"
    assert refused(start(project, tree), "allows 1 writing worker, and 1 is not ended (")
    life(project, "SubagentStop", own, last_assistant_message="done")
    assert allowed(start(project, tree))


def test_six_starts_in_the_same_moment_take_the_two_places_of_the_brief(project):
    from concurrent.futures import ThreadPoolExecutor
    tree = working(project, workers=2)
    with ThreadPoolExecutor(6) as pool:
        codes = sorted(done.returncode for done in pool.map(lambda _: start(project, tree), range(6)))
    assert codes == [0, 0, 2, 2, 2, 2]


def test_a_start_that_was_passed_and_never_came_is_forgotten(project):
    tree = working(project, workers=1)
    assert allowed(start(project, tree))
    passed, = teamlib.starts_passed(tree, "S1-T3")
    passed.write_text(json.dumps(dict(json.loads(passed.read_text()), at=0)))
    assert allowed(start(project, tree)), "such as a start the author did not permit"


def test_above_the_limit_the_brief_names_the_author_s_decision(project):
    tree = working(project, workers=3)
    assert refused(start(project, tree), "asks for 3 writing workers, above the limit of 2 (the team's own)",
                   "the author decides", "`workers_decision`")


def test_above_the_limit_with_the_log_entry_of_the_author_s_decision(project):
    """An entry of the log counts only if it is the author's decision on this task, not any entry that exists."""
    tree = working(project, workers=3, decision="D-7")
    assert refused(start(project, tree), "above the limit of 2", "the decision log holds no entry D-7")
    records = project.worktree("records", "records")
    log = project.read("plan/decision-log.md", records)
    entry = "\n### D-7 · 2026-12-02 · %s · class %d · decided\nDecision:   three at once\n%s"
    author = "Author:     \"three is fine\"\n"
    for about, kind, field, said in (
            ("the tolerance of the alignment", 3, author, "does not name the task S1-T3"),
            ("three writing workers for S1-T31", 3, author, "does not name the task S1-T3"),
            ("three writing workers for S1-T3", 2, author, "is not a decision of the author"),
            ("three writing workers for S1-T3", 3, "Delegation: G-2\n", "is not a decision of the author")):
        project.write("plan/decision-log.md", log + entry % (about, kind, field), records)
        project.commit("Records: D-7", records)
        assert refused(start(project, tree), "above the limit of 2", "D-7, which the brief names", said)
    project.write("plan/decision-log.md", log + entry % ("three writing workers for S1-T3", 3, author), records)
    project.commit("Records: D-7", records)
    assert allowed(start(project, tree)), "the Coordinator's commit on `records` is enough: no merge and no fetch"


def test_above_the_limit_a_task_s_own_branch_does_not_vouch_for_its_workers(project):
    """The log is read where the Coordinator keeps it. An entry that only the task's branch holds is nobody's record."""
    tree = working(project, workers=3, decision="D-7")
    entry = ("\n### D-7 · 2026-12-02 · three writing workers for S1-T3 · class 3 · decided\nDecision:   three at once\n"
             "Author:     \"three is fine\"\n")
    project.write("plan/decision-log.md", project.read("plan/decision-log.md", tree) + entry, tree)
    project.commit("S1-T3: an entry of my own", tree)
    assert refused(start(project, tree), "the decision log holds no entry D-7, on the default branch or on the branch `records`")
    project.write("plan/decision-log.md", project.read("plan/decision-log.md") + entry)
    project.commit("Records: D-7")
    project.git("push", "-q", "origin", "main")
    project.git("fetch", "-q", "origin", cwd=tree)
    assert allowed(start(project, tree)), "merged into the default branch, it counts as well"


def test_above_the_limit_in_a_project_that_keeps_its_own_form_of_log(project):
    """There the team cannot tell the author's entry from another, so no entry passes: the author raises the limit."""
    tree = working(project, workers=3, decision="D-7")
    pmap = json.loads(project.read("team/project.json", tree))
    project.write("team/project.json", json.dumps(dict(pmap, decision_log_form="tags"), indent=2) + "\n", tree)
    log = project.read("plan/decision-log.md", tree)
    project.write("plan/decision-log.md", log + "\nD-7 · author · three workers for S1-T3\n", tree)
    project.commit("Records: D-7", tree)
    assert refused(start(project, tree), "above the limit of 2", "keeps its own form of decision log",
                   "`/team-worker-parallel <number>`")


def test_the_limit_is_the_delegation_in_force_on_the_default_branch(project):
    entry = ("\n## G-4 · Parallel writing workers\nKind of decision: how many writing workers one task may use\n"
             "Who decides:      Coordinator\nBounds:           the brief names the pieces\nLimit:            0\n"
             "Told:             at the close of the stage\nGiven:            2026-12-01, \"/team-worker-parallel 0\"\n"
             "Status:           %s\n")
    project.write("team/delegations.md", project.read("team/delegations.md") + entry % "in force")
    project.commit("Records: G-4")
    project.git("push", "-q", "origin", "main")
    tree = working(project, workers=1)
    assert teamlib.worker_limit(tree, teamlib.ProjectMap.load(tree)) == (0, "G-4")
    assert refused(start(project, tree), "above the limit of 0 (delegation G-4)")
    project.write("team/delegations.md", project.read("team/delegations.md", tree).replace("Limit:            0", "Limit:            5"), tree)
    project.commit("S1-T3: a wider limit of my own", tree)
    assert refused(start(project, tree), "above the limit of 0"), "a branch does not widen its own limit"


def test_a_delegation_that_is_proposed_or_withdrawn_sets_no_limit(project):
    for status in ("proposed", "withdrawn on 2026-12-02"):
        text = "## G-4 · Parallel writing workers\nLimit:            0\nStatus:           %s\n" % status
        assert [entry["fields"].get("Limit") for entry in teamlib.delegations(text).values()] == ["0"]
    tree = working(project, workers=2)
    assert teamlib.worker_limit(tree, teamlib.ProjectMap.load(tree)) == (2, None)
    assert allowed(start(project, tree))


def test_only_the_owner_of_a_task_uses_writing_workers_for_it(project):
    tree = working(project, workers=2)
    teamlib.write_marker(tree, "session-R", "reviewer", "S1-T3")
    assert refused(start(project, tree, kind="reviewer", session_id="session-R"), "only the owner of S1-T3, the developer")
    teamlib.write_marker(tree, "session-C", "coordinator", "records")
    assert refused(start(project, tree, kind="coordinator", session_id="session-C"), "holds no task with a brief")


# --- the birth: a record, the branch, the rules ---

def test_a_writing_worker_is_put_on_its_branch_and_told_so(project):
    tree = working(project, workers=2)
    own, rules = born(project, tree)
    assert teamlib.git(own, "symbolic-ref", "--short", "HEAD") == BRANCH + "-w1", "the hook made the branch"
    assert teamlib.git(own, "rev-parse", "HEAD") == teamlib.git(tree, "rev-parse", "HEAD"), "cut from the task's branch"
    assert "You are a worker of the developer, on task S1-T3" in rules and "Do not run `role.py`" in rules
    assert "on the branch `%s-w1`, cut from `%s`. It is ready" % (BRANCH, BRANCH) in rules
    assert "Commit your work on that branch before you end" in rules and "You start no worker" in rules
    record = teamlib.read_worker(tree, "a1")
    assert (record["role"], record["task"], record["branch"], record["on_branch"]) == ("developer", "S1-T3", BRANCH + "-w1", True)
    assert record["worktree"] == str(own) and record["folder"] == str(tree) and record["runs"] == 1
    second, rules = born(project, tree, "a2")
    assert teamlib.git(second, "symbolic-ref", "--short", "HEAD") == BRANCH + "-w2" and "-w2`" in rules
    assert project.git("status", "--porcelain", cwd=tree) == "", "a record is never a change to the repository"


def test_a_worker_in_its_session_s_folder_is_told_that_it_changes_nothing(project):
    tree = working(project)
    rules = json.loads(life(project, "SubagentStart", tree).stdout)["hookSpecificOutput"]["additionalContext"]
    assert "You change no file of the project there, only what lies under `.scratch/`" in rules
    assert "git switch -c" not in rules and "on the branch" not in rules and "Commit" not in rules
    assert teamlib.read_worker(tree, "a1")["worktree"] is None


def test_nothing_is_recorded_outside_the_team_or_for_a_worker_the_guards_refuse(project):
    tree = working(project)
    assert life(project, "SubagentStart", tree, session_id="session-none").stdout == ""
    assert life(project, "SubagentStart", tree, agent="a9", kind="reviewer").stdout == "", "another role's kind"
    assert teamlib.read_worker(tree, "a9") is None and teamlib.workers_of(tree) == []
    assert project.hook("worker_life.py", {"hook_event_name": "SubagentStart"}, cwd=tree).stdout == "", "no worker at all"


# --- the end: the last message, what git shows, one send-back ---

def test_a_worker_that_would_leave_work_uncommitted_is_sent_back_once(project):
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.write("src/piece.py", "P = 1\n", own)
    done = life(project, "SubagentStop", own, last_assistant_message="I wrote the piece.")
    answer = json.loads(done.stdout)
    assert answer["decision"] == "block" and "src/piece.py" in answer["reason"] and BRANCH + "-w1" in answer["reason"]
    assert teamlib.read_worker(tree, "a1")["ended"] is None
    again = life(project, "SubagentStop", own, last_assistant_message="I could not commit it.")
    assert again.stdout == "", "once for each run, also where Claude Code does not say that it was sent back"
    record = teamlib.read_worker(tree, "a1")
    assert record["ended"] and record["state"]["unsaved"] == ["?? src/piece.py"]
    report = teamlib.worker_report(tree, "a1").read_text()
    assert "I wrote the piece." in report and "I could not commit it." in report


def test_a_worker_on_another_branch_is_sent_to_its_own_which_exists(project):
    """The team makes the worker's branch at its start, so `git switch -c` would fail on it."""
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.git("switch", "-q", "-c", "s1/t3-other", cwd=own)
    project.write("src/piece.py", "P = 1\n", own)
    project.commit("S1-T3: a piece", own)
    reason = json.loads(life(project, "SubagentStop", own, last_assistant_message="Done.").stdout)["reason"]
    assert "Your work is on the branch `s1/t3-other`, and your session looks for it on `%s-w1`, which exists" % BRANCH in reason
    assert "`git switch %s-w1`, and `git merge s1/t3-other`" % BRANCH in reason and "switch -c" not in reason
    project.git("switch", "-q", BRANCH + "-w1", cwd=own)  # what it says works
    project.git("merge", "-q", "--no-edit", "s1/t3-other", cwd=own)
    assert life(project, "SubagentStop", own, last_assistant_message="Done, on my branch.").stdout == ""
    assert teamlib.read_worker(tree, "a1")["state"]["branch"] == BRANCH + "-w1"


def as_the_worker(project, own, command, agent="a1"):
    """The command guard's answer to a call of the worker: the steps of a message are to be ones that it may run."""
    return project.hook("command_guard.py", {"tool_name": "Bash", "tool_input": {"command": command}, "agent_id": agent,
                                             "agent_type": "developer"}, cwd=own)


@pytest.mark.parametrize("committed", [False, True])
def test_a_worker_on_no_branch_is_sent_to_its_own_with_the_commit_it_then_has(project, committed):
    """On no branch the last commit has only its id for a name, and the commit that the hook sees is the one from
    before the worker commits: the steps take the id after the commit, and the work reaches the worker's branch."""
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.git("switch", "-q", "--detach", cwd=own)
    project.write("src/piece.py", "P = 1\n", own)
    seen = project.commit("S1-T3: a piece", own) if committed else project.git("rev-parse", "HEAD", cwd=own)
    reason = json.loads(life(project, "SubagentStop", own, last_assistant_message="Done.").stdout)["reason"]
    assert "Your work is on no branch, and your session looks for it on `%s-w1`, which exists" % BRANCH in reason
    assert "`git rev-parse HEAD`, which prints the id of your last commit; `git switch %s-w1`; and `git merge <that id>`" \
        % BRANCH in reason
    assert seen[:12] not in reason and "switch -c" not in reason, "no id that a commit of the worker leaves behind"
    # The steps, to their end, each one a call that the command guard lets a worker run.
    if not committed:
        assert allowed(as_the_worker(project, own, "git add src/piece.py"))
        assert allowed(as_the_worker(project, own, "git commit -m 'S1-T3: a piece'"))
        project.commit("S1-T3: a piece", own)
    assert allowed(as_the_worker(project, own, "git rev-parse HEAD"))
    last = project.git("rev-parse", "HEAD", cwd=own)
    assert allowed(as_the_worker(project, own, "git switch %s-w1" % BRANCH))
    project.git("switch", "-q", BRANCH + "-w1", cwd=own)
    assert allowed(as_the_worker(project, own, "git merge " + last))
    project.git("merge", "-q", "--no-edit", last, cwd=own)
    assert project.git("show", "%s-w1:src/piece.py" % BRANCH, cwd=own) == "P = 1", "the work is on the worker's branch"
    assert life(project, "SubagentStop", own, last_assistant_message="Done, on my branch.").stdout == ""
    record = teamlib.read_worker(tree, "a1")
    assert record["ended"] and record["state"] == {"branch": BRANCH + "-w1", "head": last, "unsaved": []}


def test_a_worker_whose_branch_was_never_made_is_told_to_make_it(project):
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.git("switch", "-q", "worktree-agent-a1", cwd=own)
    project.git("branch", "-q", "-D", BRANCH + "-w1", cwd=own)
    project.write("src/piece.py", "P = 1\n", own)
    reason = json.loads(life(project, "SubagentStop", own, last_assistant_message="Done.").stdout)["reason"]
    assert "Run, as a call of its own: `git switch -c %s-w1`" % BRANCH in reason and "which exists" not in reason


def test_a_worker_whose_work_is_committed_ends_and_its_state_is_on_record(project):
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.write("src/piece.py", "P = 1\n", own)
    head = project.commit("S1-T3: a piece", own)
    assert life(project, "SubagentStop", own, last_assistant_message="Done, on %s." % BRANCH).stdout == ""
    record = teamlib.read_worker(tree, "a1")
    assert record["ended"] and record["state"] == {"branch": BRANCH + "-w1", "head": head, "unsaved": []}


def test_a_worker_that_is_taken_up_again_keeps_its_record(project):
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    life(project, "SubagentStop", own, last_assistant_message="first")
    rules = json.loads(life(project, "SubagentStart", own).stdout)["hookSpecificOutput"]["additionalContext"]
    record = teamlib.read_worker(tree, "a1")
    assert record["runs"] == 2 and record["ended"] is None and record["branch"] == BRANCH + "-w1" and BRANCH + "-w1" in rules
    assert len(teamlib.workers_of(tree)) == 1


def hand_back(project, folder, message, agent="a1"):
    return project.hook("worker_life.py", {"hook_event_name": "PreToolUse", "tool_name": "SubagentHandback",
                                           "tool_input": {"message": message}, "agent_id": agent,
                                           "agent_type": "developer"}, cwd=folder)


def test_in_the_app_a_worker_is_sent_back_at_its_hand_back_and_its_report_is_kept(project):
    """Tried in the desktop app: the hand-back ends the run, and SubagentStop comes after it, too late to ask anything."""
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.write("src/piece.py", "P = 1\n", own)
    refused_once = hand_back(project, own, "I wrote the piece.")
    assert refused_once.returncode == 2 and "src/piece.py" in refused_once.stderr and BRANCH + "-w1" in refused_once.stderr
    assert teamlib.read_worker(tree, "a1")["ended"] is None
    project.commit("S1-T3: a piece", own)
    done = hand_back(project, own, "Committed on the branch.")
    assert done.returncode == 0, done.stderr
    record = teamlib.read_worker(tree, "a1")
    assert record["ended"] and record["state"]["unsaved"] == []
    report = teamlib.worker_report(tree, "a1").read_text()
    assert "I wrote the piece." in report and "Committed on the branch." in report and "the report handed back" in report
    after = life(project, "SubagentStop", own, last_assistant_message="")
    assert after.stdout == "" and teamlib.read_worker(tree, "a1")["ended"] == record["ended"], "what follows the hand-back changes nothing"


def test_a_worker_that_cannot_commit_hands_back_at_the_second_call_and_is_on_record_as_ended(project):
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.write("src/piece.py", "P = 1\n", own)
    assert hand_back(project, own, "first").returncode == 2
    assert hand_back(project, own, "I could not commit: the call was refused.").returncode == 0, "once for each run"
    record = teamlib.read_worker(tree, "a1")
    assert record["ended"] and record["state"]["unsaved"] == ["?? src/piece.py"]
    assert allowed(start(project, tree)) is True, "it no longer counts as running"


def test_a_stop_that_was_sent_back_and_then_a_hand_back(project):
    """The order seen in the app when a worker first ends with a plain message."""
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.write("src/piece.py", "P = 1\n", own)
    assert json.loads(life(project, "SubagentStop", own, last_assistant_message="plain").stdout)["decision"] == "block"
    assert hand_back(project, own, "the whole report").returncode == 0
    assert teamlib.read_worker(tree, "a1")["ended"]
    assert "the whole report" in teamlib.worker_report(tree, "a1").read_text()


def test_a_reading_worker_s_report_is_kept_at_its_hand_back(project):
    tree = working(project)
    life(project, "SubagentStart", tree)
    assert hand_back(project, tree, "Nothing found.").returncode == 0
    assert teamlib.read_worker(tree, "a1")["ended"] and "Nothing found." in teamlib.worker_report(tree, "a1").read_text()


def test_the_hook_never_stands_in_the_way(project, tmp_path):
    assert project.hook("worker_life.py", {"hook_event_name": "SubagentStop", "agent_id": "a1"}, cwd=tmp_path).returncode == 0
    tree = working(project)
    teamlib.worker_dir(tree).parent.mkdir(parents=True, exist_ok=True)
    teamlib.worker_dir(tree).write_text("not a folder")
    done = life(project, "SubagentStart", tree)
    assert done.returncode == 0 and "nothing was recorded" in done.stderr


# --- the list of a session's workers, and the leave check ---

def test_the_list_names_each_worker_what_it_left_and_the_commands_to_close_it(project):
    tree = working(project, workers=2)
    own, _ = born(project, tree)
    project.write("src/piece.py", "P = 1\n", own)
    project.commit("S1-T3: a piece", own)
    life(project, "SubagentStop", own, last_assistant_message="Done.")
    done = project.tool("check.py", "--workers", cwd=tree)
    assert done.returncode == 0, done.stderr
    out = done.stdout
    assert "started: 1" in out and "The limit of writing workers that one task may use at once: 2 (the team's own" in out
    assert "on %s-w1, no uncommitted file" % BRANCH in out and "1 commits on %s-w1 not merged into this checkout" % BRANCH in out
    for command in ("git merge --no-edit %s-w1" % BRANCH, "git worktree remove %s" % own, "git branch -d %s-w1" % BRANCH,
                    "git branch -d worktree-agent-a1"):
        assert command in out, command
    assert "report    kept by the team: python3 .claude/team/check.py --workers a1" in out
    given_up = out.split("Or, where you have given this attempt up: do not merge it.")[1]
    assert "name the attempt in your next report" in given_up and "git merge" not in given_up
    for command in ("git worktree remove %s" % own, "git branch -D %s-w1" % BRANCH, "git branch -d worktree-agent-a1"):
        assert command in given_up, command
    project.git("merge", "-q", "--no-edit", BRANCH + "-w1", cwd=tree)
    merged = project.tool("check.py", "--workers", cwd=tree).stdout
    assert "given this attempt up" not in merged and "git branch -d %s-w1" % BRANCH in merged, "nothing is left to give up"


def test_a_locked_worktree_is_left_as_it_is_and_named_to_the_coordinator(project):
    """git removes no locked worktree without force, so the list prints no command that would fail."""
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.write("src/piece.py", "P = 1\n", own)
    project.commit("S1-T3: a piece", own)
    life(project, "SubagentStop", own, last_assistant_message="Done.")
    project.git("worktree", "lock", str(own))
    out = project.tool("check.py", "--workers", cwd=tree).stdout
    assert "locked by Claude Code" in out and "git merge --no-edit %s-w1" % BRANCH in out
    assert "leave the worktree and its branch as they are, and name them to the Coordinator" in out
    assert "git worktree remove" not in out and "git branch -" not in out
    project.git("worktree", "unlock", str(own))
    assert "git worktree remove %s" % own in project.tool("check.py", "--workers", cwd=tree).stdout
    assert teamlib.MARKER_FOLDER not in out, "no command of a session may name the folder the report lies in"


def test_the_check_tool_prints_the_report_that_the_team_kept_of_a_worker(project):
    """The file lies beside the role markers, where the command guard lets no command of a session look."""
    tree = working(project, workers=2)
    for agent, said in (("a1b2c3", "The first piece is on its branch."), ("a1ffff", "The second piece is done.")):
        own, _ = born(project, tree, agent)
        life(project, "SubagentStop", own, agent, last_assistant_message=said)
    done = project.tool("check.py", "--workers", "a1b2c3", cwd=tree)
    assert done.returncode == 0 and "The first piece is on its branch." in done.stdout and "second" not in done.stdout
    assert "--- run 1, the last message, " in done.stdout
    short = project.tool("check.py", "--workers", "a1f", cwd=tree)
    assert short.returncode == 0 and "The second piece is done." in short.stdout, "the start of an id is enough"
    both = project.tool("check.py", "--workers", "a1", cwd=tree)
    assert both.returncode == 2 and "2 workers have an id that begins with 'a1'" in both.stderr
    none = project.tool("check.py", "--workers", "zz", cwd=tree)
    assert none.returncode == 2 and "`check.py --workers` lists the workers" in none.stderr
    assert project.tool("check.py", "--workers", "a1b2c3", cwd=project.root).returncode == 2, "another worktree's session"


def test_a_worker_that_said_nothing_has_no_kept_report(project):
    tree = working(project, workers=1)
    born(project, tree)
    done = project.tool("check.py", "--workers", "a1", cwd=tree)
    assert done.returncode == 2 and "the team kept no report of the worker a1" in done.stderr


def test_the_leave_check_reads_the_records_whatever_a_worker_called_its_branch(project):
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.git("switch", "-q", "-c", "a-name-of-its-own", cwd=own)
    project.write("src/piece.py", "P = 1\n", own)

    def check_5():
        out = project.tool("check.py", "--leave", "--lessons-sent", cwd=tree).stdout
        return [line.strip() for line in out.split("\n")
                if line.strip().startswith(("the worker ", "the worktree ")) and ("a1" in line or "-w1" in line)]

    lines = check_5()
    assert len(lines) == 2, lines
    assert "the worker a1 still has its worktree" in lines[0] and "a-name-of-its-own, with 1 uncommitted files" in lines[0]
    assert lines[1] == "the worker branch %s-w1 is still there" % BRANCH, "the branch the hook made, which the worker left"
    project.commit("a piece", own)
    assert any("left 1 commits on the branch a-name-of-its-own" in line for line in check_5())
    project.git("merge", "-q", "--no-edit", "a-name-of-its-own", cwd=tree)
    project.git("worktree", "remove", str(own))
    for name in ("a-name-of-its-own", BRANCH + "-w1", "worktree-agent-a1"):
        project.git("branch", "-D", name)
    assert check_5() == []


def test_a_worker_s_worktree_that_is_on_no_record_is_still_seen(project):
    tree = working(project)
    made_by_claude_code(project, "a7")
    out = project.tool("check.py", "--leave", "--lessons-sent", cwd=tree).stdout
    assert "agent-a7, which Claude Code made for a worker, is on no record" in out
    assert "on the branch worktree-agent-a7, with no uncommitted file" in out
