"""A rule that two deployed texts state must say the same in both (issues 67 and 73).

Twice a text was corrected in one file and left as it was in another. Each test here names one rule,
the places that state it, and the words every place must carry. A new duplicate gets a test of its own.
"""
import re

import spec

import _skills

PROTOCOL = _skills.text("team-protocol")
PULL_REQUESTS = _skills.text("team-protocol", "reference/pull-requests.md")
HANDOVER = _skills.text("team-protocol", "reference/handover.md")
RECORDS = _skills.text("team-protocol", "reference/records.md")
COORDINATE = _skills.text("team-coordinate")
STAGE_START = _skills.text("team-coordinate", "reference/stage-start.md")
DECISIONS = _skills.text("team-coordinate", "reference/decisions.md")
ROLE_FILES = {path.stem: _skills.as_tracked(path.read_text(encoding="utf-8")) for path in sorted((spec.ROOT / "agents").glob("*.md"))}
BLOCK = (spec.ROOT / "templates" / "CLAUDE.block.md").read_text(encoding="utf-8")
CLOSING = _skills.text("team-protocol", "reference/closing-worktrees.md")
TASK_FLOW = _skills.text("team-coordinate", "reference/task-flow.md")
WORKER_PARALLEL = _skills.text("team-worker-parallel")
WORKER_LIFE = (spec.ROOT / "hooks" / "worker_life.py").read_text(encoding="utf-8")
WRITE_GUARD = (spec.ROOT / "hooks" / "write_guard.py").read_text(encoding="utf-8")


def code(text):
    """The text of a hook's message as the hook's file holds it: over several lines, in pieces."""
    return re.sub(r'"\s*\n\s*"', "", text)


def sentence(text, start):
    """The sentence or table row of a text that holds these words."""
    found = [line for line in text.split("\n") if start in line]
    assert len(found) == 1, (start, len(found))
    return found[0]


def test_what_makes_a_records_pull_request_reserved():
    places = [sentence(PULL_REQUESTS, "A records pull request merges by itself"),
              sentence(STAGE_START, "| How they reach the default branch |")]
    for place in places:
        for words in ("delegations file", "plan", "stage note to accepted", "the author merges it"):
            assert words in place, (words, place[:80])


def test_what_the_coordinator_commits_on_records():
    places = [sentence(COORDINATE, "| 2 | Work in your own worktree, on the branch `records`"),
              sentence(ROLE_FILES["coordinator"], "| Where | In your own worktree, on the branch `records`")]
    for place in places:
        for words in ("board", "logs", "change requests", "drafts of delegations", "lessons", "requests to the team",
                      "plan", "translation", "archive copy", "`check.py --accept-note`"):
            assert words in place, (words, place[:80])


def test_where_a_slip_is_named():
    places = [sentence(PROTOCOL, "| Any other rule was not kept | A slip |"), sentence(DECISIONS, "A role sorts a rule that was not kept")]
    for place in places:
        for words in ("`Slip:`", "report", "review", "message", "decision log"):
            assert words in place, (words, place[:80])
    assert "`Slip:`" in sentence(HANDOVER, "The task folder, `<tasks>/<id>/`, holds the records")


def test_the_one_line_of_a_stage_note_that_a_tool_sets():
    for place in (sentence(RECORDS, "| Knowledge | Edited until checked"), sentence(COORDINATE, "| 2 | Work in your own worktree")):
        assert "`check.py --accept-note`" in place


def test_which_check_counts_before_a_push():
    assert "`python3 .claude/team/check.py --task <id>`" in sentence(PULL_REQUESTS, "| `team-check` before the pass |")
    assert "`python3 .claude/team/check.py --task <id>`" in sentence(HANDOVER, "| 5 | Write `report-<n>.md` and commit it.")
    assert "first push" in sentence(PULL_REQUESTS, "| `team-check` before the pass |").lower()


