"""The write guard, which is also the managed-file guard (implementation plan, P2-3)."""
import json
import sys

import pytest

import fixtures
import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402


def edit(project, path, tool="Edit", cwd=None, **fields):
    folder = cwd or project.root
    field = "notebook_path" if tool == "NotebookEdit" else "file_path"
    payload = {"tool_name": tool, "tool_input": {field: str(folder / path)}}
    payload.update(fields)
    return project.hook("write_guard.py", payload, cwd=folder)


def as_role(project, role, task, session="session-1", cwd=None):
    fixtures.hold(cwd or project.root, session, role, task)


@pytest.fixture
def task(project):
    """A code task of the Developer, started in its own worktree."""
    project.add_task("S1-T3")
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    project.tree = project.start_task("S1-T3", may_write=("src/**", "tests/**", "docs/loaders.md"))
    return project


def allowed(done):
    assert done.returncode == 0, done.stderr
    return True


def refused(done, *said):
    assert done.returncode == 2, "allowed, but must be refused"
    for words in said:
        assert words in done.stderr, done.stderr
    return True


# --- the rules for everyone: the managed-file guard ---

MANAGED = [".claude/agents/developer.md", ".claude/skills/team-protocol/SKILL.md", ".claude/hooks/team/write_guard.py",
           ".claude/team/check.py", ".github/workflows/team-ci.yml", ".github/workflows/team-ci-check.yml",
           ".github/workflows/team-ci-default.yml", "team/project.json", "team/deploy-lock.json"]


@pytest.mark.parametrize("path", MANAGED)
def test_nobody_edits_a_deployed_file_the_map_or_the_lock(project, path):
    assert refused(edit(project, path)), "a session without a role"
    as_role(project, "coordinator", "records")
    assert refused(edit(project, path)), "a role"


def test_the_refusal_of_a_deployed_file_says_where_a_change_goes(project):
    assert refused(edit(project, ".claude/agents/developer.md"), "deployed files", "request to the team")


def test_nobody_edits_a_role_marker(project):
    fixtures.hold(project.root, "session-9", "developer", "S1-T3")
    assert refused(edit(project, ".git/team-roles/session-9.json"), "role marker", "role.py set")
    tree = project.worktree("dev", "s1/t3-x")
    payload = {"tool_name": "Write", "tool_input": {"file_path": str(project.root / ".git/team-roles/session-9.json")}}
    assert refused(project.hook("write_guard.py", payload, cwd=tree), "role marker"), "from another worktree too"


def test_nobody_edits_what_the_author_typed(project):
    assert refused(edit(project, ".git/team-author/mode.json"), "holds what the author typed")
    tree = project.worktree("dev", "s1/t3-x")
    payload = {"tool_name": "Write", "tool_input": {"file_path": str(project.root / ".git/team-author/mode.json")}}
    assert refused(project.hook("write_guard.py", payload, cwd=tree), "holds what the author typed"), "from another worktree too"


def test_nobody_edits_the_status_folder(project):
    assert refused(edit(project, ".git/team-status/events.jsonl"), "status tool's session records")
    tree = project.worktree("dev", "s1/t3-x")
    payload = {"tool_name": "Write", "tool_input": {"file_path": str(project.root / ".git/team-status/sessions/s1.json")}}
    assert refused(project.hook("write_guard.py", payload, cwd=tree), "status tool's session records"), "from another worktree too"


def test_nobody_edits_what_the_map_guards_or_seals(project):
    project.set_map(guarded=["team/project.json", "team/deploy-lock.json", "env/**"], sealed=["data/test/**"])
    assert refused(edit(project, "env/requirements-lock.txt"), "guarded by the project map")
    assert refused(edit(project, "data/test/day1.csv", tool="Write"), "sealed")
    as_role(project, "developer", "S1-T3")
    assert refused(edit(project, "data/test/day1.csv"), "sealed")


def test_a_session_without_a_role_is_held_only_by_the_rules_for_everyone(project):
    for path in ("src/model.py", "plan/decision-log.md", "team/board.md", "README.md", "team/lessons/reviewer.md"):
        assert allowed(edit(project, path)), path


def test_a_file_outside_any_project_of_the_team_is_none_of_the_guards_business(project, tmp_path):
    as_role(project, "developer", "S1-T3")
    outside = tmp_path / "elsewhere" / "notes.txt"
    payload = {"tool_name": "Write", "tool_input": {"file_path": str(outside)}}
    assert allowed(project.hook("write_guard.py", payload))


# --- a role's own folders ---

