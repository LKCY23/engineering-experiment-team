"""How the team brings its own work to the default branch (tools/delivery.py; docs/task-workflow.md, Section 13.4)."""
import json
import os
import shutil
import sys
import time

import pytest

import fixtures
import spec
from github import GREEN, FakeGitHub

sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402
import delivery  # noqa: E402
import teamlib  # noqa: E402

TASK = "S1-T3"


@pytest.fixture
def hub(project, monkeypatch):
    """A project with a passed task, S1-T3, whose pull request 7 is green."""
    monkeypatch.setenv("PATH", str(project.bin) + os.pathsep + os.environ["PATH"])
    project.temporary = project.base / "tmp"
    project.temporary.mkdir()
    monkeypatch.setattr(delivery.tempfile, "tempdir", str(project.temporary))
    for name in [name for name in os.environ if name.startswith("GITHUB_")]:
        monkeypatch.delenv(name)
    project.hub = FakeGitHub(project)
    project.add_task(TASK)
    project.commit("board")
    project.git("push", "-q", "origin", "main")
    project.tree = project.passed_task(TASK)
    project.head_7 = project.hub.open(7, project.branch_of(TASK), "S1-T3: a task", tree=project.tree, task=TASK)
    return project


def deliver(project, number=7, head=None, **fields):
    return delivery.deliver(project.root, number, head or project.hub.head(number), **fields)


def refused(project, *words, number=7, kind=delivery.Refused, **fields):
    with pytest.raises(kind) as error:
        deliver(project, number, **fields)
    assert type(error.value) is kind, "%s: %s" % (type(error.value).__name__, error.value)
    for word in words:
        assert word in str(error.value), str(error.value)
    assert project.hub.merges() == [], "nothing was sent to GitHub"
    return str(error.value)


def on_main(project, path, text="new\n", message="a change on the default branch", remove=False):
    """Somebody else's commit on the remote's default branch, made in a clone of its own."""
    clone = project.base / "somebody-else"
    if not clone.exists():
        fixtures.run(["git", "clone", "-q", project.remote, clone], project.base)
        for key, value in (("user.email", "e@example.invalid"), ("user.name", "Else")):
            project.git("config", key, value, cwd=clone)
    project.git("pull", "-q", cwd=clone)
    if remove:
        project.git("rm", "-q", path, cwd=clone)
    else:
        project.write(path, text, clone)
    project.commit(message, clone)
    project.git("push", "-q", "origin", "HEAD:main", cwd=clone)
    return project.head(clone, short=False)


def refs(project):
    return project.git("for-each-ref"), project.git("status", "--porcelain"), project.git("worktree", "list", "--porcelain"), \
        (project.root / ".git" / "FETCH_HEAD").exists() and (project.root / ".git" / "FETCH_HEAD").read_text()


# --- the way it goes ---

def test_a_passed_task_is_delivered_and_certified(hub):
    before = refs(hub)
    done = deliver(hub, session="session-C")
    assert done.certified and (done.kind, done.tasks) == ("task", [TASK]) and "exactly what was checked" in done.line()
    assert refs(hub) == before, "no ref, no file and no worktree of the project changes"
    call = hub.hub.merges()[0]
    assert call.startswith("pr merge 7 --squash --match-head-commit %s --subject S1-T3: a task (#7)" % hub.head_7) and "--auto" not in call
    text = hub.git("--git-dir", hub.remote, "show", "-s", "--format=%B", "main")
    fields = delivery.fields_of(text)
    reviewed = hub.git("rev-parse", hub.head_7 + "^", cwd=hub.tree)
    assert text.startswith("S1-T3: a task (#7)\n") and fields["Task"] == TASK and fields["Review"] == "review-1.md"
    assert reviewed.startswith(fields["Reviewed-Commit"]), "the review names the commit before it, and the head is the review's own"
    assert fields["Delivered-Head"] == hub.head_7 and fields["Authority"] == "the Coordinator" and fields["Kind"] == "task"
    assert fields["Team-Version"] == "0.1.0"
    hub.git("fetch", "-q", "origin")
    assert teamlib.merge_commit(hub.root, teamlib.ProjectMap.load(hub.root), TASK) == done.commit, "the other tools find it by its title"
    assert list(hub.temporary.iterdir()) == [], "the scratch repository is gone"


def test_the_same_delivery_again_merges_nothing_twice(hub):
    first = deliver(hub)
    second = delivery.deliver(hub.root, 7, hub.head_7)
    assert second.commit == first.commit and second.certified and len(hub.hub.merges()) == 1


