# Checking protocol

> **Version 1.6, 26 Dec 2026. Ordered by the author (D-81). AI-drafted by Claude.**
> Changes since 1.5: the outer check of code asks five questions, cost at real size among them; a routine command of a code task may rest on CI or on the report; and a code task passes with no open "to fix" (Sections 2, 5, 6, 9 and 10, D-81). Changes in 1.5: the check tool is called `eet check`, as in a session with the plugin (Section 3, D-80). Changes in 1.4: `v0.19.0` workflow slimming (`docs/workflow-slimming.md`, D-73) replaces the routine fresh-worker inner check with owner in-session self-check (keeping `inner-<n>.md` optional for historical tasks), runs the upfront contract check on tasks that can change numbers or claims, sets outer-check depth from `git diff`, enforces one hand-over per task, and clarifies unit-test mutation assertions under item 6 of Section 9. Changes in 1.3: the command line of `math-proof` names a run folder that git ignores (Section 7, D-41). Changes in 1.2: the inner check lists the commands its worker ran (Section 3, D-35). Changes in 1.1: after the outer check, a pull request that is not reserved is merged by GitHub once its checks pass (task workflow, Section 13). Version 1.0 had settled every decision.
> This file is the full text of the protocol. `docs/DESIGN.md` summarises it in its Section 5.8 and points here. It replaces decision 14 of the design.
> Section 9 lists what was settled. Section 10 gives the sources it rests on.
> The Chinese version is `docs/checking-protocol_ZH.md`, section for section and table for table.

## 1. The problem

Two failures pull in opposite directions.

| Failure | Cause | Reported by |
|---|---|---|
| A role that checks its own work passes too much | It reads past its own errors and rates its own output highly | Anthropic's long-running harness; Huang et al.; Chain-of-Verification |
| An independent checker judges badly | It lacks what the role knew, so it misses real problems or raises false alarms | Luo et al.; MAST; Cognition |

The protocol answers both by combining executable self-checking in the owner's session with one independent cross-role outer check by the Reviewer (preceded by an upfront contract check on tasks that can change numbers or claims). The Reviewer never receives the owner's reasoning: it receives the contract, the work, the evidence and tools to run things, inspects `git diff` first, and asks for what it lacks.

## 2. The three checks

Work passes up to three checks, at fixed times.

