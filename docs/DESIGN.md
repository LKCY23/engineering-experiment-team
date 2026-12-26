# Engineering Experiment Team: design

> **Version 2.1, 26 Dec 2026. Ordered by the author (D-81). AI-drafted by Claude.**
> Changes since 2.0: a review of code says which routine commands rest on CI or on the report (Section 5.3, D-81). Changes in 2.0: the team reaches a project as a plugin, and no file of it lies in one (Sections 2, 4, 6 to 11 and decision 6). Changes in 1.13: the two modes are called manual and autopilot, and the guard that keeps a role's session from waiting for an answer in autopilot is `autopilot_guard.py` (Sections 3.1, 3.3 and 11.4, D-70). Changes in 1.12: the limit of parallel writing workers holds the moment the author types it, and a raised build is outside it; a worker's end is recorded and never refused (Sections 5.7 and 11.4, D-68). Changes in 1.11: no system sandbox, and what holds instead (Sections 4.3, 5.7 and 11.4; `docs/protection.md`, D-66). Changes in 1.10: the status tool, which shows the author what waits for them, how far each project's plan is and what each role's session does now; its recorder is one more hook (Sections 4.3 and 10; `docs/status.md`, D-49). Changes in 1.9: the life of a worker, from its start to its close, and the scheduling rule that work runs in parallel only where it is necessary (Section 5.7; `docs/decision-log.md`, D-42 and D-43); Claude Code's agent teams are turned off in a project (Sections 4.1 and 4.2; D-44), and Section 4.2 points to the analysis of coordination (`docs/coordination.md`, D-45). Changes in 1.8: a worker has the role of its session, and the worker guard refuses the start of a worker of another role's kind or by a worker (Sections 4.1, 4.3, 5.7 and 11.4; `docs/decision-log.md`, D-37); a writing worker works in the worktree that Claude Code makes for it (Section 5.7, D-38); the trial tried the items of Section 13 (D-40). Changes in 1.7: `check.py --accept-note` (Section 9.2, `docs/decision-log.md`, D-35). Changes in 1.6: the author's word for a hard limit is given in the session that takes the step (Section 3.3, `docs/decision-log.md`, D-33). Changes in 1.5: the types `index` and `check` of Section 7.2 (`docs/decision-log.md`, D-30). Changes in 1.4: `check.py --records` (`docs/decision-log.md`, D-29). Changes in 1.3: Section 4.3 follows `docs/protection.md`: each role's shell commands stay inside its own worktree, and nine `git` commands run outside the sandbox (`docs/decision-log.md`, D-24). Changes in 1.2: Section 4.3 says what holds where a hook does not: Claude Code's sandbox and deny rules, and held-out data kept out of the folder and out of git (`docs/decision-log.md`, D-15). Changes in 1.1: the layout of Section 10 gains `tools/teamlib.py`, the code that the hooks and the tools share (`docs/decision-log.md`, D-1).
> It is built: `README.md` says where it stands, and `CHANGELOG.md` what each release changed.
> Section 12 lists the decisions, all taken on 28 Nov 2026.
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
| 9 | The plugin, and the script that makes a project ready for it |
| 10, 11 | The layout of this repository, the build order and the trial |
| 12, 13 | Your decisions, and what is not verified |

---

## 1. Purpose and principles

The team carries out an experiment plan that the author writes and publishes. It plans the steps, builds and checks the code, runs the experiments, analyses the results and keeps the records. The author decides what the research claims and how it is tested. The team decides how to carry that out.

| # | Principle | What follows from it |
|---|---|---|
| 1 | Fixed roles, each with one duty | Seven role files. Each role has one session. A role does its work in its own session. Parallel work is the exception, turned on for a task only where it is necessary, and it happens inside the role (Section 5.7); there are no parallel copies of a role |
| 2 | Four separations | Deciding is apart from executing. Specifying is apart from implementing. Building is apart from judging. Producing a number is apart from interpreting it, and both are apart from certifying it |
| 3 | Work passes as files | A brief goes in; a pull request, a report and a verdict come out. A message only points to a file |
| 4 | Nobody closes their own work | The owner reports, the Reviewer confirms, the Coordinator closes. GitHub merges once the checks pass, and the author merges what is reserved |
| 5 | Rules that matter are enforced by tools | Tool limits and hooks stop a mistake early; a check of the changed files at review stands behind them |
| 6 | The record outlives the agents | Any role can be started cold and continue from the files alone |
| 7 | The team is generic, the project is specific | Role files name no project. Everything about one project lives in that project |

## 2. Shape: three layers

| Layer | Where | Holds | Changed by |
|---|---|---|---|
| Team package | This repository | Role files, skills, hooks, templates, the tools and the status server | A change here, with a new version number |
| Release | `~/.local/share/engineering-experiment-team/versions/<version>/` | The package at the tag of a release, which Claude Code loads as the plugin `eet` | Nobody: each release has a folder of its own |
| Project content | The project | The research plan, the logs, the task folders, code, data and results | The roles, each by its protocol |

A project holds no file of the team. Which version produced a result is in the commit of each delivery, in its field `Team-Version`.

---

## 3. Roles

Seven roles. Six are from the author's first design. The Experimenter was added on 28 Nov 2026 (decision 1), so that someone owns the runs; its value is judged in real use.

### 3.1 Positioning and boundaries