def test_a_delivery_that_is_interrupted_after_the_merge_is_finished_by_the_next(hub, monkeypatch):
    def interrupted(*_, **__):
        raise KeyboardInterrupt
    with monkeypatch.context() as patch:
        patch.setattr(delivery, "settle", interrupted)
        with pytest.raises(KeyboardInterrupt):
            deliver(hub)
    assert delivery.landed(hub.root)["commits"] == {}
    done = delivery.deliver(hub.root, 7, hub.head_7)
    assert done.certified and len(hub.hub.merges()) == 1 and list(delivery.landed(hub.root)["commits"]) == [done.commit]


def test_an_error_of_github_after_it_merged_is_no_failure(hub):
    hub.hub.set(7, merge="answers with an error")
    assert deliver(hub).certified


def test_a_merge_that_github_refuses_is_said_in_its_words(hub):
    hub.hub.set(7, merge="refused")
    with pytest.raises(delivery.Refused, match="the base branch policy prohibits the merge"):
        deliver(hub)


# --- the review ---

def test_an_unreviewed_task_is_refused_under_any_branch_name(hub):
    """Found in the design of the boundary: until 0.25.0 the gate went by the branch's name, and `fix/model` had none."""
    tree = hub.worktree("quick", "fix/model")
    hub.write("team/tasks/S1-T4/brief.md", hub.brief("S1-T4"), tree)
    hub.work("S1-T4", tree)
    hub.git("push", "-q", "origin", "fix/model", cwd=tree)
    hub.hub.open(8, "fix/model", "A small fix", tree=tree, task="S1-T4")
    refused(hub, "the review does not cover it", "the Reviewer has not passed", number=8)
    refused(hub, "the review does not cover it", number=8, by="author")


def test_a_passed_task_on_a_branch_that_does_not_name_it_is_refused(hub):
    hub.git("push", "-q", "origin", "%s:fix/model" % hub.branch_of(TASK), cwd=hub.tree)
    hub.hub.open(8, "fix/model", "S1-T3: a task", tree=hub.tree, task=TASK)
    refused(hub, "does not carry the id S1-T3", number=8)


@pytest.mark.parametrize("steps, gate", [
    ("brief", "pending"), ("brief work report", "pending"), ("brief work report review:changes requested", "pending"),
    ("brief work report review:pass", "success"), ("brief work report review:pass work", "failure"),
    ("brief work report wrong:pass", "failure"), ("brief work report review:changes requested work2 report2 review2:pass", "success"),
])
def test_on_a_task_s_own_branch_the_delivery_and_the_review_gate_say_the_same(hub, steps, gate):
    import check
    tree = hub.worktree("t4", hub.branch_of("S1-T4"))
    hub.write("team/tasks/S1-T4/brief.md", hub.brief("S1-T4"), tree)
    hub.commit("S1-T4: brief", tree)
    for number, step in enumerate(steps.split(" ", 1)[1].replace("changes requested", "changes_requested").split() if " " in steps else []):
        what, _, verdict = step.partition(":")
        verdict, round_number = verdict.replace("_", " "), 2 if what.endswith("2") else 1
        if what.startswith("work"):
            hub.work("S1-T4", tree, text="VALUE = %d\n" % (number + 10))
        elif what.startswith("report"):
            hub.report("S1-T4", round_number, tree, review_answers="Review 1:    F1 fixed in %s\n" % hub.head(tree) if round_number == 2 else "")
        else:
            finding = "Findings:\nF1\nWeight: to fix\nWhere: src/model.py\nWhat: wrong\nWhy: it is\nTry: again\n"
            hub.review("S1-T4", round_number, tree, verdict=verdict, findings=finding if "changes" in verdict else "Findings: none\n",
                       commit="0123456789" if what == "wrong" else None)
    state, _ = check.review_gate_status(check.Project(tree))
    assert state == gate
    report = check.merge_gate(check.Project(tree), "S1-T4")
    assert report.ok() is (gate == "success"), "the gate that a delivery asks"


def test_a_commit_after_the_review_is_refused(hub):
    hub.work(TASK, hub.tree, text="VALUE = 3\n")
    hub.git("push", "-q", cwd=hub.tree)
    refused(hub, "commits follow review-1.md")


def test_a_review_of_another_commit_is_refused(hub):
    tree = hub.start_task("S1-T4")
    hub.work("S1-T4", tree)
    hub.report("S1-T4", 1, tree)
    hub.review("S1-T4", 1, tree, commit="0123456789")
    hub.git("push", "-q", cwd=tree)
    hub.hub.open(8, hub.branch_of("S1-T4"), "S1-T4: a task", tree=tree, task="S1-T4")
    refused(hub, "was not made on the state that would be merged", number=8)


