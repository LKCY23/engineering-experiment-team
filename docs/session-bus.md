# Dual-host session runtime and signaling bus

> **Version 1.1, 10 Dec 2026. Architecture specification for the dual-host (`desktop` and `cli`) multi-agent session runtime and persistent signaling bus (`#133`, `#138`, `#145`).**
> Cross-references: `docs/DESIGN.md`, `docs/status.md`, `docs/deployment.md`, `docs/protection.md`, `docs/task-workflow.md`, `docs/checking-protocol.md`, `docs/maintenance.md`, `docs/workflow-slimming.md`, `docs/coordination.md`, `docs/commands-and-modes.md`, `docs/decision-log.md`, and `docs/dependencies.md`.
> The Chinese version is `docs/session-bus_ZH.md`, section for section and table for table.

## 1. Context, constraints and non-goals

### 1.1 Bottlenecks in `v0.22.1`

The governance protocol (role separation, file-based hand-overs, Git branch baton, hook guards, and independent review) is mature, but session creation and cross-session messaging remain coupled to Claude Desktop's private session machinery:

| Bottleneck | Current behaviour in `v0.22.1` | Operational impact |
|---|---|---|
| Desktop turn and slot limits | Starting sessions relies on Desktop's internal tool (`mcp__ccd_session__start_session`), which may refuse calls in turns not initiated by the author and caps concurrent launches per turn (`skills/team-coordinate/reference/autopilot.md`) | Autopilot must pre-warm roles and idle `spare` sessions upfront; overnight runs cannot dynamically replace crashed or compacted sessions, nor spawn paired sub-sessions on demand |
| Ephemeral unacknowledged signaling | Hand-overs rely on Desktop's `SendMessage` targeting `local_<id>` with no persistent team-level delivery ledger or retry watchdog | If a target turn hits `StopFailure`, an external busy conflict, or an omitted message call, the team stalls silently until manual intervention or an hourly prompt |
| Split SDK runtime | `status/server/sdk_runtime.py` already drives native sessions via `claude-agent-sdk` (`ClaudeSDKClient`) for `/team-dashboard`, but team roles cannot call it for session lifecycle or cross-session messaging | Two disconnected session runtimes exist side by side: Desktop `local_<id>` for agents and native CLI UUID `.jsonl` sessions for the status server |

### 1.2 Hard constraints

| # | Constraint | Enforcement |
|---|---|---|
| 1 | Zero protocol bifurcation: the seven role files (`agents/*.md`) and skills (`skills/team-*/`) never fork into parallel Desktop and CLI rulebooks; hand-over files (`brief.md`, `report-<n>.md`, `review-<n>.md`), `check.py`, and all guards remain shared | Host-specific transport instructions are injected thinly at turn start by `hooks/mode_line.py` |
| 2 | Pure stdlib in deployed project files: every script deployed under `.claude/team/` and `.claude/hooks/team/` uses Python 3.12 stdlib only and never imports `claude-agent-sdk` or touches the project's research `.venv` | `tools/bus.py` talks over `127.0.0.1` to `status.server`, which runs inside `<installed>/.venv` |
| 3 | Host-agnostic visualization: `/team-dashboard` (`status/ui/`) renders Desktop and CLI sessions identically with no host-branching UI logic | All hosts emit the same `.git/team-roles/*.json`, `team-status/events.jsonl`, native `~/.claude/projects/<slug>/<uuid>.jsonl`, and `status/server/broker.py` approval records |
| 4 | Single planner and anti-fission bounds: keep `docs/coordination.md` intact; only `coordinator` (and the author) may spawn, rotate, or retire role sessions, subject to hard concurrency caps and a rate circuit breaker | Enforced jointly by `hooks/command_guard.py` (caller role verification) and `status/server/bus_store.py` |
| 5 | Project-agnostic framework: never hardcode project names, machine names, or branch literals such as `main` | Verified by `tests/repo/` and review checks |

### 1.3 Non-goals

