# Field hardening

> **Draft 1.0, 5 Dec 2026. Specifies the `v0.16.0` field-hardening release from Stages 1 and 2 of the first live research project (`project tia` on `v0.15.0`: `TR-1` to `TR-6`, issues `#102` to `#107`, and log entries `D-371`, `D-462` to `D-464`, `D-507`, `D-511` to `D-512`, `D-566`, `D-573`, `D-574`).**
> Sequenced ahead of the 1.0 interactive status control plane (`docs/status.md`, scheduled for `v0.17.0`) so active projects and the control plane rest on a clean protocol baseline. Cross-references: `docs/DESIGN.md`, `docs/commands-and-modes.md`, `docs/task-workflow.md`, `docs/checking-protocol.md`, `docs/maintenance.md`, `docs/deployment.md`, and `docs/decision-log.md`.
> The Chinese version is `docs/field-hardening_ZH.md`, section for section and table for table.

## 1. Context, release order and invariants

### 1.1 Release sequencing

| Release | Scope | Branch and repository state |
|---|---|---|
| `v0.15.0` | Current deployed baseline on `main`, running in `project tia` | Released tag `v0.15.0`; `docs/status.md` 1.0 draft changes are parked on `draft/status-1.0` before `v0.16.0` implementation starts |
| `v0.16.0` | This field-hardening specification: four faults (`F-1` to `F-4`) and four workflow and governance improvements (`I-1` to `I-4`) clustered into four mechanism groups (`C1` to `C4`) | Built on `main` through issue branches, verified offline by `uv run pytest`, and rolled out to active projects via `/team-update` |
| `v0.17.0` | Interactive status control plane (`docs/status.md`, milestones `M1` to `M6`), including `--reach public` verification on Mac mini | Resumes from `draft/status-1.0` rebased onto `v0.16.0` |

### 1.2 Inventory of field findings

| ID | Kind | Source | Cluster | Observed symptom in `project tia` | Root cause |
|---|---|---|---|---|---|
| `F-1` | `fault` | `D-573` | `C1` | Typing `/team-mode autopilot work until 1:00` fell into `unread: True` instead of setting `end`, and later `mode-reading --end` left `caffeinate -i` running with no timeout | `plain_end()` in `tools/authorlib.py` uses strict `fullmatch` without leading verbs; `hooks/command_guard.py` never refreshes `caffeinate` when `--end` is resolved |
| `F-2` | `fault` | `#106`, `TR-4`, `D-511` to `D-512` | `C1` | A `role.py mode-reading` call refused by Claude Code's host permission prompt still mutated `mode.json` and blocked any corrected retry | `hooks/command_guard.py` executes `call.actions` inside `PreToolUse`, before the host permission check runs |
| `F-3` | `fault` | `#107`, `TR-5`, `D-566` | `C2` | Reviews writing `F1 · blocks` on one line yielded zero parsed findings, letting answer checks and `changes requested` verdicts pass vacuously | `_FINDING_ID` in `tools/teamlib.py` matches standalone `F<n>` lines only, and `tools/check.py` accepts `changes requested` with empty `findings()` |
| `F-4` | `fault` | `#103`, `TR-2`, `D-462` to `D-464` | `C3` | Reviewer-owned check task `S1-V1` was refused its own `brief.md` and could never pass `merge_gate`, forcing the task to be dropped | Protocol texts promise `S<stage>-V<number>` tasks while `hooks/write_guard.py` forbids the Reviewer from writing `OWNER_FILES` and `merge_gate` forbids self-review |
| `I-1` | `improvement` | Author review of `TR-4`, `TR-5` | `C4` | Non-blocking `TR-*` drafts sat on per-project `board.md` waiting for per-item author approval instead of landing in the team repository's issue list | `check.py --request` requires `status: approved` even when `team_repository` is private and `screen_issue()` already runs mechanical de-identification |
| `I-2` | `improvement` | `#105`, `TR-6`, `D-574` | `C2` | Every commit pushed on an in-progress or draft task PR showed a failing red `team-check` status, hiding real record faults behind normal pre-review work | `check.py --ci` bundles record checks and `merge_gate` into a single pass/fail exit code in `ci/team-ci.yml` |
| `I-3` | `improvement` | `#104`, `TR-3`, `D-507` | `C2` | Missing project checks, malformed `Inner check` lines, a branch behind `main`, or red PR `tests` were caught only after an irreversible `pass`, dropping tasks (`S1-T9`, `S1-T16`) | `check.py --task <id>` runs only the eight task checks and skips project checks, `Inner check` line validation, `default_ref()` ancestry, and PR `tests` checks |
| `I-4` | `improvement` | `#102`, `TR-1`, `D-371` | `C1` | In `manual` mode every PR touching a `reserved` path (such as routine `R2` settings) blocked on the author's manual merge even with a passing review and green CI | `hooks/command_guard.py` (`check_merge`) allows reserved merges only under autopilot rule `A3`, with no standing per-class permission in `manual` mode |

