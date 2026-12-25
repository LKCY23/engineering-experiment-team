"""The shared code of the hooks and tools (implementation plan, P2-1)."""
import ast
import json
import sys

import pytest

import spec

sys.path.insert(0, str(spec.ROOT / "tools"))
import teamlib  # noqa: E402

import _skills_examples  # noqa: E402


# --- path patterns ---

@pytest.mark.parametrize("path, pattern, expected", [
    ("src/model.py", "src/**", True),
    ("src/deep/er/model.py", "src/**", True),
    ("src", "src/**", False),
    ("srcs/model.py", "src/**", False),
    ("plan/decision-log.md", "plan/decision-log.md", True),
    ("plan/decision-log.md.bak", "plan/decision-log.md", False),
    ("team/lessons/reviewer.md", "team/lessons/**", True),
    ("results/stage-1/NOTE.md", "results/*/NOTE.md", True),
    ("results/stage-1/deep/NOTE.md", "results/*/NOTE.md", False),
    ("results/stage-1/AUDIT.md", "results/*/NOTE.md", False),
    ("results/stage-1/tables/t.csv", "results/*/tables/**", True),
    (".claude/agents/developer.md", ".claude/**", True),
    ("CLAUDE.md", "CLAUDE.md", True),
    ("docs/CLAUDE.md", "CLAUDE.md", False),
    ("data/test/day1.csv", "data/test", True),
    ("data/testing/day1.csv", "data/test", False),
    ("tests/checks/test_x.py", "tests/checks/**", True),
    ("a/b/c.py", "**/c.py", True),
    ("c.py", "**/c.py", True),
    ("src/a.py", "src/?.py", True),
    ("src/ab.py", "src/?.py", False),
])
def test_a_pattern_matches_as_the_project_map_means_it(path, pattern, expected):
    assert teamlib.matches(path, pattern) is expected


def test_the_start_of_a_pattern_is_its_folder():
    assert teamlib.literal_prefix("data/test/**") == "data/test"
    assert teamlib.literal_prefix("data/heldout.csv") == "data/heldout.csv"
    assert teamlib.literal_prefix("results/*/NOTE.md") == "results"


@pytest.mark.parametrize("path, expected", [
    (".claude/agents/developer.md", True), (".claude/skills/team-protocol/SKILL.md", True),
    (".claude/hooks/team/write_guard.py", True), (".claude/team/check.py", True),
    (".github/workflows/team-ci.yml", True), (".github/workflows/team-ci-default.yml", True),
    (".github/workflows/team-ci-of-a-later-release.yml", True),
    (".claude/skills/my-own-skill/SKILL.md", False), (".claude/settings.json", False),
    (".github/workflows/ci.yml", False), ("team/board.md", False),
])
def test_the_deployed_files_are_the_teams(path, expected):
    assert teamlib.is_deployed(path) is expected


# --- the project map ---

def test_the_map_gives_paths_writers_and_the_default_branch(project):
    pmap = teamlib.ProjectMap.load(project.root)
    assert pmap.path("tasks") == "team/tasks"
    assert "src/**" in pmap.writes("developer")
    assert pmap.writes("nobody") == []
    assert pmap.default_branch == "main" and pmap.remote == "origin"
    assert pmap.default_ref() == "origin/main"
    assert pmap.learning is True
    assert pmap.reserved_classes(".claude/agents/developer.md") == ["R1"]
    assert pmap.reserved_classes("plan/research-plan.md") == ["R2"]
    assert pmap.reserved_classes("src/model.py") == []
    assert pmap.to_fill() == []


def test_the_map_says_which_fields_are_still_to_fill(project):
    project.set_map(ci_tests="TODO", tools={"math_proof": "TODO"})
    assert teamlib.ProjectMap.load(project.root).to_fill() == ["ci_tests", "tools.math_proof"]


def test_a_missing_or_broken_map_is_an_error_that_says_so(tmp_path):
    with pytest.raises(teamlib.TeamError, match="no project map"):
        teamlib.ProjectMap.load(tmp_path)
    (tmp_path / "team").mkdir()
    (tmp_path / "team" / "project.json").write_text("{ not json")
    with pytest.raises(teamlib.TeamError, match="not valid JSON"):
        teamlib.ProjectMap.load(tmp_path)


def test_the_root_of_a_project_is_found_from_any_path_inside_it(project, tmp_path):
    assert teamlib.project_root(project.root / "src" / "model.py") == project.root.resolve()
    assert teamlib.project_root(project.root / "src" / "new" / "file.py") == project.root.resolve()
    tree = project.worktree("other", "s1/t1-x")
    assert teamlib.project_root(tree / "src") == tree.resolve()
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    assert teamlib.project_root(outside / "file.txt") is None
    assert teamlib.relative(project.root / "src" / "model.py", project.root) == "src/model.py"
    assert teamlib.relative(outside / "x", project.root) is None


