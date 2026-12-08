"""Issue 130 (TR-10): `compute` map checks, `Runs on:` brief validation, and author-owned `standing` lessons."""
from __future__ import annotations

import json
import sys

import pytest

import _sound
import spec
from _sound import check, failed, under

sys.path.insert(0, str(spec.ROOT / "tools"))
import deploy  # noqa: E402
import teamlib  # noqa: E402


STANDING_ALL = """### L-all-1 · 2026-12-08 · stage 1 · from D-3
When:      running checks or training in this project
Do:        run multi-file pytest checks and pilots on compute-host; leave full CI suites to CI
Why:       keeps interactive developer machines responsive
Evidence:  D-3
Verified:  Author, 2026-12-08
Scope:     project
Status:    standing
Applied:   0 · defects despite it: 0
"""


def learned_lesson(number, role="developer", status="provisional"):
    return (
        "### L-%s-%d · 2026-12-06 · stage 1 · from S1-T1\n"
        "When:      changing the model\n"
        "Do:        pass the seed on to call %d\n"
        "Why:       a seed was lost\n"
        "Evidence:  S1-T1 review-1.md\n"
        "Verified:  Coordinator, 2026-12-06\n"
        "Scope:     project\n"
        "Status:    %s\n"
        "Applied:   0 · defects despite it: 0\n"
    ) % (role, number, number, status)


@pytest.fixture
def sound(project):
    return _sound.build(project)


# --- `compute` schema in `team/project.json` and `deploy.py` ---


def test_deploy_map_gaps_checks_compute_subkeys(sound):
    class LocalRelease:
        @staticmethod
        def text(rel):
            return (spec.ROOT / rel).read_text(encoding="utf-8")

    data = sound.map()
    assert deploy.map_gaps(LocalRelease, sound, data) == ([], [], [])
    del data["compute"]["host_tests"]
    _, absent, _ = deploy.map_gaps(LocalRelease, sound, data)
    assert "compute.host_tests" in absent
    del data["compute"]
    _, absent_top, _ = deploy.map_gaps(LocalRelease, sound, data)
    assert "compute" in absent_top


def test_compute_map_schema_problems_are_caught_by_check_9(sound):
    for bad, message in (
        ("not-a-dict", "`compute` must be an object"),
        ({"host": 123}, "`compute.host` must be a string"),
        ({"host": "compute-host", "heavy": [""]}, "`compute.heavy` must be a list of non-empty strings"),
        ({"host": "compute-host", "extra": True}, "unknown fields under `compute`: extra"),
    ):
        sound.set_map(compute=bad)
        code, output, _ = check(sound)
        assert code == 2 and 9 in failed(output) and message in output, output


# --- `Runs on:` validation and historical exemption ---


def test_historical_merged_brief_before_compute_host_is_exempt_while_new_briefs_are_checked(sound):
    # `S1-T1` was merged on `main` before `compute.host` was configured: enabling `compute.host` keeps `S1-T1` green.
    sound.set_map(compute={
        "host": "compute-host",
        "scratch": "/tmp/project-scratch",
        "heavy": ["pkg.train"],
        "host_tests": ["tests/test_host_only.py"],
    })
    sound.commit("Records: configure compute-host")
    sound.git("push", "-q", "origin", "main")
    code, output, _ = check(sound)
    assert code == 0, output

    # A new `code` task without `Runs on:` fails protocol check 2 under Check 9.
    sound.add_task("S1-T2", kind="code", owner="developer")
    sound.commit("Records: add S1-T2")
    sound.git("push", "-q", "origin", "main")
    tree = sound.start_task("S1-T2")
    code, output, _ = check(sound, "--task", "S1-T2", "--offline", cwd=tree)
    assert code == 2 and 9 in failed(output) and "must carry a `Runs on:` line" in output

    # `code` task naming `CI` and negation ("never training on the local machine") passes.
    base_brief = sound.read("team/tasks/S1-T2/brief.md", tree)
    good_code = base_brief.replace(
        "Plan:",
        "Runs on:    single-file unit tests locally; full suite on `CI`; host tests on `compute-host`; never training on the local machine\nPlan:",
        1,
    )
    sound.write("team/tasks/S1-T2/brief.md", good_code, tree)
    sound.git("commit", "-q", "--amend", "-m", "S1-T2: brief", cwd=tree)
    code, output, _ = check(sound, cwd=tree)
    assert code == 0, output

    # Assigning heavy work to the local machine fails.
    bad_local = base_brief.replace(
        "Plan:",
        "Runs on:    `CI`, and pilot runs on the local machine\nPlan:",
        1,
    )
    sound.write("team/tasks/S1-T2/brief.md", bad_local, tree)
    code, output, _ = check(sound, cwd=tree)
    assert code == 2 and 9 in failed(output) and "assigns heavy work" in output

    # A `runs` task must name `compute-host` (`CI` alone is not enough).
    sound.add_task("S1-T3", kind="runs", owner="experimenter")
    sound.commit("Records: add S1-T3")
    sound.git("push", "-q", "origin", "main")
    runs_tree = sound.worktree("wt-s1-t3", sound.branch_of("S1-T3"))
    runs_ci_only = sound.brief("S1-T3", kind="runs", owner="experimenter", may_write=("configs/**",)).replace(
        "Plan:", "Runs on:    `CI`\nPlan:", 1
    )
    sound.write("team/tasks/S1-T3/brief.md", runs_ci_only, runs_tree)
    sound.commit("S1-T3: brief", runs_tree)
    code, output, _ = check(sound, cwd=runs_tree)
    assert code == 2 and 9 in failed(output) and "a `runs` task must name the compute host `compute-host`" in output

    runs_host = runs_ci_only.replace("Runs on:    `CI`", "Runs on:    `compute-host` via `tools/runner.sh run`")
    sound.write("team/tasks/S1-T3/brief.md", runs_host, runs_tree)
    code, output, _ = check(sound, cwd=runs_tree)
    assert code == 0, output