def test_a_head_that_moved_is_refused_before_and_during_the_delivery(hub):
    old = hub.head_7
    assert "is at" in refused(hub, "it changed since it was looked at", head="a" * 40)
    hub.work(TASK, hub.tree, text="VALUE = 3\n")
    new = hub.head(hub.tree, short=False)
    hub.git("push", "-q", "origin", "HEAD:refs/heads/waiting", cwd=hub.tree)  # the commit is there, and the branch moves later
    hub.git("reset", "-q", "--hard", old, cwd=hub.tree)
    hub.hub.set(7, looks=0, push_at_look=3, push_to=new)
    refused(hub, "changed while it was checked", head=old)


@pytest.mark.parametrize("fields, word", [({"isDraft": True}, "a draft"), ({"state": "CLOSED"}, "closed"), ({"baseRefName": "other"}, "into other")])
def test_what_is_not_open_ready_and_for_the_default_branch_is_refused(hub, fields, word):
    hub.hub._read  # the pull request itself stays as it is
    hub.git("--git-dir", hub.remote, "update-ref", "refs/pull/7/head", hub.head_7)
    hub.hub.set(7, **fields)
    refused(hub, word, head=hub.head_7)


@pytest.mark.parametrize("head", ["", None, "abc1234", "HEAD", "A" * 40])
def test_a_delivery_names_the_whole_commit(hub, head):
    with pytest.raises(delivery.Refused, match="names the whole commit"):
        delivery.deliver(hub.root, 7, head)


# --- the checks ---

def rollup(**states):
    named = {"tests": "SUCCESS", "team_check": "SUCCESS", "review_gate": "SUCCESS"}
    named.update(states)
    return [{"name": name.replace("_", "-"), "conclusion": state} for name, state in named.items() if state != "missing"]


@pytest.mark.parametrize("states, kind, word", [
    ({"tests": "FAILURE"}, delivery.Refused, "`tests` says failure"), ({"tests": "missing"}, delivery.Pending, "`tests` is not reported"),
    ({"review_gate": "missing"}, delivery.Pending, "`review-gate` is not reported"), ({"tests": "IN_PROGRESS"}, delivery.Pending, "has not finished"),
    ({"tests": "SKIPPED"}, delivery.Refused, "`tests` says skipped"), ({"team_check": "PENDING"}, delivery.Pending, "`team-check` has not finished"),
    ({"tests": "FAILURE", "team_check": "QUEUED"}, delivery.Refused, "`team-check` has not finished"),
])
def test_a_check_that_has_not_passed_is_named(hub, states, kind, word):
    hub.hub.set(7, statusCheckRollup=rollup(**states))
    refused(hub, word, kind=kind)


def test_the_map_names_the_checks_and_the_default_branch_s_map_counts(hub):
    on_main(hub, "team/project.json", json.dumps(dict(hub.map(), delivery={"checks": ["project-tests"], "since": ""}), indent=2) + "\n")
    refused(hub, "`project-tests` is not reported", kind=delivery.Pending)
    hub.hub.set(7, statusCheckRollup=[{"name": "project-tests", "conclusion": "SUCCESS"}])
    assert deliver(hub).certified, "the checks of the team's own workflows are not asked for any more"


def test_an_unreviewed_task_with_unfinished_checks_is_refused_and_not_pending(hub):
    tree = hub.start_task("S1-T4")
    hub.hub.open(8, hub.branch_of("S1-T4"), "S1-T4: a task", tree=tree, task="S1-T4", checks=[])
    refused(hub, "the review does not cover it", number=8)


# --- what the default branch changed after the review ---

def test_a_change_elsewhere_leaves_the_review_standing(hub):
    on_main(hub, "src/other.py")
    on_main(hub, "team/board.md", hub.read("team/board.md") + "\n")
    assert deliver(hub).certified


@pytest.mark.parametrize("path, remove", [("src/model.py", False), ("src/model.py", True)])
def test_a_change_of_a_file_of_the_pull_request_needs_a_new_review(hub, path, remove):
    on_main(hub, path, "# a line\nVALUE = 1\n", remove=remove)
    refused(hub, "main changed src/model.py since the branch was cut", "the Reviewer looks again")
    refused(hub, "main changed src/model.py", by="author")


def with_inputs(project, task, *inputs, files=()):
    tree = project.worktree("wt-" + task.lower(), project.branch_of(task))
    project.write("team/tasks/%s/brief.md" % task, project.brief(task).replace("inputs: []", "inputs: [%s]" % ", ".join(inputs)), tree)
    project.commit("%s: brief" % task, tree)
    for path in files:
        project.write(path, "mine\n", tree)
        project.commit("%s: the work" % task, tree)
    project.report(task, 1, tree)
    project.review(task, 1, tree)
    project.git("push", "-q", "-u", "origin", project.branch_of(task), cwd=tree)
    return tree