### 1.3 Backward-compatibility and safety invariants

| Invariant | Requirement | Enforced by |
|---|---|---|
| Zero-breakage `/team-update` | `tools/selfupdate.py` runs `prove()` (`check.py`) against the existing default branch of active `v0.15.0` projects. Historical merged `F1 · blocks` reviews and historical dropped `S1-V1` folders must continue to pass whole-project checks | `tools/teamlib.py` tolerant finding parsing and `TASK_ID` retention; active-only strict format checks in `tools/check.py` |
| Private-repo CI minute budget | `ci/team-ci.yml` must remain at two jobs (`tests` and `team-check`) with no extra Actions job, preserving the private-repository billing discipline settled in `#66` | Single `team-check` job emitting the `review-gate` commit status via `statuses: write` |
| Non-delegable hard limits | Classes in `NEVER_AUTOPILOT` (`R1`, `R4`), `sealed` paths, `autopilot.wait` paths, `delegations` activation, `records` plan changes in `manual` mode, and `records` stage-note acceptance remain author-only under every standing reserved word | Dual checks in `hooks/author_command.py` and `hooks/command_guard.py` |
| Offline laptop testing | Every automated test in `uv run pytest` runs offline in `tmp_path` with fake `gh` scripts and never invokes live `claude` CLI sessions on the author's MacBook | `tests/hooks/`, `tests/tools/`, `tests/deploy/`, `tests/repo/` |

## 2. Architectural clustering: problems, mechanisms and components

Each finding maps to one of four orthogonal clusters so that coupled code paths and state files are designed and modified once without cross-cluster churn:

| Cluster | Items | Core mechanism | Primary code components | Part-design documents to sync |
|---|---|---|---|---|
| `C1`: Author commands, mode state and standing authority | `F-1`, `F-2`, `I-4` | Author intent parsing -> `.git/team-state/author/` state machine -> two-phase commit via `role.py` -> `check_merge` audit and gate | `tools/authorlib.py`, `hooks/author_command.py`, `hooks/command_guard.py`, `tools/role.py`, `hooks/mode_line.py`, `skills/team-mode/SKILL.md` | `docs/commands-and-modes.md`, `skills/team-coordinate/reference/task-flow.md`, `skills/team-coordinate/reference/autopilot.md` |
| `C2`: Record parsing, hand-over checks and split CI gate | `F-3`, `I-3`, `I-2` | Record parser -> local `--task` hand-over and `pass` gate -> remote `team-check` plus `review-gate` commit status and branch protection | `tools/teamlib.py`, `tools/check.py`, `ci/team-ci.yml`, `hooks/author_command.py`, `author/skills/team-deploy/act.py`, `tools/selfupdate.py` | `docs/task-workflow.md`, `docs/checking-protocol.md`, `agents/*.md`, `skills/team-review-*/SKILL.md`, `skills/team-protocol/reference/handover.md`, `skills/team-protocol/reference/pull-requests.md` |
| `C3`: Role ownership boundary | `F-4` | Separation of duties between Owner (`OWNER_FILES`) and Reviewer (`REVIEW_FILES`) | `hooks/write_guard.py`, `tools/teamlib.py`, `tools/check.py`, `skills/team-coordinate/reference/stage-start.md`, `agents/reviewer.md` | `docs/DESIGN.md`, `docs/task-workflow.md` |
| `C4`: Cross-repo feedback pipeline | `I-1` | Local de-identification screen (`screen_issue()`) -> controlled one-shot `gh issue create` into `team_repository` | `templates/project.json`, `tools/teamlib.py`, `tools/check.py`, `hooks/command_guard.py`, `skills/team-coordinate/reference/lessons-and-requests.md` | `docs/maintenance.md`, `docs/deployment.md` |

