# Task workflow

> **Version 1.19, 6 Dec 2026. Accepted by the author. AI-drafted by Claude.**
> Changes since 1.18: `v0.19.0` workflow slimming (`docs/workflow-slimming.md`, D-73) makes `inner-<n>.md` optional, replaces routine inner checks with owner self-check, routes hand-overs and round-1 "changes requested" directly between sessions, and enforces one hand-over per task (Sections 2, 5, 6, 11, 14 and 15). Changes in 1.18: the two modes are called manual and autopilot (Section 13.1, D-70). Changes in 1.17: the leave check reminds of lessons and holds nothing for them; check 8 of a task fails once the task has passed (Sections 6 and 12.6, D-69). Changes in 1.16: the limit of writing workers holds when the author types it; nothing sends a worker back at its end (Sections 9 and 14, D-68). Changes in 1.15: nobody changes a leftover worktree; what is worth keeping is copied into one's own worktree, and the author removes it (Section 12.3, D-67). Changes in 1.14: what the sandbox asked of `git` is gone (Sections 10, 12 and 13; `docs/protection.md`, D-66). Changes in 1.13: while the author is away the Coordinator merges a reserved pull request, R1 and R4 excepted (Section 13.1, D-64). Changes in 1.12: the map alone reserves, the delegations file is judged by what changes in it, and code that guards held-out data is ordinary code (Sections 7, 8 and 13.2, D-59). Changes in 1.11: parallel work follows the scheduling rule of the design, Section 5.7, and a role's worker takes no second task (Section 9, D-42 and D-43); the leave check reads the records of a session's workers (Sections 12.3 and 12.6, D-42). Changes in 1.10: a subagent has the role of its session (Sections 3 and 14, D-37); a writing worker's worktree is the one Claude Code makes, and the leave check sees its branch (Sections 9 and 12, D-38); the reserved gate runs inside the job `team-check` (Section 13.3, D-39); the trial tried the items of Section 13.7 (D-40). Changes in 1.9: merged work is recognized by its content (Section 12.6); a stage note is set to accepted by the Coordinator's command, and that pull request is reserved (Section 13.2); the Coordinator reads the team's releases and issues (Section 13.4); D-35. Changes in 1.8: no role is set while the main folder and the worktree hold the team differently (Section 3, D-32). Changes in 1.7: `records` starts again from the default branch after each merge, and records pull requests are opened at the gates (D-29). Changes in 1.6: a session merges the default branch itself, and a worker's worktree is made inside the session's own (D-24); the role markers are no longer removed at the close of a stage (D-27). Changes in 1.5: the check after every `git switch` and `git merge`, and a brief's condition may run over two lines (D-20, D-21). Changes in 1.4: a launch worktree is made by Claude Code, and the session detaches it at the pinned commit (D-19). Changes in 1.3: every push and pull names the remote and the branch, because a session cannot write `.git/config` under the sandbox (D-18). Changes in 1.2: a deployment's pull request may create the plan and the two logs, and a stage holds no commit from before the team was deployed (`docs/decision-log.md`, D-16). Changes in 1.1: a role is set for a task that is on the board, because the task's folder does not exist yet when its owner starts; the Coordinator, which has no task, sets `records` in a task's place (`docs/decision-log.md`, D-6).
> The complete design for decision 7 of `docs/DESIGN.md`: how one task is kept together from its brief to its merge.
> Section 15 lists the decisions.
> The Chinese version is `docs/task-workflow_ZH.md`, section for section and table for table.

## 1. What this covers

Several role sessions work in one repository at the same time, each in its own worktree. This design says where each piece of work lives, how the parts of one task stay together, who may push when, and how the work reaches the default branch. Every change to the repository goes through a task, except the Coordinator's own records (Section 8).

## 2. The unit: one task

| Part | Form | Example |
|---|---|---|
| Id | `S<stage>-T<number>`, given by the Coordinator, never reused | `S1-T3` |
| Branch | `s<stage>/t<number>-<short-name>`, cut from the tip of the default branch | `s1/t3-loaders` |
| Folder | `team/tasks/<id>/` | `team/tasks/S1-T3/` |
| Pull request | One, from the task's branch into the default branch | `S1-T3: loaders for the two data sources` |

The folder holds the records of the task, in the order they are written:

| File | Written by | When |
|---|---|---|
| `brief.md` | The owner, word for word as the Coordinator sent it | First commit of the branch. Never rewritten |
| `inner-<n>.md` | The owner, as its fresh worker reported it | Optional: validated before `report-<n>.md` when present on historical tasks |
| `report-<n>.md` | The owner | At each hand-over |
| `review-<n>.md` | The Reviewer | After each outer check |

Because the work and these four records travel on one branch, merging the pull request files the whole task in the project's history.

## 3. Where each role works

| Session | Folder | Branch |
|---|---|---|
| Coordinator | Its own worktree | `records`, the branch for the board and the logs. It starts again from the default branch after each records pull request (Section 8) |
| Developer, Mathematician, Librarian, Analyst | Each its own worktree | The branch of the task in hand |
| Experimenter | Its own worktree for configuration tasks. For each launch, a launch worktree, detached at the pinned commit (Section 10) | The task's branch; none in a launch worktree |
| Reviewer | Its own worktree | None of its own. A detached checkout of the tip of the branch under review |
| A worker that writes | Its own worktree | Section 9 |

git lets a branch be checked out in one worktree only. So the Reviewer works on a detached checkout and pushes its review commit to the task's branch, and the owner pulls before its next round.

Each session says who it is with one command when it takes up a task: `python3 .claude/team/role.py set <role> <task id>`. The role belongs to the session, not to the folder: the author can open a session in any folder. Two sessions that hold a role never stand in one worktree, so a sub-session has one of its own.