# --- records ---

def test_a_header_is_read_with_its_lists_numbers_and_flags():
    header, body = teamlib.split_record(
        "---\ntype: review\nid: S1-T3\nround: 2\nverdict: changes requested\ncommit: 1234567\n"
        "may_write: [src/**, tests/**]\ninputs: []\nsupersedes:\nai-drafted: true\n---\n\nS1-T3 · pass\n")
    assert header == {"type": "review", "id": "S1-T3", "round": 2, "verdict": "changes requested",
                      "commit": "1234567", "may_write": ["src/**", "tests/**"], "inputs": [],
                      "supersedes": "", "ai-drafted": True}
    assert body == "\nS1-T3 · pass\n"
    assert teamlib.first_line(body) == "S1-T3 · pass"


def test_a_file_without_a_header_has_an_empty_one_and_an_open_header_is_an_error():
    assert teamlib.split_record("# A log\n") == ({}, "# A log\n")
    with pytest.raises(teamlib.TeamError, match="not closed"):
        teamlib.split_record("---\ntype: brief\n")


@pytest.mark.parametrize("example", _skills_examples.RECORDS, ids=lambda example: example[0])
def test_every_example_record_of_the_protocol_is_read_as_the_protocol_writes_it(example):
    name, text = example
    header, body = teamlib.split_record(text)
    assert header["type"] in teamlib.RECORD_TYPES, name
    if header["type"] not in ("lessons", "request"):
        assert header["status"] in teamlib.STATUSES and header["ai-drafted"] is True
    if header["type"] in ("inner", "report", "review"):
        assert isinstance(header["round"], int)
    if header["type"] == "brief":
        assert isinstance(header["may_write"], list) and header["kind"] in teamlib.KINDS
        assert teamlib.OWNER_OF_KIND[header["kind"]] == header["owner"]
    if header["type"] == "review":
        assert header["verdict"] in teamlib.VERDICTS
        assert teamlib.first_line(body) == "%s · %s" % (header["id"], header["verdict"])


def test_the_report_of_the_protocol_is_read_part_by_part():
    header, body = teamlib.split_record(_skills_examples.record("report"))
    parts = teamlib.labelled(body)
    assert set(parts) >= {"Done when", "Changed", "Decisions", "Not done", "Review 1", "Models"}
    assert parts["Decisions"] == "D-301, D-304" and parts["Not done"] == "none"
    assert teamlib.answers("  F1 fixed in 8a1b2c3\n") == [(None, "F1", "fixed in 8a1b2c3")]
    assert [answer[1] for answer in teamlib.answers(parts["Review 1"])] == ["F1", "F2", "F3"]
    assert teamlib.answers(parts["Review 1"])[1][2].startswith("disputed:")


def test_the_findings_of_an_inner_check_and_of_a_review_are_read():
    _, body = teamlib.split_record(_skills_examples.record("inner"))
    found = teamlib.findings(body)
    assert [finding["id"] for finding in found] == ["F1"]
    assert found[0]["evidence"] == "src/loaders/align.py:41" and "weight" not in found[0]
    review = "S1-T3 · changes requested\n\nFindings:\nF1\nStatement: a test day opens\nEvidence:  pytest -k heldout\n" \
             "           fails\nAffects:   stage 6\nWeight:    blocks\nF2\nStatement: a typo\nEvidence:  x.py:3\n" \
             "Affects:   nothing\nWeight:    note\nNot checked: none\n"
    found = teamlib.findings(review)
    assert [(finding["id"], finding["weight"]) for finding in found] == [("F1", "blocks"), ("F2", "note")]
    assert found[0]["evidence"] == "pytest -k heldout fails"


def test_earlier_findings_name_their_review():
    _, body = teamlib.split_record(_skills_examples.record("review"))
    earlier = teamlib.answers(teamlib.labelled(body)["Earlier findings"])
    assert earlier[1] == ("review-1", "F2", 'withdrawn: brief.md, second "done when"')