## 3. Cluster C1: Author commands, two-phase state commit and standing reserved merges

### 3.1 `F-1`: Natural time phrases and `caffeinate` timeout synchronization

1. **Time-phrase parsing (`tools/authorlib.py`)**: Before running `_FOR`, `_STAGE`, and `_CLOCK` against the words following `/team-mode autopilot`, strip common leading action phrases such as `work`, `run`, `go`, `keep going`, and `continue` (case-insensitive) as well as equivalent Chinese phrasing before a clock time, duration, or stage bound. Phrases such as `work until 1:00`, `run for 4h`, and `continue through stage 2` resolve directly into `end` or `last_stage` without setting `unread: True`. Words that carry genuine extra constraints (such as task bars, rule overrides, or watch instructions) still set `unread: True` for Coordinator reading.
2. **Shared `stay_awake(root, end)` helper (`tools/authorlib.py`)**: Move `caffeinate` management from `hooks/author_command.py` into `tools/authorlib.py`, storing the active PID in `.git/team-state/author/caffeinate.pid`. Whenever a new `end` timestamp is established — either directly by `/team-mode autopilot` in `hooks/author_command.py` or later when `tools/role.py mode-reading --end ...` commits a resolved reading — terminate any previously tracked `caffeinate` process and spawn `caffeinate -i -t <remaining_seconds>` (clamped to a positive integer). Switching back to `manual` terminates any tracked `caffeinate` process cleanly.

### 3.2 `F-2`: Two-phase state commit between `command_guard.py` and `role.py`

In Claude Code, `PreToolUse` runs before the host permission check. Performing `call.actions` inside `hooks/command_guard.py` causes a host-refused Bash call to leave permanent state behind (`TR-4`). Cluster `C1` replaces direct `PreToolUse` mutation with a two-phase commit:

```
PreToolUse (hooks/command_guard.py)       Host permission check       Bash execution (tools/role.py)
-----------------------------------       ---------------------       ------------------------------
1. Validate role, session, and args  -->  2. Allow or refuse     -->  3. Verify fresh pending envelope
   Write pending-<kind>-<sid>.json           (if refused: stop;          Atomically commit state + stay_awake()
   Do NOT modify mode.json / records          mode.json untouched)       Delete pending file; exit 0
```

| Detail | Contract |
|---|---|
| Covered commands | `role.py mode-reading`, `role.py decided`, and `role.py approval-reading` |
| Pending envelope path | `.git/team-state/author/pending-<kind>-<session_id>.json`, containing `kind`, `session`, `created`, exact normalized `argv`, and validated `payload` |
| Freshness window | `FRESH_SECONDS = 120`; `tools/role.py` refuses expired or mismatched envelopes with exit code `2` and `NOT_RECORDED` |
| Commit atomicity | `tools/role.py` reads the matching pending file, writes `mode.json` (clearing `unread` and refreshing `stay_awake` when `end` is set), appends to `decided`, or stores the approval reading, then removes the pending envelope |
| Refusal safety | If the host permission prompt refuses the command, `tools/role.py` never runs, `mode.json` retains `unread: True`, and the Coordinator can immediately issue a corrected `role.py` command |

