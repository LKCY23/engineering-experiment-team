# Engineering Experiment Team: design

> **Version 0.4, 28 Nov 2026. Draft for the author's review. AI-drafted by Claude.**
> Changes since 0.3: Section 7.5 is new: what a role learns is kept in lessons files, in place of Claude Code's role memory (decision 11). Version 0.3 had folded in the accepted checking protocol, decision rights, models design and maintenance design.
> Nothing described here is built: the repository holds the design files and a README.
> Every choice marked *proposed* is a recommendation. Section 12 lists the decisions that are yours.
> Section 13 lists what rests on documentation and has not been tried.
> The Chinese version is `docs/DESIGN_ZH.md`, section for section and table for table.

## How to read this file

| Section | Answers |
|---|---|
| 1, 2 | What the team is for, and its overall shape |
| 3 | Who the roles are and where each one's responsibility ends |
| 4 | Which Claude Code mechanism carries each part |
| 5 | How work is assigned, handed over, reviewed and decided |
| 6 | What the research plan must contain, and how it is published and changed |
| 7 | The kinds of record files and the protocol of each |
| 8 | What keeps the records correct over time |
| 9 | The deployment script that puts the team into a project |
| 10, 11 | The layout of this repository, the build order and the trial |
| 12, 13 | Your decisions, and what is not verified |

---

## 1. Purpose and principles

The team carries out an experiment plan that the author writes and publishes. It plans the steps, builds and checks the code, runs the experiments, analyses the results and keeps the records. The author decides what the research claims and how it is tested. The team decides how to carry that out.

| # | Principle | What follows from it |
|---|---|---|
| 1 | Fixed roles, each with one duty | Seven role files. Each role has one session. Parallel work happens inside the role, through subagents or sub-sessions that its session starts; there are no parallel copies of a role |
| 2 | Four separations | Deciding is apart from executing. Specifying is apart from implementing. Building is apart from judging. Producing a number is apart from interpreting it, and both are apart from certifying it |
| 3 | Work passes as files | A brief goes in; a pull request, a report and a verdict come out. A message only points to a file |
| 4 | Nobody closes their own work | The owner reports, the Reviewer confirms, the Coordinator closes. GitHub merges once the checks pass, and the author merges what is reserved |
| 5 | Rules that matter are enforced by tools | Tool limits and hooks stop a mistake early; a check of the changed files at review stands behind them |
| 6 | The record outlives the agents | Any role can be started cold and continue from the files alone |
| 7 | The team is generic, the project is specific | Role files name no project. Everything about one project lives in that project |

## 2. Shape: three layers

| Layer | Where | Holds | Changed by |
|---|---|---|---|
| Team package | This repository | Role files, skills, hooks, templates, the check tool, the deployment script | A change here, with a new version number |
| Deployment | The project's `.claude/` folder and `team/deploy-lock.json` | A copy of the package at a recorded version | The deployment script only |
| Project content | The project | The research plan, the logs, the task folders, code, data and results | The roles, each by its protocol |

A deployed copy is checked into the project. The project's history therefore shows which version of the team produced each result.

---

## 3. Roles

Seven roles. Six are from the author's first design. The Experimenter was added on 28 Nov 2026 (decision 1), so that someone owns the runs; its value is judged in real use.

### 3.1 Positioning and boundaries

| Role | Accountable for | Receives | Hands over | Must never |
|---|---|---|---|---|
| **Coordinator** | The task list of each stage; the task board; both logs; the diagnosis when work is blocked; every question to the author | The published plan; reports; verdicts; the author's decisions | Briefs; log entries; change requests with options; the list of work ready to merge | Write code; launch a run; review or certify; merge; take a decision that is the author's |
| **Developer** | The code and tests of one task, on that task's branch | A brief; a specification or method card where one applies | A pull request and a report | Call its own work done; launch full runs; choose settings; change a test's expected value without a log entry; fetch new data without the author's approval |
| **Experimenter** | Configuration files; the search for settings with an equal budget per method; launching, watching and pulling runs | Merged code; a brief with the run plan | Run records; a run report | Change code; run code that is not merged; repeat or drop a run without a log entry; interpret results |
| **Reviewer** | Whether handed-over work is right: code, run plans, results, mathematics and method cards, each in its own configuration | The brief; the work; the owner's report and inner-check file; the specification | A review with a verdict at every hand-over; independent check tests | Repair what it reviews; review its own work; read the owner's conversation; soften a finding to let a stage close |
| **Mathematician** | What "correct" means: formal statements, derivations, complexity, reference values on small cases, proofs with a status line | A question from the Coordinator; the plan; results that need explaining | A specification or proof, checked by a fresh worker of its own role and then by the Reviewer; reference values the Reviewer can test against | Write production code; call a claim proved before the Reviewer has passed it; state a result from the literature as verified |
| **Librarian** | The reference index; one method card per method taken from the literature; answers to literature questions with a source for each statement | A question or a list of references | Cards; answers; a list of points where a source and the plan differ | Sign in to a publisher's site; state anything from memory; change code or the plan |
| **Analyst** | What the results mean: data analysis and statistical analysis of the run records, leading to explanation, summary, conclusions, and a comparison with the author's hypotheses | Pulled results; the experiment-log section; the plan's claims and hypotheses | The stage note with its analysis, conclusions, tables and figures; the analysis scripts | Type a number by hand; leave out a failed run; bend the analysis toward an expected result; change code or run records |

