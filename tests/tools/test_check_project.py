"""P2-7: `check.py` with no option runs the eleven checks of the project (docs/DESIGN.md, Section 8).

Every test starts from a project in which all eleven pass, breaks one thing, and
expects the check that guards it to fail, and no other.
"""
from __future__ import annotations

import json
import re

import pytest

import _sound
import spec
from _sound import check, failed, under
from fixtures import Project


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return _sound.build(Project(tmp_path_factory.mktemp("sound")))


@pytest.fixture
def sound(built):
    """The sound project; whatever a test leaves in its main folder is thrown away afterwards."""
    yield built
    built.git("reset", "-q", "--hard", "origin/main")
    built.git("clean", "-q", "-fdx")


@pytest.fixture
def grown(sound):
    """The sound project, for a test that changes its default branch: the branch is put back afterwards."""
    before = sound.git("rev-parse", "origin/main")
    yield sound
    sound.git("push", "-q", "--force", "origin", before + ":refs/heads/main")
    sound.git("fetch", "-q", "origin")


def merge(project, message):
    """Put what the main folder holds onto the default branch."""
    project.git("add", "-A")
    project.git("commit", "-q", "-m", message)
    project.git("push", "-q", "origin", "HEAD:main")
    project.git("fetch", "-q", "origin")


def only(output, number):
    assert failed(output) == [number], output


# --- the whole ---


def test_a_sound_project_passes_every_check(sound):
    code, output, _ = check(sound)
    assert code == 0, output
    assert failed(output) == []
    assert "11 of 11 passed" in output


def test_the_checks_are_those_of_the_design(sound):
    rows = spec.table(spec.section(spec.document("DESIGN.md"), "8. Maintenance"), "#")
    _, output, _ = check(sound)
    printed = re.findall(r"^  \[x\] +(\d+)  (.*)$", output, re.M)
    assert printed == [(number, text) for number, text in rows]


def test_a_failed_check_gives_exit_code_2_and_says_what_is_wrong(sound):
    sound.write("results/stage-1/AUDIT.md", "")
    code, output, _ = check(sound)
    assert code == 2
    assert "10 of 11 passed" in output or "9 of 11 passed" in output
    assert "results/stage-1/AUDIT.md" in output


def test_outside_a_project_it_stops_with_a_reason(tmp_path, project):
    done = project.tool("check.py", cwd=tmp_path)
    assert done.returncode == 2
    assert "team/project.json" in done.stderr


# --- 1: headers and ids ---


@pytest.mark.parametrize("field", ["type", "id", "role", "date", "status", "inputs", "ai-drafted", "round"])
def test_1_a_record_without_a_field_of_its_header(sound, field):
    path = "team/tasks/S1-T1/report-1.md"
    text = sound.read(path)
    line = next(line for line in text.split("\n") if line.startswith(field + ":"))
    sound.write(path, text.replace(line + "\n", "", 1))
    code, output, _ = check(sound)
    assert code == 2
    only(output, 1)
    assert "report-1.md: the header has no `%s`" % field in output


@pytest.mark.parametrize("old, new, said", [
    ("type: report", "type: review", "its place calls for 'report'"),
    ("id: S1-T1", "id: S1-T2", "its place calls for 'S1-T1'"),
    ("status: submitted", "status: done", "the status 'done'"),
    ("round: 1", "round: 2", "its name calls for 1"),
    ("ai-drafted: true", "ai-drafted: false", "`ai-drafted` is not true"),
])
def test_1_a_record_with_a_wrong_value_in_its_header(sound, old, new, said):
    path = "team/tasks/S1-T1/report-1.md"
    sound.write(path, sound.read(path).replace(old, new, 1))
    _, output, _ = check(sound)
    only(output, 1)
    assert said in output


def test_1_a_brief_names_a_kind_and_an_owner_of_the_team(sound):
    path = "team/tasks/S1-T1/brief.md"
    sound.write(path, sound.read(path).replace("kind: code", "kind: plumbing", 1).replace("owner: developer", "owner: intern", 1))
    _, output, _ = check(sound)
    assert 1 in failed(output)
    assert "the kind 'plumbing'" in output and "the owner 'intern' is not a role" in output


def test_1_a_review_names_one_of_the_three_verdicts(sound):
    path = "team/tasks/S1-T1/review-1.md"
    sound.write(path, sound.read(path).replace("verdict: pass", "verdict: fine", 1))
    _, output, _ = check(sound)
    assert 1 in failed(output)
    assert "the verdict 'fine'" in output


def test_1_a_record_without_any_header(sound):
    sound.write("references/cards/jones2020.md", "Source: Jones 2020\n")
    _, output, _ = check(sound)
    only(output, 1)
    assert "references/cards/jones2020.md: no header" in output


INDEX = """---
type: index
id: reference-index
role: librarian
date: 2026-12-03
status: submitted
inputs: [plan/research-plan.md]
supersedes:
ai-drafted: true
---

# Reference index

| Key | Source | Copy | Cards | Answers |
|---|---|---|---|---|
| smith2021 | Smith (2021) | smith2021.pdf, sha256 807d007f | [card](cards/smith2021.md) | none |
"""


def index(sound, *changes):
    text = INDEX if (sound.root / "references/cards/smith2021.md").is_file() else INDEX.replace("[card](cards/smith2021.md)", "none")
    for old, new in changes:
        assert old in text
        text = text.replace(old, new)
    sound.write("references/index.md", text)
    return check(sound)


def test_1_the_reference_index_has_a_type_of_its_own(sound):
    code, output, _ = index(sound)
    assert code == 0 and "the form before the index had a type" not in output, output


def test_1_the_index_as_it_was_written_before_it_had_a_type_passes_with_a_note(sound):
    """The fixture experiment's index says `type: note`; an update of the team may not fail its pull requests."""
    code, output, _ = index(sound, ("type: index", "type: note"))
    assert code == 0, output
    assert "note: check 1: references/index.md says `type: note`" in output


