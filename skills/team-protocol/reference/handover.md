# Hand-over: the four records of a task, and the steps of a round

The task folder, `<tasks>/<id>/`, holds the records of one task in the order they are written, and no other files or subfolders. The tools read these files, so keep the forms exactly. One thing may follow the last field of a report or a review: a line that begins `Slip:`, for each rule that was not kept and is no breach (the skill, Section 3). The tools do not read it.

| File | Written by | When |
|---|---|---|
| `brief.md` | The owner, word for word as the Coordinator sent it | The first commit of the branch. Never rewritten. A change arrives as `brief-2.md`, which names what it replaces |
| `inner-<n>.md` | The owner, as its fresh worker reported it | Optional: not written on routine rounds; validated before `report-<n>.md` when present on historical tasks |
| `report-<n>.md` | The owner | At each hand-over |
| `review-<n>.md` | The Reviewer | After each outer check |

`<n>` is the round: 1, 2 or 3.

## 1. The brief

Written by the Coordinator. Every brief states in one line under `Numbers` whether the task can change experiment numbers or claims, with its reason; when `Numbers` is yes, the Reviewer runs the contract check to add the checks it will run and flag any "done when" that no command can test. When `Numbers` is no, the Coordinator sends the brief directly.

```
---
type: brief
id: S1-T3
title: loaders for the two data sources
role: coordinator
owner: developer
kind: code
stage: 1
branch: s1/t3-loaders
date: 2026-12-01
status: submitted
plan: version 1.0, Section 6, stage 1
may_write: [src/loaders/**, tests/loaders/**]
inputs: [math/M-004-loader-spec, references/cards/smith2021.md]
ai-drafted: true
---

Objective:  one or two sentences
Kind:       code
Numbers:    yes — aligns raw timestamps into training days
Plan:       version 1.0, Section 6, stage 1
Read first: the files named here
Inputs:     specification M-004; method card smith2021
May write:  src/loaders/, tests/loaders/ (the header holds the patterns that the tools read)
Runs on:    CI (test suite); local single-file tests
Must not:   what is special to this task; the role's and the project's rules always hold
Done when:
  - `uv run pytest tests/loaders` passes
  - `python -m loaders.build --all-training-days` ends with "366 days built"
Reviewer's checks:
  - I will also build one day by hand from the raw file and compare
Decisions:  class 1: go on. Class 2: send the entry text, wait for its number, go on.
            Class 3 or a hard limit: stop and send the question.
Hand over:  at the end; one task has one hand-over: a pull request, and report-1.md in this folder
```

| Field | Values |
|---|---|
| `kind` | `code`, `runs`, `results`, `mathematics` or `card` |
| `Numbers` | `yes` or `no`, with a one-line reason. When `yes`, the brief goes through the Reviewer's contract check before dispatch; when `no`, `Reviewer's checks` may be omitted and the Reviewer still checks `git diff` at review time |
| `owner` | The role that does the work: `developer` for code, `experimenter` for runs, `analyst` for results, `mathematician` for mathematics, `librarian` for a card |
| `may_write` | Path patterns, besides the role's own folders, that this task may change (never inside `<tasks>/`, which holds protocol records only) |
| `Runs on` | Required when `compute.host` is set in the project map (optional otherwise): where the task's runs and checks execute (`compute.host` for `runs` tasks and for `compute.host_tests` or host-only checks; `CI` for the full test suite when `ci_tests` is set; single-file tests and fast read-only checks locally). Validated by `check.py --task` |
| `workers` | Only where the task has parallel pieces, or a build that rule E1 raised: the number of writing workers its owner may use at once. A brief without it allows none. The body then has a line `Parallel:`, after `May write:`, which names the pieces, their folders and the gain; for a raised build it names the rule E1 in their place. For parallel pieces the number is at most the limit of writing workers, which the author sets with `/team-worker-parallel` and which is otherwise the team's own, 2; a raised build has its one worker whatever the limit. A sub-session has no header field: the line `Parallel:` names it, with the log entry of the author's decision |
| `Done when` | One condition for each line that begins with `- `, its command in backticks. A line indented under it without a dash continues that condition, such as the output it must print. No command of a condition deletes anything: one that needs an empty folder names a new folder under `.scratch/` |
| `Hand over` | One task has one hand-over, at the end of the task. Multi-part work that needs staggered merges splits into separate tasks |

## 2. The baton

One party holds a task's branch at a time, and only the holder pushes to it.

| The folder's newest record is | The holder is |
|---|---|
| A brief, or a review that asks for changes | The owner |
| A report with no review of the same round | The Reviewer |
| A review with the verdict "pass" | Nobody. GitHub merges, or the author for a reserved pull request. No role pushes any more |

## 3. A finding

Used in an inner check and in a review.

```
F3
Statement: what is wrong, in one or two sentences
Evidence:  the command and its output, or the file and line
Affects:   what depends on it
Weight:    blocks | to fix | note | question
```

Only the Reviewer gives a weight; an inner check gives none. A finding of the weight `question` asks for a fact the report does not give, and the owner answers it in its next report.

## 4. Historical inner-check record (optional)

Routine rounds do not start a fresh worker or write `inner-<n>.md`: the owner checks its own work in its own session before handing over. When an `inner-<n>.md` file is present (on historical tasks, or where an optional check worker was filed), `check.py` still validates this form, its commit order before `report-<n>.md`, and its answers under `Inner check` in `report-<n>.md`:

```
---
type: inner
id: S1-T3
round: 1
role: developer
date: 2026-12-03
status: submitted
inputs: [commit 4f2c9e1]
ai-drafted: true
---

