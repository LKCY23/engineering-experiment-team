# Workflow slimming

> **Draft 1.0, 6 Dec 2026. Specifies the `v0.18.3` bugfix patch and the `v0.19.0` workflow-slimming redesign from Stage 2 of `project tia` (`D-558`, `D-561`, `D-582`, `D-589`, `D-590`, `S2-T4`, `S2-T5`, `S2-T7`, and `S2-T8`).**
> Cross-references: `docs/DESIGN.md`, `docs/checking-protocol.md`, `docs/task-workflow.md`, `docs/field-hardening.md`, `docs/coordination.md`, `docs/commands-and-modes.md`, `docs/maintenance.md`, `docs/deployment.md`, and `docs/decision-log.md`.
> The Chinese version is `docs/workflow-slimming_ZH.md`, section for section and table for table.

## 1. Context, empirical baseline and invariants

### 1.1 Empirical baseline from `project tia`

| Source | Observed measurement or event in `project tia` | Implication for the workflow |
|---|---|---|
| `D-558` | Stage 2 took about 4.4 hours for 4 merged tasks: about 930 lines of code and 1,800 lines of tests against about 52,000 words of records and 43 log entries (2 to 3.5 hours per task from brief to merge) | Process and relay overhead dominate wall-clock time on routine and serial work |
| `S2-T4` (`D-561`) | Before any code was written, the Reviewer's contract check caught that the solver's default tolerance (`1e-4`) would let a brute-force test pass a suboptimal point, and surfaced the open rule for solver limits | The contract check pays off on tasks that change numbers or claims, and must be kept there |
| `S2-T5` | Build 44 min, inner check 14 min, report 20 min, review 24 min (passed in round 1); the inner check caught three semantic gaps (unchecked safety margins, missing reversed-flow test, missing end-to-end test), while writing `report-1.md` alone cost 20 min | Reports must be concise; removing the inner check shifts real test gaps into round 1 review, so round 1 return must be cheap |
| `S2-T7` | Two inner checks took about an hour with fixes, yet both missed that no test told the unbalance limit on line-to-neutral voltages from one on line-to-line voltages; the independent Reviewer found it by swapping the formula in memory. No number was wrong (corrected on 26 Dec 2026, D-81) | Independent cross-role review by method (reference values, re-derivation, a swapped formula), not a second reading by the same role, finds what the tests would let through |
| `S2-T8` (`D-589`, `D-590`) | Faultless stage-check work was blocked at round 4 (`MAX_ROUNDS = 3`) because the brief planned five hand-over points inside one task, forcing PR 60 to close unmerged and carry over to `S2-T15` | One task must have one hand-over; multi-stage checks split into separate small tasks instead of adding checkpoint verdicts |
| `D-582` | Running `/team-deploy settings` while `project tia` still held `0.15.0` added `review-gate` (`0.16.0`+) to branch protection and stalled open `0.15.0` pull requests | `/team-deploy settings` must match the release actually installed on the project's default branch |

### 1.2 Research grounding

| Finding | Primary source | Design consequence |
|---|---|---|
| Self-correction without an executable outside signal is unreliable | Huang et al., ICLR 2024; Kamoi et al., TACL 2024 | Owner self-check relies on tests, `Done when` commands, `check.py --task`, and reading `git diff`, not an extra prose-only critique |
| Same-model copies share blind spots and favour familiar phrasing | Knight & Leveson, IEEE TSE 1986; Panickssery et al., NeurIPS 2024; `docs/checking-protocol.md`, Section 9 | One Reviewer made strong by independent method (reference values, re-derivation) beats running two serial LLM reviews (`inner` + `outer`) |
| Generator self-checks in its own loop before one independent black-box evaluator; upfront sprint contracts align "done" on complex work | Anthropic, *Harness design for long-running application development* (2026); Anthropic, *When to fold subagents into your main agent loop* | Fold routine self-checking back into the owner's session; keep contract checks for number-changing tasks and light review for non-number tasks |
| Low-level checks ("compiles, tests pass") miss objective-level failures | Cemri et al., *Why Do Multi-Agent LLM Systems Fail?* (`MAST`, 2025) | Whenever a diff can alter numbers or claims, the Reviewer checks the scientific objective directly against reference values or independent derivation |
| Central coordination contains error amplification (`4.4x` vs `17.2x`), while serial chains suffer heavy hand-off loss (`39%`–`70%`) | Kim et al., *Towards a Science of Scaling Agent Systems* (2025); `docs/coordination.md` | Keep the Coordinator as the single planner and exception/merge gate, while removing its courier relay on routine round-1 hand-overs; keep `D-43` |
| Small single-purpose changes reviewed quickly outperform multi-checkpoint mega-tasks | Sadowski et al., ICSE-SEIP 2018; Forsgren et al., *Accelerate* (2018) | Enforce one task, one hand-over, without inventing new `checkpoint` verdicts or raising `MAX_ROUNDS` |

