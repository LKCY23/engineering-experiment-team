# Closing worktrees

A worktree is disposable. Whatever is worth keeping is committed and pushed, or copied to its place, before the worktree goes. A worktree is closed as soon as its work is merged or it has become useless.

## 1. When a worktree is ready to close

| Worktree of | Ready to close when |
|---|---|
| A worker | Its piece is merged into the task's branch, or its attempt is given up |
| A role's session | The role holds no open task and the coming work does not need it |
| A launch | Its runs have ended, their data is kept as in Section 3, and the task "Runs, afterwards" is merged |
| Nobody: a leftover | As soon as it is found |

"Merged" means: for a task's branch, its pull request has the state "merged"; for a worker's branch, its tip is contained in the task's branch.

## 2. The procedure

| # | Step | Who | How |
|---|---|---|---|
| 1 | Find. List the worktrees and mark each as in use, merged or useless | A role, for its own workers, right after it merges a piece. The Coordinator, for all, after every task's merge and at the close of a stage | A role: `python3 .claude/team/check.py --workers`, which lists its workers from the team's records. The Coordinator: `git worktree list` |
| 2 | Look inside | The role whose worktree it is; the Coordinator for a leftover | `python3 .claude/team/check.py --leave` |
| 3 | Save or discard. What belongs to the four groups of Section 3 is committed and pushed, or copied to its place. The rest is disposable | The same. For a leftover: the role whose work it holds, and the Coordinator for the team's records and for work of no role | Nobody changes a leftover itself, and a guard refuses a `git` change there: copy what is worth keeping into your own worktree, and commit it there. A worker's attempt that its role has given up is not merged. The role deletes it, with the commands that `check.py --workers` prints for that case, and names it in its next report |
| 4 | Remove the worktree | For a worker's: the role's session. For a session's: the author, by archiving the session. For any other leftover: the author, to whom the Coordinator names it | `git worktree remove <path>`, never with force. git refuses while anything is unsaved, which leads back to step 2. A role removes only its workers' worktrees: those that `check.py --workers` lists; a guard refuses any other. A worktree that Claude Code still holds locked is left as it is, with its branch, and named to the Coordinator: `check.py --workers` prints no command that removes it. A session's worktree goes when the author archives the session; one that is still on disk after that is named to the Coordinator, who names it to the author |
| 5 | Delete the branch | The role, for a worker's branch. The owner, for the local branch of a merged task | `git branch -d`. A worker leaves two: `<task branch>-w<n>`, and the one Claude Code made with its worktree, `worktree-agent-<id>`. Use `-D` in two cases only: after a squash merge, which git cannot see, once the pull request's state is confirmed as "merged"; and for the branch of your own worker's attempt that you have given up. |
| 6 | Confirm | The Coordinator | `git worktree prune`, then `git worktree list` shows only worktrees in use |

Three limits hold throughout:

| Limit | Detail |
|---|---|
| No force | A worktree or branch that will not go without force still holds something. Report it. A worktree is never removed with force. A branch is deleted with `-D` only in the two cases of step 5 |
| Own workers only | A role closes the worktrees of its own workers. Every other worktree goes through the Coordinator to the author, and a session's worktree goes when the author archives the session |
| Orphan commits need the author | Commits that are merged nowhere and belong to no pull request are deleted only on the author's word. The commits of your own worker's attempt that you have given up are not of this kind: they are a piece of your own task that you do not hand over, and your report names the attempt |

## 3. What is kept before a worktree goes

| Group | What belongs to it | Kept where |
|---|---|---|
| 1. The work and its task records | Code, tests, configurations, mathematics items, method cards, stage notes, tables and figures with their scripts; the brief, inner checks, reports and reviews | The default branch, through the task's pull request |
| 2. The team's own records | The board, the two logs, change requests, delegations, lessons, requests to the team, the records of a dropped task | The default branch, through the Coordinator's records pull request |
| 3. Run data | Run records and raw outputs | What git tracks: the default branch, through the task "Runs, afterwards". What git ignores: the project's run paths in the main folder, with checksums |
| 4. Dropped and replaced work | The code of a dropped task; files that were replaced | Dropped code: its closed pull request. Replaced files: the archive folder |

## 4. Runtime files

| What | What happens to it |
|---|---|
| The environment, caches, build outputs | Deleted with the worktree; rebuilt in a fresh one by the project's set-up command |
| Scratch outputs, in the ignored folder `.scratch/` | Emptied by the role after each merge. If a report needs one, it is evidence and belongs to group 1 |
| Copies of runs on a compute host | Removed only under the project's own compute rules, and never before the pulled copy has been verified by checksum |

## 5. The leave check

`python3 .claude/team/check.py --leave` passes only when the worktree holds nothing that would be lost:

| # | Check |
|---|---|
| 1 | No uncommitted change, and no untracked file that git does not ignore |
| 2 | No commit that is not on the remote |
| 3 | No stash |
| 4 | No local branch whose work is neither merged nor pushed |
| 5 | No worker worktree or worker branch left over |
| 6 | No open task of which this role is the holder |
| 7 | The role's proposals for lessons have been sent to the Coordinator |

Check 4 leaves a branch to the worktree that has it checked out, with one exception: a branch that Claude Code made for a worker, `worktree-agent-<id>`, counts wherever it is checked out, unless its work is merged into your checkout. Check 5 reads the team's records of your session's workers: it fails while one of them still has a worktree, or a branch that is not merged into your checkout, whatever the branch is called. It also fails on a worker's worktree of which there is no record at all; whose worker that was cannot be told, so tell the Coordinator if it is not yours. For check 7, run it with `--lessons-sent` once you have sent your proposals, or have none.