def test_parallel_work_is_turned_on_by_the_brief_wherever_workers_are_named():
    """The scheduling rule (design, Section 5.7): every text that speaks of workers says the same of parallel pieces."""
    places = [sentence(text, "Your session does the work itself.") for text in ROLE_FILES.values()]
    places += [sentence(PROTOCOL, "| A worker that writes |"), sentence(STAGE_START, "| 2 | Parallel pieces are the exception."),
               sentence(HANDOVER, "| `workers` |")]
    for place in places:
        assert "`workers`" in place, place[:80]
    assert "only where a task's brief turns it on" in sentence(BLOCK, "- A role does its work in its own session.")
    for place in places[:len(ROLE_FILES)] + [sentence(BLOCK, "- A role does its work in its own session.")]:
        assert not re.search(r"parallel pieces of its work and|that can run in parallel, for", place), "the old standing permission"


def test_a_worker_sets_no_role_wherever_a_role_is_set():
    for name, text in ROLE_FILES.items():
        assert "A worker skips this step" in sentence(text, "`python3 .claude/team/role.py set %s" % name), name
    assert "A worker skips step 1" in PROTOCOL and "do not run `role.py`" in PROTOCOL


def test_which_refused_calls_a_worker_sends_again():
    """The protocol's Section 7 has one case that is the caller's to put right; a worker is told of the same one."""
    for place in (sentence(PROTOCOL, "| A refused call |"), code(WORKER_LIFE)):
        for words in ("not got around", "in one case only: once", "automatic permission mode", "once more",
                      "every other refused call in your report"):
            assert words in place, words
    assert "lets the call be sent once more" in spec.section(PROTOCOL, "7. When work is blocked")


def test_who_files_the_inner_check():
    """The worker reports and the owner files: a worker changes no file in its session's folder."""
    design = spec.document("task-workflow.md")
    for place in (sentence(HANDOVER, "| `inner-<n>.md` |"), sentence(design, "| `inner-<n>.md` |")):
        assert "The owner, as its fresh worker reported it" in place
    assert "Inner check: the owner, as its fresh worker reported it" in sentence(RECORDS, "| Task folder | `tasks` |")
    assert "You file what it found" in sentence(PROTOCOL, "| A worker that reads or checks |")


def test_the_limit_of_writing_workers_where_the_author_set_none():
    places = [sentence(STAGE_START, "| 2 | Parallel pieces are the exception."), sentence(DECISIONS, "| Using one is logged like a class 2 choice |"),
              sentence(HANDOVER, "| `workers` |"), sentence(WORKER_PARALLEL, "The team's scheduling rule:")]
    for place in places:
        assert "the team's own" in place and re.search(r"\b2\b", place), place[:80]
    for place in places[:2]:
        assert "class 2 entry that names" in place, "the Coordinator's choice within the limit is logged, and names it"


def test_the_limit_counts_the_workers_of_a_task_that_run_at_once():
    places = [sentence(HANDOVER, "| `workers` |"), sentence(PROTOCOL, "| A worker that writes |"),
              sentence(WORKER_PARALLEL, "description:")]
    for place in places:
        assert "at once" in place, place[:80]
    assert "may use at once for parallel pieces: %d" in (spec.ROOT / "tools" / "check.py").read_text(encoding="utf-8")


def test_a_raised_build_runs_in_a_writing_worker_that_a_new_brief_allows():
    places = [sentence(PROTOCOL, "A raise applies to a subagent:"), sentence(TASK_FLOW, '| 8 | You, on "changes requested" |'),
              sentence(STAGE_START, "A brief is never rewritten.")]
    for place in places:
        assert "`workers: 1`" in place and "E1" in place, place[:80]
    assert "rule E1 raised" in sentence(PROTOCOL, "| What a worker is for |") and "rule E1 raised" in sentence(HANDOVER, "| `workers` |")
    for place in (sentence(STAGE_START, "A brief is never rewritten."), sentence(HANDOVER, "| `workers` |"),
                  sentence(WORKER_PARALLEL, "The team's scheduling rule:")):
        assert "whatever the limit" in place, "a raised build is no parallel work: " + place[:80]


