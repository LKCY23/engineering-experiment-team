---
name: team-deploy
description: Installs or updates the Engineering Experiment Team in a project, from the check of the project to the connected status page. Only the author starts it, by typing /team-deploy.
argument-hint: "<project folder> [release, or what to change in the map]"
disable-model-invocation: true
---

# Deploying the team into a project

The author typed this command, so the deployment is ordered. Two decisions stay with the author: the project map, and the merge. A change of GitHub's settings and any move of data are asked for each time.

The author follows this from outside and may not know the team's words. Whenever you stop for the author, say three things first, in plain words: which of the steps below is done and which is now; what the thing in question is; and what happens on a yes. One question at a time, and an answer that asks what you mean is not a yes. What you find on the way and what does not change the question goes into the last message.

Arguments: `$ARGUMENTS`. The first is the project's folder. The second is a release, such as `v0.9.1`, or a change of the map in the author's words; without it, the newest release. Put the folder in quotes in every command: its name may hold a space.

## 1. Find out where it stands

`TEAM` is the team repository: the top folder of the repository that holds the real path of this skill's folder (`readlink -f`, then `git rev-parse --show-toplevel`). `PROJECT` is the project's main folder, the first line of `git worktree list`.

| What you find | What you do |
|---|---|
| `PROJECT` is `TEAM`, or is no git repository, or has no remote | Stop and say so |
| No project's folder was given | Ask for it |
| This session's folder lies in `PROJECT` or in a worktree of it | Stop: once the team is in, its guards hold in that folder, and they refuse what comes after the merge. The author types the command in another folder, such as `TEAM` |
| An open pull request whose title begins with `Team: ` | Go to Section 6 with its number |
| A merged one, and the main folder's lock names another release or is missing | Go to Section 6 with its number |
| A lock, and the author names a change of the map | A change of the map: Sections 2 and 3, Section 4 for what was named and nothing else, 5, 6. The script's command is `update`, to the release that is installed unless the author names a newer one |
| A lock of the release that is asked for, and `status` finds no difference | Say that nothing is to be done, and run Section 6, steps 2 to 4 |
| A lock of an older release | An update: Sections 2, 3, 5, 6 |
| No lock | A first installation: Sections 2 to 6 |

Bring the tags of `TEAM` up to date (`git fetch --tags`). Never deploy a commit without a release tag.

## 2. Check the project

| Check | If it fails |
|---|---|
| `git status --porcelain --untracked-files=all` prints nothing | List the files and ask: commit them on a branch of their own with a pull request, or stop. Look for credentials in them first. Never use `git stash` |
| The main folder is on the default branch and not behind it | Bring it up to date with `git merge --ff-only`; where that fails, stop and say what is in the way |
| No branch, here or on the remote, has a name that begins with `records/` | The Coordinator's branch is `records`, which git refuses beside it. Show each, with what it holds that the default branch does not, and ask before you delete one. Never make a branch with such a name |
| The branch `team/deploy-<release>` and the worktree of Section 3 do not exist yet | Show what they hold. Where they hold nothing that the default branch does not and no pull request is open on them, go on with them, brought up to date; otherwise ask: go on with them, or begin under another name |
| The plan holds the line `Status: published`, in any case | Say that the Coordinator will start no stage, and that only the author publishes. Go on |
| The plan names the deployment as a step | Ask the author for the wording of a short step and of the log entry that the project's own rules want. They go first, in a pull request of their own: a deployment pull request may change neither the plan nor the log |

## 3. Work beside the main folder

This session stays in the folder it was started in: never `cd` into `PROJECT` or the worktree, never move the session there, and never enter the worktree with a tool. Use `git -C`, full paths, and, for a command that must run there, a subshell: `(cd "<the worktree>" && …)`. A session that is moved into a project with the team comes under the team's guards, which are not made for this work.

Make a worktree on a new branch, so that the author's folder is never switched:

```
git -C "<PROJECT>" worktree add -b team/deploy-<release> "<TEAM>/.scratch/deploy/<project's name>" <remote>/<default branch>
python3 "<TEAM>/tools/deploy.py" plan --project "<the worktree>" --to v<release>
python3 "<TEAM>/tools/deploy.py" install --project "<the worktree>" --to v<release>
```

For an update or a change of the map the last command is `update`. Where the script refuses, show its words and stop. A branch that exists already takes the first command without `-b` and without its starting point, and is then merged with the default branch.

## 4. The project map (first installation, or the fields the author named)

The map is the one file that tells the team about this project: where things lie, who may write where, what nobody reads, and what only the author merges. After the merge only the author changes it.

