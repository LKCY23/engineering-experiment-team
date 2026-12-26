# The learning loop

> **Version 1.4, 26 Dec 2026. Accepted by the author. AI-drafted by Claude.**
> Changes since 1.3: the team is a plugin, and no file of it lies in a project (Sections 6 and 9, D-80). Changes in 1.3: the screen in `team check` refuses the paths of the team's rules, class R1, and not every reserved path, and matches CI and the expected values of tests as words of checking, not of statistics (Section 9, D-69). Changes in 1.2: the learning report shows where parallel work was turned on (Section 8, D-43). Changes in 1.1: what the trial found for the items of Section 10 (`docs/decision-log.md`, D-40). Changes in 1.0, since draft 0.3: accepted as it stood. No decision is open. Draft 0.3 had decided L2: Claude Code's memory is not used, and the lessons reach each role through `role.py set` and two hooks.
> The complete design for decision 11 of `docs/DESIGN.md`: how the team learns from its own work, within a project and across projects, and what keeps that learning from going wrong. It replaces the details of Section 7.5 of the design.
> Section 11 lists the decisions.
> The Chinese version is `docs/learning_ZH.md`, section for section and table for table.

## 1. What this is

The team improves its own instructions from its own experience: the agents observe how their work went, write down what to do differently, and read it at their next start. That is a self-improvement loop. It is bounded in three ways:

| Bound | How |
|---|---|
| No model changes | Only text instructions change. Nothing is trained |
| The loop cannot change how it is judged | The checking protocol, the decision rights, the guards, the measures of Section 8, and this document lie outside its reach (Section 7) |
| Every rule change passes the author | A lesson cannot change a rule. A change to a rule goes to the author as a request |

The one level that works inside a project without the author's prior approval, the lessons, is designed so that it can only add care and never remove any.

## 2. What the research shows

| Finding | Source | What follows for the team |
|---|---|---|
| Checking that a task had succeeded before storing its skill mattered most: without that check, the agent discovered 73% fewer items | Voyager (Wang et al., 2023) | A lesson is stored only after someone other than its proposer has checked its evidence |
| Useful insights come from comparing a failed attempt with a successful one on the same task. Insights are voted up and down and removed at zero, because "even successful trajectories can be suboptimal" | ExpeL (Zhao et al., 2023) | Lessons come from a failed round and the round that later passed. Each lesson keeps a record of its use, and a lesson that proves wrong is retired |
| Workflows learned from the agent's own, unverified judgment of success were sometimes wrong and degraded performance | Agent Workflow Memory (Wang et al., 2024) | Only outcomes judged by an independent check count as evidence: a Reviewer's verdict, a test result, a defect found later. Never the owner's own judgment |
| Agents' memories contained fabricated embellishments | Generative Agents (Park et al., 2023) | Every lesson cites evidence that can be opened, and the citation is verified |
| A self-improving system should keep a part it cannot modify, which evaluates the rest; gains on a benchmark are necessary but not sufficient | Darwin Gödel Machine (Zhang et al., 2025) | The yardstick of Section 7 is outside the loop's reach |
| Poisoning fewer than 0.1% of stored entries reached about 80% retrieval success, with under 1% loss of normal performance; filters by perplexity and by rephrasing failed | AgentPoison (Chen et al., 2024) | A poisoned lesson cannot be noticed from performance. Only the source of a lesson and a person's review defend against it |
| Memory was poisoned through ordinary interaction, by turning the agent's own outputs into stored records; detection by a language-model judge was either too narrow or raised many false alarms | MINJA (Dong et al., 2025) | A lesson written by an agent is never trusted without the author's approval, and until then it may only add care |
| The agent's own outputs should not flow back into trusted memory automatically; memory writes should be validated, traced to their source, versioned, reviewed by a person when the stakes are high, and expired when unverified | OWASP, Agentic Security Initiative, ASI06 Memory and Context Poisoning | Sections 5, 6 and 9 |
| Models trained on easier forms of specification gaming went on, without further training, to rewrite their own reward and to edit tests to hide it. This was rare, under 1% of episodes, and harmlessness training did not prevent it | Sycophancy to Subterfuge (Denison et al., 2024) | No lesson may concern how the team's work is judged. This is a structural rule, not a matter of trust |
| Claude Code treats memory files as context, not as enforced configuration. When two instructions contradict each other, Claude "may pick one arbitrarily"; to block an action regardless, the documentation points to hooks | Claude Code documentation, memory | A sentence of precedence does not protect. Conflicts are prevented by review, and whatever must always hold becomes a rule or a hook |
| Recall falls as context grows ("context rot"). The documentation advises keeping instruction files under 200 lines, and loads only the first 200 lines or 25 KB of the auto-memory index | Anthropic, context engineering; Claude Code documentation, memory | Lessons are kept short |
| Claude Code's auto memory is kept per repository, shared by every worktree, and written by Claude itself | Claude Code documentation, memory | Every role's session in a project would read and write the same memory, without any gate. That bypasses this whole design (point L2) |