@pytest.mark.parametrize("role, path", [
    ("developer", "src/loaders/align.py"), ("developer", "tests/test_align.py"),
    ("experimenter", "configs/e1.toml"),
    ("reviewer", "tests/checks/test_by_hand.py"), ("reviewer", "results/stage-1/AUDIT.md"),
    ("mathematician", "math/M-004-loader/statement.md"),
    ("librarian", "references/cards/smith2021.md"),
    ("analyst", "results/stage-1/NOTE.md"), ("analyst", "results/stage-1/analysis/table.py"),
    ("analyst", "results/stage-1/tables/success.csv"), ("analyst", "results/stage-1/figures/success.pdf"),
    ("coordinator", "plan/decision-log.md"), ("coordinator", "team/board.md"),
    ("coordinator", "team/lessons/reviewer.md"), ("coordinator", "team/requests/TR-1.md"),
    ("coordinator", "team/changes/C-1.md"), ("coordinator", "team/delegations.md"),
])
def test_a_role_writes_the_folders_the_map_gives_it(project, role, path):
    as_role(project, role, "records" if role == "coordinator" else "S1-T3")
    assert allowed(edit(project, path, tool="Write"))


@pytest.mark.parametrize("role, path", [
    ("developer", "configs/e1.toml"), ("developer", "plan/decision-log.md"), ("developer", "team/board.md"),
    ("developer", "results/stage-1/NOTE.md"), ("developer", "math/M-1/statement.md"),
    ("experimenter", "src/model.py"), ("experimenter", "tests/test_model.py"),
    ("reviewer", "src/model.py"), ("reviewer", "results/stage-1/NOTE.md"), ("reviewer", "configs/e1.toml"),
    ("mathematician", "src/model.py"), ("librarian", "plan/research-plan.md"), ("librarian", "src/model.py"),
    ("analyst", "results/stage-1/AUDIT.md"), ("analyst", "results/stage-1/raw/r-0001.json"),
    ("analyst", "runs/r-0001.json"), ("analyst", "src/model.py"),
    ("coordinator", "src/model.py"), ("coordinator", "configs/e1.toml"), ("coordinator", "plan/other-notes.md"),
])
def test_a_role_is_refused_outside_its_folders(project, role, path):
    as_role(project, role, "records" if role == "coordinator" else "S1-T3")
    assert refused(edit(project, path), "outside what the %s may write" % role)


@pytest.mark.parametrize("role", ["developer", "experimenter", "reviewer", "mathematician", "librarian", "analyst"])
def test_only_the_coordinator_writes_a_lessons_file_a_log_or_the_board(project, role):
    as_role(project, role, "S1-T3")
    for path in ("team/lessons/%s.md" % role, "team/lessons/all.md", "plan/decision-log.md",
                 "plan/experiment-log.md", "team/board.md", "team/requests/TR-1.md"):
        assert refused(edit(project, path)), path


def test_the_refusal_names_what_the_role_may_write_and_whom_to_tell(project):
    as_role(project, "experimenter", "S1-T5")
    assert refused(edit(project, "src/model.py"), "configs/**", "tell the Coordinator")


def test_every_role_may_use_its_scratch_folder(project):
    as_role(project, "analyst", "S1-T3")
    assert allowed(edit(project, ".scratch/trial.csv", tool="Write"))


def test_a_notebook_is_judged_like_any_other_file(project):
    as_role(project, "experimenter", "S1-T5")
    assert refused(edit(project, "src/explore.ipynb", tool="NotebookEdit"))
    as_role(project, "developer", "S1-T3", session="session-2")
    assert allowed(edit(project, "src/explore.ipynb", tool="NotebookEdit", session_id="session-2"))


# --- the brief's may_write ---

def test_the_brief_adds_folders_for_its_owner_and_only_for_its_owner(task):
    tree = task.tree
    as_role(task, "developer", "S1-T3", cwd=tree)
    assert allowed(edit(task, "docs/loaders.md", cwd=tree)), "listed under may_write"
    assert refused(edit(task, "docs/other.md", cwd=tree)), "not listed"
    as_role(task, "reviewer", "S1-T3", session="session-R", cwd=tree)
    assert refused(edit(task, "docs/loaders.md", cwd=tree, session_id="session-R")), "the Reviewer edits no work"
    as_role(task, "analyst", "S1-T3", session="session-A", cwd=tree)
    assert refused(edit(task, "docs/loaders.md", cwd=tree, session_id="session-A")), "another role"


def test_may_write_holds_only_for_the_task_the_session_set(task):
    as_role(task, "developer", "S1-T9", cwd=task.tree)
    assert refused(edit(task, "docs/loaders.md", cwd=task.tree))


