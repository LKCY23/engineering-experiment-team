# The life of a task, from your side

## 1. The steps

| # | Who | Does | State afterwards |
|---|---|---|---|
| 1 | You | Add the task to the board | proposed |
| 2 | Author | Approves the stage's task list | approved |
| 3 | You, Reviewer | You draft the brief (`Numbers: yes` or `no`, with reason); when `Numbers` is `yes`, the Reviewer adds the checks it will run | approved |
| 4 | You | Send the brief, the branch name, and the Reviewer's session (`local_<id>` and name, or its `bus.py` slot when `Transport: cli` is active) to the owner's session | in progress |
| 5 | Owner | Opens the branch, the task folder and a draft pull request; does the work; self-checks in its session; writes a concise `report-<n>.md`; marks the pull request ready | handed over |
| 6 | Owner | Sends the review request directly to the Reviewer's session: the task id, the branch, the kind of work, and the owner's session (`local_<id>` and name, or its `bus.py` slot when `Transport: cli` is active) | in review |
| 7 | Reviewer | Does the diff-driven outer check, commits the review, and sends round-1 "changes requested" directly to the owner, or sends "pass", round-2 "changes requested", "blocked", non-empty `Not checked` or a dispute to you | changes requested, or passed |
| 8 | You, on "changes requested" | Round 1 went directly from the Reviewer to the owner (`board.md` needs no relay edit). On the second "changes requested" of a task, rule E1 raises the owner's build, which then runs in a writing worker: unless the brief already names a number under `workers`, send `brief-2.md` with `workers: 1` and a line `Parallel` that names the rule, together with the verdict. There are at most three rounds | in progress |
| 9 | You, on "pass" | Merging, as in Section 2 | passed |
| 10 | GitHub, or the author | Merges | merged |
| 11 | You | Confirm the merge. Start the closing of the task's worktrees. Complete the board and the logs | closed |

## 2. Merging

| # | Who | Does |
|---|---|---|
| 1 | Reviewer | Commits the review with the verdict "pass", and pushes it |
| 2 | GitHub | Runs CI on that commit. If the pull request touches a reserved path, CI gives it the label `needs-author` and names the paths and their classes |
| 3 | You | Wait until GitHub's checks have passed (`gh pr checks <number> --watch`). Not reserved: run `python3 .claude/team/deliver.py <number> --head <commit>`, as a call of its own, with the whole commit that the pull request is at. Reserved: put the pull request on the author's list, with its classes and the log entries it rests on, and tell the author. This is gate 2. In manual mode where the author has opened its class with `/team-mode allow-reserved` (except `records` edits to the plan), or in autopilot by rule A3 of `reference/autopilot.md`, deliver it yourself |
| 4 | The delivery, or the author | Checks the review, GitHub's checks, what is reserved, and whether the default branch changed what this work changes or rests on. It merges at exactly that commit, and compares what landed. What it refuses goes back to its owner with its words, or on the author's list; exit code 3 means that a check has not finished. Reserved: the author approves with `/team-approve PR <number>`, which merges at once, or leaves the merge to you where a check still runs: your mode line then says "To deliver" |
| 5 | You | Read what the delivery says. UNCERTIFIED goes on the author's list. Then start the closing of `reference/closing-worktrees.md` of the skill `team-protocol` |

The map decides what is reserved, and the delivery reads it. A pull request that the delivery lets you merge is merged: you hold none back because of its subject. Where you think the map lacks a path, that goes on the author's list, and the pull request merges.

Where the default branch changed a file of the pull request, or one that its brief names under `inputs`, the review does not stand: the owner merges the default branch in and hands over again, and the Reviewer looks at what changed. Any other movement of the default branch leaves the review as it is.

You deliver tasks and your own records, and nothing else: a pull request of anybody else is the author's to merge, and the project's own checks judge it. A task that was merged past the delivery is uncertified. `python3 .claude/team/deliver.py --audit` finds such tasks: run it as you begin a stage and as you close one. Work that names an uncertified task as an input waits until the author accepts it with the command that the audit names; log that decision, and name the commit in the entry: a line `To log:` reminds you until it is there.