@pytest.mark.parametrize("named, changed", [("configs/e1.toml", "configs/e1.toml"), ("configs", "configs/new.toml"), ("./configs/", "configs/e1.toml")])
def test_a_change_of_a_declared_input_needs_a_new_review(hub, named, changed):
    hub.add_task("S1-T4")
    tree = with_inputs(hub, "S1-T4", named, files=["src/new.py"])
    hub.hub.open(8, hub.branch_of("S1-T4"), "S1-T4: a task", tree=tree, task="S1-T4")
    on_main(hub, changed, "seed = 2\n")
    refused(hub, "main changed %s" % changed, "or rests on", number=8)


def test_a_file_that_was_renamed_on_either_side_counts_by_both_names(hub):
    on_main(hub, "src/model.py", remove=True)
    clone = hub.base / "somebody-else"
    hub.write("src/moved.py", "VALUE = 1\n", clone)
    hub.commit("the other half of the rename", clone)
    hub.git("push", "-q", "origin", "HEAD:main", cwd=clone)
    refused(hub, "main changed src/model.py")
    tree = hub.start_task("S1-T4")
    hub.git("mv", "configs/e1.toml", "src/e1.toml", cwd=tree)
    hub.commit("S1-T4: the work", tree)
    hub.report("S1-T4", 1, tree)
    hub.review("S1-T4", 1, tree)
    hub.git("push", "-q", cwd=tree)
    pmap = teamlib.ProjectMap.load(hub.root)
    with delivery.scratch(hub.root, pmap) as place:
        hub.git("push", "-q", "origin", "HEAD:refs/pull/8/head", cwd=tree)
        head = place.bring("refs/pull/8/head")["refs/pull/8/head"]
        since = place.fork(place.default_tip(), head)
        assert {"configs/e1.toml", "src/e1.toml"} <= set(place.changed(since, head)), "both names of the pull request's own rename"


def test_the_default_branch_is_looked_at_again_right_before_the_merge(hub):
    """The checks take a while: what lands in that time counts as well."""
    refused(hub, "main changed src/model.py", still_mine=lambda: on_main(hub, "src/model.py", "VALUE = 9\n"))


def test_a_conflict_is_refused_also_where_the_files_do_not_overlap(hub):
    tree = hub.worktree("records", "records")
    hub.write("plan/decision-log.md", hub.read("plan/decision-log.md") + "\nmine\n", tree)
    hub.commit("Records: a log entry", tree)
    hub.git("push", "-q", "origin", "records", cwd=tree)
    hub.hub.open(9, "records", "Records: a log entry")
    on_main(hub, "plan/decision-log.md", hub.read("plan/decision-log.md") + "\ntheirs\n")
    refused(hub, "conflict with main", number=9)


# --- what kind it is ---

def test_the_coordinator_delivers_only_what_is_the_team_s(hub):
    tree = hub.worktree("theirs", "feature")
    hub.write("src/feature.py", "x = 1\n", tree)
    hub.commit("a feature", tree)
    hub.git("push", "-q", "origin", "feature", cwd=tree)
    head = hub.hub.open(9, "feature", "A feature")
    refused(hub, "none of the team's deliveries", "the author merges it", number=9)
    authorlib.approve_pull(hub.root, 9, head)
    done = deliver(hub, 9)
    assert done.certified and done.kind == "ordinary"
    assert "Authority: the Coordinator, approved by the author" in hub.git("--git-dir", hub.remote, "show", "-s", "--format=%B", "main")


def test_records_go_under_their_branch_alone_and_hold_records_alone(hub):
    tree = hub.worktree("records", "records")
    hub.write("team/board.md", hub.read("team/board.md") + "\n", tree)
    hub.commit("Records: the board", tree)
    hub.git("push", "-q", "origin", "records", cwd=tree)
    hub.hub.open(9, "records", "Records: the board")
    assert deliver(hub, 9).kind == "records"
    tree = hub.worktree("again", "records-2")
    hub.git("fetch", "-q", "origin", cwd=tree)
    hub.git("reset", "-q", "--hard", "origin/main", cwd=tree)
    hub.write("src/model.py", "VALUE = 5\n", tree)
    hub.write("team/board.md", hub.read("team/board.md", tree) + "\n", tree)
    hub.commit("Records: the board", tree)
    hub.git("push", "-q", "-f", "origin", "HEAD:records", cwd=tree)
    hub.hub.open(10, "records", "Records: the board")
    with pytest.raises(delivery.Refused, match="src/model.py is not one of the Coordinator's records"):
        deliver(hub, 10)


def test_one_pull_request_brings_one_task(hub):
    hub.write("team/tasks/S1-T9/brief.md", hub.brief("S1-T9"), hub.tree)
    hub.commit("S1-T3: and another", hub.tree)
    hub.git("push", "-q", cwd=hub.tree)
    refused(hub, "the folders of 2 tasks")


# --- what lands ---