| Non-goal | Rationale |
|---|---|
| Hot cross-host migration mid-run | An active run uses either `desktop` or `cli` exclusively; cold switching across stages already works naturally via Git records (`docs/DESIGN.md`, Principle 6) |
| Patching Claude Desktop `app.asar` or forging `local_*.json` | Desktop's private sidebar metadata carries internal Electron state fields and breaks on app updates (`docs/decision-log.md`, `D-72`) |
| Decentralized shared work-stealing pool | Research work requires role separation and non-overlapping `may_write` planning by one Coordinator (`docs/coordination.md`) |
| Replacing in-session workers | Short-lived `reading` workers and rule `E1` `writing` workers stay inside their parent session via Claude Code's native `Agent` tool and do not join the cross-session bus |

## 2. Three-layer architecture and module boundaries

### 2.1 Layer separation

```text
+-----------------------------------------------------------------------------+
| Layer 3: Research Governance & Git State (unchanged)                        |
| 7 roles · brief/report/review · Git branches & PRs · check.py · core guards |
+-----------------------------------------------------------------------------+
                                      |
                                      v
+-----------------------------------------------------------------------------+
| Layer 2: Dispatch & Lifecycle Policy (Coordinator-owned)                    |
| Lazy role start · health/context rotation · paired sub-sessions · D-73      |
+-----------------------------------------------------------------------------+
                          |                       |
                          v                       v
+-------------------------------+   +-----------------------------------------+
| Layer 1A: Desktop Adapter     |   | Layer 1B: CLI Bus Adapter               |
| (existing v0.22.1 behaviour)  |   | • deployed stdlib .claude/team/bus.py   |
| • built-in start_session      |   | • status.server mailbox + watchdog      |
| • built-in SendMessage        |   | • execution modes (tui / headless)      |
+-------------------------------+   +-----------------------------------------+
                          |                       |
                          +-----------+-----------+
                                      v
+-----------------------------------------------------------------------------+
| Unified Visualization Layer (host-agnostic)                                 |
| /team-dashboard · team-status/events.jsonl · native .jsonl · broker.py      |
+-----------------------------------------------------------------------------+
```

### 2.2 Module boundaries

| Module | Runtime environment | Responsibility |
|---|---|---|
| `tools/bus.py` (deployed as `.claude/team/bus.py`) | Deployed project (Python 3.12 stdlib) | Agent-facing CLI for `send`, `status`, and Coordinator-only `spawn`, `rotate`, and `retire`; communicates with loopback `status.server` using a short-lived guard-verified ticket |
| `hooks/command_guard.py` | `PreToolUse` (`Bash`) | Intercepts `bus.py` commands before execution, verifies caller `session_id` and role from `.git/team-roles/`, blocks non-Coordinator lifecycle calls, rejects `/team-*` injection, and writes a signed pending ticket (same idiom as `tools/role.py`) |
| `hooks/session_guard.py` and `hooks/mode_line.py` | `PreToolUse`, `SessionStart`, `UserPromptSubmit` | Enforces active-host mutual exclusion and injects a concise `[Transport: cli]` usage hint into role turns when `host_mode` is `cli`, leaving `desktop` mode unchanged |
| `status/server/bus_store.py` (new) | Daemon (`<installed>/.venv`) | Manages `<git-common-dir>/team-bus/` state: `host.json` active-host lock, `registry.json` logical slot table, `mailbox.jsonl` persistent delivery ledger, concurrency caps, and spawn circuit breaker |
| `status/server/sdk_runtime.py` | Daemon (`<installed>/.venv`) | Abstracts CLI execution modes (`tui` and `headless`), runs asynchronous mailbox draining, captures turn errors, and executes the anti-stall watchdog |
| `status/server/terminal_ui.py` | Daemon & client (`<installed>/.venv`) | Launches native interactive `claude` CLI TUI panes, manages the terminal-attributed `tui-relay` helper, and splits panes in iTerm2, Ghostty 1.3+, or `tmux` |
| `status/server/native_sessions.py` (minor update) | Daemon (`<installed>/.venv`) | Merges CLI/SDK session titles (`rename_session`, `-n`, and `team-status/sessions/<id>.json`) with `desktop_titles()` so `/team-dashboard` displays titles identically across hosts |

## 3. Data structures and CLI contract

### 3.1 Active-host mutual-exclusion lock (`<git-common-dir>/team-bus/host.json`)

Each deployed project holds at most one active host mode at a time to prevent simultaneous writes from Desktop and CLI sessions to the same worktrees or `records` branch:

```json
{
  "host_mode": "cli",
  "project_root": "/path/to/project",
  "server_port": 8765,
  "server_pid": 48210,
  "driver": "tui",
  "max_active_sessions": 6,
  "max_per_role": 2,
  "started_at": 1796742000.12
}
```

- Entering `cli` mode checks `team-status/events.jsonl` and refuses to start if any `desktop` session is currently `working` or `waiting`; once all `desktop` sessions are `idle` or `ended`, switching stages into `cli` mode succeeds cleanly (or explicitly with `--switch-host`).
- While `host_mode` is `cli` and the daemon is alive, `hooks/session_guard.py` and `hooks/command_guard.py` warn or refuse Desktop-only cross-session tools from unregistered Desktop sessions so the two hosts never collide.

### 3.2 The slots: who holds which role (`<git-common-dir>/team-bus/registry.json`)

One session at a time holds a role on a task, on both hosts. A role marker is what a session says it is; a slot is what the team lets it be, and the guards let a role's session edit, commit, push, send, start a writing worker or deliver only where both say the same (`tools/slots.py`, `slots.standing`).

| Point | Rule |
|---|---|
| One worktree for each session | Two sessions that hold a slot never stand in one worktree, whatever their roles and tasks are. `role.py set` is refused in a worktree where another session holds a slot, also where that session has ended: only a session of the same role on the same task takes that over (below). A session that holds a role stays in its worktree, for another task as well: elsewhere `role.py set` is refused |
| Who writes it | The status server, and the command guard of every session as it sees `role.py set`. A Desktop session claims its slot with no server running. Every change is made under a lock of the operating system (`registry.lock`); reading takes none, since the file is replaced whole |
| States | `starting`, `active`, `released` (`retired` in releases before 0.25.0) |
| Starting a session | The server reserves the slot, lets go of the lock, starts the session, and then confirms it. The lock is never held while a session starts: the new session's own hook takes it. A start that fails leaves the slot free |
| Rotation | The old session is released before the new one is started, so two never hold one slot, whatever fails between |
| A released session | May read and say what it knows: of `git` and `gh` only what reads, no scheduled prompt, no terminal of the app, no worker of a role. The same holds for a session whose marker is missing or damaged, or was not seen by a hook yet. It never holds a slot again, under any role: new work takes a fresh session |
| A session that ended | Still holds its slot, since it may be opened again. A session that goes on in the same worktree, as after `/clear` or a restart of the app, takes the slot over with `role.py set`, and the ended one is released. The Coordinator's slot is not taken over: after `/clear`, or where the app was killed, the author types `/team-mode release coordinator` first. A session that the app opens again under its own id needs neither |
| Freeing a role by hand | The Coordinator: `role.py release <role> <task> "why"`, or `bus.py retire`. The Coordinator's own role: the author alone, with `/team-mode release coordinator`; `bus.py rotate` and `bus.py retire` refuse it. On the command line, `cli-start` then starts a fresh one |
| A change of the host | `cli-start` from the Desktop, and `cli-stop`, release every slot |
| A registry that cannot be read | Is not an empty one. The team's sessions do nothing for the team, sessions outside it are not held, and nothing writes over it. `/team-mode release all` keeps it aside and begins a new one, and no session whose role was set before that is let in again |

Agents address peers by logical role, slot, or task rather than raw Desktop `local_<id>` identifiers:

```json
{
  "slots": {
    "coordinator": {
      "slot": "coordinator",
      "role": "coordinator",
      "session_id": "78b2f1e6-b0bf-4c8d-a212-24dd4bc4c625",
      "task": "records",
      "worktree": "/path/to/project/.claude/worktrees/coordinator-records",
      "title": "coordinator · records",
      "host": "cli",
      "status": "active",
      "turns": 14,
      "created_at": 1796742010.0
    },
    "developer": {
      "slot": "developer",
      "role": "developer",
      "session_id": "c95fc988-8b6d-4378-b8c4-bc3b77c567c4",
      "task": "S1-T2",
      "worktree": "/path/to/project/.claude/worktrees/developer-s1-t2",
      "title": "developer · S1-T2",
      "status": "active",
      "turns": 3,
      "host": "cli",
      "created_at": 1796742100.0
    }
  },
  "released": {
    "5b0c...": {"slot": "developer", "role": "developer", "task": "S1-T2", "at": 1796742090.0, "reason": "rotated: compaction"}
  }
}
```

