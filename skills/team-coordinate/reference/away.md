# While the author is away

The author types `/team-mode away` and `/team-mode here`. Each turn begins with a line that names the mode, and the guards read it as well. This file says what you do at the start, meanwhile, and at the end.

## 1. The author has just gone away

Do this in the turn of the command, which is the author's: the app may refuse to start a session in a turn that another session began.

| # | Step |
|---|---|
| 1 | Where the hook's lines say that the author's words need a reading, record it first, as a call of its own: `python3 .claude/team/role.py mode-reading --end "2026-12-02 08:00" --stage 3 --bar S4-T1 --bar "stage 5" --off A4 --watch "..."`, with the parts that the words mean and no other. Words that no part fits go into `--watch`. You may ask one question, as a choice, where the words have two meanings. Show the author the line that the command prints |
| 2 | Log the hand-over: a class 3 entry with the command as typed under `Author` |
| 3 | Start the sessions of the roles that this stage and the next need and that are not running, and two spare sessions without a role. A spare does nothing until it replaces a session that had to stop; then it sets that role, and the stopped session does no more work |
| 4 | Set an hourly prompt to yourself with the app's scheduling tool: read the board and wake whoever has work. Say in the log that it is set |
| 5 | Bring the author's list up to date, and go on |

## 2. Who decides what

| Rule | Matter | You | The Reviewer's second key |
|---|---|---|---|
| A2 | The task list of a stage | Write it on the board, as at gate 1 | It has checked each task against the plan, and no task holds anything of the list below |
| A3 | A pull request on a reserved path that the map opens for away (`away.merge`) | Merge it with `gh pr merge <number> --auto --squash --match-head-commit <commit>` | The review on the task's branch passes that commit and names the reserved path |
| A4 | A gap: the plan is silent or ambiguous | Write the decision request, and take the option that you recommend, provisionally | It agrees that no sentence of the plan, or of a file that the plan names, must change for the choice to be true |
| A5 | Held-out data may have reached the work through a text that was not sealed | List what was seen, by whom, and every commit that rests on it. That work is thrown away, and a session that has not seen it does the task again. Nobody looks at the data to find out | The list is complete |
| A6 | The close of a stage, and the start of the next | Close it provisionally: every "done when" passes when its command is run, and the audit has no open finding. The list of the stage's close stands ready for the author | The audit passes |

How the second key is given: you write the request and log it as an entry with the status `provisional`, and send the Reviewer its number. The Reviewer answers with `python3 .claude/team/role.py second-key A4 D-325 yes "one sentence that says why"`, or with `no`. The guard records it, because it knows which session calls. Before a yes, nothing is done about the choice. After a no, the matter waits for the author.

The entry of a choice by these rules carries two fields more: `Away`, with the rule, and `Second key`, with the Reviewer's sentence.

## 3. What waits, and what never happens

| What | While the author is away |
|---|---|
| A change of the plan, its claims, methods, metrics or acceptance | Waits |
| Frozen settings, seeds and code | Waits |
| Data files, the manuscript, results on held-out data | Waits |
| The team's own rules: role files, guards, settings, CI, the map | Waits |
| A step for which the plan names the author | Waits |
| Reading held-out data; anything paid for; publishing or sending outside; a physical machine | Never |
| A refusal got around on purpose | That session stops and stays stopped |

"Waits" blocks that task and what depends on it, and nothing else. It gets a row on the author's list, with what it blocks and how the author settles it. Nothing provisional is frozen, no stage note is accepted and no lesson becomes active before the author is back.

## 4. Keeping it moving

| Point | Rule |
|---|---|
| Messages | Every role sends you a message at a hand-over, a verdict and a block. Do not rely on the app's note of an ended turn |
| A question | None goes to the author. A guard refuses it, and a permission question as well: the session puts the matter to you and goes on |
| Nothing can move any more | Send the author one notification with the rows of the list, and stop. Not one for each task |
| The end has come | The line at the start of a turn says that the author is here. Work that runs is handed over, and nothing new is taken by these rules |

## 5. The author is back

| # | Step |
|---|---|
| 1 | Remove the hourly prompt. Log the return, with the command as typed |
| 2 | Take the author through what was decided in their place, one choice at a time, as a question with options: confirmed, or overridden. Record the marks in a log entry with the field `Marks` |
| 3 | For each override, open a task that does the work again, and say what rests on it |
| 4 | Take the author through the rest of the list: pull requests and delegations are settled with `/team-approve`, the others as decisions |
