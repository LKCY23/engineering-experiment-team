"""Who holds each role on each task: one session, on both hosts, whatever fails between (tools/slots.py)."""
import json
import multiprocessing
import subprocess
import sys
import time

import pytest

import fixtures
import spec

sys.path.insert(0, str(spec.ROOT))
sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402
import slots  # noqa: E402
import teamlib  # noqa: E402
from status.server.bus_store import BusConflictError, BusStore  # noqa: E402

SET = "python3 .claude/team/role.py set %s %s"


def bash(project, command, session, cwd, **fields):
    return project.hook("command_guard.py", dict({"tool_name": "Bash", "tool_input": {"command": command}, "session_id": session},
                                                 **fields), cwd=cwd)


def typed(project, words):
    return project.hook("author_command.py", {"hook_event_name": "UserPromptExpansion", "expansion_type": "slash_command",
                                              "command_name": "team-mode", "command_args": words, "session_id": "the-author"})


def refused(done, *words):
    assert done.returncode == 2, "allowed, but must be refused: " + done.stdout
    for word in words:
        assert word in done.stderr, done.stderr
    return True


@pytest.fixture
def board(project):
    for task in ("S1-T3", "S1-T4"):
        project.add_task(task)
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    project.one, project.two = project.worktree("one", "s1/t3-work"), project.worktree("two", "s1/t3-again")
    return project


# --- one holder ---

def _claim(arguments):
    root, session, gate = arguments
    while time.time() < gate:
        pass
    try:
        slots.claim(root, session, "developer", "S1-T3", root + "/" + session)
        return session
    except slots.Taken:
        return None


def test_of_processes_that_claim_at_one_moment_exactly_one_wins(project):
    with multiprocessing.get_context("spawn").Pool(6) as pool:
        for attempt in range(5):
            gate = time.time() + 0.4
            won = [name for name in pool.map(_claim, [(str(project.root), "s-%d-%d" % (attempt, n), gate) for n in range(6)],
                                             chunksize=1) if name]
            assert len(won) == 1
            registry = slots.load(project.root)
            assert [record["session_id"] for record in slots.live(registry)] == won
            slots.release_all(project.root, "next attempt")


def _count(arguments):
    root, number = arguments
    for _ in range(number):
        with slots.change(root) as registry:
            registry["count"] = registry.get("count", 0) + 1


def test_no_change_of_two_processes_is_lost(project):
    with multiprocessing.get_context("spawn").Pool(4) as pool:
        pool.map(_count, [(str(project.root), 25)] * 4, chunksize=1)
    assert slots.load(project.root)["count"] == 100


def test_a_second_session_is_refused_and_told_how_the_role_is_freed(board):
    assert bash(board, SET % ("developer", "S1-T3"), "session-1", board.one).returncode == 0
    assert refused(bash(board, SET % ("developer", "S1-T3"), "session-2", board.two), "another session is the developer on S1-T3",
                   "role.py release developer S1-T3")
    assert teamlib.marker_state(board.root, "session-2")[0] == "missing", "a refused claim leaves no marker"
    assert bash(board, SET % ("reviewer", "S1-T3"), "session-2", board.two).returncode == 0
    assert bash(board, SET % ("developer", "S1-T4"), "session-3", board.worktree("three", "s1/t4-work")).returncode == 0
    names = {record["slot"]: record["session_id"] for record in slots.live(slots.load(board.root))}
    assert names == {"developer": "session-1", "reviewer": "session-2", "developer-2": "session-3"}


def test_a_holder_sets_its_role_again_and_moves_to_another_task(board):
    for _ in range(2):
        assert bash(board, SET % ("developer", "S1-T3"), "session-1", board.one).returncode == 0
    assert bash(board, SET % ("developer", "S1-T4"), "session-1", board.one).returncode == 0
    assert len(slots.live(slots.load(board.root))) == 1
    assert bash(board, SET % ("developer", "S1-T3"), "session-2", board.two).returncode == 0, "the first task is free again"
    assert refused(bash(board, SET % ("developer", "S1-T3"), "session-1", board.one), "another session is")


