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
| Draft and ready | Opened as a draft at the first push. The owner marks it ready at the first hand-over at the end of the task, and it stays ready through later rounds. At an earlier hand-over point named in the brief it stays a draft |
| Commits | Each message begins with the task id |
| The body is produced, not typed | `python3 .claude/team/check.py --task <id> --pr-body` writes it. The owner refreshes it at every hand-over, and the Reviewer after every review. Both refresh it before they push, so that the checks GitHub runs on the push read the body that belongs to it |
| A pass names its commit | After a pass nobody pushes, so exactly the reviewed state is merged |
| Merge | A squash merge. GitHub merges a pull request that touches no reserved path once its checks pass; the author merges a reserved one. No role merges, except that the Coordinator switches on auto-merge |

Every push and every pull names the remote and the branch. Under Claude Code's sandbox a session cannot write `.git/config`, so no branch gets an upstream: never `-u`, never a bare `git push` or `git pull`, and a branch made from `origin/...` takes `--no-track`. Without it, `git switch -c` creates the branch, fails, and leaves you on the branch you were on.

After every `git switch` and every `git merge`, run `python3 .claude/team/check.py`. If check 8 fails right after it, your worktree predates an update of the team: Claude Code's sandbox refuses every write under `.claude/agents`, `.claude/hooks` and `.claude/skills`, so git left the old files in place. Stop, commit nothing, and tell the Coordinator; the update is brought into the worktree from outside the sandbox.

The owner, at the start and at the hand-over:

```
python3 .claude/team/role.py set developer S1-T3
git fetch origin
git switch -c s1/t3-loaders --no-track origin/main
git add team/tasks/S1-T3/brief.md && git commit -m "S1-T3: brief"
git push origin s1/t3-loaders
python3 .claude/team/check.py --task S1-T3 --pr-body | gh pr create --draft --head s1/t3-loaders --title "S1-T3: loaders for the two data sources" --body-file -
# ... the work, the inner check, the report ...
git merge origin/main
python3 .claude/team/check.py --task S1-T3 --pr-body | gh pr edit s1/t3-loaders --body-file -
python3 .claude/team/check.py --task S1-T3
git push origin s1/t3-loaders
gh pr ready s1/t3-loaders
```

The Reviewer:

```
python3 .claude/team/role.py set reviewer S1-T3
git fetch origin
git switch --detach origin/s1/t3-loaders
# ... the outer check ...
git add team/tasks/S1-T3/review-1.md && git commit -m "S1-T3: review 1, changes requested"
python3 .claude/team/check.py --task S1-T3 --pr-body | gh pr edit s1/t3-loaders --body-file -
git push origin HEAD:s1/t3-loaders
```

The owner, at the start of the next round: `git pull --ff-only origin s1/t3-loaders`.

The Coordinator, once, in its own worktree: `git fetch origin`, then `git switch -c records --no-track origin/records` where the remote has the branch `records`, and `git switch -c records --no-track origin/main` where it has not yet. It pushes with `git push origin records`, and starts each later session with `git pull --ff-only origin records`.

The default branch and the tasks folder in these lines are examples; take the real ones from the project map.

## 2. The body of a records pull request

```
## Records · stage 1 · task list for approval

Occasion:        task list for approval | plan change | close of the stage
Log entries:     D-301 to D-309
Board:           tasks added S1-T1 to S1-T6
Change requests: none
Delegations:     G-1, new, for your approval
Lessons:         L-reviewer-3, new, provisional
Requests:        TR-3, drafted, for your approval
Asked of you:    approve the task list of stage 1
```

A records pull request merges by itself, unless it changes the delegations file; then it is reserved, and the author merges it.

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