S1-T3 · inner check · round 1

Ran:
  uv run pytest tests/loaders
  python -m loaders.build --day 2026-01-05
  refused: `cat data/test/day1.csv`: [team sealed guard] the command names data/test

Findings:
F1
Statement: the tolerance 1e-6 is written in src/loaders/align.py
Evidence:  src/loaders/align.py:41
Affects:   every aligned day; the setting cannot be frozen with the configuration

Questions:
Q1 Why is the helper `open_day` public?

Answers:
Q1 The test fixture calls it: tests/loaders/conftest.py:12.
```

Under `Ran`, the worker lists every command it ran, in order, one to a line, and every call that was refused, with the word `refused` and the message. Write `Ran: nothing` when it only read. Write `Findings: none` or `Questions: none` when there are none.

## 5. The report

Written by the owner, concisely. Facts only: exit status and key summary lines for each command, changed paths, decision IDs, and answers to review findings — no prose essay and no argument for the work.

```
---
type: report
id: S1-T3
round: 2
role: developer
date: 2026-12-05
status: submitted
inputs: [commit 8a1b2c3]
ai-drafted: true
---

S1-T3 · handed over

Done when:
  $ uv run pytest tests/loaders
  42 passed in 3.1s
  $ python -m loaders.build --all-training-days
  366 days built
Changed:     src/loaders/, tests/loaders/
Decisions:   D-301, D-304
Not done:    none
Review 1:
  F1 fixed in 8a1b2c3
  F2 disputed: the brief's second "done when" allows it; see brief.md
  F3 answer: 366, counted by `ls data/days | wc -l`
Models:      build opus/high
             round 2: build opus/xhigh, raised by E1
```

| Field | Rule |
|---|---|
| First line | The task and its state (`<id> · handed over`), optionally followed by ` · <pull request link>` when the pull request is already open; `check.py` and the Reviewer resolve the pull request from the branch, so never guess a number or leave a placeholder |
| `Done when` | Every command of the brief, as run, with exit status and key output lines only |
| `Inner check` | Optional: included only when an `inner-<n>.md` file exists for this round, listing every finding as `fixed in <commit>` or `open: <why>` |
| `Review <n-1>` | From round 2 on: every finding of the last review, as `fixed in <commit>`, `disputed: <evidence>`, or `answer: <fact>` |
| `Workers` | Only where you used writing workers: a field `Workers:` before `Models`, with one line for each, as `<its branch>: <its piece>, merged in <commit>` or `<its branch>: <its piece>, given up` |
| `run_commit` | Required for `runs` tasks (in the header as `run_commit: <sha>` or in the body as `Run commit: <sha>`): the exact ancestor commit that executed the runs; `check.py` refuses merge if branch code/configs or watched inputs changed after it |
| `Models` | The model and effort of each piece of work, and the rule that raised it, if any, by its name: `E1` to `E5`. Name a rule here only where it raised something: the learning report counts every rule this field names, and the words "raised by E<n>" anywhere else in the file |

## 6. The review

Written by the Reviewer, after it has run everything itself.

```
---
type: review
id: S1-T3
round: 2
role: reviewer
date: 2026-12-06
status: submitted
verdict: pass
commit: 8a1b2c3
inputs: [report-2.md]
ai-drafted: true
---

