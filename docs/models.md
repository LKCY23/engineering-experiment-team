# Models and effort

> **Draft 0.3, 28 Nov 2026, for the author's review. AI-drafted by Claude.**
> Changes since 0.2: nothing ever runs below its default, and the default effort is `high`. A raise of work that a session does itself is carried by a subagent. The command guard refuses commands that set Claude Code's model or effort variables. Draft 0.2 had aligned the design to Claude Code's own settings.
> The complete design for decision 12 of `docs/DESIGN.md`: which model and effort each piece of work runs at, and how that changes as evidence comes in. Nothing here is built yet.
> Section 9 lists the points to confirm.
> The Chinese version is `docs/models_ZH.md`, section for section and table for table.

## 1. The idea

Claude Code has two settings for how a piece of work runs: the model and the effort level. The team uses exactly these two, with Claude Code's own names and values, and sets them only through Claude Code's own mechanisms. A policy file says which model and effort each role and each kind of work uses. Fixed rules raise the effort, and if needed the model, of a single piece of work when the evidence shows that its default is not enough. At the close of each stage the defaults can be raised from what was recorded. Nothing ever runs below its default.

## 2. Claude Code's two settings

| Setting | Values | What they mean, from Claude Code's documentation |
|---|---|---|
| Model | The aliases `haiku`, `sonnet`, `opus`, `fable`, `best`, `opusplan` and `default`; a full model id; for a subagent also `inherit` | `haiku` for simple tasks; `sonnet` for daily coding; `opus` for complex reasoning; `fable` for the hardest and longest-running tasks; `best` is the same as `opus`; `opusplan` uses `opus` in plan mode and `sonnet` to carry the plan out; `default` is the account's own default; `inherit` takes the model of whatever started the subagent |
| Effort | `low`, `medium`, `high`, `xhigh`, `max` | How much the model reasons at each step. `medium` is the default on the current models; `high` suits work where verification matters; `xhigh` reasons deeper at a higher cost; `max` is for hard problems and "is prone to overthinking". A level that a model lacks falls back to the highest level it has below it |

What an alias resolves to depends on the provider. On the Anthropic API, `opus`, `sonnet` and `haiku` are Opus 5.5, Sonnet 5.5 and Haiku 5.5, and `default` is Opus 5.5 on Pro, Max, Team and Enterprise accounts. Claude Code also accepts `sonnet[1m]` and `opus[1m]`, which ask for a one-million-token context. They change nothing on the Anthropic API, because Sonnet 5.5 and Opus 5.5 already have that context, and the team does not use them.

Fast mode is a separate switch: the same model, faster, at a higher price per token. The team never turns it on; it stays the author's choice for a session.

## 3. Where each setting comes from

For a session, in Claude Code's order; the first source that sets a value wins:

| # | Model | Effort |
|---|---|---|
| 1 | `/model` during the session | The environment variable `CLAUDE_CODE_EFFORT_LEVEL` |
| 2 | `--model` at the start | A level picked during the session, with `/effort` or in the `/model` picker |
| 3 | The environment variable `ANTHROPIC_MODEL` | `--effort` at the start |
| 4 | `model` in a settings file | `effortLevel` in a settings file, or the level saved for that model |
| 5 | `ANTHROPIC_DEFAULT_MODEL`, and then the account's default | The model's default level |

For a subagent, in the same way:

| # | Model | Effort |
|---|---|---|
| 1 | The `model` passed when the subagent is started; an alias only | `CLAUDE_CODE_EFFORT_LEVEL` |
| 2 | `model` in its role file, `inherit` included | `effort` in its role file |
| 3 | The environment variable `CLAUDE_CODE_SUBAGENT_MODEL` | The effort of the subagent or the skill that started it |
| 4 | The model of the session or the subagent that started it | The environment variable `CLAUDE_CODE_SUBAGENT_EFFORT` |
| 5 | — | The session's level, if the subagent runs on the session's model |

What follows for the team:

| Consequence | Detail |
|---|---|
| `CLAUDE_CODE_EFFORT_LEVEL` is never set | It would override every effort the team chooses. Deployment never sets it, setting it in the project's settings is a reserved change, and the command guard refuses any command that sets it or any other of Claude Code's model and effort environment variables |
| A role's default lives in its role file | `model` and `effort` in the role file apply to every subagent of that role |
| Raising the model of one piece of work is a documented step | The role passes the alias when it starts that subagent |
| Raising the effort of one piece of work needs a carrier | The documented order has no effort passed at the start. The team uses the effort setting of the tool that starts subagents where it has one, and otherwise a second role file of the same role with the higher effort (Section 8) |
| A role's session takes its model and effort at its start | From the card that proposes it, or from `--model` and `--effort` in a terminal. In the desktop app a session started by another session gets at most the model and effort of the one that started it, so the Coordinator's session sets a ceiling |

## 4. The policy file