### 3.2 Three points that shape the boundaries

**The Reviewer checks every kind of handed-over work** (decided 28 Nov 2026, decision 2). It works in one configuration per kind: code, run plans, results, mathematics and method cards, each with its own tools and working method. The author's first design had the Coordinator check the Analyst's results. The Coordinator holds the most context and wants the stage to close, so it is the least independent party for that. It still reads every note and review, because it decides what follows from them.

**The Reviewer judges against sources that are not the Developer's.** "Code that runs is not code that is correct" becomes checkable when the Reviewer has something independent to check against:

| Source | Written by | Tells the Reviewer |
|---|---|---|
| The plan's "done when" | The author | What the stage must achieve |
| A specification with reference values | The Mathematician | What the code must compute, with numbers for small cases |
| A method card | The Librarian | What a method from the literature must match |

**The Analyst analyses the results and draws conclusions from them** (decided 28 Nov 2026, decision 3). It does data analysis and statistical analysis on the run records. From that it explains the results, summarises them, draws conclusions, and compares them with the author's hypotheses. The comparison is a conclusion and not a target: for each hypothesis the Analyst states whether the evidence supports it, contradicts it, or does not decide. A mismatch is reported to the Coordinator as a finding, and the Analyst does not resolve it.

| Work | What it covers |
|---|---|
| Data analysis | Organising the results; descriptive statistics; breakdowns by case, method and condition; figures |
| Statistical analysis | Variation across seeds and cases; intervals; paired comparisons between methods; whether a difference stands out from noise |
| Explanation | Why the results look as they do: which factor drives a difference, where failures concentrate, how this fits the Mathematician's theory |
| Summary | The main findings of a stage in a few lines, with the tables and figures behind them |
| Conclusions | What can be concluded, how strongly, and what cannot |
| Comparison with the hypotheses | For each one: supported, contradicted or not decided, with the evidence |

### 3.3 Who decides

The full text is `docs/decision-rights.md`, accepted on 28 Nov 2026 (decision 4). In short, every choice is sorted by what it changes. A project that already has a decision protocol keeps its own; these are the defaults.

| Class | The choice changes... | Who decides |
|---|---|---|
| 1. How the work is done | the way something is built, and no result | The role; no entry |
| 2. What comes out | a number in a result, while the plan stays as it is | The role decides and goes on; the entry is logged; the author reviews it at the close of the stage |
| 3. What the research is | the plan: claims, experiments, compared methods, acceptance rules, frozen items | The author, unless a delegation covers the choice. The work on that task stops, and the Coordinator brings the question with options |

Four hard limits stand apart from the classes and are never delegated: held-out data, money, the machine's boundary, and the team's own rules. Delegations are written in `team/delegations.md` (Section 7), so that "what the Coordinator may settle alone" is a file and not a memory.

---

## 4. Claude Code form of each part

### 4.1 One role, one file

Every role is one file in `agents/`, deployed to the project's `.claude/agents/`. The file holds the role's prompt, its tool limits, its model and its memory setting. The same file is used in three ways:

| Use | How the role file applies | Limits enforced by |
|---|---|---|
| The role's session, and any sub-session it starts | The brief names the role; the session reads the file. From a terminal, `claude --agent <role>` binds it directly | Hooks (Section 4.3) |
| A subagent that the role's session starts | Directly: the file is the subagent's definition | The `tools` field of the file |
| Teammate in an agent team (not used at the start) | The lead names the role file when it creates the teammate | The `tools` field |

### 4.2 How each role runs (decided 28 Nov 2026, decision 5)

Every role has one session, and there are no parallel copies of a role. The session does the role's work itself. When it helps, it starts workers of its own kind inside the role, as subagents or as sub-sessions, for parallel pieces or for an independent check (Section 5.7).

| Role | Where its session works | Started |
|---|---|---|
| Coordinator | The session the author talks to. Started with the skill `/team-coordinate`, or with `claude --agent coordinator` | By the author |
| Developer | Its own worktree, on the branch of the task in hand | By the Coordinator, when a stage has code tasks |
| Experimenter | The project's main folder, on merged code | By the Coordinator, when a stage has runs |
| Reviewer | Its own worktree, on a clean checkout of the branch under review | By the Coordinator, with the first review request |
| Mathematician, Librarian, Analyst | Each in its own worktree, writing only its own folders | By the Coordinator, when first needed |

A role's session starts only when a stage needs it, and is kept for the follow-up work. The author can open any of them and talk to it directly. In the desktop app a session starts only on the author's word or click; the approval of a stage's task list names the sessions that stage needs. Agent teams are not used at the start: hand-overs here go through files, and a team is not restored when a session resumes.

### 4.3 The other parts