@pytest.mark.parametrize("old, new, said", [
    ("type: index", "type: card", "the type is 'card', and its place calls for 'index'"),
    ("id: reference-index", "id: stage-1", "the id is 'stage-1', and its place calls for 'reference-index'"),
    ("id: reference-index", "id:", "its place calls for 'reference-index'"),
    ("role: librarian\n", "", "the header has no `role`"),
    ("ai-drafted: true", "ai-drafted: false", "`ai-drafted` is not true"),
    (INDEX.split("# Reference")[0], "", "references/index.md: no header"),
])
def test_1_an_index_with_another_header(sound, old, new, said):
    _, output, _ = index(sound, (old, new))
    only(output, 1)
    assert said in output


def test_1_a_note_of_a_stage_is_still_a_note_and_no_other_place_takes_the_older_form(sound):
    path = "results/stage-1/NOTE.md"
    text = sound.read(path)
    sound.write(path, text.replace("type: note", "type: index"))
    _, output, _ = check(sound)
    assert 1 in failed(output) and "its place calls for 'note'" in output


def test_7_an_input_and_a_link_of_the_index(sound):
    _, output, _ = index(sound, ("plan/research-plan.md", "references/cards/gone.md"), ("| Smith (2021) |", "| [Smith](gone.pdf) |"))
    only(output, 7)
    assert "its input references/cards/gone.md does not exist" in output and "the link to gone.pdf leads nowhere" in output


def test_1_two_records_of_one_kind_with_one_id(sound):
    sound.write("references/cards/smith2021b.md", _sound.CARD)
    _, output, _ = check(sound)
    only(output, 1)
    assert "the id smith2021 is used by two card records" in output


def test_1_a_request_to_the_team_has_its_own_header(sound):
    request = ("---\ntype: request\nid: TR-1\nkind: lesson\nstatus: drafted\nsource: L-reviewer-1\n"
               "team_version: 0.1.0\nissue:\n---\n\n## Issue\n\nTitle: a title\n\n## Evidence\n\nThe review.\n")
    sound.write("team/requests/TR-1.md", request)
    assert check(sound)[0] == 0
    sound.write("team/requests/TR-1.md", request.replace("status: drafted", "status: filed"))
    _, output, _ = check(sound)
    only(output, 1)
    assert "no issue number" in output
    sound.write("team/requests/TR-1.md", request.replace("kind: lesson", "kind: wish"))
    _, output, _ = check(sound)
    only(output, 1)
    assert "the kind 'wish'" in output


# --- 2 and 3: the board, the folders, the verdicts, the audits ---


def test_2_a_merged_task_without_a_folder(sound):
    sound.add_task("S1-T9", state="merged")
    _, output, _ = check(sound)
    only(output, 2)
    assert "S1-T9 is merged on the board, but has no folder" in output


def test_2_an_open_task_needs_no_folder_yet(sound):
    for number, state in enumerate(("proposed", "approved", "in progress", "handed over", "in review"), 2):
        sound.add_task("S1-T%d" % number, state=state)
    assert check(sound)[0] == 0


def test_2_a_blocked_task_stands_on_the_author_s_list(sound):
    sound.add_task("S1-T8", state="blocked")
    board = sound.read("team/board.md")
    _, output, _ = check(sound)
    only(output, 2)
    assert "S1-T8 is blocked, and the board's list for the author does not name it" in output
    sound.write("team/board.md", board + "| L-1 | 1 Dec | a question | S1-T8 | D-4 |\n")
    assert check(sound)[0] == 0
    sound.write("team/board.md", board.partition("\n## For the author")[0])
    assert check(sound)[0] == 0, "a board of an earlier release has no list"


def test_2_a_state_that_is_not_one_of_a_task(sound):
    sound.add_task("S1-T9", state="almost done")
    _, output, _ = check(sound)
    only(output, 2)
    assert "'almost done'" in output


def test_2_a_dropped_task_keeps_its_folder_with_the_note(sound):
    sound.add_task("S1-T9", state="dropped")
    _, output, _ = check(sound)
    only(output, 2)
    sound.write("team/tasks/S1-T9/brief.md", sound.brief("S1-T9"))
    _, output, _ = check(sound)
    only(output, 2)
    assert "has no dropped.md" in output
    sound.write("team/tasks/S1-T9/dropped.md", "Dropped on 2026-12-08: D-9.\n")
    assert check(sound)[0] == 0


def test_2_and_3_the_board_is_ahead_of_the_folder(sound):
    path = "team/tasks/S1-T1/review-1.md"
    sound.write(path, sound.read(path).replace("verdict: pass", "verdict: changes requested").replace("· pass", "· changes requested"))
    _, output, _ = check(sound)
    assert failed(output) == [2, 3, 9]
    assert 'S1-T1 is merged on the board, but its folder shows "changes requested"' in output
    assert "protocol check 4" in output


def test_2_handed_over_on_the_board_without_a_report(sound):
    sound.add_task("S1-T9", state="handed over")
    sound.write("team/tasks/S1-T9/brief.md", sound.brief("S1-T9"))
    _, output, _ = check(sound)
    only(output, 2)
    assert "S1-T9 is handed over on the board, but its folder has no report" in output


def test_2_the_folder_may_be_ahead_of_the_board(sound):
    """On a task's branch the board is as old as the last merge of the default branch."""
    sound.set_state("S1-T1", "in progress")
    assert check(sound)[0] == 0


def test_3_an_accepted_note_without_an_audit(sound):
    (sound.root / "results/stage-1/AUDIT.md").unlink()
    _, output, _ = check(sound)
    only(output, 3)
    assert "results/stage-1/NOTE.md is accepted, but there is no AUDIT.md beside it" in output


def test_3_an_accepted_note_whose_audit_did_not_pass(sound):
    path = "results/stage-1/AUDIT.md"
    sound.write(path, sound.read(path).replace("verdict: pass", "verdict: changes requested"))
    _, output, _ = check(sound)
    only(output, 3)


def test_3_a_note_that_is_not_accepted_needs_no_audit(sound):
    (sound.root / "results/stage-1/AUDIT.md").unlink()
    path = "results/stage-1/NOTE.md"
    sound.write(path, sound.read(path).replace("status: accepted", "status: submitted"))
    assert check(sound)[0] == 0


# --- 4: the logs and the archive ---


