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
ROLE_FILES = {path.stem: path.read_text(encoding="utf-8") for path in sorted((spec.ROOT / "agents").glob("*.md"))}
BLOCK = (spec.ROOT / "templates" / "CLAUDE.block.md").read_text(encoding="utf-8")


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
    places += [sentence(PROTOCOL, "| A worker that writes |"), sentence(STAGE_START, "| 5 | Parallel pieces are the exception."),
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
