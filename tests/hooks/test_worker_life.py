"""The life of a worker (design, Section 5.7; D-42 and D-43).

The scheduling rule at the start of a writing worker, the record and the rules at its birth, the
check at its end, the list of a session's workers, and the leave check that reads the records.
"""
import json
import sys

import pytest

import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402
import teamlib  # noqa: E402

BRANCH = "s1/t3-work"


def working(project, workers=None, owner="developer", parallel=None):
    """A task in work: the owner's worktree on the task's branch, the brief committed, the role set."""
    project.add_task("S1-T3", owner=owner)
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    tree = project.worktree("wt-s1-t3", project.branch_of("S1-T3"))
    text = project.brief("S1-T3", owner=owner)
    if workers is not None:
        text = text.replace("\nmay_write:", "\nworkers: %s\nmay_write:" % workers, 1)
    if parallel is not None:
        text = text.rstrip("\n") + "\n\nParallel: %s\n" % parallel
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


def test_starts_are_counted_by_the_workers_on_record(project):
    """No lock and no file for each start: two started in the same step may both pass, and the listing shows them."""
    tree = working(project, workers=1)
    assert allowed(start(project, tree)) and allowed(start(project, tree))
    own, _ = born(project, tree)
    assert refused(start(project, tree), "allows 1 writing worker, and 1 is not ended (")
    life(project, "SubagentStop", own, last_assistant_message="done")
    assert allowed(start(project, tree))
    assert not list(teamlib.worker_dir(tree).glob("*.starting")) and not (teamlib.worker_dir(tree) / "lock").exists()


def test_two_workers_born_at_once_take_two_branches(project):
    from concurrent.futures import ThreadPoolExecutor
    tree = working(project, workers=2)
    trees = {agent: made_by_claude_code(project, agent) for agent in ("a1", "a2")}
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda agent: life(project, "SubagentStart", trees[agent], agent).returncode, trees))
    assert codes == [0, 0]
    branches = sorted(teamlib.git(own, "symbolic-ref", "--short", "HEAD") for own in trees.values())
    assert branches == [BRANCH + "-w1", BRANCH + "-w2"]
    assert all(teamlib.read_worker(tree, agent)["on_branch"] for agent in trees)


def test_above_the_limit_only_the_author_raises_it(project):
    tree = working(project, workers=3)
    assert refused(start(project, tree), "names 3 writing workers, above the limit of 2 of the team's own",
                   "Only the author raises it, by typing `/team-worker-parallel 3`", "tell the Coordinator")
    authorlib.set_workers(tree, 3, "/team-worker-parallel 3")
    assert allowed(start(project, tree)), "it holds the moment it is typed: no entry, no pull request, no merge"


def test_the_limit_is_the_author_s_record_and_a_branch_has_no_say(project):
    tree = working(project, workers=1)
    assert teamlib.worker_limit(tree) == (2, None)
    authorlib.set_workers(tree, 0, "/team-worker-parallel 0")
    limit, since = teamlib.worker_limit(tree)
    assert limit == 0 and since
    assert refused(start(project, tree), "above the limit of 0 that the author set")
    entry = "\n## G-4 · Parallel writing workers\nLimit:            5\nStatus:           in force\n"
    project.write("team/delegations.md", project.read("team/delegations.md", tree) + entry, tree)
    project.commit("S1-T3: a wider limit of my own", tree)
    assert refused(start(project, tree), "above the limit of 0"), "a delegation entry sets no limit any more"


@pytest.mark.parametrize("data", ['{"limit": -1}', '{"limit": true}', '{"limit": "3"}', "not json", "[3]"])
def test_a_record_that_cannot_be_read_is_the_team_s_own_limit(project, data):
    tree = working(project)
    folder = teamlib.common_dir(tree) / teamlib.AUTHOR_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    (folder / teamlib.LIMIT_FILE).write_text(data)
    assert teamlib.worker_limit(tree) == (2, None)


def test_a_raised_build_has_its_one_worker_whatever_the_limit(project):
    tree = working(project, workers=1, parallel='rule E1: the second "changes requested" of S1-T3 raises the build')
    authorlib.set_workers(tree, 0, "/team-worker-parallel 0")
    assert allowed(start(project, tree)), "a raised build is no parallel work"


@pytest.mark.parametrize("workers, parallel", [(2, "rule E1, and a second piece"), (1, "two pieces: src/a and src/b; rule E12")])
def test_only_one_raised_build_passes_a_limit_of_0(project, workers, parallel):
    tree = working(project, workers=workers, parallel=parallel)
    authorlib.set_workers(tree, 0, "/team-worker-parallel 0")
    assert refused(start(project, tree), "above the limit of 0")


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


# --- the end: the report and what git shows; nothing is refused ---

def test_a_worker_that_leaves_work_uncommitted_ends_and_it_is_on_record(project):
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.write("src/piece.py", "P = 1\n", own)
    done = life(project, "SubagentStop", own, last_assistant_message="I wrote the piece.")
    assert done.returncode == 0 and done.stdout == "", "the worker is not sent back"
    record = teamlib.read_worker(tree, "a1")
    assert record["ended"] and record["state"]["unsaved"] == ["?? src/piece.py"]
    assert "I wrote the piece." in teamlib.worker_report(tree, "a1").read_text()
    assert allowed(start(project, tree)), "it no longer counts as running"