def test_the_claim_needs_no_server(board):
    """The session of the app has hooks and nothing else: no status folder, no host file."""
    assert bash(board, SET % ("coordinator", "records"), "session-1", board.one).returncode == 0
    assert not (teamlib.bus_folder(board.root) / "host.json").exists()
    assert slots.standing(board.root, "session-1") is None
    assert refused(bash(board, SET % ("coordinator", "records"), "session-2", board.two), "/team-mode release coordinator")


# --- one worktree for each session ---

@pytest.mark.parametrize("first, second", [(("coordinator", "records"), ("developer", "S1-T4")), (("developer", "S1-T3"), ("developer", "S1-T4")),
                                           (("developer", "S1-T3"), ("reviewer", "S1-T3")), (("developer", "S1-T3"), ("coordinator", "records"))])
def test_two_sessions_never_hold_a_role_in_one_worktree(board, first, second):
    """The app put a new Developer into the Coordinator's worktree, and the team gave it its role there."""
    assert bash(board, SET % first, "session-1", board.one).returncode == 0
    for ended in (False, True):  # one that ended may be opened again
        assert refused(bash(board, SET % second, "session-2", board.one), "two sessions never work in one", str(board.one), "a worktree of its own",
                       "/team-mode release coordinator" if first[0] == "coordinator" else "role.py release %s %s" % first)
        ends(board, "session-1", board.one)
    assert teamlib.marker_state(board.root, "session-2")[0] == "missing" and slots.standing(board.root, "session-1") is None
    assert bash(board, SET % second, "session-2", board.two).returncode == 0, "in its own it is given"
    assert refused(bash(board, SET % first, "session-1", board.two), "stays there"), "a holder does not move in with another"
    assert len(slots.live(slots.load(board.root))) == 2


def test_a_worktree_is_free_once_its_role_is(board):
    assert bash(board, SET % ("developer", "S1-T3"), "session-1", board.one).returncode == 0
    slots.release(board.root, "developer", "S1-T3", "done")
    assert bash(board, SET % ("developer", "S1-T4"), "session-2", board.one).returncode == 0
    assert bash(board, SET % ("developer", "S1-T3"), "session-2", board.one).returncode == 0, "its holder takes up another task there"


@pytest.mark.parametrize("role, tasks", [("developer", ("S1-T3", "S1-T4")), ("coordinator", ("records", "records"))])
def test_a_holder_stays_in_its_worktree(board, role, tasks):
    assert bash(board, SET % (role, tasks[0]), "session-1", board.one).returncode == 0
    before = slots.place(board.root).read_text()
    assert refused(bash(board, "cd %s && %s" % (board.two, SET % (role, tasks[1])), "session-1", board.one), "stays there", str(board.one))
    assert slots.place(board.root).read_text() == before and teamlib.read_marker(board.root, "session-1")["folder"] == str(board.one)


def test_a_holder_takes_over_no_slot_of_a_session_that_ended(board):
    """Neither in that one's worktree, nor where a release of before left both in one."""
    assert bash(board, SET % ("developer", "S1-T3"), "session-1", board.one).returncode == 0
    assert bash(board, SET % ("developer", "S1-T4"), "session-2", board.two).returncode == 0
    ends(board, "session-2", board.two)
    assert refused(bash(board, SET % ("developer", "S1-T4"), "session-1", board.two), "stays there")
    with slots.change(board.root) as registry:
        slots.of_session(registry, "session-2")["worktree"] = str(board.one)
    assert refused(bash(board, SET % ("developer", "S1-T4"), "session-1", board.one), "another session is the developer on S1-T4")
    assert "session-2" not in slots.load(board.root)["released"]


def test_a_start_of_the_server_takes_over_no_slot_of_a_session_that_ended(board):
    """What is asked before the start and what is asked as it is confirmed must say the same."""
    slots.claim(board.root, "session-1", "developer", "S1-T3", board.one)
    slots.note_end(board.root, "session-1")
    with pytest.raises(slots.Taken):
        slots.check_claim(board.root, "session-2", "developer", "S1-T3", board.one, slot="developer-2")
    slots.check_claim(board.root, "session-2", "developer", "S1-T3", board.one)