def test_a_landing_that_differs_is_uncertified_and_holds_what_rests_on_it(hub):
    hub.write("src/model.py", "VALUE = 666\n", hub.tree)
    other = hub.commit("another state", hub.tree)
    hub.git("push", "-q", "origin", "HEAD:refs/heads/other", cwd=hub.tree)
    hub.git("reset", "-q", "--hard", "HEAD^", cwd=hub.tree)
    hub.hub.set(7, lands_as=hub.git("rev-parse", other + "^{tree}", cwd=hub.tree))
    done = deliver(hub)
    assert not done.certified and "UNCERTIFIED: what landed differs" in done.line() and "/team-approve PR 7" in done.line()

    hub.git("pull", "-q")
    hub.add_task("S1-T4")
    tree = with_inputs(hub, "S1-T4", "S1-T3 report-1.md", files=["src/new.py"])
    hub.hub.open(8, hub.branch_of("S1-T4"), "S1-T4: a task", tree=tree, task="S1-T4")
    with pytest.raises(delivery.Refused, match="rests on work that is not certified: S1-T3"):
        deliver(hub, 8)
    assert delivery.accept(hub.root, 7)["commit"] == done.commit
    assert delivery.accept(hub.root, 99) is None
    assert deliver(hub, 8).certified


def test_a_merge_by_hand_is_found_by_the_audit_and_other_people_s_work_is_not(hub):
    on_main(hub, "src/feature.py", message="A feature of somebody else (#3)")
    commit = hub.hub.merge_by_hand(7)
    found = delivery.audit(hub.root)
    assert list(found) == [TASK] and found[TASK]["commit"] == commit and "merged by hand" in found[TASK]["problem"]
    assert list(delivery.landed(hub.root)["commits"]) == [commit], "what is none of the team's is not kept"
    calls = len(hub.gh_calls())
    assert list(delivery.audit(hub.root)) == [TASK] and len(hub.gh_calls()) == calls, "nothing is asked twice"
    delivery.accept(hub.root, 7)
    assert delivery.audit(hub.root) == {}


def test_a_push_past_every_pull_request_is_found_too(hub):
    on_main(hub, "team/tasks/S1-T8/brief.md", hub.brief("S1-T8"), message="S1-T8: straight to the default branch")
    assert "merged by hand" in delivery.audit(hub.root)["S1-T8"]["problem"]


def test_a_commit_that_claims_a_delivery_is_compared_with_the_pull_request(hub):
    clone = hub.base / "somebody-else"
    on_main(hub, "src/feature.py")
    hub.write("team/tasks/S1-T3/brief.md", hub.brief(TASK), clone)
    hub.commit("S1-T3: a task (#7)\n\nKind: task\nTask: S1-T3\nDelivered-Head: " + hub.head_7, clone)
    hub.git("push", "-q", "origin", "HEAD:main", cwd=clone)
    assert "what landed differs" in delivery.audit(hub.root)[TASK]["problem"]


def test_merges_before_the_beginning_are_left_alone(hub):
    commit = hub.hub.merge_by_hand(7)
    hub.write("team/project.json", json.dumps(dict(hub.map(), delivery={"checks": [], "since": commit}), indent=2) + "\n")
    assert delivery.audit(hub.root) == {}, "the map names the beginning"
    shutil.rmtree(authorlib.folder(hub.root))
    hub.git("checkout", "-q", "--", "team/project.json")
    assert list(delivery.audit(hub.root)) == [TASK]
    pmap = teamlib.ProjectMap.load(hub.root)
    with delivery.scratch(hub.root, pmap) as place:
        place.default_tip()
        first = hub.git("rev-list", "--max-parents=0", "HEAD")
        assert delivery.beginning(hub.root, pmap, place) == first, "without it, the commit that brought `delivery.py` begins the count"


# --- the ticket ---

@pytest.fixture
def coordinator(hub):
    hub.records = hub.worktree("coordinator", "records")
    fixtures.hold(hub.records, "session-C", "coordinator", "records")
    return hub


def test_a_ticket_is_good_once_for_one_pull_request_at_one_commit(coordinator):
    root, head = coordinator.root, coordinator.head_7
    delivery.stage_ticket(root, "session-C", 7, head)
    for number, commit in ((8, head), (7, "b" * 40)):
        with pytest.raises(delivery.Refused, match="no ticket"):
            delivery.claim_ticket(root, number, commit)
    assert delivery.claim_ticket(root, 7, head)["session"] == "session-C"
    with pytest.raises(delivery.Refused, match="no ticket"):
        delivery.claim_ticket(root, 7, head)