def test_semicolon_separated_answers_ignore_semicolons_in_parentheses():
    line = "F1 fixed in 521cd39 (origin/main merged; check 6 passes); F2 fixed in 0c5b0f8 (derivation.md, ending in the status)"
    assert teamlib.answers(line) == [
        (None, "F1", "fixed in 521cd39 (origin/main merged; check 6 passes)"),
        (None, "F2", "fixed in 0c5b0f8 (derivation.md, ending in the status)"),
    ]
    assert teamlib.answers("review-1 F2 withdrawn: brief.md; review-1 F3 open") == [
        ("review-1", "F2", "withdrawn: brief.md"),
        ("review-1", "F3", "open"),
    ]


# --- tasks ---

def test_a_branch_names_its_task():
    assert teamlib.task_of_branch("s1/t3-loaders") == "S1-T3"
    assert teamlib.task_of_branch("s12/v1-check") == "S12-V1"
    assert teamlib.task_of_branch("s1/t3-loaders-w2") == "S1-T3"
    for branch in ("main", "records", "feature/x", "s1/t3", "s1/x3-loaders"):
        assert teamlib.task_of_branch(branch) is None
    assert teamlib.task_stage("S4-T11") == 4


def test_the_folder_of_a_task_shows_its_state_and_its_holder(project):
    pmap = teamlib.ProjectMap.load(project.root)
    tree = project.start_task("S1-T3")

    def task():
        return teamlib.Task.in_worktree(tree, pmap, "S1-T3")

    assert task().exists() and task().brief()["owner"] == "developer"
    assert (task().state(), task().holder()) == ("in progress", "developer")
    project.inner("S1-T3", 1, tree)
    assert task().holder() == "developer"
    project.report("S1-T3", 1, tree)
    assert (task().state(), task().holder()) == ("handed over", "reviewer")
    project.review("S1-T3", 1, tree, verdict="changes requested")
    assert (task().state(), task().holder()) == ("changes requested", "developer")
    project.inner("S1-T3", 2, tree)
    project.report("S1-T3", 2, tree)
    assert (task().state(), task().holder()) == ("handed over", "reviewer")
    project.review("S1-T3", 2, tree)
    assert (task().state(), task().holder()) == ("passed", None)
    assert task().last_round() == 2 and task().rounds("review") == [1, 2]
    assert not teamlib.Task.in_worktree(project.root, pmap, "S1-T3").exists()


def test_a_task_is_read_from_a_branch_as_from_a_worktree(project):
    pmap = teamlib.ProjectMap.load(project.root)
    tree = project.passed_task("S1-T3")
    remote = teamlib.Task.at(project.root, pmap, "S1-T3", "origin/" + project.branch_of("S1-T3"))
    assert remote.state() == "passed" and remote.files == teamlib.Task.in_worktree(tree, pmap, "S1-T3").files
    assert not teamlib.Task.at(project.root, pmap, "S1-T3", "origin/main").exists()


def test_a_changed_brief_is_the_one_in_force(project):
    pmap = teamlib.ProjectMap.load(project.root)
    tree = project.start_task("S1-T3")
    project.write("team/tasks/S1-T3/brief-2.md", project.brief("S1-T3", may_write=("src/**",)), tree)
    task = teamlib.Task.in_worktree(tree, pmap, "S1-T3")
    assert task.briefs() == ["brief.md", "brief-2.md"] and task.brief()["may_write"] == ["src/**"]


# --- the board, the logs, the delegations ---

def test_the_board_lists_its_tasks(project):
    pmap = teamlib.ProjectMap.load(project.root)
    assert teamlib.board_tasks(project.read("team/board.md")) == {}
    assert not teamlib.task_on_board(project.root, pmap, "S1-T3")
    project.add_task("S1-T3", state="approved")
    tasks = teamlib.board_tasks(project.read("team/board.md"))
    assert tasks["S1-T3"]["State"] == "approved" and tasks["S1-T3"]["Kind"] == "code"
    assert teamlib.task_on_board(project.root, pmap, "S1-T3")


def test_a_task_on_the_default_branch_or_on_records_is_on_the_board_everywhere(project):
    pmap = teamlib.ProjectMap.load(project.root)
    records = project.worktree("coordinator", "records")
    project.add_task("S1-T4", cwd=records)
    project.commit("board", records)
    tree = project.worktree("dev", "s1/t4-work")
    assert teamlib.task_on_board(tree, pmap, "S1-T4"), "read from the branch `records`"
    assert not teamlib.task_on_board(tree, pmap, "S1-T5")


LOG = """# Decision log

## Entries

### D-1 · 2026-12-01 · the tolerance · class 2 · decided
Trigger:    the plan leaves it open
Decision:   1e-6, by the Developer
Not taken:  1e-4: too coarse
Evidence:   tests/test_align.py

### D-2 · 2026-12-02 · dropping a method · class 3 · decided
Trigger:    it failed three rounds
Decision:   recorded as failing
Evidence:   S1-T4 review-3.md
Delegation: G-3

### D-3 · 2026-12-09 · review of stage 1 · class 1 · decided
Decision:   the author's marks
Marks:      D-1 confirmed; D-2 overridden
"""