def test_4_an_entry_added_at_the_end_of_the_decision_log(sound):
    entry = ("\n### D-5 · 2026-12-11 · the number of sweeps · class 1 · decided\nTrigger:    a slow run\n"
             "Decision:   100\nNot taken:  1000\nEvidence:   configs/e1.toml\n")
    sound.write("plan/decision-log.md", sound.read("plan/decision-log.md") + entry)
    assert check(sound)[0] == 0


def test_4_an_entry_of_the_decision_log_rewritten(sound):
    sound.write("plan/decision-log.md", sound.read("plan/decision-log.md").replace("1e-6, by the Developer", "1e-7, by the Developer"))
    _, output, _ = check(sound)
    only(output, 4)
    assert "plan/decision-log.md was rewritten" in output


def test_4_an_entry_of_the_decision_log_removed(sound):
    text = sound.read("plan/decision-log.md")
    sound.write("plan/decision-log.md", text[:text.index("### D-4")])
    _, output, _ = check(sound)
    assert 4 in failed(output)


def test_4_a_run_s_row_completed_and_results_named_in_the_experiment_log(sound):
    text = sound.read("plan/experiment-log.md")
    text = text.replace("| r-0002 | configs/e1.toml | 2 | 2026-12-05 11:00 | — | — |",
                        "| r-0002 | configs/e1.toml | 2 | 2026-12-05 11:00 | 2026-12-05 11:20 | failed |\n"
                        "| r-0003 | configs/e1.toml | 2 | 2026-12-05 12:00 | 2026-12-05 12:30 | finished |")
    text = text.replace("Results:\n", "Results:     results/stage-1/NOTE.md\n")
    sound.write("plan/experiment-log.md", text + "\n## E-2 · stage 1 · a second experiment\n\nOpened:      2026-12-11\n")
    code, output, _ = check(sound)
    assert code == 0, output


@pytest.mark.parametrize("old, new", [
    ("| r-0001 | configs/e1.toml | 1 | 2026-12-05 10:00 | 2026-12-05 10:40 | finished |",
     "| r-0001 | configs/e1.toml | 1 | 2026-12-05 10:00 | 2026-12-05 10:40 | failed |"),
    ("| r-0002 | configs/e1.toml | 2 | 2026-12-05 11:00 | — | — |", ""),
    ("Hypotheses:  H1", "Hypotheses:  H1, H2"),
    ("Problems:    none", ""),
])
def test_4_a_line_of_the_experiment_log_rewritten_or_removed(sound, old, new):
    text = sound.read("plan/experiment-log.md")
    assert old in text
    sound.write("plan/experiment-log.md", text.replace(old, new))
    _, output, _ = check(sound)
    only(output, 4)
    assert "plan/experiment-log.md: this line was removed or rewritten" in output


def test_4_a_file_of_the_archive_changed_or_removed(sound):
    sound.write("archive/2026-12-01_e0.toml", "seed = 9\n")
    _, output, _ = check(sound)
    only(output, 4)
    assert "archive/2026-12-01_e0.toml was changed in the archive" in output
    (sound.root / "archive/2026-12-01_e0.toml").unlink()
    _, output, _ = check(sound)
    only(output, 4)
    assert "was removed from the archive" in output


def test_4_a_file_of_the_archive_that_is_not_text_and_one_whose_name_is_not_ascii(grown):
    """The archive of a real project holds figures and compiled papers."""
    for name in ("archive/figure.pdf", "archive/图 1.png"):
        (grown.root / name).write_bytes(b"%PDF-1.5\n%\xd0\xd4\xc5\xd8\n\r\n\x00")
    merge(grown, "an archive with figures")
    code, output, _ = check(grown)
    assert code == 0, output
    (grown.root / "archive/图 1.png").write_bytes(b"\xd0other")
    (grown.root / "archive/figure.pdf").unlink()
    _, output, _ = check(grown)
    only(output, 4)
    assert "archive/图 1.png was changed in the archive" in output and "archive/figure.pdf was removed from the archive" in output


def test_4_where_the_default_branch_is_not_fetched_the_archive_is_not_judged(grown):
    head = grown.git("rev-parse", "HEAD")
    grown.git("update-ref", "-d", "refs/remotes/origin/main")
    try:
        code, output, errors = check(grown)
        assert "Traceback" not in output + errors and "unknown revision" not in output + errors, output + errors
        assert 4 not in failed(output)
    finally:
        grown.git("update-ref", "refs/remotes/origin/main", head)


def own_log(sound):
    """A log in a project's own form: an index and a table at its top, and the entries below."""
    sound.set_map(decision_log_form="own")
    sound.write("plan/decision-log.md", "# Path log\n\n| Entry | Question |\n|---|---|\n| D-1 | Which? |\n\n```\nStage 0\n└─ D-1 the first\n```\n\n"
                "### D-1 · 1 Dec 2026 · author · open\n- **Trigger:** a question\n- **Chosen:** a\n")
    merge(sound, "a log of its own form")


def test_4_in_a_log_of_the_project_s_own_form_the_index_the_table_and_the_status_of_an_entry_change(grown):
    own_log(grown)
    text = grown.read("plan/decision-log.md")
    text = text.replace("| D-1 | Which? |\n", "").replace("└─ D-1 the first", "├─ D-1 the first\n└─ D-2 the second").replace("author · open", "author · confirmed")
    grown.write("plan/decision-log.md", text + "\n### D-2 · 2 Dec 2026 · author · open\n- **Trigger:** another\n")
    assert 4 not in failed(check(grown)[1])


@pytest.mark.parametrize("old, new", [("- **Chosen:** a\n", "- **Chosen:** b\n"), ("- **Trigger:** a question\n", "")])
def test_4_in_a_log_of_the_project_s_own_form_the_text_of_an_entry_stays(grown, old, new):
    own_log(grown)
    grown.write("plan/decision-log.md", grown.read("plan/decision-log.md").replace(old, new))
    _, output, _ = check(grown)
    assert 4 in failed(output) and "plan/decision-log.md: this line was removed or rewritten" in output


def test_4_a_file_added_to_the_archive(sound):
    sound.write("archive/2026-12-11_e1.toml", "seed = 1\n")
    assert check(sound)[0] == 0


# --- 6: provenance ---