### 3.3 `I-4`: Standing author word for reserved pull requests in `manual` mode

1. **Author command interface (`hooks/author_command.py`, `skills/team-mode/SKILL.md`)**:
   - `/team-mode allow-reserved <class...>` grants the Coordinator standing permission in `manual` mode to auto-merge reserved pull requests whose changed reserved paths all fall within the named classes (for example `R2`).
   - `/team-mode clear-reserved [<class...>]` revokes the named classes, or all standing reserved classes when called with no arguments.
   - Stored under `allowed_reserved` (sorted list of class names) in `mode.json`, independent of switching between `manual` and `autopilot`, and displayed by `hooks/mode_line.py` whenever non-empty.
2. **Hard exclusions**: Both `hooks/author_command.py` (when the author types `allow-reserved`) and `hooks/command_guard.py` (at merge time) refuse any class in `NEVER_AUTOPILOT` (`R1`, `R4`). At merge time, `check_merge` also continues to refuse PRs that touch `sealed` paths, `autopilot.wait` paths, `delegations` changes beyond a proposal or withdrawal, `records` stage-note acceptance, or a `records` pull request that changes `paths.plan` (`teamlib.is_the_plan`) while in `manual` mode.
3. **Merge enforcement and audit (`hooks/command_guard.py`)**: In `manual` mode, if every reserved file in a PR belongs exclusively to classes in `allowed_reserved` and none hits a hard exclusion, `check_merge` allows `gh pr merge <number> --auto --squash --match-head-commit <headRefOid>` (requiring `--match-head-commit` equal to `headRefOid`) and records an audit entry through `authorlib.decided` for the author's later review, matching the traceability contract of autopilot rule `A3`.

## 4. Cluster C2: Record parsing, hand-over verification and split CI merge gate

### 4.1 `F-3`: Finding header parsing and active-task format enforcement

1. **Tolerant parser (`tools/teamlib.py`)**: Extend `findings(body)` so that in addition to the canonical standalone line `F<n>`, it also recognizes inline headers of the form `F<n> · <weight>` or `F<n> - <weight>` (recording `"inline_header": True` and populating `"weight"` from the inline label when no separate `Weight:` field is present). Historical merged tasks in `project tia` (`S2-T1` to `S2-T3`) are therefore parsed accurately and continue to pass whole-project `check.py` during `/team-update`.
2. **Strict active-task enforcement (`tools/check.py`)**:
   - In `task_checks`, fail if a review record has `verdict: changes requested` and `findings(body)` is empty.
   - In `task_checks` (for active, non-merged tasks checked via `--task <id>` and `--ci`), fail if any finding in an inner check or review used `inline_header`, or if the body contains a line starting with `F<n>` followed by extra text that does not match the canonical standalone `F<n>` form from `skills/team-protocol/reference/handover.md`, Section 3.

### 4.2 `I-3`: Hand-over and `pass` checks in `check.py --task`

To eliminate recurring project lessons (`L-all-2`, `L-reviewer-4`) and prevent task-dropping defects after an irreversible `pass`, extend `check.py --task <id>` in `tools/check.py` with four checks:

| Addition | What it verifies | Failure condition |
|---|---|---|
| Project checks | Runs `team_check(project)` alongside the eight task checks | Any project-level record or protocol check fails on the branch |
| `Inner check` answer form | Validates every non-empty line in a report's `Inner check` field | Any line does not begin with `F<n> fixed in <commit>` or `F<n> open: <why>` |
| Default-branch freshness | Checks `git merge-base --is-ancestor <default_ref> HEAD` | Branch is behind `default_ref()` (after the latest local fetch) |
| PR `tests` status | Unless `--offline` is passed or no open PR exists for the task branch, inspects `gh pr view --json headRefOid,statusCheckRollup` | The open PR's `headRefOid` does not match the checked commit, or its `tests` check is failing or pending (ignoring `review-gate`) |

