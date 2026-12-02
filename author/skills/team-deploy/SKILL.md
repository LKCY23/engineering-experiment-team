---
name: team-deploy
description: Installs or updates the Engineering Experiment Team in a project, from the check of the project to the connected status page. Only the author starts it, by typing /team-deploy, in the project itself or anywhere else.
argument-hint: "[release | what to change in the map | merge | settings] [project folder, where this session is not in it]"
disable-model-invocation: true
hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          command: "python3 ~/.claude/skills/team-deploy/act.py"
          timeout: 600
---

# Deploying the team into a project

The author typed this command, so the deployment is ordered. It works in the project itself, in any of its sessions, and anywhere else. Two decisions stay with the author: the project map, and the merge. A change of GitHub's settings and any move of data are the author's as well.

The author follows this from outside and may not know the team's words. Whenever you stop for the author, say three things first, in plain words: which of the steps below is done and which is now; what the thing in question is; and what happens on a yes. One question at a time, and an answer that asks what you mean is not a yes. What you find on the way and what does not change the question goes into the last message.

Arguments: `$ARGUMENTS`. They may hold a release, such as `v0.10.0`; a change of the map in the author's words; `merge`; `settings`; and the project's folder, where this session is not in it. Without a release, the newest.

## 1. How the steps are done

A hook that came with this command does the steps. You ask for one with a shell call of exactly this form, alone in its call; the folder is added only where this session is not in the project:

```
echo team-deploy look
echo team-deploy look "/Users/a/a project"
```

Its answer stands beside the call and begins with `[team deploy]`. Where no such answer comes, the hook is not there any more, as after a restart of the session: ask the author to type the command again, and go on from what `look` then says. Where it says `NOT done`, show the author why and stop. Do none of the steps in another way, and do not try to get round a refusal.

| Step | What it does |
|---|---|
| `look` | Reads where the project stands and what would be done. Changes nothing |
| `prepare` | Makes a worktree of the project in the team repository's `.scratch/deploy`, installs or updates the team there, and runs the checks. With a release as a word after it, that release. Takes the map from `.scratch/team-map.json` of this session's folder, where there is one. Nothing reaches the project |
| `open` | Commits there, pushes the branch, opens the pull request, and waits for the merge in the background. Refused while a check fails or the map holds a `TODO` |
| `merge` | Merges that pull request. Only where the author typed `/team-deploy merge` |
| `settings` | Shows how the repository's settings differ. Sets exactly that only where the author typed `/team-deploy settings` |
| `finish` | After the merge: shows what the wait reported, and takes the worktree away |

## 2. The order

| The author typed | What you do |
|---|---|
| `merge` | The step `merge`, then tell the author that the main folder follows by itself |
| `settings` | The step `settings` |
| Anything else | `look`, then by its last line: prepared and not opened: `prepare` once more, then Section 5, where the author has said yes to the map, or Section 4; an open pull request: tell the author its link and that `/team-deploy merge` merges it; a first installation: Sections 3 to 5; an update: Sections 4 and 5; up to date: only a change of the map that the author named, with Sections 4 and 5, or else say so and run `finish` where something is left |

Where `look` names something in the way, such as a branch under `records/` or changes in the main folder, show it and ask. The steps work beside the main folder, so its changes hold up only the last step.

## 3. The project map at a first installation

Run `prepare` once: it drafts the map. The map is the one file that tells the team about this project: where things lie, who may write where, what nobody reads, and what only the author merges. After the merge only the author changes it.

Where `maps/<project's name>.json` lies in the team repository's `.scratch`, begin from it and check every line against the plan as it is now. Read the project's `CLAUDE.md`, its plan and its description of folders. Never open a data file: names and sizes are enough. Write the whole map to `.scratch/team-map.json` in this session's folder and run `prepare` again.

| Field | What to settle |
|---|---|
| `paths` | The plan, the two logs, and a results folder with no notes of an earlier design in it: a note without the team's header fails the check |
| `writes` | Who writes where, from the project's own description of its folders |
| `sealed` | Held-out data and credentials. Held-out data that lies in the project's folder is a question for the author: name the folders and their sizes, and propose a folder outside the project. Notes that hold statistics of the held-out part belong here as well |
| `guarded` | What no session edits, the author's own sessions in this project included; also every script that `commands` names. It holds the edit tools and not a shell command |
| `reserved` | What only the author merges: the plan, the settings of the experiments, data, the locked environment, and what the author's own sessions edit, such as a proposal |
| `autopilot` | What holds in autopilot: under `wait`, reserved paths on which a pull request waits for the author then as well (R1 and R4 always wait), and under `off`, rules that are off. A field `away` of an older map is not read: propose to rename it `autopilot`, and to take out a field `merge` in it, which has no effect |
| `ci_tests` | A command that passes in a fresh clone without licences and data. Run it there before you propose it |
| `commands` | Read every script that reaches a compute host before you allow it: one that mirrors with deletion, started from a worktree, deletes what the worktree does not hold. Where in doubt, put it under `never`, with the plain commands that reach the host, such as `ssh`, `scp` and `rsync` |
| `setup` | What a fresh worktree needs; try it twice: it leaves no broken link, and a second run does no harm |
| `author_account`, `team_repository`, `project_label`, `code_skill` | As found; confirm them |

Then ask for the author's yes, in this order and each by itself:

1. Whatever in the map is the author's to choose and not found in the project's own rules, one question for each, with your proposal.
2. The whole map, as a short table with the reason for each choice. Say before it: the checks are done and the team's files lie in the separate folder; this is the map; on a yes the checks run and the pull request is opened, and nothing reaches the project before the author merges it.
3. Which of the project's auto-memory notes bind the work and so move into `CLAUDE.md`, since the team turns auto memory off.

Name with the map what it leaves open, such as data that still lies in the folder. Shell commands reach every web host: that is the author's decision for the team, and no question of the map. Propose no limit of hosts. Where a single host must not be reached, such as that of a paid machine, ask whether a rule `WebFetch(domain:<host>)` goes among the project's own `deny` rules. Go on only with the author's yes to each.

## 4. Prepare, and the map of an update

An update keeps the map. Where the new release brings a field that the map does not have, or the author named a change, copy the project's `team/project.json` to `.scratch/team-map.json` in this session's folder, change there what was named and nothing else, and show the author the changed lines. A change that the author already decided needs no second question.

Run `prepare`. Read every line of its answer: the script's output, `status`, the checks, and the lines of the map that change. A failed check is yours to explain, never to work around.

## 5. Open, merge, finish

1. Run `open` and give the author the link. Say what the author reads before merging: the map, the settings, `CLAUDE.md`; and, for an update, what the changelog in the pull request says the project must do.
2. The author merges with `/team-deploy merge`, or on GitHub. You merge nothing yourself.
3. After the merge run `finish`. Where its lines say that something was in the way of the main folder, show that and ask; never reset, stash or switch the author's folder.
4. Run `settings`, and show what differs. `/team-deploy settings`, typed by the author, sets it.
5. Where data is to move out of the project's folder, give the author the one command that does it, and run nothing yourself.
6. Say what comes next: restart the app or start fresh sessions; after a first installation, a new session in the project with a worktree of its own, where the author types `/team-coordinate`. Sessions that already run keep the old files until they are started again.

Nothing is done behind the author's back: what was skipped, refused or not tried is in the last message.