### 1.3 Release sequencing and invariants

| Release | Scope | Rule |
|---|---|---|
| `v0.18.3` | Independent bugfix patch: version-aware `/team-deploy settings` (`author/skills/team-deploy/act.py`) and `CHANGELOG.md` `"manual"` typo fix | Ships independently ahead of `v0.19.0`; changes no workflow rule or record format |
| `v0.19.0` | Workflow-slimming update across `tools/check.py`, `agents/`, `skills/`, and paired `docs/` | Ships only after the pre-build sibling-session messaging check in Section 3.3 is verified |

| Invariant | Requirement | Enforced by |
|---|---|---|
| Zero-breakage `/team-update` | Merged historical tasks that carry `inner-<n>.md` continue to pass whole-project `check.py` (including commit order and answer completeness), while new tasks without `inner-<n>.md` pass both `check.py` and `check.py --task` | Optional `inner-<n>.md` handling in `tools/check.py` (`protocol_problems` and `round_order_problems`) |
| Single pipeline, no new schema | No `path: light` header field, no `kind`-based exemption, and no `checkpoint` verdict are added; all tasks share the same state machine and `MAX_ROUNDS = 3` | Unchanged `VERDICTS`, `BOARD_STATES`, and `MAX_ROUNDS` in `tools/teamlib.py` |
| Preserved author policies | `D-43` (no parallel work unless necessary), `R1`/`R4` and `sealed` hard limits, `holder` push guard, and the two-job private-repo CI budget remain unchanged | Unchanged `hooks/write_guard.py`, `hooks/sealed_guard.py`, `hooks/command_guard.py`, and `ci/team-ci.yml` |

## 2. Settled decisions revised and preserved

This specification revises four prior protocol rules for the author's sign-off and preserves all remaining governance rules:

| Item | Current rule and location | Post-change rule in `v0.19.0` |
|---|---|---|
| Checks per task | Three fixed checks on every task: contract check, inner check, outer check (`docs/checking-protocol.md`, Section 9, items 1 and 4) | Every task runs owner in-session self-check plus one Reviewer outer check; the upfront contract check runs on tasks that change numbers or claims, and is skipped on the rest |
| Fresh worker for inner check | Before every hand-over, the owner spawns a fresh worker of its own role to write `inner-<n>.md` (`docs/checking-protocol.md`, Section 9, item 2) | Removed on routine rounds: the owner checks its own work in its session with no fresh worker and no `inner-<n>.md`; a writing worker is spawned only when rule `E1` fires on a second `"changes requested"` |
| Coordinator hand-over relay | Every hand-over passes through the Coordinator, and roles never message each other (`docs/DESIGN.md`, Section 5.4; `skills/team-protocol/SKILL.md`, Section 2) | Routine hand-overs (`Owner -> Reviewer`) and round-1 rework returns (`Reviewer -> Owner`) go directly between sessions by session name; `pass`, round-2 `E1`, round-3 `blocked`, disputes, and class 2/3 choices go to the Coordinator |
| Earlier hand-over points | A long task may name multiple earlier hand-over points on one pull request, sharing the 3-round cap (`docs/task-workflow.md`; `skills/team-coordinate/reference/task-flow.md`, Section 3) | Removed: one task has one hand-over; multi-part work that depends on staggered upstream merges splits into separate small tasks ("Runs, before launch" and "Runs, afterwards" are already separate tasks) |
| Parallelism and hard limits | Parallel work is a justified exception (`D-43`); at most 3 rounds; `R1`/`R4`/`sealed` author-only | Preserved unchanged |

## 3. Post-change architecture and task lifecycle

### 3.1 Collaboration topology

```
                       +-------------------------------------------+
                       |                Author                     |
                       |  Stage gate · Class 3 · R1/R4/hard limits |
                       +---------------------+---------------------+
                                             |
                                             v
+----------------------------------------------------------------------------------+
|                              Coordinator (central hub)                           |
|  Splits single-handover tasks · Sends briefs · Logs real decisions · Merges/E1   |
+-----------+----------------------------------------------------------^-----------+
            | 1. Brief (+ Reviewer session name)                       | 4. Return to hub on:
            |    Contract check iff task changes numbers/claims        |    - verdict: pass
            v                                                          |    - round-2 rework (E1)
+-----------------------------------+     2. Direct review request     |    - round-3 blocked
|   Owner (Developer / Mathematician | ------------------------------> |    - class 2/3 or dispute
|    Experimenter / Analyst / etc.)  |                                 +---+-----------------------+
|  In-session self-check:            | <------------------------------ |     Reviewer (one check)  |
|  pytest + Done when + check.py     |    3. Round-1 changes requested |  Diff-driven review depth |
|  Read own git diff + short report  |       (direct return, no relay) |  Ref values / light pass  |
+-----------------------------------+                                  +---------------------------+
```