def test_a_worktree_is_kept_in_full_and_never_empty(board, monkeypatch):
    monkeypatch.chdir(board.one)
    assert slots.claim(board.root, "session-1", "developer", "S1-T3", ".")["worktree"] == str(board.one)
    with slots.change(board.root) as registry:
        token = slots.reserve(registry, "reviewer", "reviewer", "S1-T3")
    monkeypatch.chdir(board.two)
    slots.check_claim(board.root, "session-2", "analyst", "S1-T3", ".")
    for blank in ("", "  ", None):
        for act in (lambda: slots.claim(board.root, "session-2", "analyst", "S1-T3", blank),
                    lambda: slots.check_claim(board.root, "session-2", "analyst", "S1-T3", blank),
                    lambda: slots.confirm(board.root, "reviewer", token, "session-2", blank)):
            with pytest.raises(slots.SlotError, match="worktree is not known"):
                act()
    assert slots.confirm(board.root, "reviewer", token, "session-2", ".")["worktree"] == str(board.two)


def test_the_time_that_is_given_is_the_one_that_counts(board):
    with slots.change(board.root) as registry:
        slots.reserve(registry, "developer", "developer", "S1-T3", now=1000.0, worktree=str(board.one))
    for task in ("S1-T3", "S1-T4"):  # the same work, and the same worktree
        with pytest.raises(slots.Taken):
            slots.check_claim(board.root, "session-2", "developer", task, board.one, now=1001.0)
        with pytest.raises(slots.Taken):
            slots.claim(board.root, "session-2", "developer", task, board.one, now=1001.0)
        slots.check_claim(board.root, "session-2", "developer", task, board.one, now=1001.0 + slots.RESERVATION_WAIT)


def test_a_worktree_is_the_same_however_it_is_written(board, tmp_path):
    slots.claim(board.root, "session-1", "developer", "S1-T3", board.one)
    link = tmp_path / "link"
    link.symlink_to(board.one)
    for path in (link, "%s/../%s" % (board.one, board.one.name), "%s/" % board.one):
        with pytest.raises(slots.Taken, match="two sessions never work in one"):
            slots.claim(board.root, "session-2", "reviewer", "S1-T3", path)
    gone = tmp_path / "gone"  # a worktree that was taken away still counts for its slot
    slots.claim(board.root, "session-3", "developer", "S1-T4", gone)
    with pytest.raises(slots.Taken, match="two sessions never work in one"):
        slots.check_claim(board.root, "session-2", "reviewer", "S1-T4", gone)


def _claim_a_worktree(arguments):
    root, session, role, tree, gate = arguments
    while time.time() < gate:
        pass
    try:
        slots.claim(root, session, role, "S1-T3", tree)
        return session
    except slots.Taken:
        return None


def test_of_processes_that_claim_one_worktree_exactly_one_wins(project):
    roles = ("developer", "reviewer", "analyst", "librarian")
    with multiprocessing.get_context("spawn").Pool(4) as pool:
        for attempt in range(3):
            gate = time.time() + 0.4
            won = [name for name in pool.map(_claim_a_worktree, [(str(project.root), "w-%d-%s" % (attempt, role), role, str(project.root / "tree"), gate)
                                                                 for role in roles], chunksize=1) if name]
            assert len(won) == 1
            slots.release_all(project.root, "next attempt")


def test_a_record_with_two_sessions_in_one_worktree_is_left_only_apart(board):
    """What an earlier release wrote: both go on, nobody joins them, and once one is released the other is as any."""
    teamlib.write_marker(board.one, "session-1", "developer", "S1-T3")
    with slots.change(board.root) as registry:
        for number, role in ((1, "developer"), (2, "reviewer")):
            registry["slots"][role] = {"slot": role, "role": role, "task": "S1-T3", "session_id": "session-%d" % number, "status": "active",
                                       "worktree": str(board.one), "created_at": 1.0}
    assert slots.standing(board.root, "session-1") is None
    assert refused(bash(board, SET % ("developer", "S1-T4"), "session-1", board.one), "two sessions never work in one")
    slots.release(board.root, "reviewer", "S1-T3", "apart")
    assert bash(board, SET % ("developer", "S1-T4"), "session-1", board.one).returncode == 0