Update the hand-over steps in all Owner role files (`agents/developer.md`, `agents/mathematician.md`, `agents/experimenter.md`, `agents/analyst.md`, `agents/librarian.md`), the `pass` verdict steps in `agents/reviewer.md` and `skills/team-review-*/SKILL.md`, and `skills/team-protocol/reference/handover.md` to require a clean `python3 .claude/team/check.py --task <id>` before committing a report or a `pass` review.

### 4.3 `I-2`: Separating `team-check` record faults from the `review-gate` status

1. **Split check semantics (`tools/check.py`)**:
   - `check.py --ci` runs `task_checks`, `team_check`, and **gate fault checks only** (failing if a commit was pushed after a `pass` review, or if a `pass` review names a commit other than `HEAD^`). When a task is still legitimately awaiting review (`in progress`, `handed over`, `changes requested`), `check.py --ci` exits `0` so `team-check` stays green as long as all records are valid.
   - Add `check.py --review-gate` outputting `state` (`success`, `pending`, or `failure`) and a short `description`:

| Pull request state | `team-check` job result | `review-gate` commit status | Effect on GitHub |
|---|---|---|---|
| Task PR awaiting review (`in progress`, `handed over`, `changes requested`), records valid | `success` | `pending` (`Waiting for a passing review on this commit`) | Calm yellow dot; no red CI failure alarm; `auto-merge` stays blocked |
| Task PR with invalid task or project records | `failure` | `pending` or `failure` | Red failure clearly points to a real record fault |
| Task PR with a commit after `pass`, or `pass` naming another commit | `failure` | `failure` | Red failure clearly points to a gate violation |
| Task PR whose newest record is `verdict: pass` naming `HEAD^` | `success` | `success` | Both required checks green; eligible for merge |
| Non-task PR (`records`, `Team: update ...`, or manual PR) | `success` (when project checks pass) | `success` (`No task review gate applies`) | Non-task PRs merge normally without hanging on `review-gate` |

2. **Single-job CI workflow (`ci/team-ci.yml`)**: Keep `tests` and `team-check` as the only two jobs (preserving `#66`). Add `statuses: write` to `team-check` permissions, and add a step that calls `check.py --review-gate` and posts the commit status `context: "review-gate"` to `repos/$GITHUB_REPOSITORY/statuses/$HEAD_SHA` via `gh api` (running with `if: ${{ !cancelled() }}` so the status is always updated).
3. **Branch-protection synchronization**: Update `CHECKS = ("tests", "team-check", "review-gate")` in `hooks/author_command.py`, `author/skills/team-deploy/act.py`, and `tools/selfupdate.py` (adding `review-gate` to required status checks on the default branch on fresh installs and `/team-update` so `auto-merge` never bypasses the gate after upgrade).

## 5. Cluster C3: Role ownership boundary and removal of Reviewer self-tasks

Adopt `TR-2` option `(b)` for `#103`:

1. **Protocol and role cleanup**: Remove the `S<stage>-V<number>` Reviewer-owned task form from `skills/team-coordinate/reference/stage-start.md` (Section 1, step 3), `agents/reviewer.md`, `docs/DESIGN.md`, and `docs/task-workflow.md`. State explicitly that independent stage-verification work is scheduled as a normal `S<stage>-T<number>` task owned by a non-Reviewer role (such as Mathematician or Developer) and reviewed by the Reviewer through the normal merge gate.
2. **Guard and compatibility rules**: `hooks/write_guard.py` keeps strict separation between `OWNER_FILES` (non-Reviewer owner) and `REVIEW_FILES` (Reviewer only). `TASK_ID` in `tools/teamlib.py` continues matching historical `S<n>-V<n>` directory names so already-dropped tasks such as `S1-V1/dropped.md` remain readable, while `tools/check.py` refuses any non-dropped `S<n>-V<n>` task folder.