| Point | Rule |
|---|---|
| Who records it | The command guard. Every hook is told the id of the session that calls it, so when the guard allows `role.py set`, it first checks that the role is one of the seven, that the task is on the board, and that the main folder holds the team as this worktree does, then records the role and the task under that session's id. The Coordinator has no task, and sets `records` in a task's place |
| Where | One small file per session in the repository's shared git folder, never committed |
| Who reads it | Every hook, by the id of the session that calls it: the write guard, the command guard and the lessons hook |
| A session that set no role | Has none, wherever it works. It is the author's own session, or a session outside the team |
| A subagent | Has the role and the task of the session that started it, whatever kind it was started as. One of another role's kind is refused: the worker guard refuses its start, and the other guards every write and every command of it |
| A new task | `role.py set` again; the new role and task replace the old |
| One holder | One session at a time holds a role on a task (`docs/session-bus.md`, Section 3.2). `role.py set` is refused where another session holds it; the refusal names who frees it. A session that was released may read, and changes nothing for the team any more |
| A forked session | Is a new session, and has no role until it sets one |

## 4. The baton

One party holds a task's branch at a time, and only the holder pushes to it. The holder is read from the task folder at the tip of the branch.

| The folder's newest record is... | The holder is... |
|---|---|
| `brief.md`, or a review that asks for changes | The owner |
| A report with no review of the same round | The Reviewer |
| A review with the verdict "pass" | Nobody. GitHub merges, or the author for a reserved pull request. No role pushes any more |

The board repeats the holder for the reader. The folder is what counts.

## 5. Life of a task

| # | Who | Does | State afterwards |
|---|---|---|---|
| 1 | Coordinator | Adds the task to the board | proposed |
| 2 | Author | Approves the stage's task list | approved |
| 3 | Coordinator, Reviewer | The Coordinator drafts the brief (`Numbers: yes` or `no`); when `Numbers` is `yes`, the Reviewer adds the checks it will run | approved |
| 4 | Coordinator | Sends the brief, the branch name, and the Reviewer's session (`local_<id>` and name) to the owner's session | in progress |
| 5 | Owner | Sets its role with `role.py set`, which also gives it its lessons. Fetches. Cuts the branch from the tip of the default branch. Saves the brief as `brief.md` and commits it alone. Pushes, and opens the pull request as a draft | in progress |
| 6 | Owner | Does the work, in commits that begin with the task id | in progress |
| 7 | Owner | Merges the default branch in, if it has moved. Self-checks in its own session (runs tests and `Done when`, and reads its own `git diff`) | in progress |
| 8 | Owner | Writes a concise `report-<n>.md` (the pull-request link on its first line is optional; tools resolve the pull request from the branch). Refreshes the pull request's body (or opens the pull request right after a single hand-over push). Runs `team check`. Pushes. Marks the pull request ready. Sends the review request directly to the Reviewer's session, naming its own session | handed over |
| 9 | Owner (or Coordinator on re-review) | Delivers the review request to the Reviewer's session: the task id, the branch, the kind of work, and the owner's session | in review |
| 10 | Reviewer | Sets its role with `role.py set`. Fetches, and checks out the tip, detached. Loads the configuration for the kind of work and inspects `git diff` first. Does the diff-driven outer check. Commits `review-<n>.md`, refreshes the pull request's body, pushes the review to the task's branch, and sends round-1 "changes requested" directly to the owner, or sends "pass", round-2 "changes requested" (rule E1), "blocked", non-empty `Not checked` or a dispute to the Coordinator | changes requested, or passed |
| 11 | Owner, on "changes requested" | Pulls. Answers every finding. The next round starts at step 6. There are at most three rounds | in progress |
| 12 | Coordinator, on "pass" | As in Section 13.5: not reserved, delivers it; reserved, puts the pull request on the author's list, with the log entries it rests on | passed |
| 13 | The delivery, or the author | Merges: the Coordinator's delivery for a pull request that is not reserved, the author's approval for one that is (Section 13.4) | merged |
| 14 | Coordinator | Completes the board and the logs | closed |

The owner then starts its next task on a fresh branch, cut from the new tip of the default branch.

## 6. Pull requests

There are three kinds. Each has its own title and its own body.

| Kind | Opened by | Title | Body |
|---|---|---|---|
| Task | The owner | `S1-T3: loaders for the two data sources` | Produced by the check tool from the task folder |
| Records | The Coordinator | `Records: stage 1, task list for approval` | Filled from a template |
| Deployment | The session that ran the script | `Team: update 0.1.0 to 0.2.0` | Filled from a template, with the script's own output |

The three templates are files of the skill `team-protocol`. No pull-request template is installed under `.github/`, so a pull request that the author opens by hand is not pre-filled.

Rules for a task's pull request:

| Point | Rule |
|---|---|
| Draft and ready | The pull request is opened as a draft at the first push. One task has one hand-over: the owner marks the pull request ready at the first hand-over, and it stays ready through any later rounds. GitHub cannot merge a draft, so unfinished work cannot be merged by mistake |
| Commits | Each message begins with the task id |
| The body is produced, not typed | `python3 .claude/team/check.py --task S1-T3 --pr-body` writes it from the brief, the records and the last check. The owner refreshes it at every hand-over, and the Reviewer after every review. Both refresh it before they push, so that the checks GitHub runs on the push read the body that belongs to it. Check 8 of the task fails on a stale body once the task has passed, where a merge goes on it; before that it is a note |
| A pass names its commit | The review states the commit it reviewed. After a pass nobody pushes, so exactly that state is merged |
| Merge | A squash merge: one commit per task on the default branch, titled with the task id. The repository allows no other merge method. The pull request keeps the single commits. Who merges, and when: Section 13 |

The body of a task's pull request:

```
## S1-T3 · loaders for the two data sources

Stage and kind:  stage 1 · code
Plan:            version 1.0, Section 6, stage 1
Owner:           Developer
State:           passed · round 2

Records, in team/tasks/S1-T3/:
  brief.md
  round 1:  report-1.md · review-1.md (changes requested)
  round 2:  report-2.md · review-2.md (pass, on commit 4f2c9e1)

Done when, as last run by the Reviewer:
  [x] <command>   passed
  [x] <command>   passed

Open findings:   none
Not done:        none
Log entries:     D-301, D-304
team check:      10 of 10 passed
```