# --- a released session ---

def test_a_released_session_changes_nothing_and_never_comes_back(board):
    assert bash(board, SET % ("coordinator", "records"), "session-C", board.one).returncode == 0
    dev = board.worktree("dev", "s1/t3-dev")
    assert bash(board, SET % ("developer", "S1-T3"), "session-1", dev).returncode == 0
    command = 'python3 .claude/team/role.py release developer S1-T3 "its session was closed"'
    assert refused(bash(board, command, "session-1", dev), "only the Coordinator")
    assert refused(bash(board, command, "session-C", board.one, agent_id="a1"), "only the Coordinator")
    assert bash(board, command, "session-C", board.one).returncode == 0
    assert slots.standing(board.root, "session-1") is None, "nothing is freed before role.py itself has run"
    done = board.tool("role.py", "release", "developer", "S1-T3", "its session was closed", cwd=board.one)
    assert done.returncode == 0 and "Freed: the developer on S1-T3" in done.stdout, done.stderr

    said = "was released as the developer on S1-T3"
    for path in ("src/model.py", ".scratch/a.md"):
        edit = board.hook("write_guard.py", {"tool_name": "Write", "tool_input": {"file_path": str(dev / path)},
                                             "session_id": "session-1"}, cwd=dev)
        assert refused(edit, said)
    for command in ("git commit -m x", "git push origin s1/t3-dev", "gh pr ready 7", SET % ("developer", "S1-T3"),
                    SET % ("developer", "S1-T4"), "python3 .claude/team/bus.py status"):
        assert refused(bash(board, command, "session-1", dev), said)
    assert refused(board.hook("session_guard.py", {"tool_name": "SendMessage", "tool_input": {"message": "done"},
                                                   "session_id": "session-1"}, cwd=dev), said)
    assert bash(board, "git log -1", "session-1", dev).returncode == 0
    told = board.hook("mode_line.py", {"hook_event_name": "UserPromptSubmit", "prompt": "go", "session_id": "session-1"}, cwd=dev)
    assert said in told.stdout
    assert bash(board, SET % ("developer", "S1-T3"), "session-2", dev).returncode == 0
    assert refused(bash(board, SET % ("developer", "S1-T4"), "session-1", dev), said), "also when its slot is taken by then"


def test_the_coordinator_is_freed_by_the_author_alone(board):
    assert bash(board, SET % ("coordinator", "records"), "session-C", board.one).returncode == 0
    assert refused(bash(board, 'python3 .claude/team/role.py release coordinator records "it is stuck"', "session-C", board.one),
                   "only the author frees the Coordinator's role")
    assert typed(board, "release coordinator").returncode == 0
    assert "was released as the Coordinator" in slots.standing(board.root, "session-C")
    assert bash(board, SET % ("coordinator", "records"), "session-N", board.two).returncode == 0
    assert refused(typed(board, "release nobody"), "takes `coordinator`", "Nothing was changed")
    assert refused(typed(board, "release developer S1-T3"), "nobody holds the developer on S1-T3")


# --- a session that ended, and the one that goes on in its worktree ---

def ends(board, session, tree, reason="clear"):
    board.hook("status_recorder.py", {"hook_event_name": "SessionEnd", "reason": reason, "session_id": session}, cwd=tree)


def test_after_clear_the_new_session_goes_on_in_the_worktree(board):
    assert bash(board, SET % ("developer", "S1-T3"), "session-1", board.one).returncode == 0
    assert refused(bash(board, SET % ("developer", "S1-T3"), "session-2", board.one), "another session is the developer")
    ends(board, "session-1", board.one)
    assert slots.standing(board.root, "session-1") is None, "an end alone gives nothing away: a session may be opened again"
    assert refused(bash(board, SET % ("developer", "S1-T3"), "session-3", board.two), "another session is"), "another worktree"
    assert bash(board, SET % ("developer", "S1-T3"), "session-2", board.one).returncode == 0
    assert "was released" in slots.standing(board.root, "session-1")


