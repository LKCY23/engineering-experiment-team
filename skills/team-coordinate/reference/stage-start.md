# Starting a stage

## 1. The task list

| # | Step |
|---|---|
| 1 | Read the stage in the published plan: what is built, what is run, and its "done when" |
| 2 | Split it into tasks. Each task has one owner, one kind of work and one branch. A change that several tasks need, such as a shared interface, is a task of its own and merges first |
| 3 | Give each task an id `S<stage>-T<number>`, never reused, and a branch `s<stage>/t<number>-<short-name>`. A check task of the Reviewer's own is `S<stage>-V<number>` |
| 4 | Check that no two open tasks share a folder in their `may_write` lists. Compare what each task will produce with the six reserved classes (`reference/pull-requests.md` of the skill `team-protocol`, Section 4) and with the map's `reserved`: where a class has no path for it, such as results on held-out data, name the path to the author with the task list |
| 5 | Decide for each task whether it needs parallel pieces, by Section 3, step 2. What is the author's to decide there goes with the list: for each task that needs more writing workers than the limit, or a sub-session, name the task, the number and the gain under `Asked of you` in the records pull request of step 9 |
| 6 | Add the tasks to the board, in the state `proposed` |
| 7 | Open the experiment-log section of each experiment the stage runs, before its first run |
| 8 | Name the sessions the stage needs: one for each role that has a task |
| 9 | Open a records pull request with the occasion "task list for approval". This is gate 1 |

The author approves the list. The tasks move to `approved`, and only then is a brief sent.

## 2. The board

One row for each task, written only by you, at every change of a task's state.

| Column | Content |
|---|---|
| Task | The id and a few words |
| Stage, Kind | The stage of the plan; `code`, `runs`, `results`, `mathematics` or `card` |
| Owner | The role |
| Branch, Pull request | The names |
| State | `proposed`, `approved`, `in progress`, `handed over`, `in review`, `changes requested`, `passed`, `merged`, `closed`, `blocked` or `dropped` |
| Holder | Owner or Reviewer; nobody after a pass |
| Round | 1, 2 or 3 |
| Log entries | The numbers that belong to the task |

The task folder is what counts; the board repeats it for the reader.

## 3. A brief

| # | Step |
|---|---|
| 1 | Draft the brief in the form of `reference/handover.md` of the skill `team-protocol`. Cite the plan's version and section. Every "done when" is a command with its expected result. It says what the work must rest on and what it must not change; it sets no bound on looking things up beyond the skill `team-protocol` |
| 2 | Parallel pieces are the exception. Give a task writing workers, under `workers`, only when all three hold: the pieces are independent, with separate folders and none needing another's result; each piece is large beside the cost of starting, merging and closing a worker; and the gain is significant, as with several pieces of the same kind. Name the pieces and the gain under `Parallel`. Up to the limit this is yours to decide. The limit is that of the delegation "Parallel writing workers" in force; where the delegations file holds none, it is the team's own, 2. `python3 .claude/team/check.py --workers` prints the limit and where it comes from. Log your choice like a class 2 choice: with the delegation's number where one is in force, and otherwise as a class 2 entry that names the team's own limit. Above the limit, or for a sub-session, the author decides with the stage's task list (Section 1, step 5), and the brief names the log entry of that decision: a class 3 entry that names the task and carries the author's words under `Author`. For workers above the limit the header names it under `workers_decision`: the worker guard reads that entry in the log as the default branch or the branch `records` has it, and starts no worker above the limit without it. For a sub-session the line `Parallel` names it |
| 3 | Send the draft to the Reviewer for the contract check, with `workers` and `Parallel` in it where the task has them. The Reviewer adds the checks it will run, and flags any condition that no command can test. Repair those conditions |
| 4 | If the task needs a specification or a method card, the Mathematician's or the Librarian's task comes first, and the brief names its result under `inputs` |
| 5 | For long or costly work, name earlier hand-over points |
| 6 | Send the brief and the branch name to the owner's session. Set the board to `in progress` |

A brief is never rewritten. A change arrives as `brief-2.md`, which names what it replaces. One change comes by rule: when a task gets "changes requested" for the second time, its owner's build is raised and runs in a writing worker, so a brief that names no number under `workers` is followed by one with `workers: 1` (`reference/task-flow.md`, Section 1, step 8). That needs none of the three conditions of step 2, and its line `Parallel` names the rule E1 in place of pieces.

## 4. The sessions of the roles

| Rule | Detail |
|---|---|
| One session for each role | Started when a stage first needs the role, and kept for the follow-up work. Never a second session of the same role, with one exception: a sub-session, which the author approved with the stage's task list and starts (the skill `team-protocol`, Section 5) |
| Who starts it | You, once the author has approved the stage's task list, which names the sessions. Where the app lets a session start only on the author's click, show the card and wait |
| What it is told | Its role, the task id, and to load the skill `team-protocol` and set its role first |
| Parallel work | The exception, and inside a role: a role's session does its work itself, and uses writing workers only where its brief turns them on (Section 3, step 2). You start no second session for it; a sub-session is the author's to approve and to start |

## 5. Your records

The board, the two logs, the change requests, the drafts of delegations, the lessons and the requests to the team are part of no task. You commit them on the branch `records`.

| Point | Rule |
|---|---|
| How they reach the default branch | By a records pull request, in the form of `reference/pull-requests.md` of the skill `team-protocol`. It merges by itself, unless it is reserved: it changes the plan, sets a stage note to accepted, or changes the delegations file in more than a proposal or a withdrawal. Then the author merges it; while the author is away you merge a change of the plan yourself (`reference/away.md`) |
| When one is opened | At each gate: when a stage's task list is ready for approval, when the plan changes, and at the close of a stage. Between gates only when something must take effect: a lesson or a delegation. Every other record is committed and pushed to `records`, and goes with the next one: each merge moves the default branch under the tasks in work |
| After it merges | `records` starts again from the default branch: `python3 .claude/team/check.py --records`, as `reference/pull-requests.md` of the skill `team-protocol` says |
| When a lesson takes effect | When the records pull request that carries it merges |
| How a role learns of a log entry | Your message carries its number and text |