The body of a records pull request:

```
## Records · stage 1 · task list for approval

Occasion:        task list for approval | plan change | close of the stage | a lesson or a delegation takes effect
Log entries:     D-301 to D-309
Board:           tasks added S1-T1 to S1-T6
Change requests: none
Delegations:     G-1, new, for your approval
Lessons:         L-reviewer-3, new, provisional
Requests:        TR-3, drafted, for your approval
Asked of you:    approve the task list of stage 1
```

The body of a deployment pull request:

```
## Team · update 0.1.0 to 0.2.0

Command:         install | update | remove
Team version:    0.1.0 (4f2c9e1) to 0.2.0 (a81b33d)
Team's files:    3 replaced, 1 added, 0 removed
Shared files:    1 entry changed in .claude/settings.json; the block in CLAUDE.md replaced
Project map:     fields to add by hand: none
status:          no difference
```

## 7. The board

`team/board.md` has one row per task and is written only by the Coordinator.

| Column | Content |
|---|---|
| Task | The id and a few words |
| Stage, Kind | The stage of the plan; the kind of work |
| Owner | The role |
| Branch, Pull request | The names |
| State | One of the states of Section 5, or blocked, or dropped |
| Holder | Owner or Reviewer; nobody after a pass |
| Round | 1, 2 or 3 |
| Log entries | The numbers that belong to the task |

Below the tasks the board holds the author's list, `For the author`: one row for each thing that only the author can settle, with its number, since when, what, what it blocks, and how it is settled. It is the one place for it, and a blocked task always has a row, which `team check` confirms (D-59).

## 8. The Coordinator's records

The board, the two logs, the change requests, the drafts of delegations, the lessons and the requests to the team are not part of any task. The Coordinator commits them on the `records` branch.

| Point | Rule |
|---|---|
| How they reach the default branch | By a records pull request. It merges automatically, unless it changes the delegations file in more than a proposal or a withdrawal, which makes it reserved (Section 13.2) |
| When one is opened | At each gate: when a stage's task list is ready for approval, when the plan changes, and at the close of a stage. Between gates only when something must take effect: a lesson or a delegation. Every other record is committed and pushed to `records`, and goes with the next one: each merge moves the default branch under the tasks in work (D-29) |
| After it merges | `records` starts again from the default branch, and the commits that are newer than the merged ones are replayed on it. `check.py --records` compares by content what the merge carried, prints the commands, and refuses when someone else changed a record. Nothing is force-pushed (D-29) |
| Conflicts with task pull requests | None. They touch different files |
| When a lesson takes effect | When the records pull request that carries it merges (learning design, L1) |
| How other roles learn of a log entry | The Coordinator's message carries the entry's number and text. No role needs to read the live log |

This section follows decision 8 of the design, one writer for both logs, decided on 28 Nov 2026.

## 9. Parallel work

| Case | Rule |
|---|---|
| Two tasks at once | Each has its own branch, folder and pull request. Their `may_write` lists share no folder; the Coordinator checks this when it writes a brief |
| One role with two tasks | The role's session works on one task at a time. While a task waits for its review, the session may take up the next one and sets its role for it. No worker takes a second task: a worker has the task of its session |
| Pieces of one task in parallel | Only where the scheduling rule of the design, Section 5.7, allows it: within the limit by the Coordinator's brief; above it only where the author has typed a higher limit. A build that rule E1 raised has its one writing worker whatever the limit. The brief's header then carries `workers`, the number of writing workers the task may use, and its body names the pieces under `Parallel`; a brief without the field allows none. Each writing worker is started with `isolation: "worktree"`, and its worktree is put on the branch `<task branch>-w<n>`, cut from the task's branch, at its start. The session merges the pieces into the task's branch. Only the task's branch has a pull request |
| A change that several tasks need, such as a shared interface | It is a task of its own and merges first. The other tasks merge the default branch in afterwards |
| The default branch moves while a task is open | The owner merges it into the task's branch before a hand-over. It never rebases once a review exists, so that reviewed commits stay as they were |

## 10. The kinds of work

Every kind uses the same unit. What differs is what the branch carries besides the task folder.

| Kind | Owner | The branch carries |
|---|---|---|
| Code | Developer | Code and tests (plus concise method cards under `references/` and `archive/` copies in vertical tasks) |
| Runs | Experimenter | Configuration files and run records, or their checksums where the project keeps runs outside git |
| Results | Analyst | The analysis scripts, the tables and figures, the stage note |
| Mathematics | Mathematician | The item under `math/` |
| Method card | Librarian | The card under `references/` |

A run must execute committed, reproducible code and configurations, nothing may change them after `run_commit` without a re-run, and the run's record must prove both (W12):

| Part | Rule |
|---|---|
| Pin | Each `runs` task runs in one branch, one worktree and one pull request. Before launching, `check.py --launch <task id>` confirms that the branch contains the default branch and has no uncommitted changes to code or configurations; for held-out paths, it also confirms no unmerged code or configuration changes exist against the default branch |
| Snapshot | Runs are launched in the Experimenter's own task worktree at that clean committed HEAD, prepared by the project's set-up command, which also links the data. Never from the main folder, and never with uncommitted changes to code or configurations |
| Prove | The report names `run_commit` and each run record names the commit and the code hash. `check.py --task` refuses merge if own commits or watched merged inputs (from the newest brief that names `inputs`) changed after `run_commit` (an added `SHA256SUMS` or `*.sha256` manifest of unchanged files excepted), and in the single runs review the Reviewer computes the hash again from the commit's files and compares |
| The compute host | Its code does not change while a run from it is active: the project's sync tool refuses to send code meanwhile |
| Seat belt | The command guard allows the commands that the project map lists under `launch` only in the Experimenter's task worktree whose checkout contains the default branch and has no uncommitted code or configurations (and zero unmerged config diff for held-out paths) |
| Afterwards | The run data is pulled into the task worktree. What git tracks reaches the default branch through the single runs pull request (including `SHA256SUMS` or per-task `<task>.sha256` checksum files); what git ignores is copied, with checksums, to the project's run paths in the main folder |