# --- author-owned `standing` lessons ---


def test_standing_lessons_verify_author_exempt_from_cap_and_stay_active_when_learning_is_off(sound, tmp_path):
    # `standing` without `Verified: Author...` fails Check 11.
    bad_standing = STANDING_ALL.replace("Verified:  Author, 2026-12-08", "Verified:  Coordinator, 2026-12-08")
    sound.write("team/lessons/all.md", under(sound.read("team/lessons/all.md"), "## In effect", bad_standing))
    code, output, _ = check(sound)
    assert code == 2 and failed(output) == [11] and "must name `Author` under `Verified`" in output

    # With `Verified: Author...`, `standing` in `all.md` passes even though it mentions `CI` / checking,
    # and does not count toward the 20-learned-lesson cap.
    sound.write("team/lessons/all.md", under(
        sound.read("team/lessons/all.md").replace(bad_standing.strip("\n") + "\n\n", ""),
        "## In effect",
        STANDING_ALL,
    ))
    twenty_learned = "\n\n".join(learned_lesson(n) for n in range(1, 21))
    standing_dev = STANDING_ALL.replace("L-all-1", "L-developer-99")
    sound.write(
        "team/lessons/developer.md",
        under(sound.read("team/lessons/developer.md"), "## In effect", standing_dev + "\n\n" + twenty_learned),
    )
    code, output, _ = check(sound)
    assert code == 0, output

    # Commit to `origin/main` so `lessons.py` and `check.py --lessons` read them from the default branch.
    sound.commit("Records: add standing rules and 20 learned lessons")
    sound.git("push", "-q", "origin", "main")

    printed = sound.tool("check.py", "--lessons", "developer").stdout
    assert "L-developer-99" in printed and "L-all-1" in printed and "L-developer-1" in printed
    assert printed.index("L-developer-99") < printed.index("L-developer-1"), "standing entries come first"

    # Turn `learning` off: learned lessons stop printing, while `standing` rules remain in effect!
    sound.set_map(learning="off")
    printed_off = sound.tool("check.py", "--lessons", "developer").stdout
    assert "L-developer-99" in printed_off and "L-all-1" in printed_off
    assert "L-developer-1" not in printed_off

    teamlib.write_marker(sound.root, "session-dev", "developer", "S1-T1")
    hook_out = sound.hook(
        "lessons.py",
        {"hook_event_name": "SessionStart", "source": "compact", "session_id": "session-dev"},
    ).stdout
    assert "L-developer-99" in hook_out and "L-all-1" in hook_out and "L-developer-1" not in hook_out

    # `--learning-report` lists `Standing:` and does not flag standing rules as unused.
    sound.set_map(learning="on")
    report = sound.tool("check.py", "--learning-report").stdout
    assert "Standing:  L-all-1, L-developer-99" in report

    # `--reserved-gate` flags PRs that add/edit/retire a `standing` lesson, and leaves `provisional` lessons open.
    records = sound.worktree("wt-records", "records")
    out_file = tmp_path / "gh_output_1.txt"
    sound.write(
        "team/lessons/analyst.md",
        under(sound.read("team/lessons/analyst.md", records), "## In effect", learned_lesson(1, role="analyst")),
        records,
    )
    sound.commit("Records: provisional analyst lesson", records)
    gate = sound.tool("check.py", "--reserved-gate", cwd=records, env={"GITHUB_OUTPUT": str(out_file)})
    assert gate.returncode == 0 and "reserved=false" in out_file.read_text(encoding="utf-8")

    out_file_2 = tmp_path / "gh_output_2.txt"
    sound.write(
        "team/lessons/analyst.md",
        under(
            sound.read("team/lessons/analyst.md", records),
            "## In effect",
            STANDING_ALL.replace("L-all-1", "L-analyst-2"),
        ),
        records,
    )
    sound.commit("Records: standing analyst rule", records)
    gate_2 = sound.tool("check.py", "--reserved-gate", cwd=records, env={"GITHUB_OUTPUT": str(out_file_2)})
    assert gate_2.returncode == 0
    assert "A standing lesson of the author: `team/lessons/analyst.md`" in gate_2.stdout
    assert "reserved=true" in out_file_2.read_text(encoding="utf-8")