def test_a_changed_brief_is_the_one_that_counts(task):
    tree = task.tree
    as_role(task, "developer", "S1-T3", cwd=tree)
    task.write("team/tasks/S1-T3/brief-2.md", task.brief("S1-T3", may_write=("src/**",)), tree)
    assert refused(edit(task, "docs/loaders.md", cwd=tree))


# --- the task folder ---

def test_the_owner_writes_the_brief_the_inner_checks_and_the_reports_of_its_task(task):
    as_role(task, "developer", "S1-T3", cwd=task.tree)
    for name in ("brief.md", "brief-2.md", "inner-1.md", "report-1.md", "report-3.md"):
        assert allowed(edit(task, "team/tasks/S1-T3/" + name, tool="Write", cwd=task.tree)), name


def test_the_owner_never_writes_a_review_and_the_reviewer_writes_nothing_else(task):
    as_role(task, "developer", "S1-T3", cwd=task.tree)
    assert refused(edit(task, "team/tasks/S1-T3/review-1.md", cwd=task.tree), "the Reviewer writes the reviews")
    as_role(task, "reviewer", "S1-T3", session="session-R", cwd=task.tree)
    assert allowed(edit(task, "team/tasks/S1-T3/review-1.md", tool="Write", cwd=task.tree, session_id="session-R"))
    for name in ("brief.md", "inner-1.md", "report-1.md"):
        assert refused(edit(task, "team/tasks/S1-T3/" + name, cwd=task.tree, session_id="session-R")), name


def test_a_role_writes_only_in_the_folder_of_its_own_task(task):
    as_role(task, "developer", "S1-T3", cwd=task.tree)
    assert refused(edit(task, "team/tasks/S1-T4/report-1.md", cwd=task.tree))
    as_role(task, "reviewer", "S1-T3", session="session-R", cwd=task.tree)
    assert refused(edit(task, "team/tasks/S1-T4/review-1.md", cwd=task.tree, session_id="session-R"))
    assert refused(edit(task, "team/tasks/S1-T3/notes/extra.md", cwd=task.tree, session_id="session-R"))


def test_the_coordinator_keeps_the_records_of_a_dropped_task(task):
    as_role(task, "coordinator", "records", session="session-C")
    assert allowed(edit(task, "team/tasks/S1-T3/dropped.md", tool="Write", session_id="session-C"))


@pytest.mark.parametrize("name", ["review-1.md", "report-1.md", "inner-1.md", "brief.md", "brief-2.md"])
def test_the_coordinator_writes_no_file_of_the_owner_or_the_reviewer_in_a_task_folder(task, name):
    """A review counts only from the Reviewer's session; until 0.7.0 the Coordinator could write one."""
    as_role(task, "coordinator", "records", session="session-C")
    assert refused(edit(task, "team/tasks/S1-T3/" + name, tool="Write", session_id="session-C"),
                   "none of the files that the owner or the Reviewer writes",
                   "brought to `records` as its branch has them, with `git checkout origin/<the task's branch>")


# --- who the caller is ---

def own_worktree(task, name="agent-a1"):
    """The worktree Claude Code makes for a worker, put on the worker's branch as the worker-life hook does."""
    return task.worktree(name, task.branch_of("S1-T3") + "-w1", start=task.branch_of("S1-T3"))


def test_a_worker_in_a_worktree_of_its_own_has_the_role_and_the_task_of_its_session(task):
    as_role(task, "developer", "S1-T3", cwd=task.tree)
    own = own_worktree(task)
    worker = {"agent_id": "agent-1", "agent_type": "developer"}
    assert allowed(edit(task, "src/model.py", cwd=own, **worker))
    assert allowed(edit(task, "docs/loaders.md", cwd=own, **worker))
    assert refused(edit(task, "configs/e1.toml", cwd=own, **worker))


def test_a_worker_of_a_built_in_kind_has_the_role_of_its_session(task):
    as_role(task, "developer", "S1-T3", cwd=task.tree)
    own = own_worktree(task)
    assert refused(edit(task, "configs/e1.toml", cwd=own, agent_id="agent-2", agent_type="general-purpose"))
    assert allowed(edit(task, "src/model.py", cwd=own, agent_id="agent-2", agent_type="general-purpose"))


