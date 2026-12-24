# Pull requests

There are three kinds. Each has its own title and its own body.

| Kind | Opened by | Title | Body |
|---|---|---|---|
| Task | The owner | `S1-T3: loaders for the two data sources` | Produced by the check tool from the task folder |
| Records | The Coordinator | `Records: stage 1, task list for approval` | Filled from the form below |
| Deployment | The session that ran the deployment script | `Team: update 0.1.0 to 0.2.0` | Filled from the form below, with the script's own output |

## 1. A task's pull request

| Point | Rule |
|---|---|
| Draft and ready | Opened as a draft at the first push, or opened ready right after a single hand-over push (`report-<n>.md` need not carry the pull request's URL because `check.py` resolves it from the branch). One task has one hand-over: once marked ready at the first hand-over, the pull request stays ready through later rounds |
| Commits | Each message begins with the task id |
| The body is produced, not typed | `python3 .claude/team/check.py --task <id> --pr-body` writes it. The owner refreshes it at every hand-over, and the Reviewer after every review. Both refresh it before they push, so that the checks GitHub runs on the push read the body that belongs to it |
| `team-check` before the pass | GitHub's `team-check` job stays green on a sound pre-review pull request while the required commit status `review-gate` stays pending until a review passes. Before every hand-over push, run `python3 .claude/team/check.py --task <id>`: all ten checks pass (including protocol checks and the pull request's `tests` status). The first push carries the brief alone and comes before the pull request exists, so the check cannot pass yet and is not run for it |
| A pass names its commit | After a pass nobody pushes, so exactly the reviewed state is merged |
| Merge | A squash merge, at the commit of the review. The Coordinator delivers a pull request that touches no reserved path once its checks have passed; the author approves a reserved one, or the Coordinator delivers it in autopilot. No role merges with `gh` |

The commands below name the remote and the branch, so that each can be run as it stands.

You bring your own worktree up to date yourself: you merge the default branch into your branch, an update of the team included. After every `git switch` and every `git merge`, run `python3 .claude/team/check.py`. If check 8 fails right after it, git could not write the team's files: stop, commit nothing, and tell the Coordinator.

The owner, at the start and at the hand-over:

```
python3 .claude/team/role.py set developer S1-T3
git fetch origin
git switch -c s1/t3-loaders --no-track origin/main
git add team/tasks/S1-T3/brief.md && git commit -m "S1-T3: brief"
git push origin s1/t3-loaders
python3 .claude/team/check.py --task S1-T3 --pr-body | gh pr create --draft --head s1/t3-loaders --title "S1-T3: loaders for the two data sources" --body-file -
# ... the work, the self-check, the report ...
git merge origin/main
python3 .claude/team/check.py --task S1-T3 --pr-body | gh pr edit s1/t3-loaders --body-file -
python3 .claude/team/check.py --task S1-T3
git push origin s1/t3-loaders
gh pr ready s1/t3-loaders
# (Or, when batching into a single hand-over push without an earlier draft PR:
#  git push origin s1/t3-loaders
#  python3 .claude/team/check.py --task S1-T3 --pr-body | gh pr create --head s1/t3-loaders --title "S1-T3: loaders for the two data sources" --body-file -
#  python3 .claude/team/check.py --task S1-T3)
```

The Reviewer:

```
python3 .claude/team/role.py set reviewer S1-T3
git fetch origin
git switch --detach origin/s1/t3-loaders
# ... the outer check ...
git add team/tasks/S1-T3/review-1.md && git commit -m "S1-T3: review 1, changes requested"
python3 .claude/team/check.py --task S1-T3 --pr-body | gh pr edit s1/t3-loaders --body-file -
python3 .claude/team/check.py --task S1-T3
git push origin HEAD:s1/t3-loaders
```

The owner, at the start of the next round: `git pull --ff-only origin s1/t3-loaders`.

The Coordinator, once, in its own worktree: `git fetch origin`, then `git switch -c records --no-track origin/records` where the remote has the branch `records`, and `git switch -c records --no-track origin/main` where it has not yet. It pushes with `git push origin records`.

GitHub deletes `records` when a records pull request merges, and the squash leaves no link that git could see. So `records` starts again from the default branch after each merge. The Coordinator runs this at the start of each session, before it opens a records pull request, and before a push:

```
git fetch --prune origin && python3 .claude/team/check.py --records
```

It changes nothing. It says that the branch goes on as it is, or prints the commands that start it again: run them one at a time, as they are printed, and stop at the first that fails. It refuses when someone else changed a record; then change nothing, and tell the author. Once a records pull request has merged, merge the default branch into `records` only where these printed commands do it, and never force a push. While a merge or a replay is unfinished, the check tool fails and the guard refuses a push; join a check and what depends on it with `&&`, never with `;`.

The default branch and the tasks folder in these lines are examples; take the real ones from the project map.

## 2. The body of a records pull request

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

A records pull request merges by itself, unless it changes the plan, sets a stage note to accepted, changes the delegations file in more than a proposal or a withdrawal, or adds, changes or leaves a `standing` lesson; then it is reserved, and the author merges it. In autopilot the Coordinator merges a change of the plan.

## 3. The body of a deployment pull request

```
## Team · update 0.1.0 to 0.2.0

Command:         install | update | remove
Team version:    0.1.0 (4f2c9e1) to 0.2.0 (a81b33d)
Team's files:    3 replaced, 1 added, 0 removed
Shared files:    1 entry changed in .claude/settings.json; the block in CLAUDE.md replaced
Project map:     fields to add by hand: none
status:          no difference
```

A deployment is always reserved: the author merges it.

## 4. What is reserved

A pull request that changes a path of one of six classes is reserved: CI gives it the label `needs-author`, and the author merges it. In autopilot the Coordinator merges it at the commit that was reviewed, and the merge stands on the list for the author's review; R1 and R4 wait in every mode.

| Class | The pull request changes... |
|---|---|
| R1. The team's rules and guards | Role files, skills, hooks and settings; the CI workflows; the project map; the model policy; `CLAUDE.md`; any other guard the project names. Every deployment |
| R2. The plan and the claims | The research plan, and the documents that state the claims |
| R3. Frozen items | Frozen configurations and seeds. While the plan's frozen period lasts, also all code and configurations |
| R4. Held-out data | The sealed data, and results computed on it |
| R5. What comes in from outside | Data files and their checksums; new packages in the environment lock |
| R6. What enters the paper | The manuscript |

The project map lists the paths of each class under `reserved`. The map alone decides. A class whose list is empty covers nothing in this project, and a pull request that touches no listed path merges by itself, whatever its subject. No role holds one back by its own reading of a class. If you think that the map lacks a path, tell the Coordinator, who puts it on the author's list; the work goes on meanwhile.

Code that keeps held-out data from being read is code like any other: it merges after its review, which has one check more for it. What protects the data itself is that it is sealed.
