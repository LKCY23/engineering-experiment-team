# Checking protocol

> **Version 1.3, 30 Nov 2026. Accepted by the author. AI-drafted by Claude.**
> Changes since 1.2: the command line of `math-proof` names a run folder that git ignores (Section 7, D-41). Changes in 1.2: the inner check lists the commands its worker ran (Section 3, D-35). Changes in 1.1: after the outer check, a pull request that is not reserved is merged by GitHub once its checks pass (task workflow, Section 13). Version 1.0 had settled every decision.
> This file is the full text of the protocol. `docs/DESIGN.md` summarises it in its Section 5.8 and points here. It replaces decision 14 of the design.
> Section 9 lists what was settled. Section 10 gives the sources it rests on.
> The Chinese version is `docs/checking-protocol_ZH.md`, section for section and table for table.

## 1. The problem

Two failures pull in opposite directions.

| Failure | Cause | Reported by |
|---|---|---|
| A role that checks its own work passes too much | It reads past its own errors and rates its own output highly | Anthropic's long-running harness; Huang et al.; Chain-of-Verification |
| An independent checker judges badly | It lacks what the role knew, so it misses real problems or raises false alarms | Luo et al.; MAST; Cognition |

The protocol answers both with two levels of checking. Inside the role, a fresh worker checks the work before it is handed over. Across roles, the Reviewer checks it at the hand-over. Neither checker receives the owner's reasoning. Each receives the contract, the work, the evidence and tools to run things, and each may ask for what it lacks.

## 2. The three checks

Every piece of work passes the same three checks, at fixed times.

| Check | When | Who | What it checks | What comes out |
|---|---|---|---|---|
| Contract check | Before the work starts | The Reviewer's session | The brief's "done when". It adds the checks it will run later, and flags any condition that no command can test | The brief, issued with these additions |
| Inner check | Before every hand-over | A fresh worker of the owner's own role | The work against the contract | Findings in the task folder. The owner fixes each one or lists it as open |
| Outer check | At the hand-over | The Reviewer's session | Runs everything itself, works through the standing list, looks for anything else that makes the result wrong | A review with a verdict |

After the outer check the pull request is merged: by GitHub once the checks pass, or by the author when it is reserved (task workflow, Section 13).

The inner check is the first level and the outer check is the second. There are no other levels.

When work is handed over:

| Work | Owner | Hand-over points |
|---|---|---|
| A code task | Developer | Its end. Earlier points, if the brief names them |
| Runs | Experimenter | Before launch: the frozen configuration and a small pilot run. After the runs: the run records, complete |
| Results | Analyst | The stage note with its tables |
| A mathematics item | Mathematician | The written item |
| A method card | Librarian | The card, before the method is built |

For long or costly work the brief names earlier hand-over points. The same inner and outer checks run there, on the part that is done.

## 3. The fresh worker

It has one use in this protocol: the inner check.

| Question | Answer |
|---|---|
| What is it? | A subagent started from the role's own role file. It has a new context and knows nothing of the session's conversation |
| Who starts it? | The session of the role that did the work |
| When? | Once before every hand-over, when the session considers the work done |
| What is it given? | The brief, the work, and the evidence: each command as run, with its output |
| What may it do? | Read the whole repository and run things. It does not edit the work |
| How does it get what it lacks? | It asks. Its questions come back with its findings; the session answers once, in writing |
| What does it hand back? | The commands it ran and the calls that were refused to it; findings, each with evidence; and its questions. They are filed as `inner-<n>.md` |
| What happens to its findings? | The session fixes each one, or lists it as open in its report. None is dropped: the Reviewer reads the file |

A role's session may still start workers for parallel pieces of its work, as the design allows. That is outside this protocol.

## 4. The report: facts only

The owner's report carries no explanation and no argument for the work.

```
First line:  task · state · link of the pull request
Done when:   each command as run, with its output
Changed:     the folders touched
Decisions:   the log-entry numbers received
Not done:    what is missing
Inner check: the findings fixed, with the commit; the findings left open
```

When a checker needs something the report does not say, it asks. The Reviewer writes its question as a finding of the kind "question", and the owner answers it in its next report, as a fact with evidence.

## 5. The outer check

What the Reviewer's session is given:

| Given | Yes or no |
|---|---|
| The contract: the brief with its "done when" and the Reviewer's added checks, the specification with its reference values, the method card, the section of the plan | Yes |
| The work: the branch or the files | Yes |
| The report and the inner-check file | Yes |
| Tools to run and to inspect; no tool to edit the work | Yes |
| The owner's conversation | Never |

The Reviewer works in one configuration per kind of work. The hand-over names the kind, and the Reviewer's session loads that configuration. Each one is a skill of its own, which carries the tools it uses and its working method. A new kind of work needs a new configuration; the role file stays as it is.

