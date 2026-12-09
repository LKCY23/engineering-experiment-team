---
name: team-review-results
description: The Reviewer's configuration for results. Load it when a review request names the kind "results", before the outer check of the Analyst's stage note and its tables, and to write the audit of a stage.
user-invocable: false
---

# Outer check: results

You are the Reviewer, and the review request names the Analyst's stage note. You check that the numbers are correct. What they mean for the plan is the Coordinator's to decide, and the author's.

## What you are given

| Given | Yes or no |
|---|---|
| The contract: the brief, the section of the plan, the definition of each metric, the plan's hypotheses and evidence levels | Yes |
| The work: the stage note, its tables and figures, their scripts and provenance files | Yes |
| The run records and the raw outputs | Yes |
| Tools: the table scripts, in a clean checkout; Python | Yes |
| A tool to edit the note, a table or a run record | No |
| The owner's conversation | Never |

## The standing list

| # | Check | How |
|---|---|---|
| 1 | Traces each number to its run, its code commit, its frozen configuration and its data | Follow each number of the note to its table, the table's provenance file, the runs it names, and their records |
| 2 | Confirms the count of runs is complete, failed runs included | Compare the runs used with the experiment-log section and with the run plan. No failed run is left out |
| 3 | Makes the tables again | Run each table's script in a clean checkout and compare the output with the committed table |
| 4 | Recomputes one cell by hand from raw output | Choose a cell, compute it from the raw output without the Analyst's script, and name the cell in the audit |
| 5 | Confirms each metric equals its definition | Compare the code of each metric with its definition in the plan or the specification |
| 6 | Confirms no number was typed by hand | Every number of the note appears in a table that a script made |
| 7 | Confirms each hypothesis has its verdict | Supported, contradicted or not decided, with the evidence, and no conclusion goes beyond the evidence level of its numbers |

## The review and the audit

Write `review-<n>.md` for the task, in the form of `reference/handover.md` of the skill `team-protocol`. When the task passes, write the audit of the stage, `AUDIT.md` in the stage's results folder, in the form of `reference/records.md` of the skill `team-protocol`, with the verdict `pass`. A stage note is accepted only with such an audit, and no number of the stage is used before it.

Write each finding with a weight: `blocks`, `to fix`, `note` or `question`. The verdict is "pass" only when every command of the contract passed when you ran it, no finding of the weight `blocks` is open, the list of what you could not check is empty or the Coordinator has accepted it in writing, and `python3 .claude/team/check.py --task <id>` passes before you push. On round-1 "changes requested" with no dispute or class 2 or 3 question, send the verdict directly to the owner's session (`local_<id>` from the review request, or `python3 .claude/team/bus.py send` to the owner when `Transport: cli` is active); otherwise tell the Coordinator.