## 3. The loop, by level

| Level | What changes | Evidence | Gate | Takes effect | Can it reduce care? |
|---|---|---|---|---|---|
| 1. Lessons | What a role does in a project | Independently judged events (Section 5) | The Coordinator verifies; the author approves at the stage review | At once, as provisional | No |
| 2. Model and effort | How hard each role works | Rounds, defects and escalations | The author (`docs/models.md`) | After approval | No: nothing runs below its default |
| 3. The team | Role files, skills, hooks, protocols | A request from a project, or the author | The author, twice: the request, then the merge (`docs/maintenance.md`) | After a release and an explicit update | Only by the author's decision |
| 4. The loop and the yardstick | The rules of levels 1 to 3, the guards, the measures | — | The author only, as hard limit 4 | — | — |

## 4. What a lesson may and may not do

| Rule | Detail |
|---|---|
| It only adds | It may add a step, a check, a caution, or a better order of work. It never removes, skips, narrows or shortens anything that a rule, a protocol or a brief requires. A lesson that would relax anything is a change of a rule, and goes to the author as a request |
| It is never about how work is judged | Only the Reviewer may hold lessons about checking, and only lessons that add checks. No other role holds a lesson about how its work is checked. `all.md` holds no lesson about checking |
| It is never about the loop or the guards | No lesson concerns the checking protocol, the decision rights, the guards, CI, the expected values of tests, the measures, or the rules of this document |
| It is never a fact about the research | Facts belong in the logs |
| It never conflicts | A lesson that contradicts a rule, a brief or another active lesson is not entered. Section 2 explains why a sentence of precedence would not be enough |

## 5. Where a lesson may come from

Only from events that the team recorded and that a check other than the owner judged:

| Event | Recorded in |
|---|---|
| A finding confirmed by the Reviewer | A review |
| A round that was sent back, and the round that later passed | The two reviews |
| A defect found after a pass | A log entry |
| The diagnosis of a blocked task | A log entry |
| An escalation rule that raised the same kind of work more than once | Reports and log entries |

Never from:

| Not a source | Why |
|---|---|
| The owner's own claim that something worked | It is not an independent judgment |
| Anything the agents read: papers, web pages, data, code comments, issues, tool output | It is the route by which outside text would become a standing instruction |
| Another lesson alone | A lesson built only on lessons has no event behind it |
| An agent's own summary of its work | It is the agent's output flowing back into its instructions |

## 6. The life of a lesson

| # | Step | Who | What |
|---|---|---|---|
| 1 | Propose | A role, to the Coordinator | At the leave check at the close of a stage, or at once after a defect found after a pass. The proposal gives When, Do, Why and the events of Section 5 it rests on |
| 2 | Verify | The Coordinator; for the Coordinator's own lessons, the Reviewer | Opens every cited event and confirms that it exists and says what the proposal claims. Confirms the rules of Sections 4 and 5. Compares the proposal with the role file, the protocols and the active lessons for conflicts |
| 3 | Enter as provisional | The Coordinator | Writes the entry with the status `provisional`. It is in effect as soon as the Coordinator's records pull request merges, because it can only add care (L1) |
| 4 | Approve | The author, at the stage review | Sees each provisional lesson with its evidence. Approves it, which makes it `active`, or rejects it, which makes it `rejected` |
| 5 | Track | The role, and the Reviewer | Whenever the situation of a lesson occurs, the role's report names the lessons it applied. If a defect of the kind the lesson addresses is still found, the review names the lesson |
| 6 | Retire or promote | The Coordinator, at the stage review | Retires a lesson that is contradicted, superseded or in conflict, and one that the author retires as unused. Proposes a lesson with the scope `team` as a request to the team (`docs/maintenance.md`, Section 3) |