## 6. Cluster C4: De-identified automatic filing of team requests

1. **Project map switch (`templates/project.json`, `tools/teamlib.py`)**: Add optional `"request_filing": "auto"` (`"auto"` or `"manual"`) to `templates/project.json` and expose `pmap.request_filing` on `ProjectMap` defaulting to `"auto"` when omitted. Existing projects receive automatic filing immediately upon `/team-update` without editing `team/project.json`; projects targeting a public `team_repository` with confidential research can set `"request_filing": "manual"` to restore per-item author approval.
2. **Check and filing rules (`tools/check.py`, `hooks/command_guard.py`)**:
   - Under `"auto"`, `check.py --request TR-<n> --issue-body` accepts `status: drafted` (as well as `approved`), runs `screen_issue()` de-identification unchanged, and prints the issue body; Coordinator files the issue once and transitions the request directly from `drafted` to `filed` with its `issue` number. Project check 11 allows `filed` requests without an author approval log entry under `"auto"`, while enforcing the prior `approved` rule under `"manual"`.
   - `hooks/command_guard.py` (`check_team_repository`) keeps all hard external-write boundaries unchanged: Coordinator only, mandatory `check.py --request <id> --issue-body` pipe, at most one `gh issue create` per `TR-<n>`, and refusal of all comments, edits, closes, pushes, or pull requests on `team_repository`.
   - Update `skills/team-coordinate/reference/lessons-and-requests.md`, `docs/maintenance.md`, and `docs/deployment.md` to document the `"auto"` default and `"manual"` option alongside the existing release-notes `declined` close loop.

## 7. Implementation packages, document sync and test plan

### 7.1 Ordered work packages

| Package | Cluster and items | Main files changed | Done when |
|---|---|---|---|
| `H1` | `C3` (`F-4` / `#103`) | `skills/team-coordinate/reference/stage-start.md`, `agents/reviewer.md`, `tools/check.py` | Reviewer self-task references removed; historical dropped `S1-V1` passes `check.py`; non-dropped `S1-V1` fails |
| `H2` | `C4` (`I-1`) | `templates/project.json`, `tools/teamlib.py`, `tools/check.py`, `hooks/command_guard.py`, `skills/team-coordinate/reference/lessons-and-requests.md` | `"auto"` default files `drafted` requests after `screen_issue()`; `"manual"` still requires `approved`; `command_guard` still blocks duplicate or unscreened writes |
| `H3` | `C1` (`F-1`, `F-2` / `#106`, `I-4` / `#102`) | `tools/authorlib.py`, `hooks/author_command.py`, `hooks/command_guard.py`, `tools/role.py`, `hooks/mode_line.py`, `skills/team-mode/SKILL.md`, `skills/team-coordinate/reference/task-flow.md`, `skills/team-coordinate/reference/autopilot.md` | `work until 1:00` parses directly; `mode-reading` updates `caffeinate -t`; host-refused `role.py` leaves `mode.json` unchanged; `/team-mode allow-reserved R2` permits `manual` merge with audit while refusing `R1`, `R4`, `sealed`, and `records` plan changes |
| `H4` | `C2` (`F-3` / `#107`, `I-3` / `#104`, `I-2` / `#105`) | `tools/teamlib.py`, `tools/check.py`, `ci/team-ci.yml`, `hooks/author_command.py`, `author/skills/team-deploy/act.py`, `tools/selfupdate.py`, `agents/*.md`, `skills/team-review-*/SKILL.md`, `skills/team-protocol/reference/handover.md`, `skills/team-protocol/reference/pull-requests.md` | Historical `F1 · blocks` passes project check while active non-standard headers and empty `changes requested` fail `--task`; `--task` runs project checks, `Inner check` form, `default_ref()` ancestry, and PR `tests`; `--ci` stays green pre-review while `--review-gate` reports `pending` |
| `H5` | Release `v0.16.0` | `docs/DESIGN.md`, `docs/commands-and-modes.md`, `docs/task-workflow.md`, `docs/checking-protocol.md`, `docs/maintenance.md`, `docs/deployment.md` (and their Chinese pairs), `docs/decision-log.md`, `VERSION`, `pyproject.toml`, `CHANGELOG.md` | Full offline `uv run pytest` passes with zero failures; `tests/repo/` passes all bilingual, link, credential, role-file, and version checks |

