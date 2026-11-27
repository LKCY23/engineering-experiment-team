# Models and effort

> **Draft 0.1, 28 Nov 2026, for the author's review. AI-drafted by Claude.**
> The complete design for decision 12 of `docs/DESIGN.md`: which model and effort each piece of work runs at, and how that changes as evidence comes in. Nothing here is built yet.
> Section 9 lists the points to confirm.
> The Chinese version is `docs/models_ZH.md`, section for section and table for table.

## 1. The idea

Every piece of work runs at a tier, and a tier is a model together with an effort level. Each role and each kind of work has a default tier. Fixed rules raise the tier of a single piece of work when the evidence shows that its default is not enough. At the close of each stage the defaults are adjusted from what was recorded. Nothing is lowered automatically.

## 2. What Claude Code allows

| Unit of work | How its model and effort are set | Can they change while it runs? |
|---|---|---|
| A role's session | When the session is started. A session started by another session gets at most the model and the effort of the session that started it | The author can change them in the app at any time |
| A sub-session | The same | The same |
| A subagent | At each start: the role passes a model and an effort. Without them, the role file's `model` and `effort` apply, and without those, the session's | No. Each start is a new choice |

Three consequences for the design:

| Consequence | Detail |
|---|---|
| The Coordinator's session sets a ceiling | The sessions it proposes cannot exceed it. The author therefore runs the Coordinator at the highest tier that any role may need, or starts such a session personally |
| A choice per piece of work is easiest with subagents | A worker or an inner check can run at any tier up to its session's, chosen when it starts |
| The policy must be written as an instruction | Claude Code lets a session set a subagent's effort only when the user or a skill asks for it. The policy is therefore stated in the skill `team-protocol` and in the policy file |

The environment variable `CLAUDE_CODE_EFFORT_LEVEL` overrides any effort in a role file. Deployment never sets it.

## 3. Tiers

| Tier | Meant for |
|---|---|
| `deep` | The hardest reasoning: proofs, the diagnosis of a blocked task, checks where an error is costly |
| `standard` | Ordinary building, checking and analysis |
| `light` | Reading, searching, collecting, watching runs |

The policy file, `team/models.json`, names the model and the effort of each tier. A model is named by its alias (`fable`, `opus`, `sonnet`, `haiku`), by its full id, or as `inherit`, which takes the session's. The effort levels are `low`, `medium`, `high`, `xhigh` and `max`, or `inherit`; which levels exist depends on the model. A new model therefore means one change in one file.

## 4. Defaults

The starting policy, as decided: every role and every kind of work runs at `standard`, and `standard` is the model and the effort of the session. `deep` is the same model at a higher effort. `light` is defined, but no default uses it until a stage review assigns work to it.

```json
{
  "tiers": {
    "deep":     {"model": "inherit", "effort": "high"},
    "standard": {"model": "inherit", "effort": "inherit"},
    "light":    {"model": "haiku",   "effort": "low"}
  },
  "defaults": {"*": "standard"},
  "ceiling": "deep",
  "escalation": "on"
}
```

`defaults` maps a role, or a role and a kind of work, to a tier, for example `"reviewer.math": "deep"` or `"librarian": "light"`. The most specific entry wins.

## 5. Escalation rules

Each rule raises one piece of work to `deep`, never above the ceiling, and the raise is recorded.

| # | When | What is raised | For how long | Recorded in |
|---|---|---|---|---|
| E1 | A task gets "changes requested" for the second time | The owner's build and inner check | The rest of that task | The next report |
| E2 | A defect is found after a pass | The Reviewer's outer check for that kind of work | The rest of the stage | A log entry |
| E3 | A task is blocked | The Coordinator's diagnosis | That diagnosis | The log entry of the block |
| E4 | A pull request is reserved under R4 or R6: results on held-out data, or the paper | The inner and the outer check | That pull request | The review |
| E5 | A worker stops at its turn limit, or its output is cut off, for the second time | That piece, run again or split into smaller pieces | That piece | The report |

The rules only raise. A tier is lowered only at a stage review (Section 7).

## 6. Who decides

| Choice | Who | Record |
|---|---|---|
| Applying the defaults and the rules of Section 5 | The role itself | As named in Section 5 |
| Raising a piece of work above its default for another reason | The role, up to the ceiling | A log entry, like a class 2 choice |
| Changing the policy file: tiers, defaults, ceiling or rules | The author | The file is reserved, class R1 |
| Changing the model or effort of a running role session | The author | — |

## 7. Records and the stage review

Every report and every review names the tier, the model and the effort of each piece of work, and the rule that raised it, if any:

```
Models:   build standard (opus, medium) · inner check standard (opus, medium)
          round 3: build deep (opus, high), raised by E1
```

At the close of each stage the Coordinator tabulates, per role and kind of work: the tasks, the rounds per task, the defects found after a pass, the blocked tasks and the escalations. From that table it proposes changes to the defaults, as a change to the policy file:

| Evidence in the stage | Proposal |
|---|---|
| The same rule raised the same kind of work more than once | Raise its default |
| A kind of work never needed a second round, had no defect found after a pass and no escalation, and runs above `light` | It may be lowered by one tier |
| Anything else | No change |

The author decides, and the policy file changes by a reserved pull request. The first such review is at the end of the trial.

## 8. Not verified

| # | Assumption | If it fails |
|---|---|---|
| 1 | A session that the Coordinator proposes can be given a model and an effort at its start | The author sets them in the app after the start |
| 2 | When the author changes the model or the effort of a running session, the change holds for the rest of that session | The session is restarted at the new tier |
| 3 | A role passes the effort of the policy to a subagent when the skill instructs it to | The role files carry a fixed `effort` per role, and the choice per piece of work is lost |
| 4 | The usage of each session can be read for the stage review | The review uses rounds, defects and escalations only |

## 9. Points to confirm

| # | Point | Design | Alternative |
|---|---|---|---|
| M1 | Rules only raise; a tier is lowered only at a stage review | As in Sections 5 and 7 | Automatic lowering after a quiet stage |
| M2 | The policy file is reserved, class R1 | As in Section 6 | Not reserved; the Coordinator may change defaults inside a delegation |
| M3 | The five escalation rules | As in Section 5 | Add or remove rules |