| Part | Form | In this repository | Deployed to |
|---|---|---|---|
| Procedures and templates: brief, report, verdict, audit, change request, record headers, close of a stage | One skill, `team-protocol`, with reference files loaded on demand | `skills/team-protocol/` | `.claude/skills/team-protocol/` |
| Turning the main session into the Coordinator | A thin skill, `team-coordinate` | `skills/team-coordinate/` | `.claude/skills/team-coordinate/` |
| The Reviewer's configurations, one per kind of work | Five skills: `team-review-code`, `team-review-runs`, `team-review-results`, `team-review-math`, `team-review-card` | `skills/team-review-*/` | `.claude/skills/team-review-*/` |
| Early enforcement | Hooks that run before a tool call and can refuse it | `hooks/` | `.claude/hooks/team/`, and entries in `.claude/settings.json` |
| The link from the project's standing rules to the team | A short marked block | `templates/CLAUDE.block.md` | Inside the project's `CLAUDE.md` |
| Where things live in this project, and who may write where | The project map | `templates/project.json` | `team/project.json`, owned by the project |
| What a role learned about how to work | Lessons files (Section 7.5) | `templates/lessons.md` | `team/lessons/<role>.md` |

The hooks, each a short script:

| Hook | Refuses | How it knows the role |
|---|---|---|
| Write guard | An edit outside the folders the project map gives the role, or outside the `may_write` list of the brief | The subagent's type; for a session, a role marker the session sets in its worktree when it starts |
| Sealed guard | Reading or naming a path the project map lists as sealed | Applies to everyone |
| Managed-file guard | An edit to a deployed file, the project map or the lock | Applies to everyone |
| Command guard | Commands the project map lists, for example the sync script outside the main folder, or a push to the default branch | Role and folder |

A hook is a seat belt against drift. It does not stop a determined shell command. The control that holds is the check of changed files at review (Section 8), followed by the required checks of CI and, for a reserved pull request, the author's merge.

---

## 5. Coordination and hand-over

### 5.1 The unit of work

One task is one branch, one pull request and one folder, all under one id.

| Item | Form |
|---|---|
| Id | `S<stage>-T<number>`, for example `S1-T3`. A Reviewer's own check task is `S1-V1` |
| Branch | `s1/t3-<short-name>` |
| Folder | `team/tasks/S1-T3/`, holding `brief.md`, `inner-1.md`, `report-1.md`, `review-1.md` and later rounds |
| Baton | The branch is held by one role at a time, as the board shows. Only the holder pushes |

Because the brief, the code, the report and the verdict travel on one branch, merging the pull request files the whole task in the project's history.

### 5.2 Life of a task

| State | Set by | Meaning |
|---|---|---|
| proposed | Coordinator | On the task list of a stage |
| approved | Author | The stage's list is accepted (gate 1) |
| in progress | Coordinator | The brief has been sent to the owner's session |
| handed over | Owner | The pull request is open and the report is written |
| in review | Coordinator | The review request has been sent to the Reviewer's session |
| changes requested | Reviewer | Back to the same owner, which still has its context |
| passed | Reviewer | Ready for the author |
| merged | GitHub; the author for a reserved pull request | Gate 2, for a reserved pull request |
| closed | Coordinator | The board and the logs are complete |
| blocked, dropped | Coordinator | With a log entry that says why |

### 5.3 The three hand-over documents

All three begin with the common header of Section 7.2.

**Brief**, written by the Coordinator:

```
Objective:  one or two sentences
Kind:       code | runs | results | mathematics | card
Plan:       version and section this task carries out
Read first: the files named here
Inputs:     specification M-004; method card smith2021 (where they apply)
May write:  the folders named here (also in the header, where tools read it)
Must not:   what is special to this task; the role's and the project's rules always hold
Done when:  <command> gives <result>; <command> gives <result>
Decisions:  class 1: go on. Class 2: send the entry text, wait for its number, go on.
            Class 3 or a hard limit: stop and send the question.
Hand over:  at the end, and at any earlier point named here; a pull request, and report-1.md in this folder
```

**Report**, written by the owner. It holds facts only, with no explanation:

```
First line:  task · state · link of the pull request
Done when:   each command as run, with its output
Changed:     the folders touched
Decisions:   the entry numbers received
Not done:    what is missing
Inner check: the findings fixed, with the commit; the findings left open
```

**Review**, written by the Reviewer:

```
First line:  task · pass | changes requested | blocked
Checks run:  each command, run by the Reviewer itself, with its output
Findings:    each with its evidence, what it affects, and a weight
Not checked: what the review did not cover
```

A fourth file, `inner-<n>.md`, holds the findings of the owner's fresh worker (Section 5.8).

### 5.4 The standard chains

| Chain | Steps, in order |
|---|---|
| Code | The Coordinator writes the brief, and the Reviewer adds its checks. The Mathematician or the Librarian supplies a specification or a card if the task needs one. The Developer builds, has a fresh worker of its role check the work, and hands over. The Reviewer reviews. GitHub merges, or the author when the pull request is reserved. The Coordinator closes |
| Run | The Coordinator opens the experiment-log section. The Experimenter freezes the configuration and makes a pilot run, and the Reviewer checks both before launch. The Experimenter then launches from merged code, watches and pulls. The Analyst writes the note. The Reviewer checks the numbers. The Coordinator proposes what follows. The author accepts |
| Mathematics | The Coordinator states the question. The Mathematician writes the item, and a fresh worker of its role checks it line by line. The Reviewer checks it in its mathematics configuration. Reference values become tests. Anything that enters the paper goes to the author |
| Literature | A role asks through the Coordinator. The Librarian answers with a source for each statement, or says that it could not be found |