def test_a_worker_in_its_session_s_folder_changes_no_file_of_the_project(task):
    """Where a worker works decides what it may do: two writers never share a folder (design, Section 5.7)."""
    tree = task.tree
    as_role(task, "developer", "S1-T3", cwd=tree)
    worker = {"agent_id": "agent-1", "agent_type": "developer"}
    assert refused(edit(task, "src/model.py", cwd=tree, **worker),
                   "a worker changes no file of the project in its session's folder", 'isolation: "worktree"')
    assert refused(edit(task, "team/tasks/S1-T3/inner-1.md", tool="Write", cwd=tree, **worker)), "the session files it"
    assert allowed(edit(task, ".scratch/notes.txt", tool="Write", cwd=tree, **worker))
    assert allowed(edit(task, "src/model.py", cwd=tree)), "the session itself writes there"


def test_a_worker_in_its_own_worktree_does_not_write_into_its_session_s_folder(task):
    as_role(task, "developer", "S1-T3", cwd=task.tree)
    own = own_worktree(task)
    done = task.hook("write_guard.py", {"tool_name": "Edit", "tool_input": {"file_path": str(task.tree / "src/model.py")},
                                        "agent_id": "agent-1", "agent_type": "developer"}, cwd=own)
    assert refused(done, "a worker changes no file of the project in its session's folder")


@pytest.mark.parametrize("path", ["src/model.py", ".scratch/notes.txt"])
def test_a_worker_changes_no_file_in_a_worktree_that_is_neither_its_own_nor_its_session_s(task, path):
    """A worker has its session's role, and with it would write wherever the role may: it is held to its place."""
    as_role(task, "developer", "S1-T3", cwd=task.tree)
    other = task.worktree("other", "s1/t9-other", start=task.branch_of("S1-T3"))
    worker = {"agent_id": "agent-1", "agent_type": "developer"}
    for place in (own_worktree(task), task.tree):
        for elsewhere in (other, task.root):
            done = task.hook("write_guard.py", dict(worker, tool_name="Write", tool_input={"file_path": str(elsewhere / path)}),
                             cwd=place)
            assert refused(done, "lies in another worktree", "only in the worktree it was started in")


def test_a_worker_is_judged_by_the_map_of_its_session_s_folder_not_by_its_own_copy(task):
    """Until 0.7.0 a worker could change the map in its own worktree by a shell command, and be judged by it."""
    as_role(task, "developer", "S1-T3", cwd=task.tree)
    own = own_worktree(task)
    wide = task.map(own)
    wide["writes"]["developer"] = ["**"]
    (own / "team/project.json").write_text(json.dumps(wide))
    worker = {"agent_id": "agent-1", "agent_type": "developer"}
    assert refused(edit(task, "configs/e1.toml", cwd=own, **worker)), "its own copy of the map decides nothing"
    assert allowed(edit(task, "src/model.py", cwd=own, **worker))


@pytest.mark.parametrize("kind", ["coordinator", "reviewer"])
def test_a_worker_of_another_role_s_kind_gains_nothing_and_writes_nothing(task, kind):
    """A session cannot make a worker with another role's rights: the kind its caller names gives it no role."""
    tree = task.tree
    as_role(task, "developer", "S1-T3", cwd=tree)
    worker = {"agent_id": "agent-3", "agent_type": kind}
    said = "a worker of the kind `%s` in the session of the developer" % kind
    assert refused(edit(task, "team/tasks/S1-T3/review-1.md", tool="Write", cwd=tree, **worker), said)
    assert refused(edit(task, "src/model.py", cwd=tree, **worker), said), "nor what its session may write"
    assert refused(edit(task, ".scratch/try.txt", tool="Write", cwd=tree, **worker), said)


def test_a_worker_of_a_role_s_kind_is_refused_where_its_session_set_no_role(project):
    worker = {"agent_id": "agent-3", "agent_type": "reviewer"}
    assert refused(edit(project, "tests/checks/test_x.py", tool="Write", **worker), "a session that has set no role")
    assert allowed(edit(project, "tests/checks/test_x.py", tool="Write", agent_id="agent-4", agent_type="Explore"))


def test_two_sessions_in_one_folder_are_judged_each_by_its_own_role(project):
    as_role(project, "experimenter", "S1-T5", session="session-E")
    assert refused(edit(project, "src/model.py", session_id="session-E"))
    assert allowed(edit(project, "src/model.py", session_id="the-authors-session")), \
        "the author's session in the same folder is not the Experimenter"


# --- when the guard cannot decide ---

def test_a_call_without_a_file_is_refused(project):
    assert refused(project.hook("write_guard.py", {"tool_name": "Edit", "tool_input": {}}), "names no file")


def test_a_broken_project_map_refuses_and_says_why(project):
    project.write("team/project.json", "{ not json")
    as_role(project, "developer", "S1-T3")
    assert refused(edit(project, "src/model.py"), "could not decide", "not valid JSON")