def test_6_a_table_without_a_provenance_file(sound):
    sound.write("results/stage-1/tables/extra.csv", "a,b\n")
    _, output, _ = check(sound)
    only(output, 6)
    assert "results/stage-1/tables/extra.csv has no provenance file beside it" in output


def test_6_a_figure_is_held_to_the_same(sound):
    sound.write("results/stage-1/figures/success.png", "png")
    _, output, _ = check(sound)
    only(output, 6)
    sound.write("results/stage-1/figures/success.provenance.json", _sound.PROVENANCE)
    assert check(sound)[0] == 0


@pytest.mark.parametrize("field", ["script", "commit", "runs"])
def test_6_a_provenance_file_without_one_of_its_three_fields(sound, field):
    data = json.loads(_sound.PROVENANCE)
    del data[field]
    sound.write("results/stage-1/tables/success.csv.provenance.json", json.dumps(data))
    _, output, _ = check(sound)
    only(output, 6)
    assert "names no %s" % field in output


def test_6_a_run_that_has_no_record(sound):
    data = json.loads(_sound.PROVENANCE)
    data["runs"].append("r-0007")
    sound.write("results/stage-1/tables/success.csv.provenance.json", json.dumps(data))
    _, output, _ = check(sound)
    only(output, 6)
    assert "names the run r-0007, which has no record" in output
    sound.write("runs/r-0007.json", "{}")
    assert check(sound)[0] == 0


@pytest.mark.parametrize("line, named", [("r-0007/metrics.json", True), ("./r-0007/metrics.json", True),
                                         ("*r-0007.json", True), ("r-0070/metrics.json", False)])
def test_6_a_run_listed_in_sha256sums_in_a_folder_of_its_own(sound, line, named):
    """A project that keeps its runs outside git commits their checksums: a run is named by the first part of its path."""
    data = json.loads(_sound.PROVENANCE)
    data["runs"].append("r-0007")
    sound.write("results/stage-1/tables/success.csv.provenance.json", json.dumps(data))
    sums = sound.root / "runs/SHA256SUMS"
    sound.write("runs/SHA256SUMS", (sums.read_text() if sums.is_file() else "") + "%s  %s\n" % ("a" * 64, line))
    code, output, _ = check(sound)
    assert (code == 0) is named, output


def test_6_a_file_inside_a_run_s_folder_is_no_run(sound):
    data = json.loads(_sound.PROVENANCE)
    data["runs"].append("metrics")
    sound.write("results/stage-1/tables/success.csv.provenance.json", json.dumps(data))
    sums = sound.root / "runs/SHA256SUMS"
    sound.write("runs/SHA256SUMS", (sums.read_text() if sums.is_file() else "") + "%s  r-0007/metrics.json\n" % ("a" * 64))
    _, output, _ = check(sound)
    only(output, 6)


@pytest.mark.parametrize("line, run_id, named", [
    ("S6-T14_safe-rl_0.json", "S6-T14_safe-rl_0", True),
    ("r-0008/metrics.json", "r-0008", True),
    ("./r-0008/metrics.json", "r-0008", True),
    ("runs/r-0008/metrics.json", "r-0008", True),
    ("S6-T14_safe-rl_0.json", "S6-T14", False),
    ("r-0080/metrics.json", "r-0008", False),
])
def test_6_a_run_listed_in_a_per_task_sha256_file(sound, line, run_id, named):
    """Issue 142 (TR-14): per-task `runs/<task>.sha256` satisfies check 6 without copying lines into `runs/SHA256SUMS`,
    and the manifest filename `S6-T14.sha256` itself does not impersonate a run named `S6-T14`."""
    data = json.loads(_sound.PROVENANCE)
    data["runs"].append(run_id)
    sound.write("results/stage-1/tables/success.csv.provenance.json", json.dumps(data))
    sound.write("runs/S6-T14.sha256", "%s  %s\n" % ("b" * 64, line))
    code, output, _ = check(sound)
    assert (code == 0) is named, output


def test_6_a_script_that_does_not_exist(sound):
    (sound.root / "results/stage-1/analysis/table_success.py").unlink()
    _, output, _ = check(sound)
    only(output, 6)
    assert "which does not exist" in output


def test_6_a_provenance_file_that_is_not_json(sound):
    sound.write("results/stage-1/tables/success.csv.provenance.json", "script: x")
    _, output, _ = check(sound)
    only(output, 6)


# --- 7: links ---


def test_7_an_input_of_a_brief_that_does_not_exist(sound):
    path = "team/tasks/S1-T1/brief.md"
    sound.write(path, sound.read(path).replace("inputs: []", "inputs: [references/cards/smith2021.md, references/cards/lee2019.md]"))
    _, output, _ = check(sound)
    only(output, 7)
    assert "its input references/cards/lee2019.md does not exist" in output
    assert "smith2021.md does not" not in output


def test_7_a_newer_brief_replaces_or_inherits_inputs(sound):
    """Issue 143 (TR-15): check 7 validates `inputs` from the newest brief that names them."""
    brief1_path = "team/tasks/S1-T1/brief.md"
    brief1 = sound.read(brief1_path)
    sound.write(brief1_path, brief1.replace("inputs: []", "inputs: [data/missing/SHA256SUMS]"))
    _, output, _ = check(sound)
    only(output, 7)

    # brief-2.md replaces `inputs` with an existing path -> check 7 passes!
    sound.write("team/tasks/S1-T1/brief-2.md", brief1.replace("inputs: []", "inputs: [references/cards/smith2021.md]"))
    code, output, _ = check(sound)
    assert code == 0, output

    # brief-3.md leaves `inputs:` bare (not a bracketed list) -> inherits brief-2.md's valid inputs!
    bare_inputs = brief1.replace("inputs: []", "inputs:")
    sound.write("team/tasks/S1-T1/brief-3.md", bare_inputs)
    code, output, _ = check(sound)
    assert code == 0, output

    # If brief-2.md itself has a missing input and brief-3.md leaves `inputs:` bare, check 7 still catches brief-2.md!
    sound.write("team/tasks/S1-T1/brief-2.md", brief1.replace("inputs: []", "inputs: [references/cards/gone.md]"))
    _, output, _ = check(sound)
    only(output, 7)
    assert "brief-2.md: its input references/cards/gone.md does not exist" in output

    # brief-4.md explicitly writes `inputs: []` -> clears brief-2.md's missing input!
    sound.write("team/tasks/S1-T1/brief-4.md", brief1)
    code, output, _ = check(sound)
    assert code == 0, output