| Resolution priority | Target argument | Routing rule |
|---|---|---|
| 1 | Explicit slot (`--to reviewer-2` or `--to coordinator`) | Routes directly to the named active slot |
| 2 | Role plus task (`--to reviewer --task <task_id>`, or inferred from caller marker) | Prefers an active `<role>` slot bound to `<task_id>`, falling back to the primary `<role>` slot |
| 3 | Missing active slot | Returns exit code `2` with a clear error asking the Coordinator to `spawn` the role first; never silently drops a message |

### 3.3 Agent CLI contract (`.claude/team/bus.py`)

```text
# Author entrypoints (`team-status`, installed editable via `uv sync`): start (`tui` default or `--headless`) or release CLI host mode
team-status cli-start <project> [--prompt "<pointer>"] [--split [auto|ghostty|iterm|tmux|none]] [--no-split] [--headless] [--switch-host]
team-status cli-stop <project>
team-status resume <slot> [--project <folder>]

# Any registered role: send a pointer-only signal to a peer session
python3 .claude/team/bus.py send --to <role_or_slot> [--task <task_id>] --message "<pointer>"

# Any registered role: inspect active slots and queued signals
python3 .claude/team/bus.py status

# Coordinator only (enforced by command_guard.py via verified session marker):
python3 .claude/team/bus.py spawn --role <role> [--slot <name>] --task <task_id> [--prompt "<pointer>"]
python3 .claude/team/bus.py rotate --slot <name> --task <task_id> --reason "<compaction|failed|stale>" [--prompt "<pointer>"]
python3 .claude/team/bus.py retire --slot <name> --reason "<task-merged|stage-closed>"
```

- **Caller verification**: before `bus.py` executes, `hooks/command_guard.py` reads the unforgeable `session_id` from hook `stdin`, verifies its marker in `.git/team-roles/`, checks `/team-*` command-injection rules, and writes a 30-second single-use ticket under `<git-common-dir>/team-bus/pending/<nonce>.json`.
- **Loopback transport**: `bus.py` consumes that ticket and calls `POST http://127.0.0.1:<port>/api/internal/bus/<action>` authenticated with `bridge.secret`, auto-starting `status.server` via `tools/installed.py` if needed.

## 4. Persistent mailbox, delivery state machine and watchdog

### 4.1 Mailbox state machine (`<git-common-dir>/team-bus/mailbox.jsonl`)

Every signal is durably appended to `mailbox.jsonl` before `bus.py send` exits `0`, eliminating fire-and-forget notification loss:

```text
[*] -> queued (persisted by bus.py send)
queued -> delivering (target slot idle; driver starts turn)
delivering -> delivered (turn completes with Stop or ResultMessage)
delivering -> retry_wait (StopFailure or crash, retries < 2)
retry_wait -> delivering (exponential backoff: 5s, 20s)
delivering -> dead_letter (retries exhausted or unrecoverable error)
dead_letter -> escalated (alert queued to coordinator; if coordinator failed, surfaced in dashboard waiting)
```

### 4.2 End-to-end hand-over flow

```text
1. Coordinator -> bus.py spawn --role reviewer --task S1-T2 --prompt "Contract check team/tasks/S1-T2/brief.md"
2. Daemon      -> creates linked worktree + role marker + runs Reviewer Turn 1
3. Reviewer    -> commits contract check; calls bus.py send --to coordinator --message "S1-T2 contract check ready"
4. Coordinator -> bus.py spawn --role developer --task S1-T2 --prompt "Build team/tasks/S1-T2/brief.md"
5. Developer   -> builds, self-checks, opens PR; calls bus.py send --to reviewer --task S1-T2 --message "report-1.md ready"
6. Reviewer    -> pushes review-1.md (pass); calls bus.py send --to coordinator --message "S1-T2 passed"
7. Coordinator -> merges/closes task and calls bus.py retire (or reuses slot per policy)
```

### 4.3 Watchdog and anti-fission guardrails