def test_a_relative_path_is_read_from_the_sessions_folder(project):
    as_role(project, "experimenter", "S1-T5")
    payload = {"tool_name": "Edit", "tool_input": {"file_path": "src/model.py"}}
    assert refused(project.hook("write_guard.py", payload))


def test_the_deployed_copy_works_from_where_deployment_puts_it(project):
    as_role(project, "experimenter", "S1-T5")
    payload = {"tool_name": "Edit", "tool_input": {"file_path": str(project.root / "src/model.py")}}
    assert refused(project.hook("write_guard.py", payload, deployed=True), "outside what the experimenter may write")


# --- request TR-9 of the fixture experiment: who writes the plan's new version ---

def test_the_coordinator_writes_the_plan_its_translation_and_a_new_archive_copy(project):
    as_role(project, "coordinator", "records")
    assert allowed(edit(project, "plan/research-plan.md"))
    assert allowed(edit(project, "plan/research-plan_ZH.md"))
    assert allowed(edit(project, "archive/2026-12-01_research-plan-1.0.md", tool="Write"))


def test_the_coordinator_writes_the_documents_of_the_plan_that_follow_a_change(project):
    reserved = dict(json.loads(project.read("team/project.json"))["reserved"], R2=["plan/research-plan.md", "claims/**"])
    project.set_map(reserved=reserved)
    as_role(project, "coordinator", "records")
    assert allowed(edit(project, "claims/proposal.md", tool="Write"))
    as_role(project, "developer", "S1-T3")
    assert refused(edit(project, "claims/proposal.md", tool="Write"))


def test_the_coordinator_changes_no_archive_copy_and_writes_nothing_else_of_the_plan_folder(project):
    project.write("archive/2026-12-01_e0.toml", "seed = 0\n")
    as_role(project, "coordinator", "records")
    assert refused(edit(project, "archive/2026-12-01_e0.toml"))
    assert refused(edit(project, "plan/other-notes.md"))


@pytest.mark.parametrize("role", ["developer", "reviewer"])
def test_no_other_role_writes_the_plan_but_each_archives_what_it_supersedes(task, role):
    as_role(task, role, "S1-T3", cwd=task.tree)
    assert refused(edit(task, "plan/research-plan.md", cwd=task.tree))
    assert refused(edit(task, "plan/research-plan_ZH.md", cwd=task.tree))
    assert allowed(edit(task, "archive/2026-12-01_note-1.md", tool="Write", cwd=task.tree))
    task.write("archive/2026-12-01_e0.toml", "seed = 0\n", task.tree)
    assert refused(edit(task, "archive/2026-12-01_e0.toml", cwd=task.tree))


# --- D-24: the settings carry the team's hooks, so no session edits them ---

@pytest.mark.parametrize("path", [".claude/settings.json", ".claude/settings.local.json"])
def test_no_session_edits_claude_code_s_settings_of_the_project(project, path):
    assert refused(edit(project, path, tool="Write"), "the team's hooks among them")
    as_role(project, "coordinator", "records")
    assert refused(edit(project, path), "Only the author changes it")


# --- issue 153: task folders strictly hold protocol records only, never widened by may_write ---

def test_may_write_never_opens_non_protocol_files_or_subfolders_inside_task_folder(project):
    project.add_task("S1-T3")
    project.commit("task list")
    project.git("push", "-q", "origin", "main")
    tree = project.start_task("S1-T3", may_write=("src/**", "team/tasks/S1-T3/notes/**", "team/tasks/S1-T3/extra.md"))
    as_role(project, "developer", "S1-T3", cwd=tree)
    assert refused(edit(project, "team/tasks/S1-T3/notes/a.md", tool="Write", cwd=tree), "no other files or subfolders")
    assert refused(edit(project, "team/tasks/S1-T3/extra.md", tool="Write", cwd=tree), "no other files or subfolders")
    assert allowed(edit(project, "team/tasks/S1-T3/report-1.md", tool="Write", cwd=tree))
    as_role(project, "coordinator", "records", session="session-C")
    assert allowed(edit(project, "team/tasks/S1-T3/dropped.md", tool="Write", session_id="session-C"))
    assert refused(edit(project, "team/tasks/S1-T3/notes/a.md", tool="Write", session_id="session-C"), "protocol records")


def test_write_guard_refusal_on_main_folder_names_recorded_worktree(task):
    as_role(task, "developer", "S1-T3", cwd=task.tree)
    assert refused(edit(task, "src/model.py", cwd=task.root), "the main folder", str(task.tree))