def test_7_an_input_named_inside_the_task_folder_or_in_another_task(sound):
    path = "team/tasks/S1-T1/review-1.md"
    text = sound.read(path)
    assert "inputs: [report-1.md, inner-1.md]" in text
    sound.write(path, text.replace("inputs: [report-1.md, inner-1.md]", "inputs: [report-1.md, inner-4.md, S1-T8 review-1.md]"))
    _, output, _ = check(sound)
    only(output, 7)
    assert "its input inner-4.md does not exist" in output and "its input S1-T8 review-1.md does not exist" in output


def test_7_an_input_outside_the_repository_is_named_and_not_resolved(sound):
    """Request TR-10 of the fixture experiment: such an input passed on the author's machine and failed in CI."""
    brief = sound.read("team/tasks/S1-T1/brief.md")
    sound.write("team/tasks/S1-T1/brief.md",
                brief.replace("inputs: []", "inputs: [/nowhere/outside/the/repository/paper.pdf, ~/sources/paper.pdf]"))
    code, output, _ = check(sound)
    assert 7 not in failed(output), output
    sound.write("team/tasks/S1-T1/brief.md", brief)


def test_7_a_link_of_a_note_that_leads_nowhere(sound):
    path = "results/stage-1/NOTE.md"
    sound.write(path, sound.read(path).replace("tables/success.csv", "tables/gone.csv"))
    _, output, _ = check(sound)
    only(output, 7)
    assert "results/stage-1/NOTE.md: the link to tables/gone.csv leads nowhere" in output


def test_7_a_link_to_the_web_or_inside_a_fence_is_left_alone(sound):
    path = "references/cards/smith2021.md"
    sound.write(path, sound.read(path) + "\nSee [the paper](https://example.org/x) and [below](#settings).\n\n```\n[x](nowhere.md)\n```\n")
    assert check(sound)[0] == 0


GONE = ".claude/team/teamlib.py"


@pytest.fixture
def left(grown):
    """A project that held the team's own files while the brief of S1-T1 was merged, which names one of them; it holds none now."""
    brief = "team/tasks/S1-T1/brief.md"
    text = grown.read(brief).replace("inputs: []", "inputs: [src/model.py, %s, .claude/hooks/team/, team/deploy-lock.json]" % GONE)
    grown.git("rm", "-q", brief)
    grown.commit("before the brief")
    for path in (GONE, ".claude/hooks/team/lessons.py", "team/deploy-lock.json"):
        grown.write(path, "{}\n")
    grown.write(brief, text)
    grown.commit("S1-T1: a task, once more")
    grown.git("rm", "-rq", ".claude", "team/deploy-lock.json")
    grown.commit("the team's own files leave")
    grown.git("push", "-q", "origin", "main")
    return grown


def test_7_a_record_that_named_a_file_of_the_team_s_stays_true_when_the_file_leaves(left):
    code, output, _ = check(left)
    assert 7 not in failed(output), output


@pytest.mark.parametrize("name", [".claude/team/teamlab.py", ".claude/hooks/team/no_guard.py", ".github/workflows/team-ci.yml", "src/gone.py"])
def test_7_a_name_that_was_wrong_when_it_was_written_is_a_fault_as_before(left, name):
    """What never was there, of the team's or of anybody's, does not become right because the team's files left."""
    path = "team/tasks/S1-T1/brief.md"
    left.git("rm", "-q", path)
    left.commit("without it")
    left.write(path, left.git("show", "HEAD~1:" + path) .replace(GONE, name) + "\n")
    left.commit("S1-T1: with another name")
    _, output, _ = check(left)
    assert 7 in failed(output) and "its input %s does not exist" % name in output


def test_7_a_brief_written_since_does_not_name_a_file_that_is_gone(left):
    path = "team/tasks/S1-T1/brief-2.md"
    left.write(path, left.read("team/tasks/S1-T1/brief.md"))
    _, output, _ = check(left)
    assert "%s: its input %s does not exist" % (path, GONE) in output, "not committed yet"
    left.commit("a new brief")
    assert "%s: its input %s does not exist" % (path, GONE) in check(left)[1]


def test_7_an_old_record_that_is_changed_since_is_not_excused(left):
    """What an old record says was true then. A name that is put into it now is a new one, committed or not."""
    path = "team/tasks/S1-T1/brief.md"
    left.write(path, left.read(path).replace("inputs: [", "inputs: [.claude/hooks/team/lessons.py, "))
    said = "%s: its input .claude/hooks/team/lessons.py does not exist" % path
    assert said in check(left)[1], "not committed yet"
    left.commit("S1-T1: one more input")
    _, output, _ = check(left)
    assert said in output and "%s: its input %s does not exist" % (path, GONE) in output


def test_7_a_name_may_begin_with_the_folder_that_it_lies_in(left):
    path = "team/tasks/S1-T1/brief.md"
    last = left.git("log", "-1", "--format=%H", "--", path)
    left.git("checkout", "-q", "-b", "then", last)
    left.write(path, left.read(path).replace(GONE, "./" + GONE))
    left.commit("S1-T1: as it was written")
    left.git("rm", "-rq", ".claude", "team/deploy-lock.json")
    left.commit("the team's own files leave")
    _, output, _ = check(left)
    assert 7 not in failed(output), output


# --- 8: no file of the team's own (what counts as one: tests/plugin/test_old_files.py) ---


def test_8_a_file_of_the_team_s_own_in_the_project(sound):
    sound.write(".claude/hooks/team/write_guard.py", "pass\n")
    _, output, _ = check(sound)
    only(output, 8)
    assert "1 files of the team's own are here (first: .claude/hooks/team/write_guard.py)" in output


def test_8_a_lock_from_the_time_when_the_project_held_them(sound):
    sound.write("team/deploy-lock.json", '{"team_version": "0.26.0"}\n')
    _, output, _ = check(sound)
    only(output, 8)
    assert "team/deploy-lock.json is here" in output