Every hand-over passes through the Coordinator. Roles do not message each other; they read each other's files.

### 5.5 When work is blocked

The cause is recorded before anything is repaired.

1. The owner reports the problem and stops that task.
2. The Coordinator records it in the experiment log and names the possible causes.
3. The Coordinator asks the role that can tell the causes apart for evidence:

| Possible cause | Evidence from |
|---|---|
| A defect in the implementation | Reviewer: reproduce it, and narrow it down |
| An error in the model or the derivation | Mathematician: the exact answer on a small case |
| A method that differs from its source | Librarian: what the source defines |
| A setting, a seed or a resource | Experimenter: one controlled repeat |
| The data | Developer: the loader against the raw file |
| The question itself | Coordinator: a change request to the author |

4. The Coordinator writes the options, each with its effect on the claims, the experiments and the schedule.
5. The decision is taken by its class (Section 3.3). A change of the plan follows Section 6.3.

### 5.6 When the author is asked

| Gate | When |
|---|---|
| 1 | The task list of a stage, before any brief is sent |
| 2 | Every reserved pull request, after the verdict (task workflow, Section 13) |
| 3 | The close of a stage: the entries marked for review, the note and its audit |
| 4 | Before held-out data are read, and before any run that costs money or cannot be repeated |
| 5 | Any decision that is the author's |

### 5.7 A role's session and its workers

Parallelism lives inside a role. A role's session may start workers of its own kind; the Coordinator never starts a second copy of a role.

| Rule | Detail |
|---|---|
| The session works itself by default | A worker is a tool the role may use. It is not the role's normal way of working |
| When a worker helps | Independent pieces that can run in parallel; wide reading or searching that would fill the session's context; the inner check before a hand-over |
| A worker is of the role's own kind | It follows the role's own file, so the role's limits apply to it. For reading and searching, the built-in read-only kind may be used |
| A worker reports to its role's session | Never to the Coordinator or to another role. The session reads what comes back, and the hand-over is the session's |
| One level deep | A worker starts no further workers |
| Two writers never share a folder | Parallel workers each get their own worktree and branch; the board names the folders of every task |
| No crossing of boundaries | A review counts only from the Reviewer's session. A role's own inner check never stands in for it |
| When a fresh worker checks | Before every hand-over, as the inner check of Section 5.8 |

The two forms of worker:

| Form | Suits | Limits |
|---|---|---|
| Subagent | A short or medium piece; the inner check before a hand-over; reading and searching | It returns only its final report, the author cannot talk to it, and it lives only as long as its role's session. Its tool limits are enforced by the role file |
| Sub-session | A long piece that owns a branch; a piece the author may want to open and steer | It is held by hooks only, like every session. In the desktop app, a role's session that was woken by another session cannot start one by itself: it shows a card that the author starts |

### 5.8 Checking

The full text is `docs/checking-protocol.md`, accepted on 28 Nov 2026. In short, every piece of work passes three checks at fixed times.

| Check | When | Who | What comes out |
|---|---|---|---|
| Contract check | Before the work starts | The Reviewer's session | The brief, issued with the checks the Reviewer will run |
| Inner check | Before every hand-over | A fresh worker of the owner's own role | Findings, which the owner fixes or lists as open |
| Outer check | At the hand-over | The Reviewer's session, in the configuration for that kind of work | A review with a verdict |

After the outer check the pull request is merged: by GitHub once the checks pass, or by the author when it is reserved. A checker is given the contract, the work, the evidence and tools to run things, never the owner's reasoning, and it asks for what it lacks. There are at most three rounds.

---

## 6. The research plan

The plan is the author's. The team works only from a published version.

### 6.1 What a plan must contain

| Part | Content | Used by |
|---|---|---|
| Header | Version, date, status (draft or published), authors | Everyone |
| What the research shows | The claims or contributions, and for each the experiment that tests it, its compared methods, data and metrics | Coordinator, Analyst |
| Standing rules | Data splits and what is held out; where runs may execute; actions that are forbidden | Everyone; the project map and the hooks |
| Is the code right? | For each part of the code, the independent check it must pass | Reviewer, Mathematician |
| Stages | In order. Each with Build, Run, and a "done when" that can be checked | Coordinator |
| Evidence levels | Which runs may support which use of a number | Analyst, Reviewer |
| Decision rights | What the author keeps, beyond the defaults of Section 3.3 | Coordinator |
| Open decisions | Questions the author still has to answer | Coordinator |
| Change history | One row per version | Everyone |

A template is deployed as `templates/research-plan.md`. A project that already has a plan keeps it; the Coordinator reports which of these parts it lacks.

### 6.2 Two levels of plan

| Level | Owner | Form | Approved |
|---|---|---|---|
| Research plan | Author | One versioned file | By publishing it |
| Stage work plan | Coordinator | The task list of one stage on the board, each task citing the plan's version and section | By the author, at gate 1 |

### 6.3 Publishing and changing

