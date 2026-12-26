"""What the Coordinator delivers without the author, and what waits (tools/delivery.py, `judge_rules`).

These rules stood in the command guard until 0.25.0, which asked GitHub for the files. Now they are judged from the commits
themselves, by the default branch's map. What autopilot opens is in tests/hooks/test_autopilot.py.
"""
import json
import sys

import pytest

import spec
from github import rules_on

sys.path.insert(0, str(spec.ROOT / "tools"))
import authorlib  # noqa: E402
import delivery  # noqa: E402


def waits(project, files, *words, **fields):
    with pytest.raises(delivery.Refused) as error:
        rules_on(project, files, **fields)
    for word in words:
        assert word in str(error.value), str(error.value)


def on_main(project, path, text):
    project.write(path, text)
    project.commit("before")
    project.git("push", "-q", "origin", "HEAD:main")


def test_what_touches_no_reserved_path_needs_nobody(project):
    assert rules_on(project, {"src/model.py": "VALUE = 2\n", "team/tasks/S1-T3/review-1.md": "x\n"}) is None


@pytest.mark.parametrize("files, group", [
    ([".claude/agents/developer.md"], "R1"), (["src/model.py", "team/models.json"], "R1"), (["plan/research-plan.md"], "R2"),
    (["data/train/day1.csv"], "R5"), (["CLAUDE.md"], "R1"), ([".github/workflows/ci.yml"], "R1"),
])
def test_a_reserved_path_waits_for_the_author(project, files, group):
    waits(project, {name: "changed\n" for name in files}, "reserved", group, "The author merges it")


def test_a_reserved_file_that_is_moved_away_or_a_file_moved_into_a_reserved_folder_waits_too(project):
    waits(project, {"plan/research-plan.md": None, "src/plan_copy.md": project.read("plan/research-plan.md")}, "plan/research-plan.md", "R2")
    waits(project, {"src/model.py": None, "data/train/model.py": project.read("src/model.py")}, "data/train/model.py", "R5")


def test_a_sealed_path_waits_where_the_map_does_not_reserve_it_and_in_autopilot(project):
    project.set_map(sealed=["data/held-out/**"], reserved={"R2": ["plan/research-plan.md"]})
    project.commit("the map")
    project.git("push", "-q", "origin", "HEAD:main")
    for mode in ({"mode": "manual"}, {"mode": "autopilot"}):
        authorlib.set_mode(project.root, mode)
        waits(project, {"data/held-out/day.csv": "1\n"}, "reserved", "data/held-out/day.csv (sealed)", "in every mode")


def test_the_reserved_paths_are_read_from_the_default_branch_not_from_the_pull_request(project):
    opened = dict(project.map(), reserved={name: [] for name in ("R1", "R2", "R3", "R4", "R5", "R6")})
    waits(project, {"team/project.json": json.dumps(opened), "plan/research-plan.md": "mine\n"}, "R1", "R2")


DELEGATIONS = """# Delegations

Only the author gives one.

```
## G-9 · an example in a fence
Status: in force
```

## Entries
"""


def delegation(number, status, bounds="the same code", title="Repeating a failed run"):
    return "\n## G-%d · %s\nKind of decision: repeating a run\nBounds: %s\nStatus: %s\n" % (number, title, bounds, status)


def change_of_delegations(project, before, after):
    on_main(project, "team/delegations.md", before)
    return {"team/delegations.md": after, "team/board.md": project.read("team/board.md") + "\n"}


@pytest.mark.parametrize("before, after", [
    (DELEGATIONS, DELEGATIONS + delegation(1, "proposed")),
    (DELEGATIONS + delegation(1, "proposed"), DELEGATIONS + delegation(1, "proposed", "another bound")),
    (DELEGATIONS + delegation(1, "proposed"), DELEGATIONS + delegation(1, "withdrawn on 2026-12-01")),
    (DELEGATIONS + delegation(1, "proposed"), DELEGATIONS),
    (DELEGATIONS + delegation(1, "in force"), DELEGATIONS + delegation(1, "withdrawn on 2026-12-01")),
    (DELEGATIONS + delegation(1, "in force"), DELEGATIONS + delegation(1, "in force") + delegation(2, "proposed")),
])
def test_proposing_or_withdrawing_a_delegation_needs_nobody(project, before, after):
    """The map of the project still lists the file under R1: what is changed in the file decides."""
    assert rules_on(project, change_of_delegations(project, before, after), branch="records") is None