`team/models.json` names, for each role and kind of work, a model and an effort, in Claude Code's own values. A value that is missing means that the team sets nothing, and Claude Code's own order applies.

```json
{
  "defaults": {
    "*": {"effort": "high"}
  },
  "ceiling": {"model": "opus", "effort": "xhigh"},
  "escalation": "on"
}
```

The starting policy: every role and every kind of work runs at the account's default model and at the effort `high`. On a Pro, Max, Team or Enterprise account that is Opus 5.5 at `high`. The model's own default effort, `medium`, is not used, because the author rarely works below `high`. The default is a floor: no piece of work ever runs below it.

Later entries use Claude Code's values directly, for example `"reviewer.math": {"model": "opus", "effort": "xhigh"}`. The most specific entry wins.

The ceiling is the highest model and effort that a rule may reach. `max` and `fable` stay above it, for the author alone to choose.

## 5. Escalation rules

Each rule raises one piece of work by one step: first the effort, from `high` to `xhigh`; once the effort is at the ceiling, the model, through `sonnet` and `opus`, where the author has set a default below `opus`. Nothing is raised above the ceiling, and every raise is recorded. Both ladders follow Claude Code's own descriptions of the models and the levels in Section 2. With the starting policy a rule therefore has one step to give: from `high` to `xhigh`.

| # | When | What is raised | For how long | Recorded in |
|---|---|---|---|---|
| E1 | A task gets "changes requested" for the second time | The owner's build and inner check, by one step | The rest of that task | The next report |
| E2 | A defect is found after a pass | The Reviewer's outer check for that kind of work, by one step | The rest of the stage | A log entry |
| E3 | A task is blocked | The Coordinator's diagnosis, by one step | That diagnosis | The log entry of the block |
| E4 | A pull request is reserved under R4 or R6: results on held-out data, or the paper | The inner and the outer check, up to the ceiling | That pull request | The review |
| E5 | A worker stops at its turn limit, or its output is cut off, for the second time | That piece, split into smaller pieces or raised by one step | That piece | The report |

The rules only raise, and nothing ever runs below its default.

A raise applies to a subagent. Work that a session does itself is raised by moving that piece into a subagent of the same role at the raised setting, or by the author's `/effort`.

## 6. Who decides

| Choice | Who | Record |
|---|---|---|
| Applying the defaults and the rules of Section 5 | The role itself | As named in Section 5 |
| Raising a piece of work above its default for another reason | The role, up to the ceiling | A log entry, like a class 2 choice |
| Changing the policy file: defaults, ceiling or rules | The author | The file is reserved, class R1 |
| Setting `model` or `effortLevel` in the project's settings, or any of Claude Code's model and effort environment variables | The author | Reserved, class R1 |
| Changing the model or effort of a running role session, or turning on fast mode | The author | — |

## 7. Records and the stage review

Every report and every review names the model and the effort of each piece of work, in Claude Code's values, and the rule that raised it, if any:

```
Models:   build opus/medium · inner check opus/medium
          round 3: build opus/high, raised by E1
```

At the close of each stage the Coordinator tabulates, per role and kind of work: the tasks, the rounds per task, the defects found after a pass, the blocked tasks and the escalations. From that table it proposes raises of the defaults, as a change to the policy file:

| Evidence in the stage | Proposal |
|---|---|
| The same rule raised the same kind of work more than once | Raise its default by one step |
| Anything else | No change |

The stage review never proposes a lower default. The author decides, and the policy file changes by a reserved pull request; the author may also change any default at any time. The first such review is at the end of the trial.

## 8. Not verified

| # | Assumption | If it fails |
|---|---|---|
| 1 | The tool that starts a subagent accepts an effort, as the tool of the session that wrote this design does, although the documentation's order lists no such step | Each role gets a second role file with a higher effort, for example `reviewer-high` with `effort: high`, and a raise starts that file. It is the same role |
| 2 | A session that the Coordinator proposes in the desktop app can be given a model and an effort at its start | The author sets them with `/model` and `/effort` after the start |
| 3 | The usage of each session can be read for the stage review | The review uses rounds, defects and escalations only |

## 9. Points to confirm

| # | Point | Design | Alternative |
|---|---|---|---|
| M1 | Settings never go below the default | **Decided, 28 Nov 2026:** rules only raise, the stage review proposes only raises, and only the author changes a default | — |
| M2 | The policy file, and the model and effort keys of the project's settings, are reserved, class R1 | As in Section 6 | Not reserved; the Coordinator may change defaults inside a delegation |
| M3 | The five rules, each raising by one step, effort before model | As in Section 5 | Add or remove rules; raise the model first |
| M4 | The ceiling that rules may reach | `opus` and `xhigh`. `max` and `fable` only by the author | A higher or a lower ceiling |
| M5 | The default effort | `high` for every role and kind of work, as the floor | The model's own default, `medium` |