def test_nobody_takes_the_coordinator_s_role_over_and_the_author_frees_it(board):
    assert bash(board, SET % ("coordinator", "records"), "session-1", board.one).returncode == 0
    for reason in ("clear", "other"):
        ends(board, "session-1", board.one, reason)
        for command, tree in ((SET % ("coordinator", "records"), board.one),
                              ("cd %s && %s" % (board.one, SET % ("coordinator", "records")), board.root)):
            assert refused(bash(board, command, "session-2", tree), "/team-mode release coordinator", "after `/clear` as well")
    assert slots.standing(board.root, "session-1") is None and teamlib.marker_state(board.root, "session-2")[0] == "missing"
    board.hook("mode_line.py", {"hook_event_name": "SessionStart", "source": "resume", "session_id": "session-1"}, cwd=board.one)
    assert bash(board, SET % ("coordinator", "records"), "session-1", board.one).returncode == 0, "opened again under its own id it goes on"
    ends(board, "session-1", board.one)
    assert typed(board, "release coordinator").returncode == 0
    assert bash(board, SET % ("coordinator", "records"), "session-2", board.one).returncode == 0
    assert "was released" in slots.standing(board.root, "session-1")


def test_a_session_that_is_opened_again_in_time_keeps_its_slot(board):
    assert bash(board, SET % ("developer", "S1-T3"), "session-1", board.one).returncode == 0
    board.hook("status_recorder.py", {"hook_event_name": "SessionEnd", "reason": "other", "session_id": "session-1"}, cwd=board.one)
    board.hook("mode_line.py", {"hook_event_name": "SessionStart", "source": "resume", "session_id": "session-1"}, cwd=board.one)
    assert refused(bash(board, SET % ("developer", "S1-T3"), "session-2", board.one), "another session is")


# --- a state that is missing or cannot be read ---

@pytest.mark.parametrize("text", ["", "{", "[]", '{"slots": []}', '{"slots": {"developer": 1}}', '{"slots": {}, "released": []}'])
def test_a_damaged_registry_allows_nothing_and_is_never_written_over(board, text):
    assert bash(board, SET % ("developer", "S1-T3"), "session-1", board.one).returncode == 0
    slots.place(board.root).write_text(text)
    said = "cannot be read"
    assert refused(bash(board, "git push origin s1/t3-work", "session-1", board.one), said)
    assert refused(bash(board, SET % ("developer", "S1-T4"), "session-2", board.two), said)
    with pytest.raises(slots.Damaged):
        slots.claim(board.root, "session-9", "developer", "S1-T3", board.one)
    bus = BusStore()
    for act in (lambda: bus.acquire_cli_host(board.root), lambda: bus.reset_circuit(board.root), lambda: bus.status_snapshot(board.root),
                lambda: bus.register_slot(board.root, "developer", "developer", "x", "S1-T3", str(board.one))):
        with pytest.raises(BusConflictError, match=said):
            act()
    assert bus.waiting_alerts(board.root)[0]["id"] == "bus-registry-damaged"
    assert slots.place(board.root).read_text() == text
    assert bash(board, "git commit -m x", "the-author", board.root).returncode == 0, "a session outside the team is not held by it"


def test_the_author_resets_a_damaged_registry_and_no_earlier_session_is_let_in(board):
    assert bash(board, SET % ("developer", "S1-T3"), "session-1", board.one).returncode == 0
    slots.place(board.root).write_text("{")
    time.sleep(1.1)  # a marker holds whole seconds
    done = typed(board, "release all")
    assert done.returncode == 0 and "kept as registry.damaged-" in done.stdout
    assert refused(bash(board, "git push origin s1/t3-work", "session-1", board.one), "does not show it as the holder")
    assert refused(bash(board, SET % ("developer", "S1-T3"), "session-1", board.one), "the author released every session")
    assert bash(board, SET % ("developer", "S1-T3"), "session-2", board.one).returncode == 0
    assert [path.read_text() for path in slots.place(board.root).parent.glob("registry.damaged-*.json")] == ["{"]