Where `<TEAM>/.scratch/maps/<project's name>.json` exists, begin from it and check every line against the plan as it is now. Otherwise begin from the draft in `team/project.json`. Read the project's `CLAUDE.md`, its plan and its description of folders; `docs/deployment.md`, Section 4, says what each field means. Never open a data file: names and sizes are enough.

| Field | What to settle |
|---|---|
| `paths` | The plan, the two logs, and a results folder with no notes of an earlier design in it: a note without the team's header fails the check |
| `writes` | Who writes where, from the project's own description of its folders |
| `sealed` | Held-out data and credentials. Held-out data that lies in the project's folder is a question for the author: name the folders and their sizes, and propose a folder outside the project |
| `guarded` | What no session edits, the author's own sessions in this project included; also every script that `sandbox.outside` or `commands` names. It holds the edit tools and not a shell command |
| `reserved` | What only the author merges: the plan, the settings of the experiments, data, the locked environment, and what the author's own sessions edit, such as a proposal |
| `ci_tests` | A command that passes in a fresh clone without licences and data. Run it there before you propose it |
| `commands`, `sandbox.outside` | Read every script that reaches a compute host before you allow it: one that mirrors with deletion, started from a worktree, deletes what the worktree does not hold. Where in doubt, put it under `never`, with the plain commands that reach the host, such as `ssh`, `scp` and `rsync` |
| `setup` | What a fresh worktree needs; try it in the worktree, twice: it leaves no broken link, and a second run does no harm |
| `author_account`, `team_repository`, `project_label`, `code_skill` | As found; confirm them |

Then ask for the author's yes, in this order and each by itself:

1. Whatever in the map is the author's to choose and not found in the project's own rules, one question for each, with your proposal.
2. The whole map, as a short table with the reason for each choice. Say before it: the checks are done and the team's files lie in the separate folder; this is the map; on a yes the checks run and the pull request is opened, and nothing reaches the project before the author merges it.
3. Which of the project's auto-memory notes bind the work and so move into `CLAUDE.md`, since the team turns auto memory off.

Name with the map what it leaves open, such as data that still lies in the folder. Shell commands reach every web host: that is the author's decision for the team, and no question of the map. Propose no limit of hosts. Where a single host must not be reached, such as that of a paid machine, ask whether a rule `WebFetch(domain:<host>)` goes among the project's own `deny` rules. Go on only with the author's yes to each. Keep a map at `<TEAM>/.scratch/maps/<project's name>.json` only once the author has approved it.

Add `.scratch/` and `.claude/worktrees/` to the project's `.gitignore` where `status` notes that they are missing.

## 5. Prove it, and open the pull request

1. `deploy.py update`, then `deploy.py status`, until it reports no difference and no `TODO`. The note about the main folder is expected.
2. `(cd "<the worktree>" && python3 .claude/team/check.py)`. Every check passes, or the pull request is not opened.
3. Commit, push the branch, and open the pull request. Its title is `Team: install the Engineering Experiment Team <release>`, `Team: update the Engineering Experiment Team to <release>`, or `Team: change the project map: <what>`. Its body says what the author reads before merging: the map, the settings, `CLAUDE.md`; what is closed for now; and, for an update, what the changelog says the project must do, read from the installed release on. What must come first, such as a file in a pull request of its own, comes first.
4. Read its checks once they have ended. A failed check is yours to explain, never to work around.

## 6. After the author's merge

1. Give the author the pull request's link and say that everything after the merge is done by itself. Then start, in the background:

   ```
   python3 "<this skill's folder>/after_merge.py" "<PROJECT>" <number> --wait 86400
   ```

   It waits for the merge, brings the main folder up to date where it is simply behind, names the worktrees that are behind, and connects the status page. You merge nothing yourself. When it ends, report what it printed. Where it found something in the way, show that and ask; never reset, stash or switch the author's folder.
2. Remove the worktree of Section 3 and its local branch. Name the branches that this command made on the remote, and ask before you delete them.
3. Compare the repository's settings with Section 13.6 of `docs/task-workflow.md`, show the differences as a table, and ask before you set any. Only the author's yes in this session counts, and only for the settings you showed.
4. Where data is to move out of the project's folder, give the author the one command that does it, and run nothing yourself.
5. Say what comes next: restart the app or start fresh sessions; a new session in `PROJECT` with a worktree of its own, where the author types `/team-coordinate`; and the status page, `uv run python -m status.server serve` in `TEAM`. Sessions that already run are not recorded.

Nothing is done behind the author's back: what was skipped, refused or not tried is in the last message.
