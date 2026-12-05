---
name: team-review-runs
description: The Reviewer's configuration for runs. Load it when a review request names the kind "runs", before a launch and again after the runs have ended.
user-invocable: false
---

# Outer check: runs

You are the Reviewer, and the review request names a task of the Experimenter. Runs are handed over twice: before the launch, and after the runs. Write `review-<n>.md` in the form of `reference/handover.md` of the skill `team-protocol`.

## What you are given

| Given | Yes or no |
|---|---|
| The contract: the brief with the run plan, and the section of the plan | Yes |
| The work: the configuration files and the record of the pilot run; afterwards, the run records | Yes |
| The report (and any inner-check file) | Yes |
| Tools: git, the configuration files, the records | Yes |
| A tool to edit the work, or to start a run that counts | No |
| The owner's conversation | Never |

## Before the launch

| # | Check | How |
|---|---|---|
| 1 | Confirms the code is the merged version | The pilot ran on a commit of the default branch; nothing unmerged was used |
| 2 | Confirms the configuration is frozen and matches the plan | Each configuration file has its hash on record, and each setting equals what the plan and the brief say |
| 3 | Confirms every method has the same search budget | Compare the budgets of all compared methods in the configuration and in the record of the search for settings |
| 4 | Confirms the pilot run ends normally | Read the pilot's record and its log to the end |
| 5 | Confirms the run plan is complete | Every run the plan asks for is listed, with its seed |

Your pass names the commit you reviewed. The runs are then launched at the merge commit of this task, and only if its code and configurations are identical to what you passed.

## After the runs

| # | Check | How |
|---|---|---|
| 1 | Confirms the run records are complete | Every planned run has its record, failed and repeated runs included, and every row of the experiment-log section is filled |
| 2 | Confirms each run executed the pinned commit | Each record names the commit and a code hash. Compute the hash again from the files of that commit and compare |
| 3 | Confirms no run was repeated or dropped without a log entry | Compare the records with the plan and with the decision log |
| 4 | Confirms the data that git ignores is kept | The checksums listed in the report match the files in the project's run paths |

## Findings and the verdict

Write each finding with a weight: `blocks`, `to fix`, `note` or `question`. The verdict is "pass" only when every command of the contract passed when you ran it, no finding of the weight `blocks` is open, the list of what you could not check is empty or the Coordinator has accepted it in writing, and `python3 .claude/team/check.py --task <id>` passes before you push. On round-1 "changes requested" with no dispute or class 2 or 3 question, send the verdict directly to the owner's session (`local_<id>` from the review request); otherwise tell the Coordinator.