def test_a_marker_or_a_slot_alone_carries_nothing(board):
    teamlib.write_marker(board.one, "session-1", "developer", "S1-T3")
    assert refused(bash(board, "git push origin s1/t3-work", "session-1", board.one), "Set the role again")
    assert bash(board, SET % ("developer", "S1-T3"), "session-1", board.one).returncode == 0, "as after an update of the team"
    assert bash(board, "git push origin s1/t3-work", "session-1", board.one).returncode == 0
    teamlib.drop_marker(board.root, "session-1")
    assert refused(bash(board, "git push origin main", "session-1", board.one), "its role marker is missing")


def test_a_record_of_an_older_release_is_read(project):
    slots.place(project.root).parent.mkdir()
    slots.place(project.root).write_text(json.dumps({"slots": {
        "developer": {"slot": "developer", "role": "developer", "task": "S1-T3", "session_id": "old", "status": "retired",
                      "retired_at": 5.0, "retire_reason": "cli-stop"},
        "reviewer": {"slot": "reviewer", "role": "reviewer", "task": "S1-T3", "session_id": "r", "status": "active"}}}))
    registry = slots.load(project.root)
    assert registry["slots"]["developer"]["status"] == slots.RELEASED and registry["released"]["old"]["reason"] == "cli-stop"
    assert slots.of_session(registry, "r")["slot"] == "reviewer"


# --- starting ---

def test_the_session_that_is_being_started_may_claim_its_slot_itself(board):
    """The hook of a new session takes the lock: a start that held it would wait for itself."""
    bus = BusStore()
    bus.acquire_cli_host(board.root)

    def start(role, task, title=None, slot_name=None):
        teamlib.write_marker(board.one, "session-new", role, task, by="server", slot=slot_name)
        begun = time.monotonic()
        done = bash(board, SET % (role, task), "session-new", board.one)
        assert done.returncode == 0, done.stderr
        assert time.monotonic() - begun < teamlib.LOCK_WAIT / 2
        other = bash(board, SET % (role, task), "session-other", board.two)
        assert refused(other, "another session is the developer on S1-T3")
        return {"session_id": "session-new", "worktree": str(board.one)}

    record = bus.spawn_slot(board.root, "coordinator", "developer", "S1-T3", start)["slot"]
    assert record["status"] == "active" and "token" not in record
    assert slots.standing(board.root, "session-new") is None


def test_while_a_session_starts_the_slot_is_nobody_else_s(board):
    bus = BusStore()
    bus.acquire_cli_host(board.root)

    def start(role, task, title=None, slot_name=None):
        assert slots.load(board.root)["slots"]["developer"]["status"] == slots.STARTING
        assert refused(bash(board, SET % (role, task), "session-other", board.two), "a session is being started as")
        with pytest.raises(BusConflictError):
            bus.spawn_slot(board.root, "coordinator", "developer", "S1-T3", start, slot="developer-2")
        return {"session_id": "session-new", "worktree": str(board.one)}

    bus.spawn_slot(board.root, "coordinator", "developer", "S1-T3", start)


def test_a_session_is_not_confirmed_in_another_one_s_worktree(board):
    bus = BusStore()
    bus.acquire_cli_host(board.root)
    bus.register_slot(board.root, "coordinator", "coordinator", "session-C", "records", str(board.one))
    with pytest.raises(BusConflictError, match="two sessions never work in one"):
        bus.spawn_slot(board.root, "coordinator", "developer", "S1-T3", lambda *_, **__: {"session_id": "session-new", "worktree": str(board.one)})
    assert [record["session_id"] for record in slots.live(slots.load(board.root))] == ["session-C"], "the slot is free again"


def _fails(*_, **__):
    raise RuntimeError("the program is missing")


def test_a_start_that_fails_leaves_the_slot_free(board):
    bus = BusStore()
    bus.acquire_cli_host(board.root)
    with pytest.raises(RuntimeError):
        bus.spawn_slot(board.root, "coordinator", "developer", "S1-T3", _fails)
    assert slots.live(slots.load(board.root)) == []
    assert bash(board, SET % ("developer", "S1-T3"), "session-1", board.one).returncode == 0


