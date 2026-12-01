# Decision rights

> **Version 1.6, 1 Dec 2026. Accepted by the author. AI-drafted by Claude.**
> Changes since 1.5: what is public may be looked up and downloaded without a word of the author, so the third limit is what leaves the machine; while the author is away the Coordinator takes every decision of class 3 (Sections 4, 5 and 10; D-64). Changes in 1.5: a delegation is given by a typed command and no longer by a merge, the delegations file is no hard limit by itself, and some decisions are held by two roles while the author is away (Sections 4, 6 and 10; D-59). Changes in 1.4: the limit of parallel writing workers is a delegation with a number (Section 6, D-43). Changes in 1.3: what a breach is, and what a slip (Section 4, D-34). Changes in 1.2: the author's word for a hard limit is given in the session that takes the step (Sections 4 and 5, D-33). Changes in 1.1: pushing to the project's own remote is not a crossing of the machine's boundary (point W5 of `docs/task-workflow.md`). Version 1.0 had settled every point of draft 0.2.
> This file is the full text. `docs/DESIGN.md` summarises it in its Section 3.3 and points here.
> Section 9 lists what was settled.
> The Chinese version is `docs/decision-rights_ZH.md`, section for section and table for table.

## 1. The problem

| Failure | What it looks like |
|---|---|
| Drift | The team changes a claim, an experiment or a method's definition on its own, and the author finds out later, or never |
| Stall | The author is asked about every small choice, and the work waits |

The answer has three parts. Three classes sort every choice by what it changes. Four hard limits stand apart from the classes. A delegations file holds whatever the author and the Coordinator agree beyond that, so that the agreement is written down and can change over time.

## 2. Three classes, by what a choice changes

| Class | The choice changes... | Who decides | Record | Does the work go on? |
|---|---|---|---|---|
| 1. How the work is done | the way something is built, and no result | The role | None | Yes |
| 2. What comes out | a number in a result, while the plan stays as it is | The role | A log entry, written before acting. The author reviews it at the close of the stage | Yes |
| 3. What the research is | the plan itself (Section 3) | The author, unless a delegation covers the choice | A decision request, then a log entry of the decision | That task stops. Other tasks go on |

A role sorts a choice by asking from the top:

1. Does it change the plan? Then it is class 3.
2. If not, can it change any number in a result? Then it is class 2.
3. If not, it is class 1.

When a role is unsure between two classes, it takes the higher one.

Examples:

| Choice | Class |
|---|---|
| A variable name; the layout of a module; a refactoring with unchanged outputs | 1 |
| The tolerance of a solver; the number of candidates per round; how a missing value is filled, where the plan leaves it open | 2 |
| Dropping a compared method; a second forecast rule; changing a frozen seed | 3 |

## 3. What class 3 covers

A choice is class 3 when it changes one of the parts of the plan.

| Part of the plan | A choice is class 3 when it changes... |
|---|---|
| Claims | what the research claims: contributions, hypotheses, the stated meaning of a result |
| Experiments | what is compared, on which data, with which metric |
| Compared methods | the definition of a method, or whether it stays in the comparison |
| Acceptance | a "done when", or any rule for accepting a stage |
| Frozen items | settings, seeds, or the code version of a run that counts |

## 4. Four hard limits

These are not a class of choice. They are actions that no role takes without the author's word each time, whatever the class of the work around them. No delegation can cover them.

The author gives this word in the session that takes the step: typed there, or chosen there from the options that session puts. What another session passes on, the Coordinator's included, is that session's report and not the author's word, and no role takes the step on it. A session cannot tell a word that was passed on from one that was made up.