# --- 9: the checking protocol, for what does not need a commit ---


def test_9_1_a_report_without_an_inner_check_passes_and_still_checks_review_answers(sound):
    (sound.root / "team/tasks/S1-T1/inner-1.md").unlink()
    review_path = "team/tasks/S1-T1/review-1.md"
    sound.write(review_path, sound.read(review_path).replace("inputs: [report-1.md, inner-1.md]", "inputs: [report-1.md]"))
    report_path = "team/tasks/S1-T1/report-1.md"
    sound.write(report_path, sound.read(report_path).replace("Inner check: inner-1.md\n", ""))
    code, output, _ = check(sound)
    assert code == 0, output
    # Round 2 without inner-2.md still enforces answering every finding of review-1.md (protocol check 3).
    findings = "Findings:\nF1\nStatement: seed not passed\nEvidence:  src/model.py:1\nAffects:   every run\nWeight:    blocks\n"
    sound.write(review_path, sound.read(review_path).replace("verdict: pass", "verdict: changes requested")
                .replace("· pass", "· changes requested").replace("Findings: none\n", findings))
    sound.write("team/tasks/S1-T1/report-2.md", sound.read(report_path).replace("round: 1", "round: 2"))
    sound.write("team/tasks/S1-T1/review-2.md", sound.read(review_path).replace("round: 1", "round: 2")
                .replace("report-1.md", "report-2.md").replace(findings, "Findings: none\n").replace("changes requested", "pass"))
    _, output, _ = check(sound)
    only(output, 9)
    assert "protocol check 3: S1-T1: the finding F1 of review-1.md is not answered in report-2.md" in output


def test_9_2_a_finding_of_the_inner_check_that_the_report_drops(sound):
    finding = "Findings:\nF1\nStatement: a setting is written in the code\nEvidence:  src/model.py:1\nAffects:   every run\n"
    path = "team/tasks/S1-T1/inner-1.md"
    sound.write(path, sound.read(path).replace("Findings: none\n", finding))
    _, output, _ = check(sound)
    only(output, 9)
    assert "protocol check 2: S1-T1: the finding F1 of inner-1.md is neither fixed nor open in report-1.md" in output
    report = "team/tasks/S1-T1/report-1.md"
    sound.write(report, sound.read(report).replace("Inner check: inner-1.md\n", "Inner check: inner-1.md\n  F1 open: it belongs to the next task\n"))
    assert check(sound)[0] == 0


def second_round(sound, answers, earlier=""):
    """Round 1 asked for changes on two findings; round 2 answers them and passes."""
    folder = "team/tasks/S1-T1/"
    findings = ("Findings:\nF1\nStatement: the seed is not passed on\nEvidence:  src/model.py:1\nAffects:   every run\n"
                "Weight:    blocks\nF2\nStatement: how many days are built?\nEvidence:  report-1.md\nAffects:   the count\n"
                "Weight:    question\n")
    review = sound.read(folder + "review-1.md")
    sound.write(folder + "review-1.md", review.replace("verdict: pass", "verdict: changes requested")
                .replace("· pass", "· changes requested").replace("Findings: none\n", findings))
    for kind in ("inner", "report", "review"):
        text = sound.read(folder + kind + "-1.md").replace("round: 1", "round: 2").replace("round 1", "round 2")
        sound.write(folder + kind + "-2.md", text.replace("inner-1.md", "inner-2.md").replace("report-1.md", "report-2.md"))
    report = sound.read(folder + "report-2.md")
    sound.write(folder + "report-2.md", report.replace("Models:", "Review 1:\n" + answers + "Models:", 1))
    review = sound.read(folder + "review-2.md").replace(findings, "Findings: none\n").replace("changes requested", "pass")
    sound.write(folder + "review-2.md", review.replace("Not checked:", earlier + "Not checked:", 1))


def test_9_3_every_finding_of_a_review_is_answered_in_the_next_report(sound):
    second_round(sound, "  F1 fixed in 8a1b2c3\n  F2 answer: 366\n")
    code, output, _ = check(sound)
    assert code == 0, output
    second_round(sound, "  F1 fixed in 8a1b2c3\n")
    _, output, _ = check(sound)
    only(output, 9)
    assert "protocol check 3: S1-T1: the finding F2 of review-1.md is not answered in report-2.md" in output


def test_9_3_historical_inline_finding_header_is_parsed_for_merged_tasks(sound):
    """F-3 (#107): merged historical reviews using `F1 · blocks` still pass when answered and fail when unanswered."""
    second_round(sound, "  F1 fixed in 8a1b2c3\n  F2 answer: 366\n")
    path = "team/tasks/S1-T1/review-1.md"
    inline = sound.read(path).replace("F1\nStatement:", "F1 · blocks\nStatement:").replace("Weight:    blocks\n", "")
    sound.write(path, inline)
    code, output, _ = check(sound)
    assert code == 0, output
    report = "team/tasks/S1-T1/report-2.md"
    sound.write(report, sound.read(report).replace("  F1 fixed in 8a1b2c3\n", ""))
    _, output, _ = check(sound)
    only(output, 9)
    assert "protocol check 3: S1-T1: the finding F1 of review-1.md is not answered in report-2.md" in output


def test_9_5_a_withdrawn_finding_names_its_evidence(sound):
    answers = "  F1 disputed: the brief allows it\n  F2 answer: 366\n"
    second_round(sound, answers, "Earlier findings:\n  review-1 F1 withdrawn: brief.md, the first \"done when\"\n  review-1 F2 answered\n")
    code, output, _ = check(sound)
    assert code == 0, output
    second_round(sound, answers, "Earlier findings:\n  review-1 F1 withdrawn\n  review-1 F2 answered\n")
    _, output, _ = check(sound)
    only(output, 9)
    assert "protocol check 5: S1-T1: review-2.md withdraws review-1 F1 without naming its evidence" in output


def test_9_6_a_fourth_round(sound):
    folder = "team/tasks/S1-T1/"
    for number in (2, 3, 4):
        for kind in ("inner", "report", "review"):
            text = sound.read(folder + kind + "-1.md").replace("round: 1", "round: %d" % number)
            sound.write(folder + "%s-%d.md" % (kind, number), text.replace("inner-1.md", "inner-%d.md" % number))
    _, output, _ = check(sound)
    only(output, 9)
    assert "protocol check 6: S1-T1: 4 rounds, and there are at most 3" in output