| Step | Rule |
|---|---|
| Publish | Only the author publishes: the status line says "published", with a version, and the file is merged |
| Work | Every brief cites the plan's version and section. The Coordinator starts no stage from a draft |
| Change request | When the plan itself must change, the Coordinator writes `team/changes/C-<number>.md`: the problem, the evidence, the cause, the options with their effects, a recommendation, and what is not affected |
| Decide | The author decides. The decision goes into the decision log |
| Apply | The plan changes first, with a new version and a row in its change history. Other documents follow in the same step. The old version is copied to `archive/` |
| Resume | Briefs written against the old version are checked, and reissued if the change touches them |

---

## 7. Records

### 7.1 Kinds of record

Seven kinds, told apart by how they may change.

| Kind | May change how | Examples |
|---|---|---|
| Governed | Only by the author's decision, with a new version | Research plan, delegations, project map |
| Log | Lines are added at the end; nothing is rewritten; a correction is a new entry | Decision log, experiment log |
| Work item | Its state moves forward; finished parts are not rewritten | Board, briefs, reports, verdicts, change requests |
| Knowledge | Edited until checked; then changed only by a new revision that names the old one | Mathematics items, method cards, literature answers |
| Machine-written | Never edited by hand | Run records, raw outputs, frozen configurations |
| Derived | Never edited; made again by its script | Tables, figures |
| Frozen | Never changed | Everything under `archive/` |

### 7.2 The common header

Every file a role writes begins with:

```
---
type: brief | inner | report | review | audit | note | math | card | answer | change | request | lessons
id: S1-T3
role: developer
date: 2026-11-27
status: draft | submitted | checked | accepted | superseded
inputs: [files with their commit, run ids]
supersedes: (id, when this replaces something)
ai-drafted: true
---
```

Logs keep their own entry format and take no header per entry.

### 7.3 Protocol of each record

Paths are defaults. The project map can point any of them at a file the project already has.

| Record | Default path | Writer | Kind | Written when | Checked by |
|---|---|---|---|---|---|
| Research plan | `plan/research-plan.md` | Author | Governed | Before work; changed by Section 6.3 | Coordinator, for the parts of Section 6.1 |
| Delegations | `team/delegations.md` | Author; the Coordinator drafts | Governed | When the author gives or withdraws a standing permission | — |
| Project map | `team/project.json` | Author; the script drafts | Governed | At deployment | The check tool |
| Decision log | `plan/decision-log.md` | Coordinator only | Log | At the moment of a choice, before acting on it | The check tool: lines only added |
| Experiment log | `plan/experiment-log.md` | Coordinator only | Log | Section opened before the first run; a run's row completed when it ends | Reviewer, in the audit |
| Board | `team/board.md` | Coordinator only | Work item | At every change of a task's state | The check tool, against the task folders |
| Task folder | `team/tasks/<id>/` | Brief: Coordinator. Inner check: the owner's fresh worker. Report: owner. Review: Reviewer | Work item | Section 5 | The check tool: complete before "passed" |
| Change request | `team/changes/C-<n>.md` | Coordinator | Work item | Section 6.3 | Author |
| Request to the team | `team/requests/TR-<n>.md` | Coordinator | Work item | When a role proposes a change to the team (maintenance design, Section 3) | Author, at the stage review |
| Lessons | `team/lessons/<role>.md` | Coordinator | Knowledge | At the close of a stage, and when a defect is found after a pass | Author, at the stage review |
| Mathematics item | `math/M-<n>-<name>/` | Mathematician | Knowledge | On a question from the Coordinator | A fresh worker of the Mathematician's role, then the Reviewer; the author for what enters the paper |
| Reference index and cards | `references/index.md`, `references/cards/<key>.md` | Librarian | Knowledge | Before a method from the literature is built | Reviewer, when the method is reviewed |
| Literature answers | `references/answers/Q-<n>.md` | Librarian | Knowledge | On a question | The asking role |
| Configuration | `configs/<experiment>.<ext>` | Experimenter | Machine-written once frozen | Frozen with a hash before the runs that count | Reviewer, in the audit |
| Run record | `runs/<run-id>.json` | The runner, not a role | Machine-written | At launch and at the end of a run | Reviewer, in the audit |
| Tables and figures | `results/<stage>/tables/`, `figures/` | The Analyst's script | Derived | After the runs are pulled | Reviewer: made again in a clean checkout |
| Stage note | `results/<stage>/NOTE.md` | Analyst | Knowledge | After the tables | Reviewer |
| Audit | `results/<stage>/AUDIT.md` | Reviewer | Work item | Before any number of the stage is used | Coordinator reads it; the author at gate 3 |
| Superseded files | `archive/<date>_<name>` | Anyone, by copying | Frozen | When a file is replaced | The check tool: nothing under `archive/` changes |

Contents of the three knowledge records:

| Record | Contains |
|---|---|
| Mathematics item | `statement.md`: the claim, the notation, where it is used. `proof.md` or `derivation.md`, ending in a status section: proved, checked numerically, sketched or open. `checks/`: scripts and their output on small cases. `reference-values.json`: numbers for the Reviewer's tests, with how each was computed. `check-1.md`: the fresh worker's findings |
| Method card | The source and how much of it was read. What it defines, with page, section or equation for each item. The settings it reports. What our version must match. What the source leaves open. Where it differs from the plan |
| Stage note | The question. The runs used, by id. The analysis: data and statistics. The explanation. The conclusions, and what cannot be concluded. For each hypothesis: supported, contradicted or not decided. Anomalies. The evidence level of every number |