| # | Limit | What it covers | Why it is fixed |
|---|---|---|---|
| 1 | Held-out data | The sealed items and what is taken from them: reading or using them before the stage the plan sets, and anything that touches them afterwards. Not covered: a published or general figure whose time or set includes a held-out item, unless the value is known to be of that item | It cannot be unread, and the results would no longer be clean |
| 2 | Money | Anything that is paid for, and compute beyond what the plan allots | It cannot be unspent |
| 3 | What leaves the machine | An upload, a publication, an entry on an outside service, a sign-in. Not covered: looking things up and downloading what is public, which every role does on its own; pushing to the project's own remote, named in the project map, and opening pull requests there, which are part of the task workflow | It cannot be recalled |
| 4 | The team's own rules | This document, the project map, and the guards and settings that enforce them; and the giving of a delegation | Otherwise a delegation could widen itself |

When a rule was not kept, the role sorts it itself. A breach is a step that one of these limits covers, taken without the author's word, or a refusal that was got around on purpose: the task stops, and the Coordinator brings it to the author at once. Anything else is a slip: the role names it in one line of its report or review and goes on, and no question goes to the author. When unsure, it is a breach; while the author is away the Coordinator sorts such a case. While it is open whether a step crossed a limit, nobody takes that step again.

## 5. Bringing a decision to the author

Only the Coordinator asks (decided 28 Nov 2026). Another role that meets a class 3 choice or a hard limit stops that task and reports it to the Coordinator. The author may still open any session and decide there; that role then reports the decision to the Coordinator for the log.

For a hard limit the Coordinator asks and prepares in the same way, and its request names the session that will take the step, for example the launch session. The author gives the word there. The Coordinator does not pass it on; that session's role reports the author's words to the Coordinator for the log.

The request, one per decision:

```
Question:   one sentence, ending in a question mark
Why now:    what is blocked, and what goes on meanwhile
Options:    two to four. For each: what it changes in the claims, the experiments, the numbers and the schedule
Recommend:  one option, and the reason
Evidence:   the files, runs or findings the options rest on
```

The request is put as a choice between the options, not as an open question. The answer is logged in the author's own words. If the plan must change, the change request of the design's Section 6.3 follows.

## 6. Delegations

A delegation hands one kind of class 3 choice to the Coordinator, or to a named role, inside stated bounds. It is how a working method that the author and the Coordinator agree on is written down. It lives in `team/delegations.md`, and it never covers a hard limit.

The fields of an entry:

| Field | Content |
|---|---|
| Number | `G-<number>`, never reused |
| Kind of decision | Which class 3 choices it covers, stated narrowly |
| Who decides | The Coordinator, or a named role |
| Bounds | What must hold for the delegation to apply |
| Told | When the author is told that it was used: at once, or at the close of the stage. At once, if the entry does not say |
| Given | The date, and the author's words |
| Status | In force, or withdrawn on a date |

The rules:

| Rule | Detail |
|---|---|
| Only the author gives a delegation | The Coordinator writes the entry in the words agreed and shows it. The author approves exactly that text with `/team-approve G-<number>`, typed in any session of the project, and the entry is then put in force |
| A delegated choice is logged like a class 2 choice | The log entry cites the delegation's number, and the work goes on |
| Outside the bounds, the choice is the author's again | A delegation is never stretched to a neighbouring case |
| It can be withdrawn at any time | The entry stays, with its status changed. Nothing is deleted |

Examples of entries:

| Number | Kind of decision | Who decides | Bounds | Told |
|---|---|---|---|---|
| G-1 | Repeating a failed run | Coordinator | Same code, same configuration, same seed; at most twice per run | At the close of the stage |
| G-2 | Reordering tasks inside a stage | Coordinator | No task of another stage is started | At the close of the stage |
| G-3 | Recording a compared method as failing, and stopping work on it | Coordinator | It failed its check on the small instance after three review rounds, and the cause is recorded | At once |

One delegation carries a number that a guard reads: the limit of parallel writing workers (design, Section 5.7). Its entry has the fixed title "Parallel writing workers" and one more field, `Limit`. Within the limit the Coordinator gives a task its writing workers in the brief; above it, the choice is the author's, with the stage's task list. Where no such entry is in force, the limit is the team's own, 2. The author sets it by typing `/team-worker-parallel <number>` in any session of the project: the Coordinator writes a new entry with the author's words under `Given` and withdraws the old one, and that pull request merges by itself, because the guard knows the number that was typed. The guard reads the entry as the default branch has it, so no branch widens its own limit.