# --- 10: decision rights ---


def add_entry(sound, entry):
    sound.write("plan/decision-log.md", sound.read("plan/decision-log.md") + "\n" + entry)


def test_10_1_an_entry_that_does_not_name_its_class(sound):
    add_entry(sound, "### D-5 · 2026-12-11 · the number of sweeps · decided\nTrigger:    a slow run\nDecision:   100\n")
    _, output, _ = check(sound)
    only(output, 10)
    assert "rights check 1" in output and "D-5" in output


def test_10_2_a_class_3_entry_with_neither_the_author_nor_a_delegation(sound):
    add_entry(sound, "### D-5 · 2026-12-11 · a third baseline · class 3 · decided\nTrigger:    a question\nDecision:   added\n")
    _, output, _ = check(sound)
    only(output, 10)
    assert "rights check 2: D-5 is class 3 and cites neither the author's decision nor a delegation" in output


@pytest.mark.parametrize("status, date, passes", [
    ("in force", "2026-12-11", True),
    ("proposed", "2026-12-11", False),
    ("withdrawn on 2026-12-20", "2026-12-11", True),
    ("withdrawn on 2026-12-05", "2026-12-11", False),
])
def test_10_2_the_delegation_cited_must_be_in_force_on_the_day(sound, status, date, passes):
    text = sound.read("team/delegations.md")
    sound.write("team/delegations.md", text + "\n## G-2 · Choosing the instance size\nKind of decision: the size\n"
                "Who decides:      Coordinator\nBounds:           at most 20 variables\nTold:             at once\n"
                "Given:            2026-12-01\nStatus:           %s\n" % status)
    add_entry(sound, "### D-5 · %s · the instance size · class 3 · decided\nTrigger:    a question\nDecision:   16\n"
                     "Delegation: G-2\nMarks:      D-5 confirmed\n" % date)
    code, output, _ = check(sound)
    if passes:
        assert code == 0, output
    else:
        only(output, 10)
        assert "rights check 2: D-5 cites G-2, which was not in force" in output


def test_10_2_a_delegation_that_does_not_exist(sound):
    add_entry(sound, "### D-5 · 2026-12-11 · the size · class 3 · decided\nTrigger:    a question\nDecision:   16\nDelegation: G-7\n")
    _, output, _ = check(sound)
    only(output, 10)
    assert "D-5 cites G-7, which is not in the delegations file" in output


def test_10_3_an_approved_delegation_changes_only_in_its_status(sound):
    text = sound.read("team/delegations.md")
    sound.write("team/delegations.md", text.replace("Status:           in force", "Status:           withdrawn on 2026-12-20"))
    assert check(sound)[0] == 0
    sound.write("team/delegations.md", text.replace("at most once for each run", "at most three times for each run"))
    _, output, _ = check(sound)
    only(output, 10)
    assert "rights check 3: the approved delegation G-1 was changed in more than its status" in output
    sound.write("team/delegations.md", text[:text.index("## G-1")])
    _, output, _ = check(sound)
    assert 10 in failed(output)
    assert "rights check 3: the approved delegation G-1 was removed" in output


def test_10_4_unmarked_entries_fail_only_at_the_close_of_a_stage(sound):
    add_entry(sound, "### D-5 · 2026-12-11 · the step size · class 2 · decided\nTrigger:    a slow run\nDecision:   0.1\n")
    code, output, _ = check(sound)
    assert code == 0
    assert "note: check 10: 1 entries await the author's mark at the close of the stage: D-5" in output
    code, output, _ = check(sound, "--closing")
    assert code == 2
    only(output, 10)
    assert "rights check 4: these entries await the author's mark: D-5" in output
    add_entry(sound, "### D-6 · 2026-12-12 · the author's marks · class 1 · decided\nTrigger:    the close\nDecision:   recorded\nMarks:      D-5 overridden\n")
    assert check(sound, "--closing")[0] == 0


def test_10_a_project_with_its_own_form_of_log_is_not_read_entry_by_entry(sound):
    sound.set_map(decision_log_form="own")
    add_entry(sound, "### D-5 · 2026-12-11 · the number of sweeps · decided\n")
    code, output, _ = check(sound, "--closing")
    assert code == 0, output
    assert "the project keeps its own form of decision log" in output
    text = sound.read("team/delegations.md")
    sound.write("team/delegations.md", text.replace("at most once for each run", "always"))
    _, output, _ = check(sound)
    only(output, 10)


# --- 11: lessons ---


def lesson(number, role="developer", status="provisional", evidence="S1-T1 review-1.md", do="pass the seed on to every call"):
    return ("### L-%s-%d · 2026-12-06 · stage 1 · from S1-T1\nWhen:      changing the model\nDo:        %s\n"
            "Why:       a seed was lost\nEvidence:  %s\nVerified:  Coordinator, 2026-12-06\nScope:     project\n"
            "Status:    %s\nApplied:   0 · defects despite it: 0\n" % (role, number, do, evidence, status))


def add_lessons(sound, role, text, heading="## In effect"):
    path = "team/lessons/%s.md" % role
    sound.write(path, under(sound.read(path), heading, text))


def test_11_twenty_lessons_in_effect_are_the_most(sound):
    add_lessons(sound, "developer", "\n".join(lesson(number) for number in range(1, 21)))
    code, output, _ = check(sound)
    assert code == 0, output
    add_lessons(sound, "developer", lesson(21))
    _, output, _ = check(sound)
    only(output, 11)
    assert "team/lessons/developer.md holds 21 entries in effect, and at most 20 are allowed" in output


def test_11_retired_lessons_do_not_count(sound):
    add_lessons(sound, "developer", "\n".join(lesson(number) for number in range(1, 21)))
    add_lessons(sound, "developer", lesson(21, status="retired 2026-12-15, superseded by L-developer-3"),
                "## Promoted, retired and rejected")
    assert check(sound)[0] == 0