### 7.4 Ownership

Each folder has one writing role, and the project map states it. The same map feeds the write guard and the check at review, so the stated owner and the enforced owner cannot drift apart.

### 7.5 Lessons

What a role learns about how to work is kept in a lessons file, so that its next session starts with it. Claude Code's own role memory is not used, because the desktop app does not bind a role's session to its role file (Section 13, assumption 4).

| Point | Rule |
|---|---|
| Files | One per role, `team/lessons/<role>.md`, and `team/lessons/all.md` for lessons that apply to every role |
| Who reads them | Each role's session reads the active entries of its own file and of `all.md` at its start. The block in `CLAUDE.md` and the role file tell it to |
| Precedence | A lesson never overrides the role file, the protocols, the decision rights or the plan. Where they disagree, they win, and the lesson is retired |
| What qualifies | A way of working that would change what the role does next time, and that cost something to learn: a defect found late, a repeated mistake, a method that worked |
| What does not | Facts about the research, which belong in the logs. Rules, which belong in the role file or the protocols. One-off accidents |
| Who writes | The role proposes an entry, and the Coordinator writes it, as the one writer of the records. Proposals come with the leave check at the close of a stage, and at once when a defect is found after a pass |
| Never rewritten | Only the status of an entry changes. A corrected lesson is a new entry that names the one it replaces |
| Kept short | At most 20 active entries per file. At each close of a stage the Coordinator merges duplicates into a new entry and retires stale ones |
| Promotion | A lesson with the scope `team` becomes a request to the team (maintenance design, Section 3). Once a team version that contains it is deployed, the entry is marked `promoted` and leaves the active list |
| Who sees changes | The author, in the list of new, changed and retired lessons at each stage review. The files are not reserved: they reach the default branch with the Coordinator's records pull request |

The fields of an entry:

| Field | Content |
|---|---|
| Id | `L-<role>-<number>`, never reused |
| Date, stage, source | Where the lesson came from: a task, a finding, a review |
| When | The situation in which it applies, so that the role recalls it at the right moment |
| Do | What to do, in one or two sentences |
| Why | What went wrong or what worked, with a reference that can be opened |
| Scope | `project`, if it holds only in this project; `team`, if every project would benefit |
| Status | `active`; `promoted`, with the team version; or `retired`, with a date and a reason |

The template, `templates/lessons.md`, filled in for one entry:

```
---
type: lessons
role: reviewer
updated: 2026-12-15
---

# Lessons: Reviewer

Read the active lessons before you start. A lesson never overrides the role file,
the protocols, the decision rights or the plan; where they disagree, they win.

## Active

### L-reviewer-3 · 2026-12-15 · stage 1 · from S1-T4
When:    reviewing a change to a data loader
Do:      build one day by hand from the raw file and compare it with the loader's
         output, before reading the code
Why:     in S1-T4 a time-zone shift passed every test and was found only by the
         hand-built day (review-2.md, F1)
Scope:   team
Status:  active

## Promoted and retired

### L-reviewer-1 · 2026-12-02 · stage 1 · from S1-T1
...
Status:  retired 2026-12-15, replaced by L-reviewer-3
```

---

## 8. Maintenance

What keeps the records correct after the first week.

| Mechanism | Keeps true | Runs |
|---|---|---|
| The check tool, `team check` | Listed below | By every role before a hand-over; by the Reviewer in every review; later on GitHub at every pull request |
| Generated indexes | `team/INDEX.md`, `math/INDEX.md` and `references/INDEX.md` list what exists, with status. They are written by the tool, never by hand | With the check tool |
| Hooks | Section 4.3 | Before each tool call |
| The close of a stage | Every task is closed; both logs are complete; the entries marked for review are listed for the author; superseded files are in `archive/`; the lessons files are tidied | At gate 3, by the Coordinator, from a checklist in `team-protocol` |
| Deployment status | The deployed files equal the lock; the team's version is known | At the start of a stage; in every review that touches `.claude/` |

What `team check` verifies:

| # | Check |
|---|---|
| 1 | Every role-written file has a complete header, and its id is unique |
| 2 | Every task on the board has its folder, and the folder's state agrees with the board |
| 3 | No task is "passed" without a verdict, and no stage note is "accepted" without an audit |
| 4 | Against the default branch: logs only gained lines at the end, and nothing under `archive/` changed |
| 5 | Against the default branch: every changed file lies inside the brief's `may_write` list and the role's folders |
| 6 | Every table and figure has a provenance file naming its script, the script's commit and the run ids, and those runs exist |
| 7 | Every link from a brief, a note or a card to another record resolves |
| 8 | The deployed files equal the lock |
| 9 | The six checks of the checking protocol, listed in its Section 8 |
| 10 | The four checks of the decision-rights document, listed in its Section 8 |
| 11 | Every lessons file has at most 20 active entries, each with all its fields and a unique id |

Rules of upkeep:

| Rule | Detail |
|---|---|
| Supersede, never overwrite | A replaced file is copied to `archive/` with the date in its name; the new file's header names it |
| Lessons hold ways of working, not facts | A fact belongs in a record. A lesson holds a habit such as "the test suite needs the licence file first" (Section 7.5) |
| A managed file is changed in the team repository | A project never edits a deployed file. An improvement found in a project becomes a change here and reaches the project by an update |
| Ids are never reused | A dropped task keeps its id and its folder |