def test_a_ticket_that_waited_is_no_ticket(coordinator):
    now = time.time()
    delivery.stage_ticket(coordinator.root, "session-C", 7, coordinator.head_7, now=now - delivery.TICKET_LIFE - 1)
    with pytest.raises(delivery.Refused, match="waited too long"):
        delivery.claim_ticket(coordinator.root, 7, coordinator.head_7, now=now)
    delivery.stage_ticket(coordinator.root, "session-C", 7, coordinator.head_7, now=now + 60)
    with pytest.raises(delivery.Refused):
        delivery.claim_ticket(coordinator.root, 7, coordinator.head_7, now=now)


def _take(arguments):
    root, head, gate = arguments
    while time.time() < gate:
        pass
    try:
        return bool(delivery.claim_ticket(root, 7, head))
    except delivery.Refused:
        return False


def test_of_two_that_take_one_ticket_at_one_moment_one_has_it(coordinator):
    import multiprocessing
    with multiprocessing.get_context("spawn").Pool(5) as pool:
        for _ in range(5):
            delivery.stage_ticket(coordinator.root, "session-C", 7, coordinator.head_7)
            gate = time.time() + 0.3
            assert sum(pool.map(_take, [(str(coordinator.root), coordinator.head_7, gate)] * 5, chunksize=1)) == 1


def test_only_the_session_that_is_the_coordinator_gets_a_ticket_and_uses_it(coordinator):
    root, head = coordinator.root, coordinator.head_7
    fixtures.hold(coordinator.tree, "session-D", "developer", TASK)
    for session, word in (("session-D", "only the Coordinator's session"), ("nobody", "only the Coordinator's session")):
        with pytest.raises(delivery.Refused, match=word):
            delivery.stage_ticket(root, session, 7, head)
    delivery.stage_ticket(root, "session-C", 7, head)
    fixtures.hold(coordinator.worktree("next", "records-next"), "session-N", "coordinator", "records")
    with pytest.raises(delivery.Refused, match="was released as the Coordinator"):
        delivery.deliver_with_ticket(root, 7, head)
    assert coordinator.hub.merges() == []


def test_a_coordinator_that_is_rotated_during_the_delivery_merges_nothing(coordinator, monkeypatch):
    root, head = coordinator.root, coordinator.head_7
    delivery.stage_ticket(root, "session-C", 7, head)
    judge = delivery.judge_task

    def slow(place, task):
        judge(place, task)
        fixtures.hold(coordinator.worktree("next", "records-next"), "session-N", "coordinator", "records")
    monkeypatch.setattr(delivery, "judge_task", slow)
    with pytest.raises(delivery.Refused, match="was released as the Coordinator"):
        delivery.deliver_with_ticket(root, 7, head)
    assert coordinator.hub.merges() == []


def test_with_its_ticket_the_coordinator_delivers(coordinator):
    delivery.stage_ticket(coordinator.root, "session-C", 7, coordinator.head_7)
    assert delivery.deliver_with_ticket(coordinator.root, 7, coordinator.head_7).certified


# --- the author's word ---

def test_an_approval_is_for_one_commit(hub):
    authorlib.approve_pull(hub.root, 7, hub.head_7)
    assert authorlib.approved_pull(hub.root, 7, hub.head_7) and authorlib.approved_pulls(hub.root) == {7: hub.head_7}
    assert not authorlib.approved_pull(hub.root, 7, "b" * 40) and not authorlib.approved_pull(hub.root, 8, hub.head_7)
    assert not authorlib.approved_pull(hub.root, 7, "") and not authorlib.approved_pull(hub.root, 9, "")
    deliver(hub)
    assert authorlib.approved_pulls(hub.root) == {}, "it is used up by the merge"


def test_the_green_checks_of_the_fake_are_the_ones_a_delivery_waits_for():
    assert [check["name"] for check in GREEN] == list(teamlib.DELIVERY_CHECKS)


# --- which run of a check counts ---

BEGAN, LATER, NEVER = "2026-12-24T10:00:00Z", "2026-12-24T11:00:00Z", "0001-01-01T00:00:00Z"
OLD = {"__typename": "CheckRun", "name": "tests", "status": "COMPLETED", "conclusion": "SUCCESS", "startedAt": BEGAN, "completedAt": "2026-12-24T10:05:00Z"}


def ran(status, conclusion="", ended=NEVER, **fields):
    return dict({"__typename": "CheckRun", "name": "tests", "status": status, "conclusion": conclusion, "startedAt": LATER, "completedAt": ended}, **fields)