S1-T3 · pass

Checks run:
  [x] uv run pytest tests/loaders
      42 passed in 3.2s
  [x] python -m loaders.build --all-training-days
      366 days built
  [x] one day built by hand from the raw file and compared
      identical: 2024-03-10, 96 rows
Findings: none
Earlier findings:
  review-1 F1 fixed, confirmed by running the check again
  review-1 F2 withdrawn: brief.md, second "done when"
  review-1 F3 answered
Not checked: none
Models:      outer check opus/high
```

| Field | Rule |
|---|---|
| `verdict` | `pass`, `changes requested` or `blocked`. The first line repeats it |
| `commit` | The commit that was reviewed. After a pass nobody pushes, so exactly that state is merged |
| `Checks run` | Each command, run by the Reviewer itself: `[x]` passed, `[ ]` failed, with its output |
| `Findings` | Each in the form of Section 3, with a weight |
| `Earlier findings` | From round 2 on: every finding of the earlier reviews that was not yet closed. A finding is withdrawn only on evidence, which is named |
| `Not checked` | What the review did not cover |

The verdict is "pass" only when all three hold: every command of the brief passed when the Reviewer ran it; no finding of the weight `blocks` is open; and `Not checked` is empty, or the Coordinator has accepted it in writing.

## 7. The steps of a round

The owner:

| # | Step |
|---|---|
| 1 | Set the role. Fetch. Cut the branch named in the brief from the tip of the default branch. Save the brief as `brief.md` and commit it alone. Push, and open the pull request as a draft |
| 2 | Do the work, in commits that begin with the task id |
| 3 | Merge the default branch in, if it has moved. Never rebase once a review exists |
| 4 | Self-check in your own session: run the test suite and every `Done when` command, and read your own `git diff` against the default branch line by line. Do not start a fresh worker or write `inner-<n>.md` |
| 5 | Write `report-<n>.md` and commit it. Refresh the pull request's body. Run `python3 .claude/team/check.py --task <id>`: all ten checks pass before you push. Push. Mark the pull request ready. Send the review request directly to the Reviewer's session (`local_<id>` given with the brief; or look it up with `list_sessions` `{"linked": true}`; or run `python3 .claude/team/bus.py send --to reviewer` when `Transport: cli` is active), naming the task id, the branch, the kind of work, and your own session |
| 6 | On "changes requested" (received directly from the Reviewer after round 1, or from the Coordinator with rule E1 after round 2): pull with `git pull --ff-only origin <branch>`, answer every finding, and start the next round at step 2 |

The Reviewer:

| # | Step |
|---|---|
| 1 | Set the role. Fetch, and check out the tip of the task's branch, detached |
| 2 | Load the configuration for the kind of work the review request names, and inspect `git diff` against the default branch first: run the full check whenever the diff can alter numbers, model behaviour, data selection or claims, regardless of what the brief's `Numbers` line stated; take a light pass only when the diff itself cannot alter numbers or claims |
| 3 | Do the outer check. Write `review-<n>.md` and commit it. Before a "pass" verdict, run `python3 .claude/team/check.py --task <id>` so every record and the pull request's `tests` check pass |
| 4 | Refresh the pull request's body, then push the review to the task's branch with `git push origin HEAD:<branch>`. On round-1 "changes requested" with no dispute or class 2 or 3 question, send the verdict directly to the owner's session (`local_<id>` from the review request, or `python3 .claude/team/bus.py send` to the owner when `Transport: cli` is active); on "pass", round-2 "changes requested" (rule E1), round-3 "blocked", non-empty `Not checked` or a dispute, tell the Coordinator |

The commands of both are in `reference/pull-requests.md`.