@pytest.mark.parametrize("before, after, why", [
    (DELEGATIONS, DELEGATIONS + delegation(1, "in force"), "G-1 is put in force"),
    (DELEGATIONS + delegation(1, "proposed"), DELEGATIONS + delegation(1, "in force"), "G-1 is put in force"),
    (DELEGATIONS + delegation(1, "withdrawn on 2026-12-01"), DELEGATIONS + delegation(1, "in force"), "G-1 is put in force"),
    (DELEGATIONS + delegation(1, "withdrawn on 2026-12-01"), DELEGATIONS + delegation(1, "proposed"), "back to proposed"),
    (DELEGATIONS + delegation(1, "in force"), DELEGATIONS + delegation(1, "in force", "any code"), "more than its status"),
    (DELEGATIONS + delegation(1, "in force"), DELEGATIONS, "G-1, which was approved, is gone"),
    (DELEGATIONS, DELEGATIONS + delegation(1, "valid"), 'G-1 has the status "valid"'),
    (DELEGATIONS, DELEGATIONS.replace("Only the author gives one.", "The Coordinator gives them."), "the text around the entries"),
])
def test_giving_or_changing_a_delegation_is_the_author_s(project, before, after, why):
    waits(project, change_of_delegations(project, before, after), "reserved", why, "The author merges it", branch="records")


def test_in_machine_mode_the_delegations_file_stays_with_the_classes_of_the_map(project):
    project.set_map(github_identity="machine", reserved={"R1": ["team/delegations.md"]})
    project.commit("machine mode")
    project.git("push", "-q", "origin", "HEAD:main")
    waits(project, {"team/delegations.md": project.read("team/delegations.md") + delegation(1, "proposed")}, "reserved", "R1", branch="records")


def test_a_records_pull_request_that_accepts_a_stage_note_is_reserved(project):
    """Issue 55: the author's merge of that pull request is the acceptance of the note."""
    files = {"plan/decision-log.md": project.read("plan/decision-log.md") + "x\n", "results/stage-1/NOTE.md": "accepted\n"}
    waits(project, files, "reserved", "sets a stage note to accepted", "results/stage-1/NOTE.md", "the author's merge is the acceptance",
          branch="records")
    assert rules_on(project, files, branch="s1/t4-results") is None, "a task's own pull request that changes its note goes as before"


STANDING = """### L-all-1 · 2026-12-08 · stage 1 · from D-3
When:      running any check or pilot in this project
Do:        run multi-file tests and pilots on compute-host inside the scratch folder
Why:       local laptop runs starve interactive sessions
Evidence:  D-3
Verified:  Author, 2026-12-08
Scope:     project
Status:    standing
Applied:   0 · defects despite it: 0
"""
PROVISIONAL = STANDING.replace("Verified:  Author", "Verified:  Coordinator").replace("Status:    standing", "Status:    provisional")


def lessons(project, entry):
    return project.read("team/lessons/all.md").replace("## In effect\n", "## In effect\n\n" + entry + "\n") if entry else \
        project.read("team/lessons/all.md")


def test_a_provisional_lesson_needs_nobody(project):
    assert rules_on(project, {"team/lessons/all.md": lessons(project, PROVISIONAL)}, branch="records") is None


@pytest.mark.parametrize("before, after, expected", [
    ("", STANDING, "L-all-1 is set to `standing`"),
    (PROVISIONAL, STANDING, "L-all-1 is set to `standing`"),
    (STANDING, STANDING.replace("Status:    standing", "Status:    retired 2026-12-09, superseded"), "L-all-1 leaves `standing` (retired)"),
    (STANDING, STANDING.replace("compute-host", "other-host"), "L-all-1 (standing) is changed"),
])
def test_a_standing_lesson_waits_for_the_author_even_in_autopilot(project, before, after, expected):
    files = {"team/lessons/all.md": lessons(project, after)}
    if before:
        on_main(project, "team/lessons/all.md", lessons(project, before))
    for mode in ({"mode": "manual"}, {"mode": "autopilot"}):
        authorlib.set_mode(project.root, mode)
        waits(project, files, "reserved", expected, "Standing lessons are the author's rules", branch="records")