| Failure mode | Mandatory guardrail |
|---|---|
| Runaway session fission burning tokens | `command_guard.py` and `bus_store.py` both restrict `spawn` and `rotate` to `coordinator`; hard caps enforce `max_active_sessions` (default `6`) and `max_per_role` (default `1`, raised to `2` for authorized parallel work); a rate circuit breaker trips after `6` spawns in `10` minutes or `2` consecutive crashes within `60` seconds and surfaces a dashboard `waiting` alert |
| Silent overnight stall | A 15-second daemon watchdog drains any `queued` signal whose target has been `idle` for `> 5` seconds (`not is_busy_externally`), and notifies `coordinator` if an active slot becomes `stale` (`> 15` minutes with no `PostToolBatch` heartbeat and no active remote launch process) |
| Concurrent human and bus writes to the same session | Reuses `is_busy_externally` (5-second `.jsonl` modification guard in `status/server/sdk_runtime.py`): while the author interacts via native TUI panes, `claude --resume`, or `/team-dashboard`, incoming bus signals stay safely `queued` until the human turn ends |
| Auditability | Every `spawn`, `rotate`, and `retire` appends an entry to `<git-common-dir>/team-author/commands.jsonl` with `"via": "coordinator-bus"` or `"cli"` |

## 5. CLI execution modes and visualization equivalence

### 5.1 Execution modes (`tui` and `headless`)

Behind the persistent mailbox, `status/server/sdk_runtime.py` defines a thin 4-method `SessionDriver` interface (`start_turn`, `interrupt`, `is_running`, `close`) supporting two CLI execution modes (accepting legacy `sdk` as an internal alias for `headless`):

| Property | Mode A: `tui` (interactive multi-pane default) | Mode B: `headless` (background windowless mode) |
|---|---|---|
| Underlying mechanism | Native interactive `claude` CLI TUI in each terminal pane (iTerm2, Ghostty 1.3+, or `tmux`) with pane splitting on `spawn` and idle-guarded input injection on `send` | Background windowless execution inside `status.server` driven internally by `ClaudeSDKClient` (`--output-format stream-json` pipe) |
| Terminal CLI observability | Direct native Claude Code CLI TUI in every split pane (native permission prompts, diffs, slash commands, and `team-status resume <slot>`) | Full native TUI via `team-status resume <slot>` whenever `idle`; live supervision and messaging via `/team-dashboard` |
| `/team-dashboard` observability | Full parity via shared `.jsonl` and `hooks/status_recorder.py` (local TUI prompts bypass `status_bridge.py` with zero delay) | Real-time token streaming, remote messaging, and `ApprovalBroker` permission/`AskUserQuestion` brokering |
| Adoption rule | Default on interactive TTYs (`team-status cli-start`) for native multi-pane CLI experience | Selected via `--headless` / `--detach`, or automatically when `cli-start` runs without an interactive TTY |

### 5.2 Host-agnostic visualization

`/team-dashboard` (`status/ui/`) requires zero host-specific branches because every observable artifact is already unified across `desktop` and `cli` (`tui` and `headless`):

| Observable channel | Unified source | Required change |
|---|---|---|
| Active roles and parallel slots | `.git/team-roles/*.json` read by `roles_of` in `status/server/build.py` (already renders multiple concurrent sessions per role) | None |
| Live state and activity feed | `hooks/status_recorder.py` -> `team-status/events.jsonl` | None |
| Transcripts and tool outputs | Native `~/.claude/projects/<slug>/<uuid>.jsonl` via `status/server/native_sessions.py` | Merge CLI/SDK session titles with `desktop_titles()` in backend |
| Queued signals and approvals | `status/server/broker.py` + `queued_count` in `/status.json` | Expose `bus_store.py` pending queue count through existing `queued_count` |

## 6. Rejected alternatives