---

## 9. Deployment

One script, `tools/deploy.py`, puts the team into one project. It uses only Python's standard library.

### 9.1 Commands

| Command | Does |
|---|---|
| `deploy.py plan --project <path>` | Prints every file it would create or change. Changes nothing |
| `deploy.py install --project <path>` | First deployment |
| `deploy.py status --project <path>` | Compares the deployed files with the lock; reports the version and any file changed by hand |
| `deploy.py update --project <path>` | Replaces managed files with the current version. Refuses a file that was changed by hand |
| `deploy.py remove --project <path>` | Removes the managed files and the entries it added. Leaves every record |

### 9.2 What it manages, and what it leaves alone

| Item | Treatment |
|---|---|
| `.claude/agents/<role>.md`, `.claude/skills/team-*/`, `.claude/hooks/team/` | The team's: copied, and replaced at an update |
| `.claude/settings.json` | Shared: only the hook entries and permission rules the script added are ever touched; they are listed in the lock |
| `CLAUDE.md` | Shared: one block between two marker lines; text outside it is never touched |
| `team/project.json`, `team/board.md`, `team/delegations.md`, the plan and log templates | The project's: created only if missing; never overwritten |
| `team/deploy-lock.json` | Written by the script: the team's version, the commit it came from, the date, a checksum of each of the team's files, and the team's entries in the shared files |
| Everything else in the project | Never read and never written |

The script makes no commit, pushes nothing, reads no data and uses no network. The session that runs it puts the result on a branch, and it reaches the project by a pull request like any other change.

### 9.3 The project map

`team/project.json` is the one place where the generic team meets the specific project. The script drafts it by looking for files the project already has; the author approves it.

```json
{
  "paths": {
    "plan": "plan/research-plan.md",
    "decision_log": "plan/decision-log.md",
    "experiment_log": "plan/experiment-log.md",
    "tasks": "team/tasks",
    "math": "math",
    "references": "references",
    "configs": "configs",
    "runs": "runs",
    "results": "results"
  },
  "writes": {
    "coordinator": ["plan/decision-log.md", "plan/experiment-log.md", "team/board.md", "team/changes/**"],
    "developer": ["src/**", "tests/**"],
    "experimenter": ["configs/**"],
    "reviewer": ["tests/checks/**", "team/tasks/*/review-*.md", "results/*/AUDIT.md"],
    "mathematician": ["math/**"],
    "librarian": ["references/**"],
    "analyst": ["results/*/NOTE.md", "results/*/analysis/**"]
  },
  "sealed": [],
  "guarded": ["team/project.json", "team/deploy-lock.json"],
  "commands": {"main_folder_only": [], "never": []},
  "code_skill": "research-engineering-code"
}
```

A role file never names a path. It says "the decision log", and the role looks the path up here.

### 9.4 Why a copy, and not a link or a plugin *(proposed, decision 6)*

| Way | For | Against |
|---|---|---|
| **Copy with a lock** | Checked into the project, so the results can be tied to a team version; works in every worktree and on every machine; frontmatter hooks and tool limits all apply | An update is a step someone must take |
| Link to this repository | Always current | Breaks in worktrees and on other machines; the project's history no longer shows what ran |
| Plugin | One install for all projects | Role files of a plugin ignore their own hooks and permission mode; not checked into the project |

This repository keeps `agents/`, `skills/` and `hooks/` at its top level, which is the layout a plugin needs. Packaging it as a plugin later is therefore a small step, and the natural route to using it across projects.

### 9.5 The first project

The author's experiment repository already has a plan, a decision log and an experiment log with their own protocols. At deployment:

| Point | Treatment |
|---|---|
| Existing files | The project map points `plan`, `decision_log` and `experiment_log` at them. No template is written over them |
| Existing protocols | The protocol at the top of a project's file wins over the team's default |
| The project's hard rules | Become entries of `sealed`, `guarded` and `commands` in the project map |
| Arrival | The project's own plan names the deployment first; the files arrive by a pull request that the author merges |

---

## 10. Layout of this repository

```
agents/            coordinator.md  developer.md  experimenter.md  reviewer.md
                   mathematician.md  librarian.md  analyst.md
skills/
  team-protocol/   SKILL.md, and reference files: handover, records, stage-close, plan-change
  team-coordinate/ SKILL.md
  team-review-*/   SKILL.md each, for code, runs, results, math and card
hooks/             write_guard.py  sealed_guard.py  managed_guard.py  command_guard.py
                   settings-fragment.json
templates/         project.json  board.md  delegations.md  research-plan.md
                   decision-log.md  experiment-log.md  CLAUDE.block.md  pull-request.md
tools/             deploy.py  team_check.py
tests/             tests of the hooks, the check tool and the deployment; a small fixture project
docs/              DESIGN.md (this file)  DESIGN_ZH.md (Chinese version)
                   checking-protocol.md  checking-protocol_ZH.md
                   decision-rights.md  decision-rights_ZH.md
VERSION  CHANGELOG.md  README.md
```

---

## 11. Build order and trial

