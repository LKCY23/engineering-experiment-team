"""A sound project for the tests of the check tool: one task merged, with every kind of record in place.

Each test of a check starts from this project, in which every check passes, and breaks one thing.
"""
from __future__ import annotations

ENTRIES = """
### D-1 · 2026-12-02 · the tolerance of the alignment · class 2 · decided
Trigger:    the model needs a tolerance
Decision:   1e-6, by the Developer
Not taken:  1e-9: slower, and no result changes
Evidence:   tests/test_model.py

### D-2 · 2026-12-03 · repeating a failed run · class 3 · decided
Trigger:    the run r-0002 failed
Decision:   repeated once, by the Coordinator
Not taken:  leaving the run out
Evidence:   runs/SHA256SUMS
Delegation: G-1

### D-3 · 2026-12-04 · a second baseline · class 3 · decided
Trigger:    the Reviewer asked what the method is compared with
Decision:   the greedy baseline is added
Not taken:  no second baseline
Evidence:   plan/research-plan.md
Author:     "add the greedy baseline", 4 Dec 2026

### D-4 · 2026-12-10 · the author's marks at the close of stage 1 · class 1 · decided
Trigger:    the close of stage 1
Decision:   recorded as the author gave them
Not taken:  none
Evidence:   the stage review
Marks:      D-1 confirmed; D-2 confirmed
"""

DELEGATION = """
## G-1 · Repeating a failed run
Kind of decision: whether a failed run is repeated
Who decides:      Coordinator
Bounds:           at most once for each run, with the same configuration
Told:             at the close of the stage
Given:            2026-12-01, "repeat a failed run once"
Status:           in force
"""

LESSON = """### L-reviewer-1 · 2026-12-06 · stage 1 · from S1-T1
When:      reviewing a change to the model
Do:        run it twice with one seed and compare the two outputs
Why:       a seed that was not passed on went unnoticed in the tests
Evidence:  S1-T1 review-1.md
Verified:  Coordinator, 2026-12-06
Scope:     project
Status:    provisional
Applied:   0 · defects despite it: 0
"""

EXPERIMENT = """
## E-1 · stage 1 · whether the method finds the optimum

Plan:        version 1.0, Section 4
Hypotheses:  H1
Opened:      2026-12-05

| Run | Configuration | Seed | Started | Ended | Outcome |
|---|---|---|---|---|---|
| r-0001 | configs/e1.toml | 1 | 2026-12-05 10:00 | 2026-12-05 10:40 | finished |
| r-0002 | configs/e1.toml | 2 | 2026-12-05 11:00 | — | — |

Results:
Problems:    none
"""

NOTE = """---
type: note
id: stage-1
role: analyst
date: 2026-12-09
status: accepted
inputs: [runs r-0001, commit 0000000]
ai-drafted: true
---

Question:    whether the method finds the optimum
Runs:        r-0001
Analysis:    see [the table](tables/success.csv)
Conclusions: it does, on this instance
"""

AUDIT = """---
type: audit
id: stage-1
role: reviewer
date: 2026-12-10
status: submitted
verdict: pass
inputs: [results/stage-1/NOTE.md, commit 0000000]
ai-drafted: true
---

stage 1 · pass

Traced:      each number of the note to its run
Findings: none
Not checked: none
"""

CARD = """---
type: card
id: smith2021
role: librarian
date: 2026-12-02
status: checked
inputs: []
ai-drafted: true
---

Source: Smith 2021, read in full
"""

PROVENANCE = '{"script": "results/stage-1/analysis/table_success.py", "commit": "0000000", "runs": ["r-0001"]}\n'


def under(text, heading, addition):
    """A text with an addition placed right under one of its headings."""
    assert heading + "\n" in text, heading
    return text.replace(heading + "\n", heading + "\n\n" + addition.strip("\n") + "\n", 1)


def build(project):
    """Fill a fresh fixture project so that every check of the project passes on its default branch."""
    project.add_task("S1-T1")
    project.commit("Records: the task list of stage 1")
    project.git("push", "-q", "origin", "main")
    tree = project.passed_task("S1-T1")
    project.merge("S1-T1", tree)
    project.set_state("S1-T1", "merged")
    project.write("plan/decision-log.md", project.read("plan/decision-log.md") + ENTRIES)
    project.write("plan/experiment-log.md", project.read("plan/experiment-log.md") + EXPERIMENT)
    project.write("team/delegations.md", project.read("team/delegations.md") + DELEGATION)
    project.write("team/lessons/reviewer.md", under(project.read("team/lessons/reviewer.md"), "## In effect", LESSON))
    project.write("results/stage-1/NOTE.md", NOTE)
    project.write("results/stage-1/AUDIT.md", AUDIT)
    project.write("results/stage-1/analysis/table_success.py", "print('table')\n")
    project.write("results/stage-1/tables/success.csv", "method,success\nours,1.0\n")
    project.write("results/stage-1/tables/success.csv.provenance.json", PROVENANCE)
    project.write("runs/SHA256SUMS", "0f0f0f  r-0001.json\n")
    project.write("references/cards/smith2021.md", CARD)
    project.write("archive/2026-12-01_e0.toml", "seed = 0\n")
    project.commit("Records: the close of stage 1")
    project.git("push", "-q", "origin", "main")
    return project


def check(project, *args, cwd=None, env=None):
    """Run the check tool; returns (exit code, what it printed, what it wrote to the error stream)."""
    done = project.tool("check.py", *args, cwd=cwd, env=env)
    return done.returncode, done.stdout, done.stderr


def failed(output):
    """The numbers of the checks that an output of the tool shows as failed."""
    import re
    return [int(number) for number in re.findall(r"^  \[ \] +(\d+)  ", output, re.M)]
