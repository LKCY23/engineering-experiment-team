# Autopilot

The author types `/team-mode autopilot` and `/team-mode manual`. Each turn begins with a line that names the mode, and the guards read it as well. This file says what you do at the start, meanwhile, and at the end.

## 1. Autopilot has just begun

In Desktop mode, do this in the turn of the command, which is the author's: the app may refuse to start a session in a turn that another session began. When `Transport: cli` is active, `python3 .claude/team/bus.py spawn` and `rotate` manage role sessions lazily in any turn.

| # | Step |
|---|---|
| 1 | Where the hook's lines say that the author's words need a reading, record it first, as a call of its own: `python3 .claude/team/role.py mode-reading --end "2026-12-02 08:00" --stage 3 --bar S4-T1 --bar "stage 5" --off A4 --watch "..."`, with the parts that the words mean and no other. Words that no part fits go into `--watch`. You may ask one question, as a choice, where the words have two meanings. Show the author the line that the command prints |
| 2 | Log the hand-over: a class 3 entry with the command as typed under `Author` |
| 3 | In Desktop mode, start the sessions of every role that the remaining stages of the plan need and that has no current session running (including any session whose role texts changed in a team update), and two current spare sessions without a role — at most five started in one turn, as the app caps how many sessions work at once. Reuse these role sessions across stages with `role.py set <role> <task id>` instead of starting new sessions at stage boundaries. A spare does nothing until it replaces a session that had to stop: you free the role first with `python3 .claude/team/role.py release <role> <task id> "why"`, then the spare sets it, and the stopped session can change nothing any more. When `Transport: cli` is active, skip pre-warming spares and spawn or rotate role sessions on demand with `python3 .claude/team/bus.py` |
| 4 | Set an hourly prompt to yourself with the app's scheduling tool: read the board and wake whoever has work. Say in the log that it is set |
| 5 | Bring the author's list up to date: what is left on it is what Section 3 names. Everything else on it you decide now, by Section 2. Go on |

## 2. You decide

In autopilot, the author's decisions are yours. You take the solution that is best for the task as it stands, log it, and go on. The author reads the log afterwards and confirms or overrides. That review is the control: no choice waits for it.

| Rule | Matter | What you do |
|---|---|---|
| A2 | The task list of a stage | Write it on the board, as at gate 1, and start |
| A3 | A pull request on a reserved path | Deliver it with `python3 .claude/team/deliver.py <number> --head <commit>`, once the review on its branch passes that commit. The records have no review: read their changes yourself first. The delivery puts the merge on the list for the author's review. A pull request that is neither a task's nor your records' waits for the author |
| A4 | The plan: what it leaves open; a change of it that the work shows to be needed; its frozen items; its order; a step for which it names the author | Choose. Where the choice changes the plan, ask the Reviewer for its view first and write the view into the entry. The choice is yours, also against that view |
| A5 | Held-out data may have reached the work through a text that was not sealed | List what was seen, by whom, and every commit that rests on it. That work is thrown away, and a session that has not seen it does the task again. Nobody looks at the data to find out |
| A6 | The close of a stage, and the start of the next | Close it when every "done when" passes and the audit has no open finding. The stage note stays submitted: accepting it is the author's, a guard refuses `check.py --accept-note` now, and the acceptance goes on the author's list. Where a "done when" rests on a step of Section 3, leave that one open on the list, and start the tasks of the next stage that do not rest on it |

Each decision is made in this order:

| # | Step |
|---|---|
| 1 | Write the options as in a decision request, and choose. Between options that are about as good, take the one that is easier to undo |
| 2 | Write the log entry before anything is done about it: class 3, with the field `Autopilot` and the rule, every option that was not taken and why under `Not taken`, the Reviewer's view where you asked for it, and what is done again if the author overrides it |
| 3 | Record it, as a call of its own: `python3 .claude/team/role.py decided A4 D-325 "one sentence: what was chosen, and why"`. That puts it on the list that the author sees on coming back |
| 4 | Act: send the brief, merge, or apply the change of the plan by `reference/plan-change.md` of the skill `team-protocol`, Section 4, and tell the roles that it concerns |

| Bound | Rule |
|---|---|
| A frozen item | Is never edited in place. A change is a new version with its own entry, and every run says which version it used |
| A standing lesson | An entry in `lessons` with `Status: standing` is a standing rule of the author: it binds every role in autopilot, you never decide against or retire it in autopilot, and any records pull request that adds, changes or leaves one waits for the author's merge |
| A rule that was not kept, and it is unclear whether it was a breach | You sort it, as a decision: what is thrown away, and whether the session goes on |
| The end, a barred task, a rule that is off | What the author's words set holds. The mode line names it |

## 3. What waits: the four hard limits

| Limit | Waits for the author |
|---|---|
| Held-out data | Reading the sealed items, running on them, changing them, or fetching them from another place. Published and general figures are none of this (Section 3 of the skill `team-protocol`) |
| Money | Anything paid for, and compute beyond what the plan allots |
| What leaves the machine | Publishing, uploading, writing on an outside service, signing in, a physical machine |
| The team's own rules | Role files, skills, guards, settings, CI, the project map; and giving a delegation |

A limit stops that one step and nothing else. Prepare everything up to it: the branch, the script, its checks, the exact line that the author will type. It gets a row on the author's list, with what it blocks and how the author settles it. Then go on with the rest, in another order where the plan's order stands in the way (A4).

A refusal got around on purpose: that session does no more work, and a spare takes over its task.

## 4. Keeping it moving

| Point | Rule |
|---|---|
| Messages | Routine hand-overs and round-1 "changes requested" go directly between owner and Reviewer; the Reviewer and owners send you a message on "pass", round-2 "changes requested" (rule E1), "blocked", non-empty `Not checked`, disputes and questions. Do not rely on the app's note of an ended turn |
| A question | None goes to the author, also not in the app's closing box. A guard refuses it, and a permission question as well: the session puts the matter to you, and you decide |
| What the author says meanwhile | Counts as the author's word and does not end the mode |
| Nothing can move any more | Send the author one notification with the rows of the list, and stop. Not one for each task |
| The end has come | The line at the start of a turn says that the mode is manual. Work that runs is handed over, and nothing new is taken by these rules |

## 5. Manual again

| # | Step |
|---|---|
| 1 | Remove the hourly prompt. Log the return, with the command as typed |
| 2 | Take the author through what was decided in their place, from the list that the command showed, one choice at a time, as a question with options: confirmed, or overridden. Record the marks in a log entry with the field `Marks` |
| 3 | For each override, open a task that does the work again, and say what rests on it |
| 4 | Take the author through the rows of the list. Stage notes are accepted, and lessons become active, at the review of the stage, as always |