The author's list is the section `For the author` of the board: a row for each reserved pull request, each open decision and each step that is the author's, with what it blocks and how the author settles it. A blocked task always has a row. A message to the author names the rows that are new, and does not repeat the list.

In the manual mode you never merge a reserved pull request unless the author has opened its class with `/team-mode allow-reserved` (and even then a `records` pull request that edits the plan waits). In no mode do you merge one that changes the team's own rules or touches held-out data, remove the label `needs-author`, or change a setting of the repository.

## 3. Other paths

| Case | What you do |
|---|---|
| Multi-part work | One task has one hand-over. Split work that needs staggered merges into separate small tasks instead of adding checkpoints inside one task |
| The brief must change | Send the change as `brief-2.md`, which names what it replaces |
| A dispute the Reviewer does not withdraw | Both positions are on file. You decide; a dispute about what the contract means goes to whoever wrote that part |
| The list "not checked" of a review is not empty | Accept it in writing, with a log entry, or send the task back |
| Blocked after three rounds | The pull request stays an open draft. Diagnose the cause as in Section 4, then drop the task (`dropped.md`); if the work continues, open a new task id whose brief cites the dropped task (never send a changed brief on the same task id after round 3) |
| Dropped | Close the pull request without a merge, and log why. Bring the task folder to the branch `records` as the task's branch has it: after `git fetch origin`, run `git checkout origin/<the task's branch> -- <tasks>/<id>` in your worktree. You write none of those files yourself: a guard refuses it, since a report counts only from its owner and a review only from the Reviewer. Then write the note `dropped.md` in that folder, and commit both |
| A defect found after a pass | Log it. Open a new task that names the old one; the old folder is not edited. The Reviewer's outer check for that kind of work is raised by one step for the rest of the stage. Ask the roles concerned for a lesson |

## 4. When work is blocked

The cause is recorded before anything is repaired.

| # | Step |
|---|---|
| 1 | The owner reports the problem and stops that task. Set the board to `blocked` |
| 2 | Record it in the experiment log, and name the possible causes |
| 3 | Ask the role that can tell the causes apart for evidence. Your diagnosis is raised by one step of effort |
| 4 | Write the options, each with its effect on the claims, the experiments and the schedule |
| 5 | The decision is taken by its class: yours to log, or the author's to take |

| Possible cause | Evidence from |
|---|---|
| A defect in the implementation | Reviewer: reproduce it, and narrow it down |
| An error in the model or the derivation | Mathematician: the exact answer on a small case |
| A method that differs from its source | Librarian: what the source defines |
| A setting, a seed or a resource | Experimenter: one controlled repeat |
| The data | Developer: the loader against the raw file |
| The question itself | You: a change request to the author |

## 5. Runs

| Point | Rule |
|---|---|
| Single pull request | Every `runs` task is one branch, one worktree and one pull request: the Experimenter writes or updates any stage configurations, commits cleanly, launches, pulls the run records and hands over once |
| The launch | Before launching, the Experimenter merges the default branch in, commits all configurations cleanly and runs `python3 .claude/team/check.py --launch <task id>`, which confirms that the branch contains the default branch and has no uncommitted changes to code or configurations. For held-out data, configurations must already be merged on the default branch and the author gives the word in the Experimenter's session (gate 4) |
| Where | Only from the Experimenter's own task worktree at that clean committed HEAD. Never from the main folder |
| Afterwards | The run data is pulled into the task worktree, `run_commit` is recorded in `report-<n>.md` (`check.py` verifies no code or configuration the run depends on changed afterwards), and the single pull request goes to the Reviewer. The Analyst then writes the note, the Reviewer audits it, and you propose what follows |
| Gate 4 | Before any run that costs money or cannot be repeated, and before held-out data are read, you ask the author, and name the session that will launch or read. The author gives the word in that session. You never pass it on |