| Alternative | Why rejected |
|---|---|
| Mixing `desktop` (`local_<id>`) and `sdk` (`<uuid>`) sessions inside one active run | Desktop `SendMessage` cannot reach pure SDK sessions, SDK sessions lack Desktop's `SendMessage` tool, and concurrent `.jsonl` writes split state |
| Patching Desktop `app.asar` or synthesizing `local_*.json` sidebar files | Relies on undocumented Electron internal fields (`turnBoxMounted`, `bridgeSessionIds`) that break on client updates (`docs/decision-log.md`, `D-72`) |
| Maintaining separate Desktop and CLI versions of `agents/*.md` and `skills/` | Doubles prompt maintenance and test surface; turn-start injection in `hooks/mode_line.py` keeps protocol files unified |
| Decentralized agent work-stealing pool without a Coordinator | Violates independent review separation and explicit `may_write` planning (`docs/coordination.md`) |
| Experimental `claude --bg` (`cli-bg`) driver and custom ANSI `team-status attach` panel | `claude --bg` ignored `--session-id`, stalled on untrusted worktrees, and left resident background processes across turns; the custom ANSI `attach` stream panel duplicated `/team-dashboard` without matching native `claude` CLI TUI fidelity |

## 7. Phased implementation and verification plan

All work proceeds on branch `feat/sdk-session-bus`, keeping offline development tests strictly under `TEAM_FORBID_LIVE_CLAUDE=1` and running live CLI/SDK verification exclusively on the dedicated live verification host via `scripts/verify_macmini_live.py` with the zero-token `FakeAnthropic` server.

| Milestone | Scope | Verification criteria |
|---|---|---|
| Milestone 0 (Driver spike) | Run a zero-token `FakeAnthropic` probe on the live verification host to confirm `claude --bg` turn exit semantics, hook execution, and `claude --bg --resume <uuid>` multi-turn queuing | Confirmed matrix ruling out `cli-bg` in favour of native multi-pane `tui` and `headless` modes |
| Milestone 1 (Bus core) | Implement `status/server/bus_store.py` (`host.json`, `registry.json`, `mailbox.jsonl`, retries, dead-letter escalation, concurrency caps, rate circuit breaker, and 15-second watchdog) | Offline unit tests in `tests/status/test_bus_store.py` covering state transitions, caps, circuit breaker, and host-lock conflict refusal |
| Milestone 2 (CLI client and guards) | Implement stdlib `tools/bus.py`, `deploy.py` wiring, `hooks/command_guard.py` caller-verified tickets, `hooks/mode_line.py` transport injection, `hooks/session_guard.py` host guard, and `native_sessions.py` title merge | Offline tests in `tests/tools/test_bus_cli.py`, `tests/hooks/test_bus_guard.py`, and `tests/status/test_native_sessions.py`; zero regression across all existing `tests/` |
| Milestone 3 (CLI entry and protocol decoupling) | Add CLI startup command (`status.server cli-start <project>`) and decouple Desktop-specific wording in `agents/*.md` and `skills/team-coordinate/` while preserving `desktop` mode behaviour verbatim | `tests/repo/`, `tests/roles/`, and `tests/skills/` pass 100% |
| Milestone 4 (End-to-end live verification) | Extend `scripts/verify_macmini_live.py` with a full multi-agent `FakeAnthropic` handover loop (`Coordinator -> Spawn Reviewer & Developer -> Handover -> Review Pass -> Retire`) plus one bounded real-model smoke run | Clean end-to-end pass and verified parity in both `claude --resume` and `/team-dashboard` |

## 8. Settled policy defaults

The two Layer 2 scheduling defaults were settled by the author for `#133` without altering the Layer 1 bus contract:

| Item | Settled default | Alternative not taken |
|---|---|---|
| `P-1`: Default session lifecycle granularity in `cli` mode | **Role-resident with automatic rotation and on-demand parallel pairs**: lazily spawn one resident session per needed role, `rotate` on error/stale/compaction threshold, and `spawn`/`retire` paired sub-sessions (`developer-2`, `reviewer-2`) only for parallel tasks | **Pure task-scoped ephemeral sessions**: keep only `coordinator` resident; spawn fresh task-bound `owner` and `reviewer` sessions for every task and `retire` on merge |
| `P-2`: Multi-task concurrent dispatch trigger in `cli` mode | **Coordinator-checked explicit concurrency**: Coordinator checks disjoint `may_write` paths and `max_active_sessions` before dispatching parallel tasks, keeping the board schema unchanged | **Board `Waits on` dependency queue**: add an explicit dependency column to the board so the runtime auto-dispatches ready disjoint tasks up to the cap |