@pytest.mark.parametrize("newer, code, kind", [
    (ran("IN_PROGRESS"), "IN_PROGRESS", delivery.Pending), (ran("QUEUED"), "QUEUED", delivery.Pending),  # as `gh` 2.107 shows them: with the year 1
    (ran("IN_PROGRESS", ended=""), "IN_PROGRESS", delivery.Pending), (ran("PENDING"), "PENDING", delivery.Pending),
    (ran("QUEUED", startedAt=NEVER), "QUEUED", delivery.Pending),
    ({"__typename": "StatusContext", "context": "tests", "state": "PENDING", "startedAt": LATER}, "PENDING", delivery.Pending),
    ({"__typename": "StatusContext", "context": "tests", "state": "EXPECTED", "startedAt": LATER}, "EXPECTED", delivery.Pending),
    (ran("COMPLETED", "CANCELLED", "2026-12-24T11:01:00Z"), "CANCELLED", delivery.Refused),
    (ran("COMPLETED", "STARTUP_FAILURE", "2026-12-24T11:01:00Z"), "STARTUP_FAILURE", delivery.Refused),
    (ran("COMPLETED", "STALE", "2026-12-24T11:01:00Z"), "STALE", delivery.Refused),
    (ran("COMPLETED", "FAILURE", "2026-12-24T11:01:00Z"), "FAILURE", delivery.Refused),
])
@pytest.mark.parametrize("turned", [False, True])
def test_an_older_success_does_not_stand_for_a_newer_run(hub, newer, code, kind, turned):
    runs = [newer, OLD] if turned else [OLD, newer]
    assert authorlib.check_states(runs) == {"tests": code}
    if not turned:
        hub.hub.set(7, statusCheckRollup=runs + GREEN[1:])
        refused(hub, "`tests`", kind=kind)


def test_a_newer_success_stands_whatever_was_before(hub):
    for older in (ran("COMPLETED", "CANCELLED", "2026-12-24T10:59:00Z", startedAt="2026-12-24T09:00:00Z"),
                  ran("COMPLETED", "FAILURE", "2026-12-24T12:00:00Z", startedAt="2026-12-24T09:00:00Z")):  # it began first and ended last
        assert authorlib.check_states([OLD, older]) == {"tests": "SUCCESS"}
    hub.hub.set(7, statusCheckRollup=[older, OLD] + GREEN[1:])
    assert deliver(hub).certified


def test_a_map_that_asks_for_no_check_gets_none_and_one_that_does_not_say_gets_the_three(hub):
    def names(**delivery_field):
        return teamlib.ProjectMap(dict(hub.map(), **delivery_field), hub.root).delivery_checks
    assert names(delivery={"checks": []}) == [] and names(delivery={"checks": ["a", "b"]}) == ["a", "b"]
    for unsaid in ({}, {"checks": "tests"}, {"checks": [""]}):
        assert names(delivery=unsaid) == list(teamlib.DELIVERY_CHECKS)
    hub.hub.set(7, statusCheckRollup=[])
    refused(hub, "`tests` is not reported", kind=delivery.Pending)
    on_main(hub, "team/project.json", json.dumps(dict(hub.map(), delivery={"checks": [], "since": ""}), indent=2) + "\n")
    assert deliver(hub).certified
    assert delivery.fields_of(hub.git("--git-dir", hub.remote, "show", "-s", "--format=%B", "main"))["Checks"] == "none, by the project map"


# --- what landed is judged by its files ---

@pytest.mark.parametrize("text", ["Kind: code", "Kind: records", "Kind: ordinary\nTask: S9-T9", "* S1-T3: the work\n\nKind: code\n\n* S1-T3: report 1"])
def test_the_text_of_a_merge_by_hand_hides_no_task_and_blames_no_other(hub, text):
    hub.hub.merge_by_hand(7, body=text)
    found = delivery.audit(hub.root)
    assert list(found) == [TASK] and found[TASK]["pr"] == 7 and "merged by hand" in found[TASK]["problem"]


def test_every_task_of_a_merge_by_hand_is_uncertified_and_accepted_with_it(hub):
    tree = hub.worktree("two", "two/tasks")
    for task in ("S1-T5", "S1-T6"):
        hub.write("team/tasks/%s/brief.md" % task, hub.brief(task), tree)
    hub.commit("two at once", tree)
    hub.git("push", "-q", "origin", "two/tasks", cwd=tree)
    hub.hub.open(8, "two/tasks", "two at once")
    hub.hub.merge_by_hand(8)
    found = delivery.audit(hub.root)
    assert sorted(found) == ["S1-T5", "S1-T6"] and {entry["pr"] for entry in found.values()} == {8}
    assert len(authorlib.holds(hub.root, ["S1-T5", "S1-T6", TASK])) == 2
    assert delivery.accept(hub.root, 8)["tasks"] == ["S1-T5", "S1-T6"] and delivery.audit(hub.root) == {}