## 11. Other paths

| Case | What happens |
|---|---|
| Multi-part work | One task has one hand-over. Work that needs staggered checkpoints splits into separate tasks |
| The brief changes | The change arrives as `brief-2.md`, which says what it replaces (`inputs` are read from the newest brief that names them). `brief.md` is never rewritten |
| Blocked after three rounds | The pull request stays open as a draft. The Coordinator diagnoses the cause (Section 5.5 of the design), drops the task with `dropped.md`, and opens a new task citing it if the work continues |
| Dropped | The pull request is closed without a merge. The Coordinator copies the task folder to the `records` branch with a note, `dropped.md`, so that the record still reaches the default branch |
| A fault found after the merge | A new task that names the old one. The old folder is not edited |

## 12. Closing worktrees

### 12.1 The rule

**A worktree is disposable.** Whatever is worth keeping is committed and pushed, or copied to its place, before the worktree goes. Whatever is left in a worktree can be deleted without loss. A worktree is closed as soon as its work is merged or it has become useless; the team does not wait for the app's own clean-up of idle sessions.

### 12.2 Which worktrees there are, and when one is ready to close

| Worktree of | Made by | Ready to close when |
|---|---|---|
| A worker that is a subagent | Claude Code | Its piece is merged into the task's branch, or its attempt is given up. If it changed nothing, Claude Code has already removed it |
| A worker that is a sub-session | The app | The same |
| A role's session | The app | The role holds no open task and the coming work does not need it |
| A runs task | The Experimenter | Its runs have ended, their data is kept as in Section 12.4, and the runs task is merged |
| Nobody: a leftover | Either | As soon as it is found. Examples: a worktree the app kept after archiving because it held uncommitted changes; one left by a subagent that stopped halfway |

Two tests decide "ready":

| Test | How it is made |
|---|---|
| Merged | For a task's branch: its pull request has the state "merged". For a worker's branch: its tip is contained in the task's branch |
| Useless | The Coordinator has dropped the task and logged it; or the role has given up its own worker's attempt; or the worktree has no session any more |

### 12.3 Procedure: closing a worktree

| # | Step | Who | How |
|---|---|---|---|
| 1 | **Find.** List the worktrees and mark each one as in use, merged or useless | A role, for its own workers, right after it merges a piece. The Coordinator, for all, after every task's merge and at the close of a stage | A role: `check.py --workers`. The Coordinator: `git worktree list` in the main folder, and the app's storage view |
| 2 | **Look inside.** See what the worktree holds that is not yet saved | The role whose worktree it is; the Coordinator for a leftover | The leave check of Section 12.6 |
| 3 | **Save or discard.** Sort every leftover. What belongs to the four groups of Section 12.4 is committed and pushed, or copied to its place. The rest is disposable | The same. For a leftover: the role whose work it holds, and the Coordinator for the team's records and for work of no role | Nobody changes a leftover itself: a guard refuses a role's `git` change in a worktree that is not its own. What is worth keeping is copied into the copier's own worktree and committed there. A worker's attempt that its role has given up is deleted by the role, which says so in its next report. A task's own commits are never lost: its pull request keeps them after the branch is deleted |
| 4 | **Remove the worktree.** | For a subagent's: the role's session. For a session's: the author, by archiving the session. For any other leftover: the author, to whom the Coordinator names it | `git worktree remove <path>`, never with force. git refuses while anything is unsaved, which leads back to step 2. A role removes only its workers' worktrees: those that `check.py --workers` lists from the team's records. A worktree that Claude Code still holds locked is left and named to the Coordinator. The environment, the caches and the scratch folder go with the worktree |
| 5 | **Delete the branch.** | The role, for a worker's branch. The owner, for the local branch of a merged task | `git branch -d`. A worker leaves two branches: `<task branch>-w<n>`, and the one Claude Code made with its worktree, `worktree-agent-<id>`. For a task merged by squash, git cannot see the merge, so the branch is deleted with `-D` only after the pull request's state is confirmed as "merged". The one other case for `-D` is the branch of a worker's attempt that its role has given up. The remote branch is deleted by the hosting service at the merge |
| 6 | **Confirm.** | The Coordinator | `git worktree prune`, then `git worktree list` shows only worktrees in use |

Three limits hold throughout:

| Limit | Detail |
|---|---|
| No force | A worktree or branch that will not go without force still holds something. It is reported, not forced. A worktree is never removed with force, and a branch is deleted with `-D` only in the two cases of step 5 |
| Own workers only | A role closes the worktrees of its own workers. Every other worktree goes through the Coordinator to the author, and a session's worktree goes when the author archives the session |
| Orphan commits need the author | Commits that are merged nowhere and belong to no pull request, as in a leftover worktree, are deleted only on the author's word. The commits of a worker's attempt that its role has given up are not of this kind: they are a piece of the role's own task that it does not hand over, and its report names the attempt |

### 12.4 What is kept before a worktree goes

Four groups, each with one place.

| Group | What belongs to it | Kept where | When |
|---|---|---|---|
| 1. The work and its task records | Code, tests, configurations, mathematics items, method cards, stage notes, tables and figures with their scripts. The brief, the inner checks, the reports and the reviews. Evidence, which is written inside the report | The default branch, through the task's pull request | At the merge |
| 2. The team's own records | The board, the two logs, change requests, delegations. Each role's lessons, and the requests to the team. The records of a dropped task | The default branch, through the Coordinator's records pull request | At each gate |
| 3. Run data | Run records and raw outputs | What git tracks: the default branch, through the runs task's pull request. What git ignores: the project's run paths in the main folder, with checksums | After the runs are pulled |
| 4. Dropped and replaced work | The code of a dropped task. Files that were replaced | Dropped code: its closed pull request, which keeps its commits after the branch is deleted. Replaced files: `archive/` | When a task is dropped; at the replacement |

