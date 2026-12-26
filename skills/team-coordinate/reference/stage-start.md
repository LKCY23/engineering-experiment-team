# Starting a stage

## 1. The task list

| # | Step |
|---|---|
| 1 | Read the stage in the published plan: what is built, what is run, and its "done when" |
| 2 | Split it into tasks (guidance: 3 to 8 tasks per stage, typically at most 10). Each task has one owner, one kind of work, one branch and one hand-over. Multi-part work that needs staggered merges splits into separate tasks; a change that several tasks need, such as a shared interface, is a task of its own and merges first. Literature baselines and engineering modules default to vertical `code` tasks (one pull request carrying any method card under `references/cards/**`, code, tests, entrypoint registration and `archive/` cleanup — never separate glue tasks for registry wiring or archiving). Create `mathematics` tasks only for the paper's proposed method and claims or proofs the paper rests on (computing small exact reference values under `checks/`, never re-implementing the pipeline and never for literature baselines). Every `runs` task is a single pull request (never split into before-launch and afterwards tasks) |
| 3 | Give each task an id `S<stage>-T<number>`, never reused, and a branch `s<stage>/t<number>-<short-name>`. An independent check of a stage is a task of another role, reviewed at the normal gate |
| 4 | Check that no two open tasks share a folder in their `may_write` lists; when two `code` tasks run in parallel, scope `may_write` to specific files rather than shared parent folders. Compare what each task will produce with the six reserved classes (`reference/pull-requests.md` of the skill `eet:team-protocol`, Section 4) and with the map's `reserved`: where a class has no path for it, such as results on held-out data, name the path to the author with the task list |
| 5 | Decide for each task whether it needs parallel pieces, by Section 3, step 2. What is the author's to decide there goes with the list: for each task that needs more writing workers than the limit, or a sub-session (including a paired second Reviewer sub-session whenever two Developer sessions build in parallel), name the task, the number and the gain under `Asked of you` in the records pull request of step 9 |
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
| 1 | Draft the brief in the form of `reference/handover.md` of the skill `eet:team-protocol`. Cite the plan's version and section, state in one line under `Numbers` (`yes` or `no`, with reason) whether the task can change experiment numbers or claims, and when `compute.host` is set in the project map, state under `Runs on` where the task's runs and checks execute (never placing heavy runs, trainings, multi-job pilots or full test suites on the local machine). Every "done when" is a command with its expected result. It says what the work must rest on and what it must not change; it sets no bound on looking things up beyond the skill `eet:team-protocol` |
| 2 | Parallel pieces are the exception. Give a task writing workers, under `workers`, only when all three hold: the pieces are independent, with separate folders and none needing another's result; each piece is large beside the cost of starting, merging and closing a worker; and the gain is significant, as with several pieces of the same kind. Name the pieces and the gain under `Parallel`. Up to the limit this is yours to decide; log it as a class 2 entry that names the limit. The limit is the author's: `/team-worker-parallel <number>`, typed by the author, sets it and it holds at once; where the author has set none, it is the team's own, 2. `eet check --workers` prints it and since when it holds. Above it, ask the author to raise it, or have the pieces done one after another; you do not raise it, also not in autopilot. A sub-session is the author's to decide with the stage's task list (Section 1, step 5); the log entry of that decision is a class 3 entry that names the task and carries the author's words under `Author`, and for a sub-session the line `Parallel` names it |
| 3 | When `Numbers` is `yes`, send the draft to the Reviewer for the contract check, with `workers` and `Parallel` in it where the task has them: the Reviewer adds the checks it will run (never rerunning jobs, pilots or trainings on `runs` tasks), confirms `Runs on` when `compute.host` is set, and flags any condition that no command can test; repair those conditions. When `Numbers` is `no`, skip the contract check and keep every "done when" testable by command |
| 4 | A separate Mathematician task precedes code only for the paper's proposed method or claims the paper rests on, and the brief names its result under `inputs`. For literature baselines, method cards may be written inside the Developer's vertical `code` task via `may_write` (or batched upfront in one Librarian task when no code task waits on a single card) |
| 5 | Keep one hand-over per task: if a piece of work would need intermediate checkpoints, split it into separate tasks instead |
| 6 | Send the brief, the branch name, and the Reviewer's session (`local_<id>` and name, such as `reviewer-s1`, or its `eet bus` slot when `Transport: cli` is active) to the owner's session. Set the board to `in progress` |

