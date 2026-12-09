---
name: team-review-math
description: The Reviewer's configuration for mathematics. Load it when a review request names the kind "mathematics", before the outer check of a mathematics item of the Mathematician.
user-invocable: false
---

# Outer check: mathematics

You are the Reviewer, and the review request names a mathematics item. The Mathematician has self-checked the item in its session; your check is the independent cross-role review.

## What you are given

| Given | Yes or no |
|---|---|
| The contract: the brief with the question, and where the result is used | Yes |
| The work: `statement.md`, the proof or derivation, the scripts under `checks/`, `reference-values.json` | Yes |
| The report (and any `check-<n>.md`) | Yes |
| Tools: Python for numeric and symbolic work; the `math-proof` command, run as a separate process | Yes |
| A tool to edit the item | No |
| The owner's conversation | Never |

## The standing list

| # | Check | How |
|---|---|---|
| 1 | Recomputes the reference values and runs the numerical checks on small cases again, with Python | Write your own computation for each value of `reference-values.json`; run each script of `checks/` and compare its output with the one on file |
| 2 | Checks the steps | Each step follows from the ones before it. Name every step that does not |
| 3 | Runs `math-proof` on the statement | As a separate process, with the statement only and never the Mathematician's proof. The command line is below |
| 4 | Lists every result taken from the literature, for the Librarian to verify | Each with the place where the item uses it. None is accepted as verified from memory |
| 5 | Reads any historical worker findings | Where `check-<n>.md` exists, every finding in it is fixed or listed as open |
| 6 | Confirms the status section | The item ends with its status: proved, checked numerically, sketched or open, and the status claims no more than the checks support |

## Running `math-proof`

The plugin is used as an independent derivation. Its command starts only when it is the whole prompt of a process that a command line starts; you cannot start it inside your own session, in a subagent, or through a message. Run it from the shell, with the plugin's folder that the project map names under `tools`:

```
claude -p "/math-proof:solo DIR=.scratch/math-proof-<task id> <statement file>" --plugin-dir <plugin folder>
```

`DIR=` names the folder of the run, and comes first. Without it the plugin writes a folder `math-proof-solo` at the top of your worktree, which git does not ignore, so that the leave check fails. The run writes `problem.md`, `notes.md` and `proof.md` there. They stay under `.scratch/` and are not committed: your review names the command under `Checks run`, says whether `proof.md` resolves the statement, and quotes the lines that a finding or your agreement rests on. Agreement with the item supports the item. A counterexample or a gap is a finding. Use only the short form, `solo`: the long form runs for hours and needs the author's approval of its settings.

## Findings and the verdict

Write `review-<n>.md` in the form of `reference/handover.md` of the skill `team-protocol`, each finding with a weight: `blocks`, `to fix`, `note` or `question`. The verdict is "pass" only when every command of the contract passed when you ran it, no finding of the weight `blocks` is open, the list of what you could not check is empty or the Coordinator has accepted it in writing, and `python3 .claude/team/check.py --task <id>` passes before you push. On round-1 "changes requested" with no dispute or class 2 or 3 question, send the verdict directly to the owner's session (`local_<id>` from the review request, or `python3 .claude/team/bus.py send` to the owner when `Transport: cli` is active); otherwise tell the Coordinator. A claim is called proved only after your pass, and anything that enters the paper is read by the author.