def test_a_rotation_whose_start_fails_never_brings_the_old_session_back(board):
    bus = BusStore()
    bus.acquire_cli_host(board.root)
    bus.spawn_slot(board.root, "coordinator", "developer", "S1-T3",
                   lambda *_, **__: {"session_id": "session-old", "worktree": str(board.one)})
    closed = []
    with pytest.raises(RuntimeError):
        bus.rotate_slot(board.root, "coordinator", "developer", "S1-T3", "stale", _fails, close_fn=closed.append)
    registry = slots.load(board.root)
    assert closed == ["session-old"] and slots.live(registry) == [] and "session-old" in registry["released"]
    with pytest.raises(slots.Gone):
        slots.claim(board.root, "session-old", "developer", "S1-T3", board.one)
    made = bus.spawn_slot(board.root, "coordinator", "developer", "S1-T3",
                          lambda *_, **__: {"session_id": "session-new", "worktree": str(board.one)})
    assert made["slot"]["session_id"] == "session-new"


def test_a_slot_that_is_given_up_during_the_start_is_not_confirmed(board):
    bus = BusStore()
    bus.acquire_cli_host(board.root)

    def start(role, task, title=None, slot_name=None):
        slots.release_all(board.root, "the author freed every role")
        return {"session_id": "session-new", "worktree": str(board.one)}
    with pytest.raises(BusConflictError, match="given up while its session started"):
        bus.spawn_slot(board.root, "coordinator", "developer", "S1-T3", start)
    assert slots.live(slots.load(board.root)) == []


def test_a_reservation_whose_starter_died_holds_nothing_for_ever(board):
    with slots.change(board.root) as registry:
        slots.reserve(registry, "developer", "developer", "S1-T3", now=time.time() - slots.RESERVATION_WAIT - 5)
    assert bash(board, SET % ("developer", "S1-T3"), "session-1", board.one).returncode == 0


# --- the host ---

def test_a_change_of_the_host_releases_every_slot_both_ways(board):
    bus = BusStore()
    assert bash(board, SET % ("developer", "S1-T3"), "of-the-app", board.one).returncode == 0
    bus.acquire_cli_host(board.root)
    assert "was released" in slots.standing(board.root, "of-the-app")
    bus.spawn_slot(board.root, "coordinator", "developer", "S1-T3",
                   lambda *_, **__: {"session_id": "of-the-line", "worktree": str(board.one)})
    bus.acquire_cli_host(board.root)
    assert len(slots.live(slots.load(board.root))) == 1, "the server started again on the same host takes nothing away"
    bus.release_cli_host(board.root)
    assert "of-the-line" in slots.load(board.root)["released"] and slots.live(slots.load(board.root)) == []
    assert bash(board, SET % ("developer", "S1-T3"), "of-the-app-2", board.one).returncode == 0
    bus.release_cli_host(board.root)
    assert slots.standing(board.root, "of-the-app-2") is None, "stopped twice, it takes nothing from the app"


def test_the_lock_waits_and_then_says_so(project, monkeypatch):
    holder = subprocess.Popen([sys.executable, "-c", (
        "import sys, time; sys.path.insert(0, %r); import slots\n"
        "with slots.locked(%r):\n    print('held', flush=True); time.sleep(30)") % (str(spec.ROOT / "tools"), str(project.root))],
        stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        with pytest.raises(slots.SlotError, match="locked by another process"):
            with slots.locked(project.root, wait=0.2):
                pass
    finally:
        holder.kill()
        holder.wait()
    with slots.change(project.root) as registry:  # a process that died holds no lock
        registry["count"] = 1


def test_the_page_s_composer_frees_a_role_too(board):
    from status.server import actions
    fixtures.hold(board.one, "session-1", "developer", "S1-T3")
    assert "Freed: the developer on S1-T3" in actions.execute_slash_command(board.root, "/team-mode release developer S1-T3")["text"]
    with pytest.raises(ValueError, match="nobody holds"):
        actions.execute_slash_command(board.root, "/eet:team-mode release developer S1-T3")
    assert authorlib.commands(board.root)[-1]["via"] == "dashboard"