```
## G-4 · Parallel writing workers
Kind of decision: how many writing workers one task may use at once
Who decides:      Coordinator
Bounds:           the pieces are independent, each is large beside the cost of a worker, and the gain is significant; the brief names the pieces
Limit:            2
Told:             at the close of the stage
Given:            2026-12-01, "/team-worker-parallel 2"
Status:           in force
```

"Told" is not "asked". When a delegation is used, the work goes on. Being told means that the Coordinator sends the author a short notice, and no answer is needed.

One delegation over time:

| When | What happens |
|---|---|
| Day 1 | The author says: "If a run fails because of the machine, run it again; no need to ask me." The Coordinator writes this as G-1, with its bounds and with "told at the close of the stage". The author approves it |
| Day 5 | A run stops when the host restarts. The Coordinator checks G-1, and the bounds hold. It has the run repeated and logs the choice, citing G-1. The author is not interrupted |
| Day 6 | The same run fails a third time. That is outside the bounds, so the choice is the author's again: the Coordinator stops that task and asks |
| Close of the stage | The author sees the list of the stage's delegated choices, the repeat of day 5 among them, and marks each one confirmed or overridden |

## 7. Review at the close of a stage

| Step | Who | What |
|---|---|---|
| 1 | Coordinator | Lists every class 2 entry and every delegated choice of the stage |
| 2 | Author | Marks each one confirmed or overridden |
| 3 | Coordinator | For each override, opens a task to redo the work, and logs it |

A stage is not closed while an entry is unmarked.

## 8. Records and upkeep

The default form of a log entry follows. A project that already has a decision log keeps its own form; the first project's log uses the tags `claude`, `claude, review` and `author`, which are these three classes.

```
D-<number> · date · what it concerns · class 1, 2 or 3 · status
Trigger:    what raised the choice
Decision:   what was chosen, and by whom
Not taken:  each other option, with one line on why
Evidence:   a file, a test or a run that a reader can open
Delegation: G-<number>, when the choice was delegated
```

What `team check` verifies:

| # | Check |
|---|---|
| 1 | Every log entry names its class |
| 2 | Every class 3 entry cites the author's decision or a delegation in force |
| 3 | In the delegations file, only the status of an entry has changed since it was approved |
| 4 | At the close of a stage, no class 2 entry and no delegated choice is unmarked |

## 9. What is settled

Settled by the author on 28 Nov 2026:

| # | Decision |
|---|---|
| 1 | Only the Coordinator brings a decision to the author |
| 2 | Three classes, sorted by what a choice changes: how the work is done, what comes out, what the research is |
| 3 | Class 3 covers the five parts of the plan of Section 3 |
| 4 | The four hard limits of Section 4 stand apart from the classes and cannot be delegated |
| 5 | The author is told of a delegated choice as its entry says, and at once if the entry does not say |
| 6 | Pushing to the project's own remote, and opening pull requests there, is part of the task workflow and not a crossing of the machine's boundary; looking up and downloading what is public is none either |

No decision is open.

## 10. While the author is away

The project is in one of two modes, which only the author switches: `/team-mode here` and `/team-mode away`. The full design is `docs/commands-and-modes.md` (D-59). While the author is away, nobody is asked.

| Matter | Who decides |
|---|---|
| Every decision of class 3: the plan, a change of it included, its frozen items and its order; the task list and the close of a stage; a pull request on a reserved path; a step for which the plan names the author. Held-out data that may have reached the work through a text that was not sealed: thrown away and done again | The Coordinator. It takes the best solution, logs it with every option that was not taken, and goes on. Before a change of the plan it asks the Reviewer for its view, which is logged and does not hold the decision |
| The four hard limits of Section 4 | Wait for the author. Each stops its own step and nothing else, and everything up to that step is prepared |

When the author is back, they confirm or override each decision that was taken in their place. An override opens a task that does again the work that was built on it.