def test_a_sub_session_is_the_one_second_session_of_a_role_and_the_author_s():
    places = [sentence(PROTOCOL, "| A sub-session |"), sentence(STAGE_START, "| One session for each role |"),
              sentence(STAGE_START, "| Parallel work |"), sentence(ROLE_FILES["coordinator"], "You never start a second session of a role")]
    for place in places:
        assert "sub-session" in place and "author" in place, place[:80]
    for place in (sentence(STAGE_START, "| 2 | Parallel pieces are the exception."), sentence(HANDOVER, "| `workers` |")):
        assert re.search(r"sub-session.*`Parallel:?` names it", place), "its log entry is named in the brief's body"


def test_an_attempt_that_was_given_up_is_deleted_by_its_role_and_named():
    rows = [sentence(CLOSING, "| 3 | Save or discard."), sentence(CLOSING, "| 5 | Delete the branch |"),
            sentence(CLOSING, "| No force |"), sentence(CLOSING, "| Orphan commits need the author |")]
    for row in rows[:2] + rows[3:]:
        assert "given up" in row, row[:60]
    assert "`check.py --workers` prints" in rows[0] and "`-D`" in rows[1] and "two cases of step 5" in rows[2]
    assert "or to close an attempt you have given up" in sentence(PROTOCOL, "| Merging and closing |")
    assert "where you have given this attempt up" in (spec.ROOT / "tools" / "check.py").read_text(encoding="utf-8")


def test_how_the_records_of_a_dropped_task_reach_records():
    command = "`git checkout origin/<the task's branch> -- "
    assert command in sentence(TASK_FLOW, "| Dropped |") and command in code(WRITE_GUARD)
    assert "`dropped.md`" in sentence(TASK_FLOW, "| Dropped |") and "`dropped.md`" in code(WRITE_GUARD)


def test_what_every_role_writes_besides_its_folders():
    row = sentence(PROTOCOL, "| You write only your own folders |")
    assert "archive folder" in row and "role file" in row
    assert "archive copy" in sentence(ROLE_FILES["coordinator"], "| Where | In your own worktree, on the branch `records`")


def test_a_typed_limit_holds_at_once_and_is_no_delegation():
    """The author's typed command sets the limit in the author's record: no entry, no pull request, no merge to wait for."""
    assert "holds from the next start of a writing worker" in WORKER_PARALLEL and "change nothing" in WORKER_PARALLEL
    assert "is no entry of this file" in (spec.ROOT / "templates" / "delegations.md").read_text(encoding="utf-8")
    assert "is no delegation" in sentence(spec.document("decision-rights.md"), "The limit of parallel writing workers")
    assert "/team-worker-parallel" not in sentence(DECISIONS, "| Only the author gives one |")
    assert "`Limit`" not in sentence(DECISIONS, "The fields of an entry:")
    assert "level 1" not in WORKER_PARALLEL, "the levels are the design's words, which no role reads"


def test_where_a_kept_report_is_read():
    for place in (sentence(PROTOCOL, "| Its report |"), code((spec.ROOT / "hooks" / "command_guard.py").read_text(encoding="utf-8")),
                  (spec.ROOT / "tools" / "check.py").read_text(encoding="utf-8")):
        assert "check.py --workers <worker id>" in place or "check.py --workers %s" in place


def test_a_sub_session_has_a_worktree_of_its_own():
    for row in (sentence(PROTOCOL, "| A sub-session |"), sentence(STAGE_START, "| One session for each role |")):
        assert "in a worktree of its own" in row
    assert "so a sub-session has one of its own" in spec.document("task-workflow.md")


def test_how_a_role_is_started_in_a_worktree_that_is_there():
    """The refusal of the guard, what the Coordinator reads, and the design. None asks for a name that the Coordinator does not know."""
    row = sentence((spec.ROOT / "skills" / "team-coordinate" / "reference" / "stage-start.md").read_text(encoding="utf-8"), "| Who starts it |")
    guard = code((spec.ROOT / "hooks" / "session_guard.py").read_text(encoding="utf-8"))
    design = sentence(spec.document("plugin.md"), "| A role in a worktree that is there already")
    for place in (row, guard, design):
        assert "`use_worktree: false`" in place and "`cd <worktree> && eet role set <role> <task>`" in place and "`cd <worktree> &&`" in place
    assert "`preset`" not in row and "`preset`" not in guard and "needs no `preset`" in design