| Role | Accountable for | Receives | Hands over | Must never |
|---|---|---|---|---|
| **Coordinator** | The task list of each stage; the task board; both logs; the diagnosis when work is blocked; every question to the author | The published plan; reports; verdicts; the author's decisions | Briefs; log entries; change requests with options; the list of work ready to merge | Write code; launch a run; review or certify; merge; take a decision that is the author's, except in autopilot |
| **Developer** | The code and tests of one task, on that task's branch | A brief; a specification or method card where one applies | A pull request and a report | Call its own work done; launch full runs; choose settings; change a test's expected value without a log entry; fetch new data without the author's approval |
| **Experimenter** | Configuration files; the search for settings with an equal budget per method; launching, watching and pulling runs | Merged code; a brief with the run plan | Run records; a run report | Change code; run code that is not merged; repeat or drop a run without a log entry; interpret results |
| **Reviewer** | Whether handed-over work is right: code, run plans, results, mathematics and method cards, each in its own configuration | The brief; the work; the owner's report; the specification | A review with a verdict at every hand-over | Repair what it reviews; review its own work; read the owner's conversation; soften a finding to let a stage close |
| **Mathematician** | What "correct" means: formal statements, derivations, complexity, reference values on small cases, proofs with a status line | A question from the Coordinator; the plan; results that need explaining | A specification or proof, self-checked in its session and then checked by the Reviewer; reference values the Reviewer can test against | Write production code; call a claim proved before the Reviewer has passed it; state a result from the literature as verified |
| **Librarian** | The reference index; one method card per method taken from the literature; answers to literature questions with a source for each statement | A question or a list of references | Cards; answers; a list of points where a source and the plan differ | Sign in to a publisher's site; state anything from memory; change code or the plan |
| **Analyst** | What the results mean: data analysis and statistical analysis of the run records, leading to explanation, summary, conclusions, and a comparison with the author's hypotheses | Pulled results; the experiment-log section; the plan's claims and hypotheses | The stage note with its analysis, conclusions, tables and figures; the analysis scripts | Type a number by hand; leave out a failed run; bend the analysis toward an expected result; change code or run records |

### 3.2 Three points that shape the boundaries

**The Reviewer checks every kind of handed-over work** (decided 28 Nov 2026, decision 2). It works in one configuration per kind: code, run plans, results, mathematics and method cards, each with its own tools and working method. The author's first design had the Coordinator check the Analyst's results. The Coordinator holds the most context and wants the stage to close, so it is the least independent party for that. It still reads every note and review, because it decides what follows from them.

**The Reviewer judges against sources that are not the Developer's.** "Code that runs is not code that is correct" becomes checkable when the Reviewer has something independent to check against:

| Source | Written by | Tells the Reviewer |
|---|---|---|
| The plan's "done when" | The author | What the stage must achieve |
| A specification with reference values | The Mathematician | What the code must compute, with numbers for small cases |
| A method card | The Librarian (or Developer in a vertical baseline task, checked against the source by the Reviewer) | What a method from the literature must match |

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

Four hard limits stand apart from the classes and are never delegated: held-out data, money, what leaves the machine, and the team's own rules. Every role looks up and downloads what is public on its own. In autopilot the Coordinator takes every class 3 decision and logs it for the author's review; the hard limits wait. The author gives the word for one of them in the session that takes the step; a word that another session passes on does not count. Delegations are written in `team/delegations.md` (Section 7), so that "what the Coordinator may settle alone" is a file and not a memory.

---

## 4. Claude Code form of each part

### 4.1 One role, one file

Every role is one file in `agents/`, which the plugin brings as the agent `eet:<role>`. The file holds the role's prompt, its tool limits, its model and its memory setting. The same file is used in three ways:

| Use | How the role file applies | Limits enforced by |
|---|---|---|
| The role's session, and any sub-session it starts | The brief names the role; the session reads the file. From a terminal, `team-status cli-start` starts and binds the sessions | Hooks (Section 4.3) |
| A subagent that the role's session starts | Directly: the file is the subagent's definition | The `tools` field of the file, and the hooks: a subagent has the role of its session |
| Teammate in an agent team (not used: agent teams are off in the team's sessions, because a teammate does not get the skills that its role file preloads; D-44) | The lead names the role file when it creates the teammate | The `tools` field |

### 4.2 How each role runs (decided 28 Nov 2026, decision 5)

Every role has one session, and there are no parallel copies of a role. The session does the role's work itself, including its self-check before handing over. It starts a worker of its own kind for wide reading, and for a parallel piece only where the scheduling rule allows it (Section 5.7). Keep all role sessions of a stage in the same permission mode so direct session messages wake idle sessions automatically.

| Role | Where its session works | Started |
|---|---|---|
| Coordinator | The session the author talks to. Started with the skill `/eet:team-coordinate`, or with `team-status cli-start` | By the author |
| Developer | Its own worktree, on the branch of the task in hand | By the Coordinator, when a stage has code tasks |
| Experimenter | Its own worktree, on the branch of the runs task in hand (task workflow, Section 10) | By the Coordinator, when a stage has runs |
| Reviewer | Its own worktree, on a clean checkout of the branch under review | By the Coordinator, with the first review request |
| Mathematician, Librarian, Analyst | Each in its own worktree, writing only its own folders | By the Coordinator, when first needed |

A role's session starts only when a stage needs it, and is kept for the follow-up work. The author can open any of them and talk to it directly. In the desktop app a session starts only on the author's word or click; the approval of a stage's task list names the sessions that stage needs. Agent teams are not used, and they are off in the team's sessions (D-44): hand-overs here go through files, and a team is not restored when a session resumes. Why the team has one planner, and no shared pool of work that free roles take from, is argued in `docs/coordination.md`.

### 4.3 The other parts

| Part | Form | In this repository | In a session |
|---|---|---|---|
| Procedures and templates: brief, report, verdict, audit, change request, record headers, close of a stage | One skill, `team-protocol`, with reference files loaded on demand | `skills/team-protocol/` | `eet:team-protocol` |
| Turning the main session into the Coordinator | A thin skill, `team-coordinate` | `skills/team-coordinate/` | `eet:team-coordinate` |
| The author's command for the limit of parallel writing workers | A skill that only the author invokes, `team-worker-parallel` (Section 5.7) | `skills/team-worker-parallel/` | `eet:team-worker-parallel` |
| The author's commands for the mode, an approval and an update | Three skills that only the author invokes, `team-mode`, `team-approve` and `team-update`; a hook carries them out (`docs/commands-and-modes.md`) | `skills/team-mode/`, `skills/team-approve/`, `skills/team-update/` | `eet:team-mode`, `eet:team-approve`, `eet:team-update` |
| The Reviewer's configurations, one per kind of work | Five skills: `team-review-code`, `team-review-runs`, `team-review-results`, `team-review-math`, `team-review-card` | `skills/team-review-*/` | `eet:team-review-*` |
| Early enforcement | Hooks that run before a tool call and can refuse it | `hooks/` | The hooks that `hooks/hooks.json` registers |
| Where things live in this project, and who may write where | The project map | `templates/project.json` | `team/project.json`, owned by the project |
| What a role learned about how to work | Lessons files (Section 7.5) | `templates/lessons.md` | `team/lessons/<role>.md` |

The hooks, each a short script:

| Hook | Refuses | How it knows the role |
|---|---|---|
| Write guard | An edit outside the folders the project map gives the role, or outside the `may_write` list of the brief; and a role's edit of a project file outside its own worktrees | The role the session set with `eet role set`, kept under its session id. A subagent has the role and the task of the session that started it, whatever kind it was started as; one of another role's kind is refused |
| Sealed guard | Reading or naming a path the project map lists as sealed | Applies to everyone |
| Managed-file guard | A file of the team's own put into the project, an edit to the project map, or one to a path that the map lists under `guarded` or `sealed` | Applies to everyone |
| Command guard | Commands the project map lists, for example a launch command outside a launch worktree at the pinned commit, or a push to the default branch; and a role's `git` command that changes another role's worktree or the main folder | Role and folder |
| Worker guard | The start of a subagent of another role's kind, and any start from inside a subagent | The session's role |
| Lessons hook | Nothing. It puts the role's lessons into the context after compaction or resume, and into each worker at its start (`docs/learning.md`, Section 9) | The session's role; the worker's type |

The table names the guards and the lessons hook; Section 11.4 lists every hook. A hook is a seat belt against drift. It reads the text of a command before the command runs, so it does not stop a determined shell command, nor one that reaches a file without naming it. The team adds no wall behind it (`docs/protection.md`, D-66). What holds where a hook does not: deny rules, which `setup` writes from the project map, close sealed paths to Claude Code's own tools and to the shell commands it recognises (`docs/deployment.md`, Section 6). Held-out data and credentials stay out of the project's folder and out of git until the author opens them. git itself refuses to take a branch or unsaved work from another worktree. And the check of changed files at review (Section 8) is followed by the required checks of CI and, for a reserved pull request, the author's merge.

---

## 5. Coordination and hand-over

### 5.1 The unit of work

One task is one branch, one pull request and one folder, all under one id.

| Item | Form |
|---|---|
| Id | `S<stage>-T<number>`, for example `S1-T3`. A Reviewer's own check task is `S1-V1` |
| Branch | `s1/t3-<short-name>` |
| Folder | `team/tasks/S1-T3/`, holding `brief.md`, `report-1.md`, `review-1.md` and later rounds (plus optional `inner-1.md` on legacy tasks) |
| Baton | The branch is held by one role at a time, as the board shows. Only the holder pushes |

Because the brief, the code, the report and the verdict travel on one branch, merging the pull request files the whole task in the project's history.

### 5.2 Life of a task

| State | Set by | Meaning |
|---|---|---|
| proposed | Coordinator | On the task list of a stage |
| approved | Author | The stage's list is accepted (gate 1) |
| in progress | Coordinator | The brief has been sent to the owner's session |
| handed over | Owner | The pull request is open and the report is written |
| in review | Owner, or Coordinator | The review request has been sent to the Reviewer's session |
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
Numbers:    yes | no, with a one-line reason
Plan:       version and section this task carries out
Read first: the files named here
Inputs:     specification M-004; method card smith2021 (where they apply)
May write:  the folders named here (also in the header, where tools read it)
Runs on:    where runs and checks execute (required when compute.host is set)
Must not:   what is special to this task; the role's and the project's rules always hold
Done when:  <command> gives <result>; <command> gives <result>
Decisions:  class 1: go on. Class 2: send the entry text, wait for its number, go on.
            Class 3 or a hard limit: stop and send the question.
Hand over:  at the end; one task has one hand-over: a pull request, and report-1.md in this folder
```

**Report**, written by the owner. It holds facts only, with no explanation:

```
First line:  task · state (pull-request link optional)
Done when:   each command as run, with exit status and key lines
Changed:     the folders touched
Decisions:   the entry numbers received
Not done:    what is missing
```

**Review**, written by the Reviewer:

```
First line:  task · pass | changes requested | blocked
Checks run:  each command with its output, run by the Reviewer itself, or for routine code checks shown by CI or the report
Findings:    each with its evidence, what it affects, and a weight
Not checked: what the review did not cover
```

An optional fourth file, `inner-<n>.md`, holds findings on legacy tasks where an inner-check worker was used (Section 5.8).

### 5.4 The standard chains

| Chain | Steps, in order |
|---|---|
| Code | The Coordinator writes the brief (`Numbers: yes` or `no`), and the Reviewer runs the contract check when `Numbers` is `yes`. The Mathematician supplies a minimal specification for the proposed method and claims of the paper; literature baselines default to vertical tasks where the Developer writes any concise card, code and tests together. The Developer builds, checks its own work in its session, and hands over directly to the Reviewer. The Reviewer reviews at diff-driven depth (verifying any method card against its source). GitHub merges, or the author when the pull request is reserved. The Coordinator closes |
| Run | The Coordinator opens the experiment-log section. In a single runs pull request, the Experimenter prepares and commits configurations, confirms `eet check --launch`, launches in its task worktree, pulls the run records, records `run_commit`, and hands over to the Reviewer. The Analyst writes the note. The Reviewer checks the numbers. The Coordinator proposes what follows. The author accepts |
| Mathematics | The Coordinator states the question. The Mathematician writes the item and checks it line by line in its own session. The Reviewer checks it in its mathematics configuration. Reference values become tests. Anything that enters the paper goes to the author |
| Literature | A role asks through the Coordinator. The Librarian answers with a source for each statement, or says that it could not be found |

Routine hand-overs from owner to Reviewer and round-1 "changes requested" returns go directly between their sessions; "pass", round-2 "changes requested" (rule E1), round-3 "blocked", non-empty `Not checked`, disputes, code fixes outside `May write`, and class 2 or 3 choices go to the Coordinator (`docs/workflow-slimming.md`, D-73, D-81). Every message points to files, never conversation history.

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

A role does its work in its own session. A worker is a helper that the session starts for one piece of its own task: a subagent with a fresh context, the role and the task of its session, and one report back to that session. Work runs in parallel only as the last table of this section allows; otherwise the session does it directly.

What a worker is for:

| Use | What the worker does | When |
|---|---|---|
| Reading | Wide reading or searching that would fill the session's context | When the session needs it |
| A parallel piece | Writes one independent piece of the task | The exception: only as the last table of this section allows |
| A raised build | Runs the build at the raised model or effort when rule E1 fires | After a second "changes requested" |

Where a worker works decides what it may do:

| Place | The worker may | Used for |
|---|---|---|
| The session's folder | Read, search and run. It changes no file of the project, only the scratch folder | Reading |
| A worktree of its own, which Claude Code makes when the worker is started with `isolation: "worktree"` | Write and commit, on a branch of its own | A parallel piece, or a raised build: a writing worker |

A worker changes no file in any other worktree, from either place. So two writers never share a folder, and a writing worker is known by where it is, not by what it says.

The life of a worker. Each step is taken at a moment the team can see, and none rests on a name the worker chooses:

| Step | What happens | Held by |
|---|---|---|
| Start | The worker is of the session's own role, or of a kind that is no role; a worker starts no worker. For a writing worker also: the brief allows it, fewer are running than it allows, and the session's own work is committed, new files included, since the worker would not see what is not. Starts are counted one at a time, so that several started in one step cannot all take the last place | The worker guard |
| Birth | A record is written: the session, its role and task, the worker, its worktree and its branch. A writing worker's worktree is put on its branch, `<task branch>-w<n>`, cut from the task's branch, before the worker's first step. The worker is given its rules, written for a worker and with the real names, and its role's lessons | The worker-life hook; the lessons hook |
| Work | The worker has the role and the task of its session, whatever kind it was started as; one of another role's kind is refused. It edits and runs `git` only in its own worktree, and the team's files and the sealed paths are closed to it as they are to a session | Every guard; the deny rules |
| End | The worker's report is saved beside its record: in the app the text of its hand-back, from the command line its last message. What git shows of its worktree is recorded with it: the branch, the last commit, and what is uncommitted. Nothing is refused at a worker's end: what it left uncommitted is for its session to commit there or to discard, and `eet check --workers` prints both ways | The worker-life hook |
| Merge | The session reads the report and merges the worker's branch into the task's branch. `eet check --workers` lists each worker of the session with its state, and prints the commands | The session; the check tool |
| Close | The session removes the worker's worktree, never with force, and its branches. The leave check fails while a worker of the session still has a worktree or a branch that is not merged | The session; the leave check |

What holds throughout:

| Rule | Detail |
|---|---|
| A worker reports to its session | Never to the Coordinator or to another role. Its last message is its whole report. The hand-over is the session's |
| A worker is never more than its session | The same role, the same task, the same rights. Nobody gains a role by being started |
| No crossing of boundaries | A review counts only from the Reviewer's session. An owner's self-check never stands in for it |
| A sub-session is a session | A long piece that the author may want to open and steer runs in a session that the author starts and that sets the role itself. It follows the life of a session, not of a worker, and it is parallel work in the sense of the table below |

When work runs in parallel. This is the team's scheduling rule: no parallel work unless it is necessary.

| Level | What is allowed | Who decides | How the author sees it |
|---|---|---|---|
| 0. In the session | A role holds one task and does it in its own session. This is the default | Nobody has to | — |
| 1. Within the limit | Parallel pieces: up to the limit of writing workers for one task, which the author sets. The team ships with the limit 2 | The Coordinator, in the brief, which names the pieces and the gain. The Reviewer reads that brief in the contract check | In the list of the stage's choices, at the close of the stage |
| 2. Above the limit; a sub-session | More writing workers than the limit; any at all where the limit is 0; a sub-session | The author: by typing a higher limit, or, for a sub-session, with the approval of the stage's task list, which carries the line. A build that rule E1 raised has its one writing worker whatever the limit | Before the work starts |

The Coordinator turns parallel work on for a task only when all three hold: the pieces are independent, with separate folders and none needing another's result; each piece is large beside the cost of starting, merging and closing a worker; and the gain is significant, as with several pieces of the same kind. The limit is the author's setting (`docs/decision-rights.md`, Section 6). The author sets it by typing `/team-worker-parallel <number>` in any session of the project; it is kept in the author's record and holds from the next start of a writing worker. The worker guard reads the limit and the brief at every start of a writing worker, and counts the writing workers of the task that are running. The report names each writing worker, and the learning report counts them for each task beside its rounds and its defects, so that the author can judge at the close of a stage whether the parallel work paid.

### 5.8 Checking

The full text is `docs/checking-protocol.md`, accepted on 28 Nov 2026 and revised in `v0.19.0` (`docs/workflow-slimming.md`, D-73). In short, work passes up to three checks at fixed times.

| Check | When | Who | What comes out |
|---|---|---|---|
| Contract check | Before the work starts, on tasks that can change numbers or claims | The Reviewer's session | The brief, issued with the checks the Reviewer will run |
| Self-check | Before every hand-over | The owner, in its own session | Runs tests, `Done when` and `eet check --task`, reads its own `git diff`, and writes a concise report |
| Outer check | At the hand-over | The Reviewer's session, in the configuration for that kind of work | A review with a verdict, at diff-driven depth |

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

The template is `templates/research-plan.md`. A project that already has a plan keeps it; the Coordinator reports which of these parts it lacks.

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
type: brief | inner | report | review | audit | note | math | check | card | answer | index | change | request | lessons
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
| Task folder | `team/tasks/<id>/` | Brief: Coordinator. Report: owner (plus optional inner check on legacy tasks). Review: Reviewer | Work item | Section 5 | The check tool: complete before "passed" |
| Change request | `team/changes/C-<n>.md` | Coordinator | Work item | Section 6.3 | Author |
| Request to the team | `team/requests/TR-<n>.md` | Coordinator | Work item | When a role proposes a change to the team (maintenance design, Section 3) | Author, at the stage review |
| Lessons | `team/lessons/<role>.md` | Coordinator | Knowledge | At the close of a stage, and when a defect is found after a pass | Author, at the stage review |
| Mathematics item | `math/M-<n>-<name>/` | Mathematician | Knowledge | On a question from the Coordinator | Self-checked by the Mathematician, then the Reviewer; the author for what enters the paper |
| Reference index and cards | `references/index.md`, `references/cards/<key>.md` | Librarian | Knowledge | Before a method from the literature is built | Reviewer, when the method is reviewed |
| Literature answers | `references/answers/Q-<n>.md` | Librarian | Knowledge | On a question | The asking role |
| Configuration | `configs/<experiment>.<ext>` | Experimenter | Machine-written once frozen | Frozen with a hash before the runs that count | Reviewer, in the audit |
| Run record | `runs/<run-id>.json` | The runner, not a role | Machine-written | At launch and at the end of a run | Reviewer, in the audit |
| Tables and figures | `results/<stage>/tables/`, `figures/` | The Analyst's script | Derived | After the runs are pulled | Reviewer: made again in a clean checkout. Beside each lies its provenance, with the checksums `output_sha256` and `script_sha256` |
| Stage note | `results/<stage>/NOTE.md` | Analyst | Knowledge | After the tables | Reviewer |
| Audit | `results/<stage>/AUDIT.md` | Reviewer | Work item | Before any number of the stage is used | Coordinator reads it; the author at gate 3 |
| Superseded files | `archive/<date>_<name>` | Anyone, by copying | Frozen | When a file is replaced | The check tool: nothing under `archive/` changes |

Contents of the three knowledge records:

| Record | Contains |
|---|---|
| Mathematics item | `statement.md`: the claim, the notation, where it is used. `proof.md` or `derivation.md`, ending in a status section: proved, checked numerically, sketched or open. `checks/`: scripts and their output on small cases. `reference-values.json`: numbers for the Reviewer's tests, with how each was computed |
| Method card | The source and how much of it was read. What it defines, with page, section or equation for each item. The settings it reports. What our version must match. What the source leaves open. Where it differs from the plan |
| Stage note | The question. The runs used, by id. The analysis: data and statistics. The explanation. The conclusions, and what cannot be concluded. For each hypothesis: supported, contradicted or not decided. Anomalies. The evidence level of every number |

### 7.4 Ownership

Each folder has one writing role, and the project map states it. The same map feeds the write guard and the check at review, so the stated owner and the enforced owner cannot drift apart.

### 7.5 Lessons

What a role learns about how to work is kept in a lessons file, so that its next session starts with it. The full design is `docs/learning.md`: what a lesson may hold, where it may come from, how it is verified and approved, how its effect is measured, and what the loop can never change.

| Point | Rule |
|---|---|
| Files | One per role, `team/lessons/<role>.md`, and `team/lessons/all.md` for lessons that apply to every role |
| What a lesson does | It only adds a step, a check or a caution. It is never about how work is judged or about the loop and its guards, and never a fact about the research |
| Where it comes from | Only from events that a check other than the owner judged: a finding the Reviewer confirmed, a round sent back and the round that later passed, a defect found after a pass, a blocked task, a repeated escalation |
| Who writes | The role proposes an entry, and the Coordinator verifies its evidence and writes it, as the one writer of the records. The Reviewer verifies the Coordinator's own |
| When it is in effect | As `provisional`, as soon as the Coordinator's records pull request merges. The author approves or rejects it at the stage review |
| Who reads them | Each role when it sets its role for a task and again after compaction, and each of its workers at its start, through `eet role set` and two hooks. Nothing reaches them when the project map turns learning off |
| Claude Code's memory | Not used. Role memory is not relied on (Section 13, assumption 4), and auto memory is off in the team's sessions |
| Who sees changes | The author, at each stage review. The files are not reserved: they reach the default branch with the Coordinator's records pull request |

---

## 8. Maintenance

What keeps the records correct after the first week.

| Mechanism | Keeps true | Runs |
|---|---|---|
| The check tool, `team check` | Listed below | By every role before a hand-over; by the Reviewer in every review; later on GitHub at every pull request |
| Generated indexes | `team/INDEX.md`, `math/INDEX.md` and `references/INDEX.md` list what exists, with status. They are written by the tool, never by hand | With the check tool |
| Hooks | Section 4.3 | Before each tool call |
| The close of a stage | Every task is closed; both logs are complete; the entries marked for review are listed for the author; superseded files are in `archive/`; the lessons are reviewed and the learning report is made (`docs/learning.md`, Sections 6 and 8) | At gate 3, by the Coordinator, from a checklist in `team-protocol` |
| The team's files | The project holds none of them; the team's version is known | At the start of a stage; in every review that touches `.claude/` |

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
| 8 | The project holds none of the team's own files |
| 9 | The six checks of the checking protocol, listed in its Section 8 |
| 10 | The four checks of the decision-rights document, listed in its Section 8 |
| 11 | Every lessons file holds at most 20 entries in effect, each with all its fields, a unique id and cited events that exist (`docs/learning.md`, Section 9) |

Rules of upkeep:

| Rule | Detail |
|---|---|
| Supersede, never overwrite | A replaced file is copied to `archive/` with the date in its name; the new file's header names it |
| Lessons hold ways of working, not facts | A fact belongs in a record. A lesson holds a habit such as "the test suite needs the licence file first" (Section 7.5) |
| A managed file is changed in the team repository | A project holds no file of the team. An improvement found in a project becomes a change here and reaches the project by an update |
| Ids are never reused | A dropped task keeps its id and its folder |

---

## 9. Deployment

The team is a plugin of Claude Code. A release is installed once on a computer, and one script, `tools/deploy.py`, makes a project ready for it. The full design is `docs/deployment.md`, and `docs/plugin.md` says how a session gets the plugin.

### 9.1 Commands

| Command | Does |
|---|---|
| `installed.py install <tag> --repository <owner/name>` | Installs a release beside the others |
| `deploy.py setup --project <path>` | Creates the project's own files that are missing, and the deny rules on the sealed paths |
| `deploy.py status --project <path>` | Reports the release that the project uses, gaps in the project map, a missing deny rule, and any file of the team's own |
| `deploy.py switch --project <path> --to <tag>` | Puts the project on another release, while nobody holds a role there. `/team-update` does both steps |

### 9.2 What it manages, and what it leaves alone

| Item | Treatment |
|---|---|
| The team's roles, skills, hooks and tools | In the release's folder, and in no project |
| `.claude/settings.json` | The project's: a deny rule for a sealed path is added where it is missing, and nothing else is touched |
| `CLAUDE.md` | The project's: never touched |
| `.github/CODEOWNERS` | The project's: in machine-account mode the author writes the owners of the reserved paths into it |
| `team/project.json`, `team/board.md`, `team/delegations.md`, `team/models.json`, `team/lessons/`, the plan and log templates | The project's: created only if missing; never overwritten |
| `.github/workflows/project-ci.yml`, `ci/integrity.py`, `ci/integrity.json` | The project's: created only if missing; never overwritten (`docs/project-ci.md`) |
| Everything else in the project | Never read and never written |

The script makes no commit, pushes nothing, reads no data and uses no network. The session that runs it puts the result on a branch, and it reaches the project by a pull request like any other change.

### 9.3 The project map

`team/project.json` is the one place where the generic team meets the specific project. The script drafts it by looking for files the project already has; the author approves it. Its fields, and an example, are in Section 4 of `docs/deployment.md`.

A role file never names a path. It says "the decision log", and the role looks the path up here.

### 9.4 Why a plugin, and not a copy *(decided, decision 6)*

The team reached its first projects as a copy with a lock, checked into the project. That was changed on 26 Dec 2026 (D-80).

| Way | For | Against |
|---|---|---|
| **Plugin** | Loaded into the sessions that are started as the team, and into no other: ordinary work in the project is held by nothing. One install for all projects, and an update changes no file of a project | A session that is resumed without it has the text of its role and no guard, so each role file says to stop where `eet` is missing. Role files of a plugin ignore their own hooks, so all hooks are the plugin's |
| Copy with a lock | The project's history shows the files that ran; works on every machine | Every session of the project had the team's hooks, the author's own as well, and every update was a pull request in each project |
| Link to this repository | Always current | Breaks in worktrees and on other machines, and no version is fixed |

A version of the team stays whole and unchanged in its folder, so what ran can still be read, by the version that a delivery names.

### 9.5 The first project

The author's experiment repository already has a plan, a decision log and an experiment log with their own protocols. At deployment:

| Point | Treatment |
|---|---|
| Existing files | The project map points `plan`, `decision_log` and `experiment_log` at them. No template is written over them |
| Existing protocols | The protocol at the top of a project's file wins over the team's default |
| The project's hard rules | Become entries of `sealed`, `guarded` and `commands` in the project map |
| Arrival | The project's own plan names the deployment first; the project's own files arrive by a pull request that the author merges |

---

## 10. Layout of this repository

```
.claude-plugin/    plugin.json
bin/               eet
agents/            coordinator.md  developer.md  experimenter.md  reviewer.md
                   mathematician.md  librarian.md  analyst.md
skills/
  team-protocol/   SKILL.md, and reference files: handover, records, pull-request bodies,
                   stage-close, plan-change, closing worktrees
  team-coordinate/ SKILL.md
  team-mode/           SKILL.md
  team-approve/        SKILL.md
  team-update/         SKILL.md
  team-worker-parallel/ SKILL.md
  team-review-*/   SKILL.md each, for code, runs, results, math and card
hooks/             write_guard.py  sealed_guard.py  command_guard.py  worker_guard.py  worker_life.py
                   lessons.py  status_recorder.py  status_bridge.py  author_command.py
                   autopilot_guard.py  session_guard.py  mode_line.py
                   hooks.json
templates/         project.json  board.md  delegations.md  research-plan.md
                   decision-log.md  experiment-log.md  lessons.md  models.json
                   project-ci/
tools/             deploy.py  selfupdate.py  check.py  role.py  bus.py  slots.py  delivery.py  deliver.py  teamlib.py  authorlib.py  installed.py
status/            the status tool: server/ in Python and ui/, the page
author/            the author's command team-dashboard, which the plugin brings as well
tests/             tests of the hooks, the tools and the deployment, with their fixtures
docs/              DESIGN.md and the seven part designs, each with its _ZH version
                   decision-log.md  dependencies.md  coordination.md  status.md  commands-and-modes.md
                   plugin.md  project-ci.md
.github/workflows/ the repository's own CI
VERSION  CHANGELOG.md  README.md
```

---

## 11. Build order and trial

Every part is built as a change under the maintenance design: one issue, one branch, one pull request that the author merges. Sections 11.1, 11.2, 11.5 and 11.6 are the record of the first build, in Nov 2026, when the team was still a copy in the project. What went out with that copy is named in D-80.

### 11.1 The phases

| Phase | Builds | Done when |
|---|---|---|
| 0 | This design, accepted. The branch `design/team-design` merged, and `main` protected with the settings of Section 4 of the maintenance design | The author has merged the design and protected `main` (maintenance design, Section 10) |
| 1 | The repository's scaffolding and the team's text: role files, skills, templates, the settings fragment (Section 11.2) | The repository's CI passes its documents, links, role-files and version checks. Each role file loads in Claude Code. A brief, a report, a review and each kind of pull-request body can be written from the templates |
| 2 | The tools and the hooks, with their tests, and the project's CI workflow (Sections 11.3 and 11.4) | Every hook refuses each of its trial cases and allows each of its allowed ones. Every check fails on a test fixture built to break it. The tests job of the repository's CI is required |
| 3 | The deployment script, with the tests of Section 10 of the deployment design | Cases 1 to 14 pass in CI. The first release is tagged, `v0.1.0` |
| 4 | Trial on the fixture experiment (Section 11.5), deployed from `v0.1.0` | The roles carry the chains of Section 11.5 through to their merges. Every untested item of Section 11.6 is confirmed, or corrected in `docs/decision-log.md` and a new release |
| 5 | First deployment into the experiment repository | Its own plan names the step. The steps of Section 9 of the deployment design are done, and the author has merged the pull request |

Test fixtures and the fixture experiment are different things. The tests of Phases 2 and 3 build small synthetic projects, fresh for each case. The fixture experiment of Phase 4 is a real, small experiment, worked by the roles.

### 11.2 What Phase 1 writes

| Part | Files | Specified in |
|---|---|---|
| Scaffolding | `VERSION` at 0.1.0, `CHANGELOG.md`, `docs/decision-log.md`, `docs/dependencies.md`, and the repository's CI workflow | Maintenance design, Sections 5 to 7 |
| Role files | Seven, under `agents/`: name, description, tools, `effort: high`, and the role's rules | Sections 3 and 4.1; models design, Section 4 |
| Skills | `team-protocol`, `team-coordinate`, `team-mode`, `team-approve`, `team-update` and `team-worker-parallel`; the five Reviewer configurations, `team-review-code`, `team-review-runs`, `team-review-results`, `team-review-math` and `team-review-card` | Section 5; checking protocol, Section 5 |
| Templates | `project.json`, `board.md`, `delegations.md`, `research-plan.md`, `decision-log.md`, `experiment-log.md`, `lessons.md`, `models.json` | Sections 6 and 7; deployment design, Sections 4 and 6; learning design, Section 9 |
| The list of the hooks | `hooks/hooks.json` | `docs/plugin.md`, Section 1 |

### 11.3 The tools, in one list

| Tool and command | Does | Specified in |
|---|---|---|
| `check.py` | The checks of `team check` | Section 8 |
| `eet check --task <id>` | The eight checks of a task | Task workflow, Section 14 |
| `eet check --task <id> --pr-body` | Writes the body of the task's pull request | Task workflow, Section 6 |
| `eet check --workers` | Lists the workers that sessions of a worktree started, what each left, and the commands to merge and close it, or to close an attempt that was given up. With a worker's id: prints the report that the team kept of that worker | Section 5.7 |
| `eet check --leave` | The leave check before a worktree is closed | Task workflow, Section 12.6 |
| `eet check --launch <task id>` | Confirms the runs branch contains the default branch and has a clean committed HEAD ready to launch | Task workflow, Section 10 |
| `eet check --records` | Says whether the branch `records` starts again from the default branch, and prints the commands | Task workflow, Section 8 |
| `eet check --accept-note <stage>` | Sets the note of a stage to accepted, on `records`, once its audit has passed. The pull request that carries it is reserved | Task workflow, Section 13.2 |
| `eet check --reserved-merges <stage>` | Lists the stage's merges that touched a reserved path | Task workflow, Section 13.5 |
| `eet check --lessons <role>` | Prints the lessons in effect, read from the default branch | Learning design, Section 9 |
| `eet check --learning-report` | The measures of learning at the close of a stage; also the table of Section 7 of the models design | Learning design, Section 8 |
| `eet check --request <id> --issue-body` | Prints the issue part of an approved request | Maintenance design, Section 3.5 |
| `eet role set <role> <task id>` | Sets the session's role, through the command guard, and prints its lessons | Task workflow, Section 3 |
| `deploy.py setup`, `switch`, `status` | Make a project ready, put it on a release, and say where it stands; with `--project`, and `--to <tag>` for `switch` | Deployment design, Section 7 |
| `installed.py list`, `install`, `prune` | The releases on this computer | `docs/plugin.md`, Section 2 |

### 11.4 The hooks, in one list

| Hook | Event | Holds | Specified in |
|---|---|---|---|
| `write_guard.py` | PreToolUse, `Edit\|Write` | A role writes only its folders, the brief's `may_write` and its task folder; each file of a task folder only by its writer; lessons and requests only by the Coordinator. A file of the project only in one of its own worktrees. As the managed-file guard: no file of the team's own in the project, and no edit to the project map or the role markers | Section 4.3; task workflow, Section 14; protection, Section 5; learning design, Section 9 |
| `sealed_guard.py` | PreToolUse, `Read\|Bash` | No role reads a sealed path, or names one in a command | Section 4.3; protection, Section 5 |
| `command_guard.py` | PreToolUse, `Bash` | Records a session's role at `eet role set`. Launch commands only in the Experimenter's task worktree at a clean committed HEAD containing the default branch (and with zero unmerged config diff for held-out paths). Pushes only by the holder (or by the owner while a draft pull request has no review), never to the default branch, never forced. No `git` command that changes another role's worktree or the main folder. The refusals of Section 13.4 of the task workflow. On the team repository, only the issue of an approved request. The project's `never` list | Task workflow, Sections 3, 10 and 13.4; protection, Section 5; maintenance design, Section 3.5 |
| `worker_guard.py` | PreToolUse, `Agent\|Task` | A session starts no worker of another role's kind, and a worker starts none. A writing worker is started only where the brief allows it, within the number it names, and from committed work | Section 5.7 |
| `worker_life.py` | SubagentStart; SubagentStop; PreToolUse, `SubagentHandback` | Records a worker at its start, puts a writing worker's worktree on its branch, and gives the worker its rules. At its end it saves the report and what git shows, and refuses nothing. In the desktop app a run ends with the worker's hand-back, so the hook reads the report from that call; from the command line, when the worker stops | Section 5.7 |
| `lessons.py` | SessionStart (`resume`, `compact`); SubagentStart | Puts the role's lessons into the context | Learning design, Section 9 |
| `author_command.py` | UserPromptExpansion, `team-mode\|team-approve\|team-worker-parallel\|team-dashboard\|team-update` | Carries out what the author types: the mode, an approval, the limit of writing workers, the status page, an update. It runs for a command that a person typed, and writes the author's record in the git folder | `docs/commands-and-modes.md` |
| `autopilot_guard.py` | PreToolUse, `AskUserQuestion` and the app's closing box; PermissionRequest | In autopilot, no session of a role waits for an answer | `docs/commands-and-modes.md` |
| `session_guard.py` | PreToolUse, the tools that start, message, schedule and type | No session types a command of the team for the author; no role uses the app's terminal or controls other programs | `docs/commands-and-modes.md` |
| `mode_line.py` | UserPromptSubmit; SessionStart | Tells a role's session the mode in autopilot; the Coordinator what the author typed elsewhere; a session that a command of the team stands inside a message and did not run; a new session that a newer release exists | `docs/commands-and-modes.md` |
| `status_recorder.py` | SessionStart; UserPromptSubmit; PostToolBatch; PermissionRequest; Notification; Stop; StopFailure; SubagentStart; SubagentStop; SessionEnd | Writes down what a session does, for the status tool: a line per event, `transcript_path` index and the session's newest last message, in the project's git folder. It refuses nothing, and writes nothing where the author has not turned the tool on | `docs/status.md` |
| `status_bridge.py` | PreToolUse, `AskUserQuestion\|mcp__ccd_turn__wrap_up`; PermissionRequest | In manual mode, forwards desktop-started permissions and questions to the local status server (`127.0.0.1`) and falls back silently (`exit(0)`) if unreachable, timed out or in autopilot | `docs/status.md` |

### 11.5 The fixture experiment *(decided, decision 15)*

A small, real experiment with a known answer, in a repository of its own, so that a wrong result is visible.

| Point | Decision |
|---|---|
| Question | Does simulated annealing find the optimum of small QUBO instances more often than a greedy baseline, under the same budget of evaluations? |
| Known answer | No instance has more than 20 variables, so each optimum is found exactly by enumeration |
| Why this one | It is close in kind to the experiment repository: a quadratic binary problem and a heuristic solver. It uses none of that repository's code, data or licences, and no quantum hardware |
| Chains it carries | A code chain: the two solvers and the enumerator. A run chain: configuration, clean launch, runs and records in one runs pull request. A results chain: tables, stage note, audit. A mathematics item: the size of the search space and the success rate of random search. A method card: the paper that defines the annealing schedule. One lesson and one request, each through its whole cycle |
| Where it runs | On the author's computer, so that no compute host is needed |

### 11.6 What the trial must confirm

| List | Items |
|---|---|
| This design, Section 13 | 13 |
| Task workflow, Section 13.8 | 4 |
| Models design, Section 8 | 3 |
| Learning design, Section 10 | 4 |

Each item is confirmed, or corrected in `docs/decision-log.md`. A correction that changes one of the team's files is a change of its own, with its issue and its release.

---

## 12. Decisions

| # | Decision | Taken | Other options |
|---|---|---|---|
| 1 | A seventh role, the Experimenter | **Decided, 28 Nov 2026:** added; its value is judged in real use | — |
| 2 | Who certifies the Analyst's results | **Decided, 28 Nov 2026:** the Reviewer, in its results configuration. The Coordinator decides what the numbers mean for the plan | — |
| 3 | The Analyst's position | **Decided, 28 Nov 2026:** it analyses the results, with data analysis and statistical analysis, to explain, summarise, conclude and compare with the hypotheses. The comparison is a conclusion, not a target | — |
| 4 | Decision classes | **Decided, 28 Nov 2026:** three classes sorted by what a choice changes, four hard limits, and delegations in `team/delegations.md`. The full text is `docs/decision-rights.md` | — |
| 5 | How the roles run | **Decided, 28 Nov 2026:** every role has one session, which works itself. Parallelism is inside the role, through subagents or sub-sessions that the session starts, never through parallel copies of the role | — |
| 6 | How the team reaches a project | **Decided, 28 Nov 2026, and changed on 26 Dec 2026 (D-80):** as a plugin of Claude Code, one release beside the other, installed and updated only on the author's word. A project holds none of the team's files. The full design is `docs/deployment.md`, with `docs/plugin.md` | A copy with a lock in each project, as decided first |
| 7 | How one task is kept together, merged and closed | **Decided, 28 Nov 2026:** one task, one branch, one pull request, one folder, with the baton rule; merged through CI, automatically unless reserved; runs pinned to the commit the Reviewer passed. The full design is `docs/task-workflow.md`, accepted | — |
| 8 | One writer for both logs | **Decided, 28 Nov 2026:** the Coordinator. A role sends the entry text and waits for its number before it acts | — |
| 9 | The mathematics plugin `math-proof` | **Decided, 28 Nov 2026:** part of the Reviewer's mathematics configuration. The hand-over carries the command line, and the Reviewer runs it as a separate process | — |
| 10 | A Chinese version of this design | **Decided, 28 Nov 2026:** `docs/DESIGN_ZH.md`, kept in step with this file | — |
| 11 | Role memory and lessons | **Decided, 28 Nov 2026:** lessons files in a bounded learning loop; Claude Code's memory is not used. The full design is `docs/learning.md`, accepted | — |
| 12 | Model and effort per role | **Decided, 28 Nov 2026:** every role starts at the account's default model at the effort `high`, nothing ever runs below its default, defaults are only raised, and only the author changes them. The full design is `docs/models.md`, accepted | — |
| 13 | Changes in this repository | **Decided, 28 Nov 2026:** `main` protected from the start of building, every change by a pull request that the author merges, CI for the team's own tests, and requests from projects filed as issues after the author's approval. The full design is `docs/maintenance.md`, accepted | — |
| 14 | When a role must use a fresh worker for a check | **Decided, 28 Nov 2026:** before every hand-over, as the inner check of the checking protocol | — |
| 15 | The fixture experiment of the trial | **Decided, 28 Nov 2026:** small QUBO instances with at most 20 variables, simulated annealing against a greedy baseline under the same budget, the optimum known by enumeration; in a repository of its own, on the author's computer (Section 11.5) | — |

---

## 13. Not verified

Each item rests on documentation or on reasoning. Phase 4 tries each one.

| # | Assumption | If it fails |
|---|---|---|
| 1 | A hook that runs inside a subagent is told the subagent's type, as the hooks documentation now states | The write guard falls back to the role of the session |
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
| 13 | A session keeps its id after compaction and resume, and the hooks inside a subagent are told the id of the session that started it. The hooks documentation says neither | A session whose id changed sets its role again: the SessionStart hook tells it so when it finds no role. A subagent's write outside the role's folders is still caught by the check of changed files at review |

The trial tried these on 30 Nov 2026; its results, item by item, are in `docs/decision-log.md`, D-40. Two of them changed the team's files. Item 5: a hook can refuse both, and the team now has it, the worker guard (D-37). Item 6: it holds for the worktree that Claude Code makes for a subagent, and not for one the session makes itself (D-38). Item 10 is corrected: a session starts only in a turn that the author began. Item 12 was not tried: the fixture has no mathematics tool.

The life of a worker (Section 5.7) rests on what Claude Code gives a hook at a worker's start and end (`docs/dependencies.md`, entries 66 to 68). Each part was tried on 30 Nov 2026, from the command line and in two sessions of the desktop app (`CHANGELOG.md`, 0.8.0; `docs/decision-log.md`, D-42). Not tried: a worker that is taken up again after its worktree was removed; the limit above 2 and the command `/team-worker-parallel` in a session; Linux.