def test_the_entries_of_a_decision_log_are_read_with_their_class_and_fields():
    entries = teamlib.log_entries(LOG)
    assert [(entry["id"], entry["class"]) for entry in entries] == [("D-1", 2), ("D-2", 3), ("D-3", 1)]
    assert entries[1]["fields"]["Delegation"] == "G-3"
    assert entries[2]["fields"]["Marks"] == "D-1 confirmed; D-2 overridden"
    assert teamlib.log_entries((spec.ROOT / "templates" / "decision-log.md").read_text()) == [], \
        "the form inside the template is an example, not an entry"


def test_the_delegations_are_read_and_the_form_in_the_template_is_not_one():
    template = (spec.ROOT / "templates" / "delegations.md").read_text()
    assert teamlib.delegations(template) == {}
    text = template + "\n## G-1 · Repeating a failed run\nKind of decision: repeats\nWho decides:      Coordinator\n" \
        "Bounds:           same code, at most twice\nTold:             at the close of the stage\n" \
        "Given:            2026-12-01, \"run it again\"\nStatus:           in force\n"
    found = teamlib.delegations(text)
    assert list(found) == ["G-1"] and found["G-1"]["fields"]["Status"] == "in force"


# --- lessons ---

LESSON = _skills_examples.LESSON


def test_a_lesson_is_read_with_its_fields_and_its_status():
    entries = teamlib.lessons("# Lessons: Reviewer\n\n## In effect\n\n" + LESSON + "\n")
    assert len(entries) == 1
    entry = entries[0]
    assert (entry["id"], entry["role"], entry["stage"], entry["from"]) == ("L-reviewer-3", "reviewer", 1, "S1-T4")
    assert set(entry["fields"]) == set(teamlib.LESSON_FIELDS) and entry["status"] == "provisional"
    assert entry["lines"][0].startswith("### L-reviewer-3") and entry["lines"][-1].startswith("Applied:")


@pytest.mark.parametrize("written, status", [
    ("provisional", "provisional"), ("active 2026-12-20", "active"), ("active, 2026-12-20", "active"),
    ("retired 2026-12-15, superseded by L-reviewer-3", "retired"), ("promoted: 0.2.0", "promoted"),
])
def test_the_status_of_a_lesson_is_its_first_word_whatever_follows_it(written, status):
    entry = teamlib.lessons(LESSON.replace("Status:    provisional", "Status:    " + written))[0]
    assert entry["status"] == status


def test_lessons_in_effect_are_read_from_the_default_branch_and_only_those_in_effect(project):
    pmap = teamlib.ProjectMap.load(project.root)
    assert teamlib.lessons_in_effect(project.root, pmap, "reviewer") == ""
    retired = LESSON.replace("L-reviewer-3", "L-reviewer-1").replace("provisional", "retired 2026-12-15, superseded by L-reviewer-3")
    text = project.read("team/lessons/reviewer.md").replace("## In effect\n", "## In effect\n\n" + LESSON + "\n") + "\n" + retired + "\n"
    project.write("team/lessons/reviewer.md", text)
    assert teamlib.lessons_in_effect(project.root, pmap, "reviewer") == "", "not yet on the default branch"
    project.commit("lessons")
    project.git("push", "-q", "origin", "main")
    printed = teamlib.lessons_in_effect(project.root, pmap, "reviewer")
    assert "L-reviewer-3" in printed and "L-reviewer-1" not in printed
    assert "follow the rule and tell the Coordinator" in printed
    assert teamlib.lessons_in_effect(project.root, pmap, "developer") == ""
    assert teamlib.lessons_in_effect(project.root, pmap, "Explore") == ""
    tree = project.worktree("old", "s1/t1-old", start="origin/main~1")
    assert "L-reviewer-3" in teamlib.lessons_in_effect(tree, teamlib.ProjectMap.load(tree), "reviewer"), \
        "a worktree cut earlier still gets the current lessons"
    off = teamlib.ProjectMap(dict(pmap.data, learning="off"), project.root)
    assert teamlib.lessons_in_effect(project.root, off, "reviewer") == ""


# --- role markers ---