### 3.2 Contract check and owner self-check

1. **Brief call on numbers and claims**: Every `brief.md` states in one line whether the task can change experiment numbers or scientific claims, with its reason. When yes, the Coordinator sends the draft brief to the Reviewer for the contract check before dispatching it to the owner; when no (tools that run no method, environment chores, documentation, records, or refactors that alter no output), the Coordinator writes testable `Done when` commands and dispatches the brief directly.
2. **Owner self-check in its own session**: Before handing over, the owner runs the test suite, every `Done when` command, and `python3 .claude/team/check.py --task <id>` in its own session, reads its own `git diff` against the default branch line by line, and commits a concise `report-<n>.md` (listing commands run with exit status and key lines only, changed paths, cited decision IDs, and answers to prior review findings from round 2 on). No fresh worker is started and no `inner-<n>.md` is written.
3. **Planted-fault boundary (`docs/checking-protocol.md`, Section 9, item 6)**: Planting defects in work to test whether a checker catches them remains forbidden. Unit tests inside the test suite that swap a formula or sign in memory and assert that another test catches the fault (mutation-style test assertions) are welcome and encouraged: they guard cheaply against code and tests failing together without adding review rounds.

### 3.3 Direct session addressing, routing table and pre-build check

Role markers under `.git/team-state/roles/` store Claude Code's internal session UUID rather than the session name or `local_...` identifier used by the desktop app to address a session. No `role.py sessions` command or guard change is introduced. Instead:

1. **Session-name passing**: Because the Coordinator starts every role session for the stage, it knows each session's app name (such as `reviewer-s1` or `developer-s1`). The Coordinator writes the Reviewer's session name into each brief dispatch message to the owner, and the owner includes its own session name in the review request sent to the Reviewer.
2. **Pre-build verification gate**: Before implementing `v0.19.0`, verify in Claude Desktop that one role session can send a message directly to a sibling session it did not start and wake that sibling session when idle. If the desktop host delivers and wakes sibling sessions as expected, direct routing ships as specified below; if the host restricts wake-up to parent-started sessions, hand-over messages fall back to a one-line Coordinator pass-through with zero summary or log entry.
3. **Exact post-review routing**:

| Review outcome | Who the Reviewer messages | Why |
|---|---|---|
| `verdict: pass` (with empty `Not checked`) | Coordinator | Coordinator enables `--auto --squash` merge (or lists reserved PRs under `For the author`), closes worktrees, updates `board.md`, and dispatches waiting tasks |
| Non-empty `Not checked` or unresolved contract dispute | Coordinator | Only the Coordinator may accept `Not checked` in writing with a log entry or settle a contract dispute |
| Round 1 `verdict: changes requested` | Owner directly (using the owner's session name from the review request) | Needs neither `brief-2.md` nor a board change (`check_board` and the dashboard already read task state ahead of `board.md` from the task folder), saving two Coordinator relays |
| Round 2 `verdict: changes requested` | Coordinator | Triggers rule `E1`: Coordinator issues `brief-2.md` with `workers: 1` (`Parallel: rule E1`) together with the verdict |
| Round 3 without `pass` (`blocked`) or any class 2/3 question | Coordinator | Task is `blocked` after 3 rounds (`MAX_ROUNDS = 3`) or requires decision logging / author escalation |

### 3.4 Diff-driven Reviewer depth and anti-bloat logging

1. **Reviewer depth follows the `git diff`, never the brief's label alone**: Regardless of what `brief.md` stated, the Reviewer inspects `git diff` against the default branch first. Whenever the diff can alter numbers, model behaviour, data selection, or claims (for example, a `code` task touching a data loader, metric, or solver wrapper), or for `code` the cost of a hot path (D-81), the Reviewer runs the full check against `reference-values.json`, published cases, or an independent calculation. Only when the diff can alter none of these does the Reviewer take the light pass (contract commands, folder bounds and green CI; for `code`, by reading the diff, CI and the output that the report quotes, with nothing run, D-81).
2. **Decision-log discipline**: The Coordinator writes decision-log entries only for choices that can change numbers, claims, interfaces, or the plan, plus class 2/3 authorizations and learning `Event` markers (`defect after pass`, `blocked`, `escalation E3`). Routine task dispatches, hand-overs, verdicts, merges, and wording-only brief fixes stay on `board.md` and in the task folder.

## 4. How we measure whether `v0.19.0` worked

Against the `D-558` Stage 2 baseline (2 to 3.5 hours per task; ~52,000 words of records for ~930 lines of code), evaluate `v0.19.0` on the first tasks of the next stage after upgrade using four metrics:

| Metric | Baseline (`D-558`) | What to measure and expect under `v0.19.0` |
|---|---|---|
| Wall-clock time from brief to `pass` | 2 to 3.5 hours per task | Timestamps in `.git/team-status/events.jsonl` and git commits; expected to drop substantially on both light and full tasks |
| Rounds per task | 1 to 3 rounds (plus inner-check loops inside round 1) | Count of `review-<n>.md` files; first-round `changes requested` is expected to rise initially as the Reviewer absorbs test gaps formerly caught by the inner check, kept cheap by direct round-1 return |
| Record volume vs code change | ~52,000 words of records for ~930 lines of code | Total words across `team/tasks/<id>/` and new decision-log entries per merged task |
| Post-`pass` escaped defects | Tracked via `Event: defect after pass, <id>` | Must remain at zero or no higher than baseline; this already-logged protocol metric is the safety valve for removing the fresh-worker inner check |

## 5. Implementation packages and affected modules

### 5.1 Package 1: `v0.18.3` bugfix patch (independent PR)

| File | Change |
|---|---|
| `author/skills/team-deploy/act.py` | In `settings_differences()` and `settings()`, check `project.installed`: require `review-gate` only on fresh installs or when `project.installed >= 0.16.0`; when `< 0.16.0`, require only `tests` and `team-check` and print a note to run `/team-update` first |
| `CHANGELOG.md` | Fix the `0.16.0` entry typo naming `"request_filing": "author"` so it accurately states `"request_filing": "manual"` (matching `tools/check.py` and `skills/team-coordinate/reference/lessons-and-requests.md`) |
| `tests/author/test_team_deploy_act.py` | Add regression test verifying `/team-deploy settings` on a `0.15.0` project does not require `review-gate`, while `>= 0.16.0` requires all three checks |
| `VERSION`, `pyproject.toml`, `uv.lock` | Bump version from `0.18.2` to `0.18.3` |

### 5.2 Package 2: `v0.19.0` workflow-slimming update (after pre-build check)

| Layer | Files | Change |
|---|---|---|
| Python check tool | `tools/check.py` | Make `inner-<n>.md` optional in `protocol_problems()`, `round_order_problems()`, and `TASK_CHECKS[4]`; keep order and answer validation whenever `inner-<n>.md` is present on historical or `E1` tasks |
| Role definitions | `agents/coordinator.md`, `agents/reviewer.md`, `agents/developer.md`, `agents/mathematician.md`, `agents/experimenter.md`, `agents/analyst.md`, `agents/librarian.md` | Update contract-check condition, in-session owner self-check, session-name direct hand-over and round-1 return, diff-driven Reviewer depth, planted-fault vs unit-test mutation wording, one-task-one-handover rule, and anti-bloat logging |
| Protocol & review skills | `skills/team-protocol/SKILL.md`, `skills/team-protocol/reference/handover.md`, `skills/team-coordinate/SKILL.md`, `skills/team-coordinate/reference/stage-start.md`, `skills/team-coordinate/reference/task-flow.md`, `skills/team-coordinate/reference/decisions.md`, `skills/team-coordinate/reference/autopilot.md`, `skills/team-review-code/SKILL.md`, `skills/team-review-runs/SKILL.md`, `skills/team-review-results/SKILL.md`, `skills/team-review-math/SKILL.md`, `skills/team-review-card/SKILL.md` | Remove mandatory `inner-<n>.md` / `check-<n>.md` and multi-handover guidance; align concise `report-<n>.md` template, direct round-1 routing, and diff-driven Reviewer checks |
| Specification docs | `docs/DESIGN.md`, `docs/DESIGN_ZH.md`, `docs/checking-protocol.md`, `docs/checking-protocol_ZH.md`, `docs/task-workflow.md`, `docs/task-workflow_ZH.md`, `docs/decision-log.md` (`D-73`), `CHANGELOG.md`, `VERSION`, `pyproject.toml`, `uv.lock` | Sync normative specifications line-for-line in English and Chinese; record `D-73` |
| Offline test suite | `tests/tools/test_check_task.py`, `tests/tools/test_check_project.py`, `tests/skills/`, `tests/repo/` | Test round order and protocol checks both without `inner-<n>.md` (new tasks) and with `inner-<n>.md` (historical tasks), plus full skill-example and bilingual-doc parity |
| Project-side cleanup (`project tia`) | `CLAUDE.md` in `project tia` (author's action after `/team-update` to `0.19.0`) | Remove the temporary `D-558` (PR 59) lighter-path paragraph in `project tia` so project instructions do not overlap with `0.19.0` |
