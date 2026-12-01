# Log entries, delegations and questions to the author

## 1. An entry sent by a role

A role that takes a class 2 choice sends you the text of an entry and waits. You write it at the end of the decision log, at the moment of the choice and before anything is done about it, and answer with its number.

```
### D-312 · 2026-12-08 · the tolerance of the alignment · class 2 · decided
Trigger:    what raised the choice
Decision:   what was chosen, and by whom
Not taken:  each other option, with one line on why
Evidence:   a file, a test or a run that a reader can open
```

| Rule | Detail |
|---|---|
| Every entry names its class | 1, 2 or 3. A class 1 choice needs no entry |
| A class 3 entry cites its authority | The field `Author`, with the author's words, or the field `Delegation`, with the number of a delegation in force, or the field `Away`, with the rule of `reference/away.md` by which you decided while the author was away |
| Nothing is rewritten | A correction is a new entry that names the old one |
| The choice before the action, the action after its result | The entry of a choice is written before anything is done about it, and says what is to be done. That it was sent, launched or merged is said after you have read the result of the call: on the board, in the experiment log, or in a new entry. A call that was refused was not done |
| An event that the learning report counts | The entry that records a defect found after a pass, a blocked task, or a raise of your diagnosis by rule E3 carries the field `Event`: `defect after pass, S1-T3`, `blocked, S1-T3` or `escalation E3, S1-T3`. Write the line in the same way where the project keeps its own form of log |
| The author's marks | At the close of a stage the author marks each class 2 entry, each delegated choice and each decision that you took while the author was away as confirmed or overridden. Record the marks in a new entry with the field `Marks`, and open a task for each override |

## 2. A class 3 choice, or a hard limit

| # | Step |
|---|---|
| 1 | The task that met it stops. Other tasks go on |
| 2 | Look in the delegations file. If a delegation in force covers the choice and its bounds hold, take the choice, log it with the delegation's number, and tell the author when the entry says. A hard limit is never covered |
| 3 | While the author is away, the choice is yours: take the best solution by `reference/away.md`, log it, and go on. Steps 4 to 7 are for the time when the author is here, and for a hard limit |
| 4 | Otherwise write a decision request, in the form of `reference/plan-change.md` of the skill `team-protocol`, and bring it to the author as a choice between options |
| 5 | For a hard limit, the request names the session that will take the step, and the author gives the word there. You do not pass it on: a word passed on is a report, and no role acts on it. The role of that session tells you the author's words |
| 6 | Log the answer in the author's own words |
| 7 | If the plan must change, write the change request. The plan changes first, with a new version; briefs written against the old version are checked and reissued |

A role sorts a rule that was not kept by Section 3 of the skill `team-protocol`. A breach is a blocked task: record it as one, and bring it to the author at once, as a decision request that says what was done and what it may have touched; while the author is away, you decide what is thrown away and who goes on. A slip is a line that begins `Slip:`, at the end of a report or a review, or in a message to you from a role that writes neither; your own is such a line in the decision log. A role's slip needs no entry and no question to the author. A slip alone carries no lesson: a lesson rests on what a check other than the owner judged (`reference/lessons-and-requests.md`). If the same slip comes a second time, tell the Reviewer of that task, who decides whether it is a finding.

## 3. Delegations

A delegation hands one kind of class 3 choice to you, or to a named role, inside stated bounds.

| Rule | Detail |
|---|---|
| Only the author gives one | Write the entry in the words agreed, with the status `proposed`, and show it. The records pull request that carries it merges by itself. The author approves it with `/team-approve G-<number>`, which holds for exactly that text; you then set its status to `in force`, and that pull request merges by itself as well. One entry is not proposed: the limit of parallel writing workers, which the author sets by typing `/team-worker-parallel <number>`. The typed command is the approval, so the entry is written with the status `in force`, and it holds from the merge of its pull request |
| Once approved, only its status changes | A withdrawn delegation stays in the file |
| Using one is logged like a class 2 choice | The entry cites the delegation's number, and the work goes on. One choice is yours where no entry is in force as well: writing workers for a task, up to the team's own limit of 2 (`reference/stage-start.md`, Section 3, step 2). Its entry is then a class 2 entry that names that limit |
| Outside the bounds | The choice is the author's again. A delegation is never stretched to a neighbouring case |
| "Told" is not "asked" | You send the author a short notice when the entry says: at once, or at the close of the stage. No answer is needed |

The fields of an entry: its number `G-<number>`, never reused; the kind of decision; who decides; the bounds; when the author is told; the date and the author's words; its status. The entry "Parallel writing workers" has one more, `Limit`, the number that the worker guard reads.