def test_a_merge_by_hand_is_no_records_for_the_name_of_its_branch(hub):
    tree = hub.worktree("quick", "quick")
    hub.write("team/tasks/S1-T5/brief.md", hub.brief("S1-T5"), tree)
    hub.git("add", "-A", cwd=tree)
    hub.write("team/board.md", hub.read("team/board.md", tree) + "\n", tree)
    hub.commit("Records: a task that was dropped", tree)
    hub.git("push", "-q", "-f", "origin", "HEAD:records", cwd=tree)
    hub.hub.open(8, "records", "Records: a task that was dropped")
    hub.hub.merge_by_hand(8)
    assert delivery.audit(hub.root) == {}, "the Coordinator's records, whoever merged them"
    hub.git("fetch", "-q", "origin")
    hub.git("reset", "-q", "--hard", "origin/main", cwd=tree)
    hub.write("team/tasks/S1-T6/brief.md", hub.brief("S1-T6"), tree)
    hub.write("src/model.py", "VALUE = 9\n", tree)
    hub.commit("Records: and code", tree)
    hub.git("push", "-q", "-f", "origin", "HEAD:records", cwd=tree)
    hub.hub.open(9, "records", "Records: and code")
    hub.hub.merge_by_hand(9)
    assert list(delivery.audit(hub.root)) == ["S1-T6"]


# --- the author's word, and the record of what landed ---

def test_a_word_for_another_commit_is_dropped_and_a_mistyped_commit_costs_nothing(hub):
    authorlib.approve_pull(hub.root, 7, hub.head_7)
    refused(hub, "it changed since it was looked at", head="a" * 40)
    assert authorlib.approved_pulls(hub.root) == {7: hub.head_7}, "the slip was in the command"
    hub.write("src/model.py", "VALUE = 5\n", hub.tree)
    hub.commit("S1-T3: later", hub.tree)
    hub.git("push", "-q", cwd=hub.tree)
    refused(hub, "it changed since it was looked at", head=hub.head_7)
    assert authorlib.approved_pulls(hub.root) == {}


def test_a_word_for_a_closed_pull_request_is_dropped(hub):
    authorlib.approve_pull(hub.root, 7, hub.head_7)
    data = hub.hub.head(7)
    hub.git("push", "-q", "origin", "%s:refs/pull/7/head" % data, cwd=hub.tree)
    hub.hub.set(7, state="CLOSED")
    refused(hub, "PR 7 is closed")
    assert authorlib.approved_pulls(hub.root) == {}


@pytest.mark.parametrize("text", ["{broken", "[]", "{\"commits\": []}", "{\"commits\": {\"a\": 1}}"])
def test_a_record_of_what_landed_that_cannot_be_read_is_not_an_empty_one(hub, text):
    hub.hub.merge_by_hand(7)
    delivery.audit(hub.root)
    folder = authorlib.folder(hub.root)
    (folder / "delivered.json").write_text(text)
    assert "nobody knows what is certified" in authorlib.holds(hub.root, [TASK])[0] and authorlib.holds(hub.root, []) == []
    delivery.keep_landed(hub.root, {"c" * 40: delivery.landed_entry(9, "ordinary", [], None)})
    assert "nobody knows" in authorlib.holds(hub.root, [TASK])[0], "one more merge does not make it whole"
    assert [path.read_text() for path in folder.glob("delivered.damaged-*.json")] == [text]
    assert list(delivery.audit(hub.root)) == [TASK] and "merged by hand" in authorlib.holds(hub.root, [TASK])[0]


def test_another_beginning_in_the_map_is_followed_both_ways(hub):
    before = hub.git("rev-parse", "origin/main")
    commit = hub.hub.merge_by_hand(7)
    assert list(delivery.audit(hub.root)) == [TASK]

    def since(where):
        hub.write("team/project.json", json.dumps(dict(hub.map(), delivery={"checks": [], "since": where}), indent=2) + "\n")
        return list(delivery.audit(hub.root))
    assert since(commit) == [] and since(before) == [TASK]


def _write_many(arguments):
    root, first = arguments
    for number in range(first, first + 30):
        authorlib.approve_pull(root, number, "a" * 40)
        delivery.keep_landed(root, {"%040d" % number: delivery.landed_entry(number, "task", ["S1-T%d" % number], "a test")})
    return True


def test_what_many_write_into_the_author_s_record_at_once_is_all_there(hub):
    """Found in the review of Phase 1: every writer used one file name for its draft, and one took another's away."""
    import multiprocessing
    with multiprocessing.get_context("spawn").Pool(4) as pool:
        assert all(pool.map(_write_many, [(str(hub.root), 100 * n) for n in range(1, 5)], chunksize=1))
    wanted = sorted(100 * n + k for n in range(1, 5) for k in range(30))
    assert sorted(authorlib.approved_pulls(hub.root)) == wanted
    assert sorted(entry["pr"] for entry in authorlib.landed(hub.root)["commits"].values()) == wanted
    assert not [path.name for path in authorlib.folder(hub.root).iterdir() if "partial" in path.name]