### 12.5 Runtime files

| What | Where it sits | What happens to it |
|---|---|---|
| The Python environment, caches, build outputs | The worktree, ignored by git | Stay while the worktree lives. Deleted with it. Rebuilt in a fresh worktree by the project's set-up command |
| Scratch outputs of trial runs and quick checks | One ignored folder in the worktree, `.scratch/` | Emptied by the role after each merge. If a report needs one, it is evidence and belongs to group 1 |
| Temporary files of the tools | The system's temporary folder, never the repository | Deleted by the tool |
| The role markers | The repository's shared git folder, one per session | Replaced at each new task. They stay: they lie outside every worktree and name only their own session, and no tool or session removes them (D-27) |
| Copies of runs on a compute host | The host | Removed only under the project's own compute rules, and never before the pulled copy has been verified by checksum |

### 12.6 The leave check

`python3 .claude/team/check.py --leave` passes only when the worktree holds nothing that would be lost:

| # | Check |
|---|---|
| 1 | No uncommitted change, and no untracked file that git does not ignore |
| 2 | No commit that is not on the remote |
| 3 | No stash |
| 4 | No local branch whose work is neither merged nor pushed |
| 5 | No worker worktree or worker branch left over |
| 6 | No open task of which this role is the holder |

After a squash merge git sees no merge, and the remote branch is gone. A branch, or a checkout with no branch such as the Reviewer's, then counts as merged when a commit that the default branch gained later holds every file it changed, exactly as it left it, whatever the branch is called. Check 4 leaves a branch to the worktree that has it checked out, with one exception: a branch that Claude Code made for a worker, `worktree-agent-<id>`, counts wherever it is checked out, unless its work is merged into this checkout. Check 5 reads the team's records of the workers that sessions of this worktree started: it fails while one of them still has a worktree, or a branch that is not merged into this checkout, whatever the branch is called. A worker's worktree of which there is no record at all fails it too; whose worker that was cannot be told.

### 12.7 When the procedure runs

| Moment | Whose worktrees | Who starts it |
|---|---|---|
| A worker's piece is merged into the task's branch, or given up | That worker's | The role's session |
| A task's pull request is merged | The task's workers'. The role's own worktree stays: it deletes the task's local branch, empties `.scratch/`, and moves to its next task | The Coordinator tells the owner |
| A task is dropped | The same, after its pull request is closed | The Coordinator |
| A runs task has ended and its pull request is merged | The Experimenter's local task branch | The Experimenter |
| The close of a stage | Every worktree. Sessions that the next stage does not need are archived by the author | The Coordinator |
| The app reports a kept or idle worktree | That one | The Coordinator |

## 13. Merging and CI

### 13.1 Two ways a pull request is merged

| Way | Which pull requests | What happens after the Reviewer's pass |
|---|---|---|
| Automatic | Every pull request that touches no reserved path | The Coordinator delivers it with `deliver.py` once its checks have passed |
| Reserved | Every pull request that touches a reserved path (Section 13.2) | The author decides, as in Section 13.4. In manual mode, classes opened with `/team-mode allow-reserved` (except `records` changes to the plan) may be merged by the Coordinator; in autopilot, with one account for all, the Coordinator merges it at the commit that was reviewed, and the merge is listed for the author's review; R1 and R4 wait |

Either way, no work of the team is merged before the Reviewer's pass: the delivery checks it for every pull request that changes a task's folder, whatever its branch is called (Section 13.7), and the commit status `review-gate` (Section 13.3) shows it on GitHub. This is a promise about the team's own deliveries. A pull request of anybody else is judged by the project's checks and by the author.

### 13.2 The reserved paths

A pull request is reserved when merging it would put into the default branch a change that is the author's to decide under the decision rights. The project map lists these paths in its field `reserved`, in six classes:

| Class | The pull request changes... | From the decision rights |
|---|---|---|
| R1. The team's rules and guards | Role files, skills, hooks and settings; the CI workflows; the project map; the model policy; `CLAUDE.md`; any other guard the project names. Every deployment | Hard limit 4 |
| R2. The plan and the claims | The research plan, and the documents that state the claims | Class 3 |
| R3. Frozen items | Frozen configurations and seeds. While the plan's frozen period lasts, also all code and configurations | Class 3 |
| R4. Held-out data | The sealed data, and results computed on it | Hard limit 1 |
| R5. What comes in from outside | Data files and their checksums; new packages in the environment lock | What becomes part of the project from outside is seen before it does |
| R6. What enters the paper | The manuscript | The checking protocol |

R3 is kept as a list of paths too: the freeze is itself an R1 pull request that adds the code and configuration folders to `reserved`, and the end of the freeze removes them.

The map alone decides: a pull request that touches no listed path is not held back because of its subject (D-59). The delegations file is in no class, whatever the map lists: the command guard reads what a records pull request changes in it. A new proposal and a withdrawal merge; an entry that is put in force, an approved entry that is changed or gone, and a change of the text around the entries are the author's. In machine mode GitHub holds the paths and cannot read that, so there the file stays reserved where the map lists it. Code that keeps held-out data from being read is ordinary code, with one check more in its review.

A records pull request that sets a stage note to accepted is reserved as well, whatever the map lists. The Coordinator sets that one line with `check.py --accept-note`, which the check allows on `records` and nowhere else, and the author's merge is the acceptance.

Not reserved, and so merged automatically: code and tests outside these paths, configurations before the freeze, run records and results of the development stages, mathematics items, method cards, the board and the logs. The author reads mathematics items and method cards when the manuscript uses them, which is R6.

### 13.3 CI