### 7.2 Offline verification matrix

| Item | Primary test suite | Key pass and fail fixtures |
|---|---|---|
| `F-1` | `tests/hooks/test_autopilot.py` | `/team-mode autopilot work until 1:00` sets `end` with `unread` absent; `mode-reading --end` replaces unbounded `caffeinate` PID with `-t` |
| `F-2` | `tests/hooks/test_autopilot.py`, `tests/hooks/test_command_guard.py` | Running `command_guard` alone for `mode-reading`, `decided`, or `approval-reading` without executing `role.py` leaves `mode.json` untouched; executing `role.py` commits and consumes pending file; expired envelope is rejected |
| `F-3` | `tests/tools/test_check_task.py`, `tests/tools/test_check_project.py` | Historical merged `F1 · blocks` review passes whole-project `check.py` and enforces answers; active review with `F1 · blocks` or `changes requested` with 0 findings fails `--task` |
| `F-4` | `tests/tools/test_check_project.py`, `tests/tools/test_check_task.py`, `tests/hooks/test_write_guard.py` | Dropped `S1-V1/dropped.md` passes whole-project `check.py`; active `S1-V1/brief.md` fails; Reviewer remains barred from `OWNER_FILES` |
| `I-1` | `tests/tools/test_check_workflow.py`, `tests/hooks/test_command_guard.py` | Default `"auto"` prints `--issue-body` for `drafted` and passes project check 11 after `filed`; `"manual"` refuses `drafted`; `screen_issue()` still rejects paths, tables, links, and repo names |
| `I-2` | `tests/tools/test_check_workflow.py`, `tests/author/test_team_deploy_act.py`, `tests/deploy/test_real_install.py` | Pre-review task PR exits `0` on `--ci` and outputs `pending` on `--review-gate`; post-`pass` extra commit exits `2` on `--ci` and outputs `failure` on `--review-gate`; valid `pass` and `records`/deployment PRs output `success` |
| `I-3` | `tests/tools/test_check_task.py` | `--task` fails on a project-check violation, a malformed `Inner check` line, a branch behind `origin/main`, or a fake `gh` red/pending `tests` check; passes when all four are clean or under `--offline` without PR |
| `I-4` | `tests/hooks/test_autopilot.py`, `tests/hooks/test_command_guard.py` | `/team-mode allow-reserved R2` lets Coordinator merge an `R2` PR in `manual` mode with `--match-head-commit` and logs an audit entry; `R1`, `R4`, `sealed`, `records` plan PRs, and unlisted classes remain refused; `clear-reserved` revokes immediately |

### 7.3 Decisions confirmed before `H1`

| # | Point | Decision | Alternative |
|---|---|---|---|
| `H-Q1` | Where the author sets standing reserved merge classes (`I-4` / `#102`) | **Decided, 5 Dec 2026:** `/team-mode allow-reserved <class...>` and `clear-reserved` stored in `mode.json`; in `manual` mode, `records` PRs changing `paths.plan` still wait for the author | A static field in `team/project.json` edited outside a session |
| `H-Q2` | Resolution of Reviewer self-tasks (`F-4` / `#103`) | **Decided, 5 Dec 2026:** Option `(b)`: remove `S<stage>-V<number>` Reviewer-owned tasks; independent checks run as normal `S<stage>-T<number>` tasks owned by another role | Option `(a)`: build a bespoke self-owned Reviewer task gate and write-guard exception |