| Check | When | Who | What it checks | What comes out |
|---|---|---|---|---|
| Contract check | Before the work starts, on tasks that can change numbers or claims | The Reviewer's session | The brief's "done when" (and `Runs on` when `compute.host` is set). It adds the checks it will run later, and flags any condition that no command can test | The brief, issued with these additions (skipped when `Numbers` is `no`) |
| Self-check | Before every hand-over | The owner, in its own session | Verifies tests (the project's tests check, the first name under `delivery.checks`, green on the pull request, plus any touched `compute.host_tests` on `compute.host` when `ci_tests` is set; single-file tests locally), runs every `Done when` command where `Runs on` places it and `eet check --task`, and reads its own `git diff` against the default branch | A concise `report-<n>.md` in the task folder |
| Outer check | At the hand-over | The Reviewer's session | Inspects `git diff` first: checks at diff-driven depth (full reference-value and re-derivation check whenever the diff can alter numbers or claims, or for code the cost of a hot path; light pass otherwise; for `runs`, provenance and checksum audit plus metric recomputation without rerunning jobs or trainings) | A review with a verdict |

After the outer check the pull request is merged: by GitHub once the checks pass, or by the author when it is reserved (task workflow, Section 13).

The owner's executable self-check prepares the hand-over and the Reviewer's outer check is the independent gate. There are no other levels.

When work is handed over:

| Work | Owner | Hand-over points |
|---|---|---|
| A code task | Developer | Its end. One task has one hand-over |
| Runs | Experimenter | After the runs: the run records, complete. The first heavy job of a batch is the pilot: a deadline miss or slowdown is explained, with CPU time compared with elapsed time, before the rest is launched |
| Results | Analyst | The stage note with its tables |
| A mathematics item | Mathematician | The written item |
| A method card | Librarian | The card, before the method is built |

One task has one hand-over. Multi-part work that needs staggered merges splits into separate tasks.

## 3. Owner self-check and historical inner checks

Routine rounds run self-check inside the owner's session rather than spawning a fresh worker.

| Question | Answer |
|---|---|
| Who runs it? | The owner's own session, before every hand-over |
| What does it run? | The test suite, every `Done when` command of the brief, and `eet check --task <id>` |
| What does it read? | Its own `git diff` against the default branch, line by line, verifying scope, edge cases and tests |
| Does it write `inner-<n>.md`? | No on routine rounds. `inner-<n>.md` is optional and validated by `eet check` whenever present on historical tasks |
| What about mutation assertions in tests? | Unit tests inside `tests/` that swap a formula or sign in memory and assert that another test catches the fault are encouraged; planting defects to test a checker remains forbidden |

A role's session may still start workers for wide reading or for parallel pieces where the brief turns them on, as the design allows.

## 4. The report: facts only

The owner's report is concise and carries no explanation and no argument for the work.

```
First line:  task · state (pull-request link optional)
Done when:   each command as run, with exit status and key lines
Changed:     the folders touched
Decisions:   the log-entry numbers received
Not done:    what is missing
```

When a checker needs something the report does not say, it asks. The Reviewer writes its question as a finding of the kind "question", and the owner answers it in its next report, as a fact with evidence.

## 5. The outer check

What the Reviewer's session is given:

| Given | Yes or no |
|---|---|
| The contract: the brief with its "done when" and the Reviewer's added checks, the specification with its reference values, the method card, the section of the plan | Yes |
| The work: the branch or the files | Yes |
| The report (and any inner-check file) | Yes |
| Tools to run and to inspect; no tool to edit the work | Yes |
| The owner's conversation | Never |

The Reviewer works in one configuration per kind of work. The hand-over names the kind, and the Reviewer's session loads that configuration and inspects `git diff` against the default branch first: whenever the diff can alter numbers, model behaviour, data selection or claims, or for code the cost of a hot path (code that runs per step, row, candidate or round), it runs the full check (reference values, re-derivation) regardless of what the brief's `Numbers` line stated; only when the diff can alter none of these does it take the light pass (contract commands, folder bounds, green CI; for code, by reading the diff, CI and the output that the report quotes, with nothing run, also where the brief asks for a run of the Reviewer's). Each configuration is a skill of its own, which carries the tools it uses and its working method. A new kind of work needs a new configuration; the role file stays as it is.

| Configuration | Skill | Tools | Working method |
|---|---|---|---|
| Code | `team-review-code` | The project's test runner; git; Python | Works out at least one key value itself. Follows the change from the entry point to the record it writes. Finds avoidable work that grows with the problem size. Tries bad input at each boundary that the change touches. Looks for code that nobody asked for or that exists already, and for key tests that cannot fail. Where the diff touches a setting or an expected value, confirms no setting sits in the code and no test's expected value changed without a log entry. Where the diff touches seeds or random draws, confirms the same seed gives the same output twice. Where the diff touches a cache, a key or parallel code, confirms no input is given another input's result. Where the diff touches what keeps held-out data from being read, confirms every held-out item is still refused and nothing new is opened. Where the diff touches a method card, confirms every statement of the card against the source |
| Runs | `team-review-runs` | git; the configuration files; the run records | Confirms the code is the merged version, the configuration matches the plan, every method has the same search budget, the run records are complete, and each run executed the recorded commit |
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

1. every command of the contract passed when the Reviewer ran it; on a code task a routine command may rest on green CI for the reviewed commit, or on its output quoted in the report for the same code;
2. no finding with the weight "blocks" is open; on a code task no "to fix" either, unless the finding says that its fix lies outside `May write` and names the task that lands it before the next large batch (`eet check --task` refuses a pass otherwise);
3. the list of what could not be checked is empty, or the Coordinator has accepted it in writing.

There are at most three rounds. After the third round without a pass the task is blocked and goes to the Coordinator (Section 5.5 of the design).

When the owner disputes a finding and the Reviewer keeps it, the dispute goes to the Coordinator with both positions on file. A dispute about what the contract means goes to whoever wrote that part of it.

## 7. Mathematics

| Check | Who | What it does |
|---|---|---|
| Self-check | The Mathematician, in its own session | Reads the written item line by line, runs every script under `checks/`, and confirms every step follows from the ones before |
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
  brief.md      Coordinator (with the Reviewer's added checks when Numbers is yes)
  report-1.md   Owner: concise facts only
  review-1.md   Reviewer: commands run, findings with weights, verdict
  report-2.md  review-2.md   (inner-<n>.md optional, validated when present on legacy tasks)
```

What `team check` verifies:

| # | Check |
|---|---|
| 1 | Whenever an `inner-<n>.md` file exists for a round, it was committed before that round's `report-<n>.md` |
| 2 | Whenever an `inner-<n>.md` file exists, every finding in it appears in that round's report as fixed or as open |
| 3 | Every finding of a review is answered in the next report |
| 4 | A task is "passed" only with a review whose verdict is "pass" |
| 5 | Every withdrawn finding names its evidence |
| 6 | No task has more than three rounds |

One example, a code task:

| Step | What happens |
|---|---|
| Contract check | Because the task alters loader alignment (`Numbers: yes`), the draft brief goes to the Reviewer: the loaders build every training day and a test proves that a test day is refused. The Reviewer adds: "I will also build one day by hand and compare" |
| Self-check & hand-over | The Developer runs `pytest`, the `Done when` commands and `eet check --task`, reads its own `git diff`, catches a hardcoded tolerance and moves it to configuration, opens the pull request with a concise `report-1.md`, and sends the review request directly to the Reviewer's session |
| Outer check | The Reviewer inspects `git diff`, runs the commands, and compares its hand-built day. It finds F1: a test day can be opened through a public helper. Weight: blocks. Verdict: changes requested, sent directly back to the Developer's session |
| Round 2 | The Developer closes the helper, self-checks and pushes `report-2.md`. The Reviewer runs everything again, and no path opens a test day. Verdict: pass, sent to the Coordinator |

## 9. Limits, and what is settled

What the protocol does not solve:

| Limit | What stands behind it |
|---|---|
| Owner and Reviewer are the same underlying model, and share its blind spots | Checks that run; reference values worked out apart from the code; the author's merge |
| Finding an error is harder for a model than fixing one | The contract, `git diff` inspection and the standing lists point the Reviewer at things it can run |
| Self-check in the owner's session shares the owner's context | The independent Reviewer outer check, plus cheap direct round-1 return and post-`pass` tracking (`Event: defect after pass`) |

Settled by the author on 28 Nov 2026, with items 1, 2, 4 and 6 revised in `v0.19.0` on 6 Dec 2026 (`docs/workflow-slimming.md`, D-73) and item 12 added on 26 Dec 2026 (D-81):

| # | Decision |
|---|---|
| 1 | Owner in-session self-check and Reviewer outer check on every task; upfront contract check on tasks that can change numbers or claims |
| 2 | Routine rounds spawn no fresh worker and write no `inner-<n>.md` (kept optional for historical tasks) |
| 3 | The report holds concise facts only; the Reviewer asks when it needs more |
| 4 | One independent cross-role checker (the Reviewer), whose depth follows `git diff`. No further levels |
| 5 | At most three rounds, and one hand-over per task |
| 6 | No planted-defect drill against a checker; unit tests in `tests/` that swap a formula or sign in memory to prove another test catches the fault are encouraged. A defect found after a pass is logged |
| 7 | No checker of another model family |
| 8 | The Reviewer does the outer check of mathematics |
| 9 | The Reviewer works in one configuration per kind of work, each with its own tools and working method |
| 10 | For a mathematics item the hand-over carries the `math-proof` command line, and the Reviewer runs it as a separate process |
| 11 | The Reviewer checks that the Analyst's numbers are correct, in its results configuration. The Coordinator then decides what they mean for the plan |
| 12 | Testing and the review of code share five questions: is it right, does it fit together, does it work at real size, does it fail safely, is it worth keeping? Code that is unrequested or duplicated, a key test that cannot fail, and avoidable cost that grows with the problem size are "to fix"; equal outputs, a longer estimate, a fix outside the brief's folders or a run that did not reach it lower no cost finding. Tests may be retired only as `reference/handover.md` of the skill `team-protocol` says, each listed in the report |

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
| The five questions on code | A review covers design, complexity, performance and whether a test would fail; checks are triggered by the diff | [Google, what to look for in a review](https://google.github.io/eng-practices/review/reviewer/looking-for.html); [Ten simple rules for scientific code review](https://pmc.ncbi.nlm.nih.gov/articles/PMC11376551/); [Claude Code on verification](https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/) |
| A proof checked from its written text alone | Workers see only the question and the problem | The `math-proof` plugin |
| The limits of Section 9 | Models locate reasoning errors poorly; an evaluator favours text it recognises as its own | [Tyen et al.](https://arxiv.org/abs/2311.08516); [Panickssery et al.](https://arxiv.org/abs/2404.13076) |