def test_a_role_is_kept_under_the_sessions_id_and_shared_by_all_worktrees(project):
    tree = project.worktree("dev", "s1/t3-work")
    teamlib.write_marker(tree, "session-A", "developer", "S1-T3")
    teamlib.write_marker(project.root, "session-B", "experimenter", "S1-T5")
    assert teamlib.read_marker(project.root, "session-A")["role"] == "developer"
    assert teamlib.read_marker(tree, "session-B")["task"] == "S1-T5"
    assert teamlib.read_marker(tree, "session-C") is None and teamlib.read_marker(tree, "") is None
    assert teamlib.marker_dir(tree) == teamlib.marker_dir(project.root)
    assert teamlib.marker_just_set(tree, "developer", "S1-T3", 120)["session"] == "session-A"
    assert teamlib.marker_just_set(project.root, "developer", "S1-T3", 120) is None, "another worktree's session"
    assert teamlib.marker_just_set(tree, "developer", "S1-T5", 120) is None
    assert not (teamlib.marker_dir(tree) / teamlib.SHARED_MARKER).exists(), "no record is shared by the sessions"
    assert project.git("status", "--porcelain") == "", "a marker is never a change to the repository"


def test_the_role_of_a_caller_is_the_role_its_session_set_whatever_kind_it_is(project):
    teamlib.write_marker(project.root, "session-A", "developer", "S1-T3")

    def role(**fields):
        return teamlib.role_of(project.root, fields)

    assert role(session_id="session-A") == ("developer", "S1-T3")
    assert role(session_id="session-A", agent_type="developer") == ("developer", "S1-T3")
    assert role(session_id="session-A", agent_type="Explore") == ("developer", "S1-T3")
    assert role(session_id="session-A", agent_type="reviewer") == ("developer", "S1-T3"), "a kind gives no role"
    assert role(session_id="session-other") == (None, None)
    assert role(session_id="session-other", agent_type="analyst") == (None, None)
    assert role() == (None, None)


def test_a_worker_of_a_role_s_kind_belongs_only_in_a_session_of_that_role():
    assert teamlib.not_its_kind("developer", "developer") is None
    assert teamlib.not_its_kind("developer", "Explore") is None and teamlib.not_its_kind(None, None) is None
    assert "the kind `reviewer` in the session of the developer" in teamlib.not_its_kind("developer", "reviewer")
    assert "a session that has set no role" in teamlib.not_its_kind(None, "analyst")


def test_a_call_from_a_worker_of_another_role_s_kind_is_refused_and_a_session_s_own_kind_is_not_judged(project):
    teamlib.write_marker(project.root, "session-A", "developer", "S1-T3")
    teamlib.check_kind(project.root, {"session_id": "session-A", "agent_id": "a1", "agent_type": "developer"})
    teamlib.check_kind(project.root, {"session_id": "session-A", "agent_type": "reviewer"})
    with pytest.raises(teamlib.Refusal, match="this call comes from a worker of the kind `reviewer`"):
        teamlib.check_kind(project.root, {"session_id": "session-A", "agent_id": "a1", "agent_type": "reviewer"})


# --- every deployed file ---

DEPLOYED = sorted(list((spec.ROOT / "tools").glob("*.py")) + list((spec.ROOT / "hooks").glob("*.py")))


@pytest.mark.parametrize("path", DEPLOYED, ids=lambda path: path.name)
def test_a_deployed_file_can_be_read_by_an_older_python_so_that_it_can_say_what_it_needs(path):
    # A file that an older Python cannot even read fails before its first line runs,
    # and Claude Code lets the call through. So the syntax stays readable for 3.8.
    ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 8))


@pytest.mark.parametrize("path", DEPLOYED, ids=lambda path: path.name)
def test_a_deployed_file_uses_only_the_standard_library(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names.add(node.module.split(".")[0])
    assert names <= set(sys.stdlib_module_names) | {"teamlib", "authorlib", "installed", "slots", "delivery", "check"}, names - set(sys.stdlib_module_names)


def test_the_guard_runner_refuses_on_a_refusal_and_on_any_error(monkeypatch, capsys):
    import io

    def run(decide, text="{}"):
        monkeypatch.setattr(sys, "stdin", io.StringIO(text))
        code = teamlib.run_guard(decide, "test guard")
        return code, capsys.readouterr().err

    def refuse(_):
        raise teamlib.Refusal("not yours")

    def crash(_):
        raise KeyError("role")

    assert run(lambda _: None) == (0, "")
    code, said = run(refuse)
    assert code == 2 and "[team test guard] not yours" in said
    code, said = run(crash)
    assert code == 2 and "could not decide, so it refuses" in said and "KeyError" in said
    code, said = run(lambda _: None, text="not json")
    assert code == 2 and "could not decide" in said
    assert json.loads("{}") == {}