| Configuration | Skill | Tools | Working method |
|---|---|---|---|
| Code | `team-review-code` | The project's test runner; git; Python | Runs the whole test suite and every command of the contract. Confirms the change stays inside the brief's folders. Confirms no setting sits in the code and no test's expected value changed without a log entry. Reproduces the specification's reference values. Confirms the same seed gives the same output twice |
| Runs, before launch | `team-review-runs` | git; the configuration files; the record of the pilot run | Confirms the code is the merged version, the configuration is frozen and matches the plan, every method has the same search budget, and the pilot run ends normally |
| Results | `team-review-results` | The table scripts, in a clean checkout; the run records | Traces each number to its run, its code commit, its frozen configuration and its data. Confirms the count of runs is complete, failed runs included. Makes the tables again. Recomputes one cell by hand from raw output. Confirms each metric equals its definition |
| Mathematics | `team-review-math` | Python for numeric and symbolic work; the `math-proof` command, run as a separate process | Section 7 |
| Method card | `team-review-card` | The source itself | Confirms every statement of the card at the place in the source that the card cites |

## 6. Findings, the verdict and rounds

A finding, in an inner check or in a review:

```
F3
Statement: what is wrong, in one or two sentences
Evidence:  the command and its output, or the file and line
Affects:   what depends on it
Weight:    blocks | to fix | note | question     (given by the Reviewer; an inner check gives none)
```

How a finding ends:

| Outcome | Who | Condition |
|---|---|---|
| Fixed | The owner, in its next report | The commit is named, and the Reviewer's next round confirms it by running the check again |
| Disputed | The owner, in its next report | Evidence is given: a command's output, or a line of the contract |
| Withdrawn | The Reviewer | Only on such evidence. The owner's word alone is not enough |

The verdict is "pass" only when all three hold:

1. every command of the contract passed when the Reviewer ran it;
2. no finding with the weight "blocks" is open;
3. the list of what could not be checked is empty, or the Coordinator has accepted it in writing.

There are at most three rounds. After the third round without a pass the task is blocked and goes to the Coordinator (Section 5.5 of the design).

When the owner disputes a finding and the Reviewer keeps it, the dispute goes to the Coordinator with both positions on file. A dispute about what the contract means goes to whoever wrote that part of it.

## 7. Mathematics

| Check | Who | What it does |
|---|---|---|
| Inner | A fresh worker of the Mathematician's role | Reads only the written item, line by line. Reports every step that does not follow from the ones before |
| Outer | The Reviewer's session, in its mathematics configuration | Recomputes the reference values and runs the numerical checks on small cases again, with Python. Checks the steps. Runs `math-proof` on the statement. Lists every result taken from the literature, for the Librarian to verify |
| Author | The author | Reads whatever enters the paper |

The `math-proof` plugin is part of the mathematics configuration. It is used as an independent derivation: it is given the statement only, not the Mathematician's proof. Agreement supports the item; a counterexample or a gap is a finding.

Its two commands start only when the command is the first thing in a prompt that a person or a command line supplies; a model cannot start them. The routes were tried on 28 Nov 2026, with the real command in the first row and a stand-in command with the same restriction in the others:

| Route | Result |
|---|---|
| The Reviewer starts a separate process with the command as its whole prompt: `claude -p "/math-proof:solo <statement file>" --plugin-dir <plugin folder>` | Works. The run wrote its `proof.md`, with the plugin not installed and no permission option. Proposed as the rule |
| The author types the command in the Reviewer's session | Works by the plugin's own instructions; not tried here |
| The command is the first prompt of a newly started session | Does not start. The app wraps the prompt in a background section, so the command is no longer first |
| A message from another session carries the command | Does not start. It arrives as text |
| The command is a subagent's whole prompt | Does not start. The subagent's attempt is refused |
| The command stands inside a sentence, or after a label line | Does not start |

So the hand-over of a mathematics item carries the command line, and the Reviewer runs it as a separate process. Only the short form, `solo`, was tried, on a trivial problem. The long form, `siege`, was not: it runs for hours, needs settings that turn off background workers, and its shell steps need the author's approval of a permission mode, so it is run from a folder of its own. The command names a run folder that git ignores, `DIR=.scratch/math-proof-<task id>`, in front of the statement file. The plugin's own text gives that form; without it the run leaves a folder `math-proof-solo` at the top of the Reviewer's worktree, which the leave check then finds.

## 8. Records, enforcement and one example

The files of one task:

```
team/tasks/S1-T3/
  brief.md      Coordinator, with the Reviewer's added checks
  inner-1.md    Fresh worker of the owner's role: findings, questions, the session's answers
  report-1.md   Owner: facts only
  review-1.md   Reviewer: commands run, findings with weights, verdict
  inner-2.md  report-2.md  review-2.md
```