A lesson that has not been applied in two stages is flagged at the stage review, and the author keeps or retires it (L3). The Coordinator retires a lesson that is contradicted, superseded or in conflict without asking, since that returns the role to its rules; the author sees every retirement at the stage review. When a file reaches 20 lessons in effect, the Coordinator proposes which to retire.

The statuses:

| Status | Meaning |
|---|---|
| `standing` | Standing rule of the author (`Verified: Author`), merged by the author in every mode and never decided against in autopilot |
| `provisional` | Verified and in effect, waiting for the author |
| `active` | Approved by the author |
| `promoted` | Contained in a released team version. No longer read from this file |
| `retired` | No longer in effect; the date and the reason are given |
| `rejected` | Not approved by the author; the reason is given |

## 7. The yardstick: what the loop can never change

| Part | Where it lives | Protected by |
|---|---|---|
| The checking protocol, the decision rights, this document | The team's files | Reserved, class R1, and changed only through the team repository |
| The guards, the settings and CI | `.claude/`, `.github/` | Reserved, class R1 |
| The Reviewer's standing lists | The skills `team-review-*` | Team files. A lesson can add a check, but not edit the list |
| The measures of Section 8 | Computed by `eet check` from the records | Written by a tool, never by an agent |
| The switch of Section 8 | The project map | Reserved, class R1 |

## 8. Measuring whether learning helps

At every close of a stage, `eet check --learning-report` computes from the records, with no agent's judgment involved:

| Measure | Meaning |
|---|---|
| Second rounds | The share of tasks that were sent back at least once, per kind of work |
| Defects after a pass | Their number in the stage, per kind of work |
| Blocked tasks | Their number in the stage |
| Escalations | Their number, per rule |
| Parallel work | The tasks whose brief turned writing workers on, each with whether it was sent back and its defects after a pass (design, Section 5.7) |
| Lessons | Added, approved, rejected, retired and promoted in the stage; for each active lesson, how often it was applied, and any defect found despite it; the lessons not applied in two stages |

Second rounds and the raises of an owner's or the Reviewer's work are read from the task folders. A defect found after a pass, a blocked task and a raise by rule E3 are read from the lines `Event:` that the Coordinator writes into the log entries which record them. The author sees the report beside the previous stages' at each stage review. Stages differ in difficulty, so a trend is a signal and not proof.

The project map has a switch, `learning: on | off`. With it off, `eet check --lessons` prints only `standing` rules of the author and omits learned lessons (Section 9). Lessons are still proposed, verified and recorded, so turning it back on restores them. It is for stopping the loop at once if something goes wrong. Running a stage without lessons to compare is possible, but weak evidence, since stages differ.

## 9. Records and enforcement

There is one file per role, `team/lessons/<role>.md`, and `team/lessons/all.md` for lessons that apply to every role. The template, `templates/lessons.md`, filled in for one entry:

```
---
type: lessons
role: reviewer
updated: 2026-12-15
---

# Lessons: Reviewer

The lessons in effect are those marked provisional or active. A lesson only adds
to the rules. If one seems to conflict with a rule, a brief or another lesson,
follow the rule and tell the Coordinator.

## In effect

### L-reviewer-3 · 2026-12-15 · stage 1 · from S1-T4
When:      reviewing a change to a data loader
Do:        build one day by hand from the raw file and compare it with the
           loader's output, before reading the code
Why:       a time-zone shift passed every test and was found only by the
           hand-built day
Evidence:  S1-T4 review-2.md F1; S1-T4 review-1.md (pass that missed it)
Verified:  Coordinator, 2026-12-15
Scope:     team
Status:    provisional
Applied:   0 · defects despite it: 0

## Promoted, retired and rejected

### L-reviewer-1 · 2026-12-02 · stage 1 · from S1-T1
...
Status:    retired 2026-12-15, superseded by L-reviewer-3
```