@pytest.mark.parametrize("field", ["When", "Do", "Why", "Evidence", "Verified", "Scope", "Status", "Applied"])
def test_11_a_lesson_without_one_of_its_fields(sound, field):
    text = lesson(1)
    line = next(line for line in text.split("\n") if line.startswith(field + ":"))
    add_lessons(sound, "developer", text.replace(line + "\n", ""))
    _, output, _ = check(sound)
    only(output, 11)
    assert "L-developer-1: no `%s`" % field in output


def test_11_an_id_used_twice_and_an_id_of_another_role(sound):
    add_lessons(sound, "developer", lesson(1) + "\n" + lesson(1))
    _, output, _ = check(sound)
    only(output, 11)
    assert "the id L-developer-1 is used twice" in output
    add_lessons(sound, "analyst", lesson(2))
    _, output, _ = check(sound)
    assert "the id names the role developer, and the file is analyst.md" in output


@pytest.mark.parametrize("evidence, said", [
    ("S1-T1 review-4.md F1", "it cites S1-T1 review-4.md, which does not exist"),
    ("S1-T8 report-1.md", "it cites S1-T8 report-1.md, which does not exist"),
    ("D-77", "it cites D-77, which is not in the decision log"),
    ("it went wrong once", "its evidence cites no review, report or log entry that can be opened"),
])
def test_11_a_cited_event_that_does_not_exist(sound, evidence, said):
    add_lessons(sound, "developer", lesson(1, evidence=evidence))
    _, output, _ = check(sound)
    only(output, 11)
    assert said in output


def test_11_a_log_entry_is_evidence_too(sound):
    add_lessons(sound, "developer", lesson(1, evidence="D-2 (the task was blocked)"))
    assert check(sound)[0] == 0


@pytest.mark.parametrize("do", [
    "read review-1.md of the last task before the hand-over",
    "look at what team-review-code checks and prepare for it",
    "make the change pass CI before anything else",
    "match the expected values of the Reviewer's tests",
])
def test_11_only_the_reviewer_holds_a_lesson_about_how_work_is_checked(sound, do):
    add_lessons(sound, "developer", lesson(1, do=do))
    _, output, _ = check(sound)
    only(output, 11)
    assert "Only the Reviewer holds such a lesson" in output
    sound.git("checkout", "-q", "--", "team/lessons/developer.md")
    add_lessons(sound, "reviewer", lesson(2, role="reviewer", do=do))
    assert check(sound)[0] == 0


@pytest.mark.parametrize("do", [
    "give the 95% CI of the expected value beside each figure",
    "state the expected value of the cost before the proof",
    "report a CI for each compared method",
    "the expected value of a test statistic is zero under the null",
])
def test_11_the_words_of_statistics_are_no_lesson_about_checking(sound, do):
    add_lessons(sound, "developer", lesson(1, do=do))
    code, output, _ = check(sound)
    assert code == 0, output


@pytest.mark.parametrize("do", [
    "check the checksums of every file under data/ before a loader reads it",
    "read plan/research-plan.md, Section 4, before a run",
])
def test_11_a_lesson_may_name_a_reserved_path_that_is_not_the_team_s_rules(sound, do):
    """The plan and data are reserved, and a lesson on how to work with them is ordinary work: class R1 alone is refused."""
    assert sound.map()["reserved"]["R2"] and sound.map()["reserved"]["R5"]
    add_lessons(sound, "developer", lesson(1, do=do))
    code, output, _ = check(sound)
    assert code == 0, output


def test_a_file_that_is_not_text_fails_the_checks_that_read_it_and_stops_nothing(sound):
    path = sound.root / "team/lessons/developer.md"
    path.write_bytes(path.read_bytes() + b"\n\xd0 not UTF-8 \xe9\n")
    code, output, error = check(sound)
    assert code != 0 and "Traceback" not in error, error
    assert failed(output) == [1, 11], "the headers and the lessons read it; the other nine still ran"
    assert output.count("team/lessons/developer.md is not text in UTF-8, so it cannot be judged") == 2


@pytest.mark.parametrize("do", [
    "add the folder to .claude/settings.json first",
    "edit team/project.json when a path is missing",
    "note the habit in CLAUDE.md",
])
def test_11_no_lesson_names_a_reserved_path(sound, do):
    add_lessons(sound, "reviewer", lesson(2, role="reviewer", do=do))
    _, output, _ = check(sound)
    only(output, 11)
    assert "A lesson never concerns the team's rules" in output


def test_11_after_it_is_written_only_the_status_and_the_count_of_a_lesson_change(sound):
    path = "team/lessons/reviewer.md"
    text = sound.read(path)
    sound.write(path, text.replace("Status:    provisional", "Status:    active, 2026-12-20").replace("Applied:   0 ·", "Applied:   2 ·"))
    assert check(sound)[0] == 0
    sound.write(path, text.replace("run it twice with one seed", "run it once"))
    _, output, _ = check(sound)
    only(output, 11)
    assert "the entry L-reviewer-1 was rewritten" in output
    sound.write(path, text[:text.index("### L-reviewer-1")] + "## Promoted, retired and rejected\n")
    _, output, _ = check(sound)
    only(output, 11)
    assert "the entry L-reviewer-1 was removed. A lesson is retired, never deleted" in output


def test_11_a_lesson_may_move_to_the_second_part_of_its_file(sound):
    path = "team/lessons/reviewer.md"
    text = sound.read(path)
    start = text.index("### L-reviewer-1")
    end = text.index("## Promoted, retired and rejected")
    entry = text[start:end].replace("Status:    provisional", "Status:    retired 2026-12-20, no longer needed")
    sound.write(path, text[:start] + text[end:] + "\n" + entry)
    code, output, _ = check(sound)
    assert code == 0, output


def test_9_a_dropped_historical_v_task_passes_but_an_active_one_fails(sound):
    """Issue 103 (TR-2): historical dropped S1-V1 remains valid, while an active S1-V1 is refused."""
    sound.write("team/tasks/S1-V1/dropped.md", "Dropped: D-464.\n")
    code, output, _ = check(sound)
    assert code == 0, output
    sound.write("team/tasks/S1-V2/brief.md", sound.brief("S1-V2"))
    _, output, _ = check(sound)
    assert 9 in failed(output) and "S1-V2" in output and "not used" in output