| Phase | Builds | Done when |
|---|---|---|
| 0 | This design | The author has taken the decisions of Section 12 |
| 1 | Role files, the two skills, the templates | Each role file loads; a brief, a report and a verdict can be written from the templates |
| 2 | Hooks and the check tool, with tests | Every hook refuses its trial case; every check of Section 8 fails on a fixture built to break it |
| 3 | The deployment script, with tests | On the fixture project: `install`, `status`, `update` and `remove` each leave the expected files, and a second `install` changes nothing |
| 4 | Trial on the fixture project | One code chain and one run chain are carried through by the roles. Every item of Section 13 is confirmed or corrected |
| 5 | First deployment | By a pull request into the experiment repository, after its plan names the step |

The fixture project is a small, real experiment with a known answer, so that a wrong result is visible.

---

## 12. Decisions that are yours

| # | Decision | Proposed | Other options |
|---|---|---|---|
| 1 | A seventh role, the Experimenter | **Decided, 28 Nov 2026:** added; its value is judged in real use | — |
| 2 | Who certifies the Analyst's results | **Decided, 28 Nov 2026:** the Reviewer, in its results configuration. The Coordinator decides what the numbers mean for the plan | — |
| 3 | The Analyst's position | **Decided, 28 Nov 2026:** it analyses the results, with data analysis and statistical analysis, to explain, summarise, conclude and compare with the hypotheses. The comparison is a conclusion, not a target | — |
| 4 | Decision classes | **Decided, 28 Nov 2026:** three classes sorted by what a choice changes, four hard limits, and delegations in `team/delegations.md`. The full text is `docs/decision-rights.md` | — |
| 5 | How the roles run | **Decided, 28 Nov 2026:** every role has one session, which works itself. Parallelism is inside the role, through subagents or sub-sessions that the session starts, never through parallel copies of the role | — |
| 6 | How the team reaches a project | A copy with a lock | A link; a plugin |
| 7 | One task, one branch, one pull request, one folder, with the baton rule | As in Section 5.1 | Verdicts as comments on the pull request, outside the repository |
| 8 | One writer for both logs | **Decided, 28 Nov 2026:** the Coordinator. A role sends the entry text and waits for its number before it acts | — |
| 9 | The mathematics plugin `math-proof` | **Decided, 28 Nov 2026:** part of the Reviewer's mathematics configuration. The hand-over carries the command line, and the Reviewer runs it as a separate process | — |
| 10 | A Chinese version of this design | **Decided, 28 Nov 2026:** `docs/DESIGN_ZH.md`, kept in step with this file | — |
| 11 | Role memory and lessons | **Proposed:** lessons files, as in Section 7.5, in place of Claude Code's role memory | No lessons at all, so that every session starts only from its role file and the records |
| 12 | Model and effort per role | **Decided, 28 Nov 2026:** every role starts at the account's default model at the effort `high`, nothing ever runs below its default, defaults are only raised, and only the author changes them. The full design is `docs/models.md`, accepted | — |
| 13 | Changes in this repository | **Decided, 28 Nov 2026:** `main` protected from the start of building, every change by a pull request that the author merges, CI for the team's own tests, and requests from projects filed as issues after the author's approval. The full design is `docs/maintenance.md`, accepted | — |
| 14 | When a role must use a fresh worker for a check | **Decided, 28 Nov 2026:** before every hand-over, as the inner check of the checking protocol | — |

---

## 13. Not verified

Each item rests on documentation or on reasoning. Phase 4 tries each one.

| # | Assumption | If it fails |
|---|---|---|
| 1 | A hook that runs inside a subagent is told the subagent's type | The write guard falls back to the role marker for subagents too |
| 2 | Hooks of the project's settings run inside subagents and in worktree sessions | The check at review becomes the only enforcement there |
| 3 | A role file can preload a skill that is installed at user level | The role file tells the role to load the skill itself |
| 4 | Claude Code's role memory works for a role's session | Not relied on: the team keeps its lessons in files of its own (Section 7.5) |
| 5 | A hook can refuse a subagent of another role's kind, and a subagent started by a subagent | The rules "of the role's own kind" and "one level deep" of Section 5.7 rest on the prompt alone |
| 6 | A subagent in its own worktree can check out a task branch, although the worktree starts from the default branch | The role's session does those pieces itself, one after another |
| 7 | A session started from the desktop app cannot be bound to a role file | Confirmed for the tool this design was written with; if a later version allows it, sessions gain enforced tool limits |
| 8 | Role files of a plugin ignore their own hooks and permission mode | Read in the documentation; matters only for decision 6 |
| 9 | A subagent that builds for hours in its own worktree can be taken up again by its session for the review rounds | Long pieces go to a sub-session of the role |
| 10 | Sessions can be started as the design needs: role sessions by the Coordinator once the author has approved a stage's task list, and sub-sessions by a role's session | Read in the desktop app's own rules, not tried: a session starts only on the author's word or click, and a session woken by another session may only show a card. If that holds, the author clicks once per session |
| 11 | The block in the project's `CLAUDE.md`, which says a role may start workers of its own kind, counts as the author asking for them | A session treats subagents as not asked for and works alone; parallel pieces then need the author's word in that session |
| 12 | The long form of `math-proof` runs unattended as a separate process, as its short form did when it was tried | Only the short form is used |