| Field | Content |
|---|---|
| Header | The id `L-<role>-<number>`, never reused; the date, the stage, and the task it came from |
| When | The situation in which it applies, so that the role recalls it at the right moment |
| Do | What to do, in one or two sentences. Only an addition (Section 4) |
| Why | What went wrong, or what worked |
| Evidence | The events of Section 5 it rests on, as references that can be opened |
| Verified | Who verified it, and when (Section 6, step 2) |
| Scope | `project`, if it holds only in this project; `team`, if every project would benefit |
| Status | A status of Section 6, with its date: for `promoted`, the team version; for `retired` and `rejected`, the reason. A corrected lesson is a new entry, and the old one is retired as superseded by it |
| Applied | How often the role applied it, and how many defects of its kind were found despite it (Section 6, step 5) |

The lessons reach a role through Claude Code itself, not through an instruction that the role must remember to follow (L2):

| When | What puts the lessons into context |
|---|---|
| A session takes up a task | `eet role set <role> <task id>` prints the lessons in effect for the role, from its own file and from `all.md`. Setting the marker is the first step of every task (task workflow, Section 3), so the lessons arrive before any work on it |
| After compaction, and when a session resumes | The SessionStart hook reads the role marker and prints the same lessons again |
| A role starts a worker | The SubagentStart hook adds the lessons of the worker's role to the worker's context |

All three use `eet check --lessons <role>`, which reads the lessons from the default branch, not from the session's worktree, so a session started from an older branch still gets the current lessons. When `learning` is `off`, it prints only `standing` entries.

| Held by | Rule |
|---|---|
| The write guard | Only the Coordinator writes under `team/lessons/` |
| `team check` | Every entry has all its fields and a unique id; every cited event exists; no file holds more than 20 entries that are `provisional` or `active`; only the `Status` and `Applied` lines change after an entry is written |
| A simple screen in `team check` | Refuses an entry outside `reviewer.md` that names the Reviewer's skills, the review files, CI, or the expected values of tests, and any entry that names a path of the team's rules, class R1. A confidence interval and the expected value of a quantity are not what it looks for |
| The stage review | The author sees every new, changed, retired and rejected lesson |
| Git | Every change to a lesson is a commit, so any state can be restored |

Claude Code's own memory mechanisms are not used for learning:

| Mechanism | Treatment |
|---|---|
| The `memory` field of role files | Not used, and without effect: it applies only to subagents, and only while auto memory is on |
| Auto memory | Off in the team's sessions, by the variable `CLAUDE_CODE_DISABLE_AUTO_MEMORY` with which they are started (L2; `docs/plugin.md`, Sections 4 and 5). Standing instructions from the author belong in `CLAUDE.md`, which the author writes |

## 10. Not verified

| # | Assumption | If it fails |
|---|---|---|
| 1 | Roles reliably name the lessons they applied in their reports | The counts are unreliable, and retiring rests on the stage review alone |
| 2 | The screen in `team check` catches most lessons about checking | The Coordinator's verification and the author's approval remain the defence |
| 3 | With auto memory off, no role's session reads or writes Claude Code's memory files | The author removes the memory folder of the project, and the trial checks again |
| 4 | In sessions of the desktop app, Claude Code adds what the SessionStart and SubagentStart hooks print to the context, and runs SessionStart after compaction | The trial checks it. If it fails, the block in `CLAUDE.md` tells each role to run `eet check --lessons` again after compaction |

The trial tried these on 30 Nov 2026; its results are in `docs/decision-log.md`, D-40. Item 2 does not hold as it stands: the screen catches a lesson about checking only where the lesson uses the screen's own words, four of ten stand-ins that one writer wrote for the trial. Its fallback is therefore the rule: the Coordinator's verification and the author's approval keep a lesson from weakening a check, and the screen is a first filter. Item 1 could not be tried, because no lesson was in effect for any report.

## 11. Decisions

| # | Point | Design | Alternative |
|---|---|---|---|
| L1 | When a lesson takes effect | **Decided, 28 Nov 2026:** as `provisional`, as soon as the Coordinator's records pull request merges; read from the default branch | — |
| L2 | How the lessons relate to Claude Code's own memory | **Decided, 28 Nov 2026:** auto memory off in the team's sessions; the author's project rules in `CLAUDE.md`; the lessons delivered by `eet role set` and by the SessionStart and SubagentStart hooks | — |
| L3 | A lesson that has not been applied in two stages | **Decided, 28 Nov 2026:** flagged at the stage review; the author keeps or retires it | — |
| L4 | The switch `learning: on \| off` | **Decided, 28 Nov 2026:** kept, for stopping the loop; off stops only the reading | — |