A brief is never rewritten. A change arrives as `brief-2.md`, which names what it replaces. One change comes by rule: when a task gets "changes requested" for the second time, its owner's build is raised and runs in a writing worker, so a brief that names no number under `workers` is followed by one with `workers: 1` (`reference/task-flow.md`, Section 1, step 8). That needs none of the three conditions of step 2, and holds whatever the limit; its line `Parallel` names the rule E1 in place of pieces.

## 4. The sessions of the roles

| Rule | Detail |
|---|---|
| One session for each role | Started when a stage first needs the role, and kept for the follow-up work. Never a second session of the same role, with one exception: a sub-session, which the author approved with the stage's task list and starts in a worktree of its own (the skill `eet:team-protocol`, Section 5) — for example a second Developer and a paired second Reviewer when two Developers build in parallel |
| Who starts it | You, once the author has approved the stage's task list, which names the sessions. In the app, never name `cwd`: the session would have neither the team's environment nor its guards. Start it with `use_worktree: true`: it then has a worktree of its own, the environment of your session, and the team with it. Where the project's main folder is not trusted in the app, the app makes no worktree and starts it in your folder without a question; it cannot set its role there, and the author opens the main folder in the app once and trusts it. For a worktree that is there already, start it with `use_worktree: false`: it stands in your folder and has the environment of your session. It begins with `cd <worktree> && eet role set <role> <task>`, and puts `cd <worktree> &&` before every later shell command as well, since the app sets its shell back to your folder. Where the app lets a session start only on the author's click, show the card and wait. When `Transport: cli` is active, start role sessions on demand with `eet bus spawn` |
| What it is told | Its role, the task id, to load the skill `eet:team-protocol` and set its role first, and (for an owner) the Reviewer's `local_<id>` and session name (or `eet bus` slot when `Transport: cli` is active). Keep all role sessions in the same permission mode |
| When it counts as started | Once `eet role holders` lists it on its task. That shows that the team's guards run in it and that no other session has the role. Send it no brief and count on no work before that. One that does not appear says why in its own session: tell the author |
| Parallel work | The exception, and inside a role: a role's session does its work itself, and uses writing workers only where its brief turns them on (Section 3, step 2). You start no second session for it; a sub-session is the author's to approve and to start |

## 5. Your records

The board, the two logs, the change requests, the drafts of delegations, the lessons and the requests to the team are part of no task. You commit them on the branch `records`.

| Point | Rule |
|---|---|
| How they reach the default branch | By a records pull request, in the form of `reference/pull-requests.md` of the skill `eet:team-protocol`. It merges by itself, unless it is reserved: it changes the plan, sets a stage note to accepted, changes the delegations file in more than a proposal or a withdrawal, or adds, changes or leaves a `standing` lesson. Then the author merges it; in autopilot you merge a change of the plan yourself (`reference/autopilot.md`) |
| When one is opened | At each gate: when a stage's task list is ready for approval, when the plan changes, and at the close of a stage. Between gates only when something must take effect: a lesson or a delegation. Every other record is committed and pushed to `records`, and goes with the next one: each merge moves the default branch under the tasks in work |
| After it merges | `records` starts again from the default branch: `eet check --records`, as `reference/pull-requests.md` of the skill `eet:team-protocol` says |
| When a lesson takes effect | When the records pull request that carries it merges |
| How a role learns of a log entry | Your message carries its number and text |