Three workflows, all among the team's files. `.github/workflows/team-ci.yml` runs `tests` on pull-request code and state events (opened, pushed to, reopened, marked ready; title and body edits are excluded so `gh pr edit` never cancels or re-runs `tests`). `.github/workflows/team-ci-check.yml` runs `team-check` on every pull-request event, title and body edits included. `.github/workflows/team-ci-default.yml` runs on a push and checks the default branch after each merge; on every other branch its one job skips itself. GitHub reports a job that skips itself as passed, under the job's name. So no job with a required name has a condition, and no push starts one: a required check is reported only by a run that checked the pull request (D-48). A pull request is judged by what is already merged: the jobs take the check tool, `reserved`, `ci_tests` and `config_tests` from the default branch, and from the pull request only while the default branch has none, which is the first deployment. For `team-check`, that is a default branch with neither the team's lock nor its map: anywhere else its three files are taken from there alone, and where one of them is missing the job fails, whatever the pull request brings.

| Job | What it does | Required for the merge |
|---|---|---|
| tests | In `team-ci.yml`: defers `ci_tests` while the pull request is a draft (marked non-reusable so `ready_for_review` runs the suite); runs `config_tests` when configured and the pull request changes only non-executable files under `paths.configs` and non-code records; skips `ci_tests` when only non-code record or documentation paths changed; or reuses an earlier matching `success` of `tests` on the pull request; otherwise runs `ci_tests` | Yes |
| team-check | First the reserved gate, on a pull request: it lists the changed files and matches them against `reserved`, read from the default branch and never from the pull request. If any match, it labels the pull request `needs-author` and names the paths and classes in a comment. Next it runs `check.py --review-gate` and sets the commit status `review-gate` (`pending` before a task's pass, `success` once a valid pass covers the head commit or on a non-task pull request, `failure` on a fault, and also where the check tool is missing, breaks or gives no answer). Then it runs `check.py --ci`, whatever the gate did: on a task pull request before the Reviewer's pass it fails only on record faults, so a sound pre-review pull request stays green while `review-gate` holds the merge; once a review says "pass", nothing may follow that review and every changed file must lie inside the brief's folders. For a records or deployment pull request: the checks of that kind. A deployment may also create the plan and the two logs, where the default branch has none. An ordinary pull request, which belongs to none of these kinds and changes nothing of the team's, is not held by what is wrong in the team's records already: checks 1 to 3 and 7 to 11 then only warn, and so does check 6 for a table or a figure of which it changes neither the file, its provenance, its script nor its runs. What it does itself still fails, such as a changed archive or a new table without its provenance. The team's hooks or skills beside the plugin fail on every pull request. The job fails when `check.py --ci` fails, and when a reserved pull request could not be labelled or commented on | Yes |
| default-branch | In `team-ci-default.yml`, on a push to the default branch: runs `ci_tests` (skipping it when the commit changed only non-code record or documentation paths on a healthy default branch, or reusing the merged pull request's passing `tests` run when the merged code tree is unchanged), and then `check.py --ci` on the project as merged, whatever the tests did. It shows two pull requests that pass alone and fail together | No |

GitHub's machines have no licences and none of the raw data that git does not hold. So `ci_tests` runs only the tests that need neither. The Reviewer's local check still runs every test and remains the main check; CI is the automatic gate behind it. Every job defaults to `ubuntu-latest`; a repository may override the heavy test runner (`tests` and `default-branch`) through the GitHub Actions repository variable `TEAM_CI_RUNNER` (for example `self-hosted`) and route `team-check` to a separate light runner through `TEAM_CI_LIGHT_RUNNER` without editing the deployed workflow files.

### 13.4 Two identity modes

The project map's field `github_identity` says how the agents sign in to GitHub.

| | Single account (`single`) | Machine account (`machine`) |
|---|---|---|
| Who the agents act as | The author's own account | A machine account, a collaborator with write access. The author's account is the only admin |
| An automatic pull request | The Coordinator delivers it once its checks have passed | The same |
| A reserved pull request | The author merges it by hand, with the squash button | The author approves it on its review page; GitHub then merges by itself |
| What stops an agent from merging a reserved pull request | The command guard only | GitHub: CODEOWNERS assigns every reserved path to the author, and the default branch requires the code owner's review. The command guard as well |
| What stops an agent from changing the protection | The command guard only | GitHub: the machine account is not an admin |
| Installed by the deployment script | The CI workflow | The CI workflow, and a marked block in `.github/CODEOWNERS`, generated from `reserved` |
| Strength | Holds against mistakes and drift. An agent that deliberately went around the guard with the author's stored login would not be stopped, only found at the stage's check of reserved merges | Holds as long as the agents' sessions are signed in only as the machine account |

In both modes the command guard refuses the following:

| Refused | Exception |
|---|---|
| `gh pr merge` | None. The Coordinator delivers with `python3 .claude/team/deliver.py <number> --head <commit>` (Section 13.7), as a call of its own: the guard gives that session one ticket for that pull request at that commit |
| Removing the label `needs-author` | None |
| `gh api` calls and `gh repo edit` that change settings, protection, rulesets or collaborators | None |
| `gh auth` commands | None |
| Setting any of Claude Code's model or effort environment variables in a command | None |
| Any `gh` command on the team repository | The Coordinator's `gh issue create` for a `drafted` or `approved` request (as `request_filing` in the map allows), and its reading with `gh release view`, `gh release list` and `gh issue view` (maintenance design, Section 3.5) |
| Pushes to the default branch, and force pushes | None |

Switching from single to machine: an R1 pull request that changes `github_identity`, then `update`, which installs the CODEOWNERS block. The author adds the machine account as a collaborator and changes the protection (Section 13.6).

### 13.5 Procedure: merging a pull request

| # | Who | Does |
|---|---|---|
| 1 | Reviewer | Commits the review with the verdict "pass", and pushes it |
| 2 | GitHub | Runs CI on that commit |
| 3 | Coordinator | Waits until the checks have passed. Not reserved: runs `python3 .claude/team/deliver.py <number> --head <commit>`. Reserved: puts the pull request on the author's list, with its classes and log entries, and tells the author |
| 4 | The delivery, or the author | Not reserved: the delivery checks and merges as Section 13.7 says. What it refuses goes back to its owner. Reserved, single mode: the author approves with `/team-approve PR <number>` (or the Coordinator delivers where `/team-mode allow-reserved` or autopilot A3 permits it). Reserved, machine mode: the author approves the review on GitHub, and the delivery follows |
| 5 | Coordinator | Reads whether the merge is certified, and starts the closing of Section 12 |

At the close of each stage the Coordinator runs `check.py --reserved-merges <stage>`, which lists every merge of the stage that touched a reserved path. The author sees the list at the stage review, so nothing reserved reaches the default branch unseen. The first stage begins with the commit that deployed the team: an earlier commit belongs to no stage, whatever its title says.

### 13.6 Repository settings

The author changes these on GitHub; no agent may.

| Setting | Single account | Machine account |
|---|---|---|
| Allowed merge methods | Squash only | Squash only |
| Allow auto-merge | On | On |
| Delete branches after merge (W8) | On | On |
| Default branch: pull request required; no exemption for admins | On | On |
| Default branch: required checks `tests`, `team-check` and `review-gate` | On | On |
| Default branch: review from code owners required | Off | On, with no further approval required |
| Collaborators | None | The machine account, with write access |

### 13.7 What a delivery checks

`tools/delivery.py` brings every pull request of the team to the default branch: for the Coordinator's `deliver.py`, for the author's `/team-approve` and the page, and for an update of the team.

| Step | What is checked |
|---|---|
| The ticket | `deliver.py` runs as a call of its own, with the number and the whole commit written out. The command guard gives the session that holds the Coordinator's slot one ticket for them, good once and for 60 seconds. The slot is looked at again right before the merge. The author's own commands need no ticket |
| What it is | A task: it changes one task's folder. Records: the branch is `records`, and every file is one of the Coordinator's. Anything else the Coordinator delivers only with the author's approval |
| The review | The newest review says "pass", names the commit before it, and is the last commit of the pull request. The checks of `check.py --task` pass |
| GitHub's checks | Every name in `delivery.checks` of the project map has passed: the run of it that began last, whatever an older one said, and no run of it still goes on. One that is missing or has not finished stops the delivery, and is named. An empty list, `[]`, asks for none, and the commit's text says so |
| What is reserved | As Section 13.4 says, by the map of the default branch. An approval that the author gave for this pull request at this commit opens it. A further commit ends the approval |
| The default branch | Where it changed a file of the pull request since the branch was cut, by either name of a renamed one, or a path that the brief names under `inputs`, the work goes back for a new review. Any other movement leaves the review standing, if the merge is clean: the delivery computes it with `git merge-tree` on the default branch as it is at that moment, once more right before the merge, and does not ask for GitHub's `mergeable`, which GitHub works out later and may not know yet. GitHub itself refuses a merge that it blocks. An input outside git cannot be watched |
| What it rests on | No task that the brief names as an input is uncertified. The command guard asks the same as the work begins, and looks at the default branch for it: at `role.py set` and `bus.py spawn` where the brief is there already, and else as the brief is first committed or pushed. A session that is at work already goes on, and its delivery waits |
| The merge | Squash, at exactly the commit that was checked (`--match-head-commit`). The commit's text names the task, the review, the reviewed commit, the delivered head, whose word it was, and the team's version |
| What landed | `git merge-tree` of the default branch before the merge and the delivered commit gives the tree that landed. Git 2.38 or later is needed |

All of this is read in a scratch repository: no branch, file or worktree of the project changes. A delivery that was interrupted after the merge is run again, and merges nothing twice. GitHub's checks ran on the pull request's own commit: how two changes work together shows in the checks of the default branch after the merge.

A task that was merged by hand, or that did not land as it was checked, is uncertified. What a commit is goes by the files it changed, with every task among them, and never by its text. `deliver.py --audit` finds such tasks, from the commit that `delivery.since` names; where that changes, it looks again from there. A record of this that cannot be read (`delivered.json`) counts as not known: what names a task as an input waits until the audit has read the default branch again. Tasks that name one as an input wait, and nothing else does, until the author accepts it with `/team-approve PR <number>`, in any session or on the page. The Coordinator is reminded of it until an entry of the decision log names the commit.

### 13.8 Not verified

| # | Assumption | If it fails |
|---|---|---|
| 1 | Code-owner review can be required while no other approval is, on a private repository of a personal account | Machine mode must require one approval for every pull request. Every merge then needs the author, and machine mode loses its point |
| 2 | Draft pull requests, code owners and auto-merge are available on the author's plan for a private repository | A missing feature is replaced by the command guard, as in single mode |
| 3 | The agents' sessions can be signed in to GitHub only as the machine account, with no access to the author's login on the same computer | Machine mode is no stronger than single mode |
| 4 | GitHub Actions can run `ci_tests` within the monthly minutes of a private repository | CI runs a smaller set, or only on the default branch |

The trial tried these on 30 Nov 2026; its results, item by item, are in `docs/decision-log.md`, D-40. Items 1 and 3 were not tried: the trial ran in single mode. For item 4 the use was read and the plan's allowance was not: GitHub counts each job as at least one minute, so the workflow has two jobs and not three (D-39), and the author compares the use with the allowance of the plan.

## 14. What holds the rules in place

| Rule | Held by |
|---|---|
| A role writes only its own folders, the task's `may_write`, and the task folder | The write guard, from the role of the calling session and the brief's header; then check 2 below |
| A worker has the role of its session, is of its kind, and starts no worker | Every guard judges a call by the role its session set, and refuses a worker of another role's kind. The worker guard refuses the start of such a worker, and any start from inside a worker |
| Work runs in parallel only where the brief turns it on | The worker guard, at the start of every writing worker: the brief's `workers`, the limit the author set, the number running, and the session's uncommitted work |
| A worker writes only in a worktree of its own, and leaves no work unsaved there | The write guard refuses a worker's change of a project file in its session's folder. The worker-life hook records what a worker left; `check.py --workers` prints how its session commits or discards it, and the leave check reads the records |
| Only the Coordinator pushes `records`, and it writes no review or report | The command guard; the write guard |
| A session's role is the one it set | The command guard records it (Section 3). The managed-file guard refuses edits to the markers, and the command guard refuses commands that name their folder |
| A run executes committed merged code and unmodified configurations | `check.py --launch` before the launch; `run_commit` checked by `check.py --task` and the Reviewer; the command guard as a seat belt (Section 10) |
| In a task folder, only the Reviewer writes `review-*.md`, and only the owner writes `brief.md`, `report-*.md` and `inner-*.md` | The write guard |
| Only the holder pushes | The command guard refuses a push to a task's branch from a role that is not the holder |
| Nothing reaches the default branch except by a pull request that passed the required checks | The protection of the default branch (Section 13.6) |
| No work of the team lands without the Reviewer's pass, and what lands is what was checked | The delivery (Section 13.7); `deliver.py --audit` for what was merged past it |
| A reserved pull request is merged only by the author | The delivery (Section 13.7), and the command guard, which refuses `gh pr merge`; in machine mode also GitHub's code-owner review (Section 13.4) |
| The pull request is complete | `team check`, run by the owner before each hand-over and by the Reviewer in each outer check |

What `team check` verifies for a task:

| # | Check |
|---|---|
| 1 | The branch, the folder and the pull request's title carry the same task id |
| 2 | Every changed file lies in the brief's `may_write`, in the role's folders, or in the task folder |
| 3 | `brief.md` is unchanged since its first commit |
| 4 | Each round has its records in order: report, review (and inner check before report when present) |
| 5 | No commit follows a review with the verdict "pass" |
| 6 | At a hand-over, the branch is not behind the default branch |
| 7 | Every record has a complete header |
| 8 | The pull request's body equals what the tool produces |
| 9 | The records keep the checking protocol, and the project's other checks pass |
| 10 | On the pull request, the tests check has not failed, and at a pass has passed on the reviewed commit |

## 15. One example, and the decisions

The owner, at the start and at the hand-over:

```
git fetch origin
git switch -c s1/t3-loaders --no-track origin/main
python3 .claude/team/role.py set developer S1-T3
git add team/tasks/S1-T3/brief.md && git commit -m "S1-T3: brief"
git push origin s1/t3-loaders
python3 .claude/team/check.py --task S1-T3 --pr-body | gh pr create --draft --head s1/t3-loaders --title "S1-T3: loaders for the two data sources" --body-file -
# ... the work, the self-check, the report ...
git merge origin/main
python3 .claude/team/check.py --task S1-T3 --pr-body | gh pr edit s1/t3-loaders --body-file -
python3 .claude/team/check.py --task S1-T3
git push origin s1/t3-loaders && gh pr ready s1/t3-loaders
```

The Reviewer:

```
git fetch origin
git switch --detach origin/s1/t3-loaders
python3 .claude/team/role.py set reviewer S1-T3
# ... the outer check ...
git add team/tasks/S1-T3/review-1.md && git commit -m "S1-T3: review 1, changes requested"
python3 .claude/team/check.py --task S1-T3 --pr-body | gh pr edit s1/t3-loaders --body-file -
git push origin HEAD:s1/t3-loaders
```

The owner, at the start of round 2: `git pull --ff-only origin s1/t3-loaders`.

The commands below name the remote and the branch, so that each can be run as it stands. A session brings its own worktree up to date: it merges the default branch in, an update of the team included. After every `git switch` and `git merge` it runs `check.py`; if check 8 fails right after it, git could not write the team's files, and the session stops and tells the Coordinator.

Decisions:

| # | Point | Design | Alternative |
|---|---|---|---|
| W1 | Where the review lives | **Decided, 28 Nov 2026:** a file on the task's branch, committed by the Reviewer. The team-check job of Section 13 reads it | — |
| W2 | How a task is merged | **Decided, 28 Nov 2026:** squash only, enforced by the repository setting that allows no other merge method | — |
| W3 | When the pull request is opened | **Decided, 28 Nov 2026:** as a draft at the first push; switched to ready the first time the owner says the whole task is done (Section 6) | — |
| W4 | The Coordinator's records | **Decided, 28 Nov 2026, and changed on 29 Nov 2026 (D-29):** a `records` branch, merged by a records pull request at each gate and when a lesson or a delegation must take effect, and started again from the default branch after each merge. It merges automatically, unless it is reserved (Section 13.2; D-59) | A permanent branch, merged whenever there are new records, as decided first |
| W6 | The bodies of pull requests | **Decided, 28 Nov 2026:** three kinds, as in Section 6. A task's body is produced by the check tool. No pull-request template is installed under `.github/` | — |
| W5 | Pushing to the project's own remote | **Decided, 28 Nov 2026:** pushing a task's branch there and opening its pull request are part of the workflow, not a crossing of the machine's boundary. Any other remote is | — |
| W7 | The transcripts of sessions | **Dropped, 28 Nov 2026:** not archived. The records hold everything that matters, and the app keeps its own history for 30 days by default | — |
| W8 | The remote branch of a merged task | **Decided, 28 Nov 2026:** deleted by the hosting service at the merge, a repository setting that the author turns on | — |
| W9 | The code of a dropped task | **Dropped, 28 Nov 2026:** no tag. The code stays in the task's closed pull request, which keeps its commits after the branch is deleted | — |
| W10 | CI and automatic merge | **Decided, 28 Nov 2026:** as in Section 13. GitHub merges a pull request that is not reserved once its checks pass; the author merges a reserved one | — |
| W11 | How the agents sign in to GitHub | **Decided, 28 Nov 2026:** both modes are supported, single account and machine account. The project starts with the single account | — |
| W12 | What a run is launched from | **Decided, 28 Nov 2026, updated 7 Dec 2026:** pin, snapshot, prove, as in Section 10. Each runs task executes in one PR from the Experimenter's clean task worktree containing the default branch (with zero unmerged config diff for held-out paths), records `run_commit`, and the check tool and Reviewer verify code and configuration integrity. The main folder is not used for runs | — |