def test_a_worker_on_another_branch_ends_and_its_branch_is_on_record(project):
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.git("switch", "-q", "-c", "s1/t3-other", cwd=own)
    project.write("src/piece.py", "P = 1\n", own)
    project.commit("S1-T3: a piece", own)
    assert life(project, "SubagentStop", own, last_assistant_message="Done.").stdout == ""
    assert teamlib.read_worker(tree, "a1")["state"]["branch"] == "s1/t3-other"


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


def test_in_the_app_the_report_is_kept_at_the_hand_back_which_is_never_refused(project):
    """Tried in the desktop app: the hand-back ends the run, and SubagentStop comes after it with an empty last message."""
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.write("src/piece.py", "P = 1\n", own)
    done = hand_back(project, own, "I wrote the piece, and could not commit it.")
    assert done.returncode == 0 and done.stderr == "", done.stderr
    record = teamlib.read_worker(tree, "a1")
    assert record["ended"] and record["state"]["unsaved"] == ["?? src/piece.py"]
    report = teamlib.worker_report(tree, "a1").read_text()
    assert "could not commit it." in report and "the report handed back" in report
    after = life(project, "SubagentStop", own, last_assistant_message="")
    assert after.stdout == "" and teamlib.read_worker(tree, "a1")["ended"] == record["ended"], "what follows the hand-back changes nothing"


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
    assert "started: 1" in out and "may use at once for parallel pieces: 2 (the team's own" in out
    assert "rule E1 raised has one whatever the limit" in out
    assert "on %s-w1, no uncommitted file" % BRANCH in out and "1 commits on %s-w1 not merged into this checkout" % BRANCH in out
    for command in ("git merge --no-edit %s-w1" % BRANCH, "git worktree remove %s" % own, "git branch -d %s-w1" % BRANCH,
                    "git branch -d worktree-agent-a1"):
        assert command in out, command
    assert "report    kept by the team: python3 .claude/team/check.py --workers a1" in out
    given_up = out.split("Or, where you have given this attempt up: do not merge it,")[1]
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


def test_a_locked_worktree_that_loses_nothing_does_not_hold_the_leave_check(project):
    """The list says to leave it, so the leave check does not fail on it where its work is merged and nothing is open."""
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.write("src/piece.py", "P = 1\n", own)
    project.commit("S1-T3: a piece", own)
    life(project, "SubagentStop", own, last_assistant_message="Done.")
    project.git("worktree", "lock", str(own))

    def leave():
        return project.tool("check.py", "--leave", "--lessons-sent", cwd=tree).stdout

    assert "the worker a1 still has its worktree" in leave(), "not merged yet: something would be lost"
    project.git("merge", "-q", "--no-edit", BRANCH + "-w1", cwd=tree)
    out = leave()
    assert "check 5: the worker a1 still has its worktree %s, which Claude Code holds locked" % own in out
    assert "name it to the Coordinator, who names it to the author" in out
    assert not [line for line in out.split("\n") if line.strip().startswith("the worker a1")], out
    project.write("src/piece.py", "P = 2\n", own)
    assert "the worker a1 still has its worktree" in leave() and "1 uncommitted files" in leave(), "uncommitted: it fails"


def test_the_list_prints_how_to_commit_or_to_discard_what_a_worker_left(project):
    tree = working(project, workers=1)
    own, _ = born(project, tree)
    project.write("src/piece.py", "P = 1\n", own)
    life(project, "SubagentStop", own, last_assistant_message="Done, not committed.")
    out = project.tool("check.py", "--workers", cwd=tree).stdout
    assert "It left 1 uncommitted files. Take it up again to commit them, or commit them yourself:" in out
    commit = ["git -C %s add -A" % own, "git -C %s commit -m 'S1-T3: what the worker left'" % own]
    then, given_up = out.split("Then merge and close it, never with force:")[1].split("Or, where you have given this attempt up:")
    assert all(line in out.split("Then merge")[0] for line in commit)
    for command in ("git merge --no-edit %s-w1" % BRANCH, "git worktree remove %s" % own):
        assert command in then, command
    assert "discard what it left uncommitted" in given_up
    for command in ("git -C %s reset --hard" % own, "git -C %s clean -fd" % own, "git worktree remove %s" % own):
        assert command in given_up, command
    # Each step is a call that the command guard lets the session run: the worker's worktree is its own.
    for command in commit + ["git -C %s reset --hard" % own, "git -C %s clean -fd" % own, "git worktree remove %s" % own]:
        guarded = project.hook("command_guard.py", {"tool_name": "Bash", "tool_input": {"command": command},
                                                    "session_id": "session-1"}, cwd=tree)
        assert allowed(guarded), command
    # And they work, in the order printed.
    project.git("-C", str(own), "add", "-A")
    project.git("-C", str(own), "commit", "-q", "-m", "S1-T3: what the worker left")
    project.git("merge", "-q", "--no-edit", BRANCH + "-w1", cwd=tree)
    project.git("worktree", "remove", str(own))
    assert project.read("src/piece.py", tree) == "P = 1\n"


def test_a_worker_s_worktree_with_spaces_in_its_path_is_quoted(project):
    tree = working(project, workers=1)
    own = project.worktree("agent a1", "worktree-agent-a1")
    assert life(project, "SubagentStart", own).returncode == 0
    project.write("src/piece.py", "P = 1\n", own)
    life(project, "SubagentStop", own, last_assistant_message="Done.")
    out = project.tool("check.py", "--workers", cwd=tree).stdout
    assert "git -C '%s' add -A" % own in out and "git worktree remove '%s'" % own in out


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