What `team check` verifies:

| # | Check |
|---|---|
| 1 | Every report has an inner-check file of the same round, committed before it |
| 2 | Every finding of an inner check appears in the report as fixed or as open |
| 3 | Every finding of a review is answered in the next report |
| 4 | A task is "passed" only with a review whose verdict is "pass" |
| 5 | Every withdrawn finding names its evidence |
| 6 | No task has more than three rounds |

One example, a code task:

| Step | What happens |
|---|---|
| Contract check | The draft brief says: the loaders build every training day; a test proves that a test day is refused. The Reviewer adds: "I will also build one day by hand and compare" |
| Inner check | The Developer's session considers the task done and starts a fresh worker with the brief, the change and the command outputs. The worker finds that a setting is written in the code, and asks why one helper function is public. The session moves the setting to the configuration and answers the question |
| Hand-over | The Developer opens the pull request. Its report lists the commands with their output, and the inner finding as fixed, with the commit |
| Outer check | The Reviewer's session runs the commands, and all pass. Its hand-built day agrees. It finds F1: a test day can be opened through the public helper. Weight: blocks. Verdict: changes requested |
| Round 2 | The Developer closes the helper. A new fresh worker checks again and finds nothing. The Reviewer runs everything again, and no path opens a test day. Verdict: pass |

## 9. Limits, and what is settled

What the protocol does not solve:

| Limit | What stands behind it |
|---|---|
| Owner, fresh worker and Reviewer are the same underlying model, and share its blind spots | Checks that run; reference values worked out apart from the code; the author's merge |
| Finding an error is harder for a model than fixing one | The contract and the standing lists point the checkers at things they can run |
| A fresh worker may edit the work in spite of its instruction, since it has its role's tools | The Reviewer sees every change in the pull request; a hook can be added if it happens |

Settled by the author on 28 Nov 2026:

| # | Decision |
|---|---|
| 1 | Three checks at fixed times: contract check, inner check, outer check |
| 2 | A fresh worker is used for the inner check, by the owner's own role, before every hand-over |
| 3 | The report holds facts only; a checker that needs more asks |
| 4 | Two levels by structure: inner and outer. No further levels |
| 5 | At most three rounds |
| 6 | No planted-defect drill. A defect found after a pass is logged |
| 7 | No checker of another model family |
| 8 | The Reviewer does the outer check of mathematics |
| 9 | The Reviewer works in one configuration per kind of work, each with its own tools and working method |
| 10 | For a mathematics item the hand-over carries the `math-proof` command line, and the Reviewer runs it as a separate process |
| 11 | The Reviewer checks that the Analyst's numbers are correct, in its results configuration. The Coordinator then decides what they mean for the plan |

No decision is open.

## 10. What it rests on

| Element of the protocol | Taken from | Source |
|---|---|---|
| A checker apart from the owner, with a fresh context | The generator and the evaluator are separate agents; a reviewer that has not seen the writer's reasoning | [Anthropic, harness design](https://www.anthropic.com/engineering/harness-design-long-running-apps); [Claude Code best practices](https://code.claude.com/docs/en/best-practices) |
| The contract check before the work | Generator and evaluator agree on "done" before any code; tests are written from the requirements without sight of the code | [Anthropic, harness design](https://www.anthropic.com/engineering/harness-design-long-running-apps); [AgentCoder](https://arxiv.org/abs/2312.13010) |
| Checks at more than one point | Reliance on a single check at the end fails; checks at several levels are needed | [MAST](https://arxiv.org/abs/2503.13657) |
| No explanation passed to the checker | Checks answered without the draft in view did better than with it | [Chain-of-Verification](https://arxiv.org/abs/2309.11495) |
| Evidence and tools for the checker | An auditor with logs and code was right far more often than with the paper alone; the evaluator operates the running application | [Luo et al.](https://arxiv.org/abs/2509.08713); [Anthropic, harness design](https://www.anthropic.com/engineering/harness-design-long-running-apps) |
| Checks that run, in place of opinion | Self-correction helps only with a valid outside signal | [Huang et al.](https://arxiv.org/abs/2310.01798); [Reflexion](https://arxiv.org/abs/2303.11366) |
| The checker may ask | An agent asks the other for detail before it answers | [ChatDev](https://arxiv.org/abs/2307.07924) |
| A proof checked from its written text alone | Workers see only the question and the problem | The `math-proof` plugin |
| The limits of Section 9 | Models locate reasoning errors poorly; an evaluator favours text it recognises as its own | [Tyen et al.](https://arxiv.org/abs/2311.08516); [Panickssery et al.](https://arxiv.org/abs/2404.13076) |
