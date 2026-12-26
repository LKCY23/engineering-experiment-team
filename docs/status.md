# The status tool

> **Version 1.0 (M1 to M6 built and verified on Mac mini in 0.17.0), 5 Dec 2026; brought up to 0.28.0 on 26 Dec 2026. Built on the author's decisions (D-49 to D-51, D-58, D-61, D-63, D-72, D-80).**
> One page that shows the author what waits for them, how far each project's plan is and what each role's session does right now, and in 1.0 extends into an authenticated control plane for native Claude Code sessions, GitHub pull requests, team commands and `--reach public` remote access (`docs/commands-and-modes.md`, `docs/protection.md`, `docs/deployment.md`, `docs/dependencies.md`, `docs/decision-log.md`).
> Section 10 defines the four-layer test architecture and the `--reach public` verification plan; Section 11 distinguishes what is already built in 0.2 from the 1.0 implementation milestones.
> The Chinese version is `docs/status_ZH.md`, section for section and table for table.

## 1. Purpose, scope and invariants

### 1.1 What the page answers and controls

| Question or capability | Version | Where the page handles it |
|---|---|---|
| What needs me? | 0.2 | The inbox: pull requests to merge or approve, board author-list items, and sessions that wait for an answer, across all projects |
| Where does the project stand? | 0.2 | The plan's stages, and a four-column board of the tasks of one stage |
| Who is doing what right now? | 0.2 | The roles: each role's session, its task, its workers and its last message |
| What happened? | 0.2 | The activity of a project, newest first |
| F1: Full native session transcript and live stream | 1.0 | Complete conversation history (user turns, thinking blocks, assistant replies, collapsible `tool_use` and `tool_result` blocks, Claude Desktop custom titles) plus live incremental deltas |
| F2: GitHub pull request and team control actions | 1.0 | Inspect PR changed files, reserved classes (`R1` to `R6`), checks (by default `project-tests`, `project-integrity`) and lightweight diff; merge PRs pinned to `headRefOid`; comment on or close PRs; approve delegations (`G-<n>`); switch `manual` and `autopilot` modes, toggle standing manual `allow-reserved` classes (`R2`, `R3`, `R5`, `R6`; `R1` and `R4` locked) and update the parallel writing-worker limit |
| F3: Unified Claude Code permission and `AskUserQuestion` handling | 1.0 | Surface pending tool approvals and structured `AskUserQuestion` or `mcp__ccd_turn__wrap_up` prompts in the inbox and session panel, whether started from the dashboard (`can_use_tool`) or on the computer (`hooks/status_bridge.py`) |
| F4: Sending messages, queueing and interrupting native sessions | 1.0 | Send free-text messages to any native role session via official Python `claude-agent-sdk` (`resume=session_id`), queue messages with edit and cancel while busy, interrupt active SDK turns cleanly, and start a new native role session in a linked worktree |

It joins two kinds of state: the work state in the team's git records and on GitHub, and the live state of Claude Code sessions on the author's computer.

### 1.2 Unified native session model

Following the `Native Unified Mode` architecture verified in `LKCY23/claude-reach` (`unified-native-sessions.md`), version 1.0 exposes **one single kind of session** — a native Claude Code session — instead of splitting sessions into "observed external" and "dashboard-hosted" tiers:

1. **Single source of truth on disk**: Claude Desktop, terminal `claude` CLI and `claude-agent-sdk` all read and write the same `~/.claude/projects/<slug>/<session_id>.jsonl` transcript files. Desktop stores only sidebar UI metadata such as custom titles under `~/Library/Application Support/Claude*/claude-code-sessions/local_*.json`.
2. **Turn-level mutual exclusion instead of permanent session classification**: Any idle native session (regardless of where it was created) can be continued in place with `ClaudeSDKClient` using `resume=session_id`, keeping the same `session_id`, worktree `cwd` and `.git/team-roles/<session_id>.json` role marker. Before resuming, the server checks recorder state and a 5-second `.jsonl` modification guard (`is_busy_externally`) to prevent dual-process write corruption; if the computer is mid-turn, the dashboard queues the message and dispatches it automatically once the external turn ends.
3. **Unified approval coverage**: Turns driven from the dashboard route permissions and `AskUserQuestion` through SDK `can_use_tool`; turns started on the computer route them into the same `ApprovalBroker` through `hooks/status_bridge.py`.

Rejected alternatives:

| Alternative | Why rejected |
|---|---|
| Patching and re-signing Claude Desktop `app.asar` | Breaks on every Desktop auto-update when internal chunk hashes change |
| Running blind `claude --resume <id> -p` against an actively writing Desktop session | Risks concurrent `.jsonl` corruption or forked session copies |
| AppleScript or macOS Accessibility UI automation | Fragile, steals window focus, fails when screen is locked or lid is closed |
| Relying on MCP Channels alone | Incomplete support in Desktop App and does not natively arbitrate permission prompts |

### 1.3 Engineering invariants

| # | Invariant | Mechanism |
|---|---|---|
| I1 | **Machine boundary (MacBook vs. Mac mini)** | MacBook edits source/docs and runs offline L1 to L3 tests only; `tests/conftest.py` redirects `HOME` and `TEAM_STATUS_HOME` to `tmp_path` and blocks any invocation of the local `claude` binary or `~/.claude`. All live `claude` CLI, `claude-agent-sdk` and `--reach public` tests run exclusively on Mac mini via `scripts/verify_macmini_live.py --on-mac-mini` with a hostname guard |
| I2 | **Zero third-party dependencies in what a session runs** | `claude-agent-sdk>=0.1.46` lives only in the team repository's `pyproject.toml` for `status.server`; `hooks/*.py` and `tools/*.py` remain 100% Python 3.12 standard library. The installed copy provisions `.venv` via `uv sync --locked`, and `status.server` lazy-imports `claude_agent_sdk` so status views, stdlib `.jsonl` reading and GitHub PR actions degrade gracefully if the SDK runtime is unavailable |
| I3 | **Network write gate and CSRF boundary** | `local` (`127.0.0.1`) and `public` (Tailscale `100.64.0.0/10` or explicit `--public-origin`) allow writes; unencrypted `lan` defaults to read-only unless `--allow-lan-writes` is set. Every `POST` and `PATCH` requires `Cookie`, `X-Team-CSRF` and an allowed `Origin` |
| I4 | **Unified audit trail and `team-status` protection** | Every dashboard mutation appends to `<git-dir>/team-author/commands.jsonl` with `"via": "dashboard"`; `hooks/command_guard.py` and `hooks/write_guard.py` close `team-status` (including `token` and `bridge.secret`) to role sessions alongside `team-author` and `team-roles` |
| I5 | **Multi-project, opt-in and bilingual** | One server instance serves every connected project, shows only team role sessions, stays off in a project until added, and switches between English and Chinese on desktop and phone |

## 2. Architecture and file map

```mermaid
flowchart LR
  subgraph Devices["Clients"]
    LocalBrowser["Local browser\n127.0.0.1 (--reach local)"]
    RemotePhone["Phone / remote device\nTailscale 100.64/10 or HTTPS\n(--reach public)"]
  end

  subgraph Server["status/server/ (team repository daemon)"]
    Web["web.py\nReach gate + Cookie + CSRF + Origin"]
    Build["events.py & build.py\nBoard, task folders, PRs, live state"]
    Native["native_sessions.py\nlist_sessions + get_session_messages"]
    SDK["sdk_runtime.py\nClaudeSDKClient pool + 5s guard + queue"]
    Broker["broker.py\nUnified permission and question queue"]
    Act["actions.py\nPR merge/diff/comment + Delegation + Mode"]
  end

  subgraph Env["Author's machine / Mac mini (~/.claude & project)"]
    JSONL["~/.claude/projects/*.jsonl\n+ Desktop local_*.json (read-only titles)"]
    Author["<git-dir>/team-author/\ncommands.jsonl & mode.json"]
    Rec["hooks/status_recorder.py"]
    Bridge["hooks/status_bridge.py\nFallback bridge for desktop-started turns"]
    ClaudeCLI["Local claude CLI\nCLAUDE.md / Hooks / Skills / CC Switch"]
    GH["GitHub (gh CLI)"]
  end

  LocalBrowser & RemotePhone <-->|"GET / POST / PATCH"| Web
  Web --> Build & Native & SDK & Broker & Act
  Native -->|"read-only"| JSONL
  SDK <-->|"resume=session_id\ncan_use_tool"| ClaudeCLI
  ClaudeCLI <-->|"read/write same .jsonl"| JSONL
  SDK <--> Broker
  Bridge <-->|"127.0.0.1 /api/internal/wait"| Broker
  Rec --> Build
  Act --> Author & GH
```

| Part | Where | Version | What it is |
|---|---|---|---|
| Recorder | `hooks/status_recorder.py`, in the plugin | 0.2 / 1.0 | Hook that appends session events to `team-status/events.jsonl`, keeps newest `last/<session_id>.txt`, and in 1.0 records `transcript_path` in `sessions/<session_id>.json`. Python standard library only |
| Fallback bridge | `hooks/status_bridge.py`, in the plugin | 1.0 | Hook that forwards desktop-started `PermissionRequest`, `AskUserQuestion` and `mcp__ccd_turn__wrap_up` to `127.0.0.1` and falls back silently (`exit(0)`) if unreachable or timed out. Python standard library only |
| Shared author library | `tools/authorlib.py`, in the plugin | 0.2 / 1.0 | Shared pure-stdlib operations for PR inspect/diff/merge/comment, delegation approvals, mode switching and worker limits, writing unified `commands.jsonl` entries |
| Builder | `status/server/events.py`, `status/server/build.py` | 0.2 / 1.0 | Joins recorder lines, git records, role markers, worker records and cached GitHub PRs into `/status.json` (`RECORD_VERSION = 1`) |
| Native sessions and SDK runtime | `status/server/native_sessions.py`, `status/server/sdk_runtime.py`, `status/server/broker.py`, `status/server/actions.py` | 1.0 | Reads native `.jsonl` transcripts, runs lazy `ClaudeSDKClient` sessions with 5s busy guard and message queues, arbitrates approvals/questions, and serves GitHub/team mutations |
| Server and daemon | `status/server/web.py`, `status/server/background.py`, `status/server/__main__.py` | 0.2 / 1.0 | Python `ThreadingHTTPServer` (`daemon_threads = True`), reach enforcement, CSRF/Origin checks, `/status.json`, `/api/*` and built static UI |
| Page | `status/ui/` | 0.2 / 1.0 | TypeScript + React + Tailwind + shadcn/ui web app, styled by `status/ui/DESIGN.md` |

A project receives none of these parts. The recorder, the fallback bridge and `tools/authorlib.py` run in the team's sessions, as parts of the plugin; the builder, server, SDK runtime and page run once on a computer, from the folder of a release, for all projects.

### 2.1 File map for 1.0

| Layer | Paths | Action | Responsibility |
|---|---|---|---|
| Dependencies and version | `pyproject.toml`, `uv.lock`, `VERSION`, `CHANGELOG.md` | Modify | Pin `claude-agent-sdk>=0.1.46` for `status.server`; bump `VERSION` to `0.17.0` and add changelog entry when implementation lands |
| Shared tools | `tools/authorlib.py`, `tools/installed.py`, `tools/teamlib.py` | Modify | Extract PR/delegation/mode/worker-limit actions into `authorlib.py`; add `.venv` `uv sync --locked` helper in `installed.py`; add `STATUS_FOLDER` (`team-status`) protection constant in `teamlib.py` |
| The team's hooks | `hooks/author_command.py`, `hooks/status_recorder.py`, `hooks/status_bridge.py`, `hooks/command_guard.py`, `hooks/write_guard.py`, `hooks/hooks.json` | Modify / Add | Delegate slash commands to `authorlib.py` and start `status.server` from team `.venv` with `--public-origin` and `--allow-lan-writes`; record `transcript_path`; add `status_bridge.py`; close `team-status` to role sessions in `command_guard.py` and `write_guard.py` |
| Author command skill | `author/skills/team-dashboard/SKILL.md` | Modify | Update command description from read-only to control plane and document `--public-origin` and `--allow-lan-writes` |
| Status server (team repo) | `status/server/web.py`, `status/server/background.py`, `status/server/__main__.py`, `status/server/build.py` | Modify | Add `do_POST` and `do_PATCH`, CSRF/Origin checks, `--reach public` dual topologies, `--public-origin`, `--allow-lan-writes`, `daemon_threads = True`, and backward-compatible `RECORD_VERSION = 1` fields |
| Status server (team repo) | `status/server/native_sessions.py`, `status/server/sdk_runtime.py`, `status/server/broker.py`, `status/server/actions.py` | Add | Native transcript reader with stdlib fallback, `ClaudeSDKClient` pool with linked-worktree creation and queue, unified `ApprovalBroker`, and GitHub/mode action handlers |
| Status UI (team repo) | `status/ui/package.json`, `status/ui/src/api.ts`, `status/ui/src/conversation.tsx`, `status/ui/src/pr-sheet.tsx`, `status/ui/src/panel.tsx`, `status/ui/src/views.tsx`, `status/ui/src/App.tsx`, `status/ui/src/model.ts`, `status/ui/src/record.ts`, `status/ui/src/words.ts` | Modify / Add | Add `jsdom` and `@testing-library/react` dev dependencies; build Inbox actions, unified conversation stream and composer with queue bar, PR diff sheet, mode switcher and bilingual `WORDS` |
| Tests and live verifier | `tests/conftest.py`, `tests/status/test_public_reach.py`, `tests/status/test_actions.py`, `tests/status/test_native_sessions.py`, `tests/status/test_sdk_runtime.py`, `tests/status/test_broker.py`, `tests/hooks/test_status_bridge.py`, `tests/plugin/test_package.py`, `status/ui/src/interaction.test.ts`, `scripts/verify_macmini_live.py` | Modify / Add | Add MacBook Claude guard in `conftest.py`, L1/L2 offline suites, offline `public` tests, updated hook fragment tests, and Mac mini live verifier |
| Documentation | `docs/status.md`, `docs/status_ZH.md`, `docs/commands-and-modes.md`, `docs/deployment.md`, `docs/deployment_ZH.md`, `docs/DESIGN.md`, `docs/DESIGN_ZH.md`, `docs/dependencies.md`, `docs/decision-log.md` | Modify | Keep `docs/status.md` (`_ZH.md`), `docs/deployment.md` (`_ZH.md`) and `docs/DESIGN.md` (`_ZH.md` Sections 4.3, 10 and 11.4) in step; close entry 76 and record SDK evidence in `docs/dependencies.md` |

## 3. The recorder and the fallback bridge

### 3.1 The recorder (`hooks/status_recorder.py`)

At ten events of a session it appends one line of JSON to `<the project's git folder>/team-status/events.jsonl`. Every worktree of a project shares that folder, as it shares the role markers, and nothing in it is ever committed.

| Event | What it tells | Kept from it |
|---|---|---|
| SessionStart | A session exists | how it started; in 1.0 also records `transcript_path` and `cwd` into `team-status/sessions/<session_id>.json` |
| UserPromptSubmit | A turn began; also fires when a background task wakes the session | the session's title, where it has one; no text of the prompt |
| PostToolBatch | The session is still working | nothing |
| PermissionRequest | The session asks for a permission | the tool's name, and not what the tool was asked to do |
| Notification | The session waits, or tells something | its kind and its one line |
| Stop | The turn ended | the first line of the last message in the events file; the whole message in `team-status/last/<session id>.txt`, written over at every turn |
| StopFailure | The turn ended in an error | nothing |
| SubagentStart, SubagentStop | A worker started or ended | the worker's id and kind |
| SessionEnd | The session is gone | the reason |

| Rule | Why |
|---|---|
| Writes only where the folder `team-status` exists | That folder is created when the author adds the project; until then the tool is off |
| One line of at most 3,500 bytes, appended | Two sessions that write at the same moment do not mix their lines |
| Runs in the background, refuses nothing, exits with 0 whatever happens | A session never feels it |
| A last message is cut at 64 kB | Bounds disk and payload size |

### 3.2 The fallback bridge (`hooks/status_bridge.py`, 1.0)

Registered in `hooks/hooks.json` after `autopilot_guard.py` on `PermissionRequest` and `PreToolUse` (`AskUserQuestion|mcp__ccd_turn__wrap_up`) with `timeout: 600`.

| Condition | Behaviour |
|---|---|
| Project is in `autopilot`, `team-status` does not exist, or `~/.claude/team-status/server.json` has no live local server | Exits `0` immediately with empty stdout so nothing delays ordinary work (`docs/protection.md`, Principle 1) |
| Active local server in `manual` mode | Sends `POST http://127.0.0.1:<port>/api/internal/wait` with `X-Team-Bridge` and blocks up to 540 seconds |
| Author clicks Allow or Deny on the dashboard | Prints `PermissionRequest` `hookSpecificOutput` decision JSON (`allow` or `deny` with message) |
| Author answers `AskUserQuestion` on the dashboard | Prints `PreToolUse` `permissionDecision: "allow"` with `updatedInput: {**input, "answers": answers}` |
| Author answers Desktop's `mcp__ccd_turn__wrap_up` box on the dashboard | Exits `2` and writes `[Author via Dashboard] The author answered your question: <answer>. Proceed accordingly.` to `stderr`, delivering the author's words back to the session (the same refusal path `autopilot_guard.py` already verified) |
| Author clicks `fallback_local`, server stops, or 540 seconds elapse | Exits `0` with empty stdout so Claude Desktop immediately pops up its native prompt |

## 4. Session state, native transcripts and SDK runtime

### 4.1 From events to a session's state

| State | Entered when |
|---|---|
| working | a turn began, or a heartbeat came; or the turn ended and a worker of the session still runs |
| waiting | a permission request of the session or of a worker of its; or a notification that the session needs a permission or an answer. The next event of any other kind ends it |
| idle | the turn ended, and no worker of the session runs |
| failed | the turn ended in an error |
| ended | the session ended. It is shown for a day |
| stale | it was working, and nothing came for 15 minutes. A session that crashed sends no end |

A session is joined to its role and task by the role marker that `eet role set` wrote for it. Its workers are the writing workers of the worker records that have not ended, and the reading workers whose start came and whose end did not.

### 4.2 Native session discovery and transcript reading (`native_sessions.py`, 1.0)

1. **Discovery**: Calls `claude_agent_sdk.list_sessions(directory=str(root), include_worktrees=True)` (falling back to scanning `team-status/sessions/*.json` when the SDK is absent), joins each `session_id` with `.git/team-roles/*.json`, and scans `~/Library/Application Support/Claude*/claude-code-sessions/local_*.json` read-only for Desktop custom titles.
2. **Safe path lookup**: Clients pass only `(project, session_id)`, never a filesystem path. The server resolves the `.jsonl` path from the SDK index or `team-status/sessions/<session_id>.json` and verifies it is a `.jsonl` file inside `~/.claude/` (or the test fixture root).
3. **Projection and caching**: Calls `get_session_messages(session_id, directory=str(cwd))` (or parses the `.jsonl` directly with Python stdlib if SDK is unavailable), cached by `(mtime_ns, size)`. Projects `user`, `assistant`, `thinking`, `tool_use` and `tool_result` blocks, skips `isMeta` and `<local-command-*>` / `<task-notification>` noise, strips base64 images, and folds `tool_result` entries over `16 KB` with an on-demand expand endpoint.
4. **External busy check**: `is_busy_externally(session_id, last_sdk_write_ms, busy_window_ms=5000)` returns `True` when the `.jsonl` file was modified within the last 5 seconds by an external process.

### 4.3 Unified Agent SDK runtime and message queue (`sdk_runtime.py`, 1.0)

`status/server/sdk_runtime.py` runs a dedicated daemon `asyncio` event-loop thread bridged from synchronous HTTP handlers via `asyncio.run_coroutine_threadsafe`:

1. **Per-session slot (`SessionSlot`)**: Holds `project_root`, native `session_id`, worktree `cwd`, `role`, lazy `ClaudeSDKClient`, `active_op_id`, `last_sdk_write_ms`, bounded `live_events` ring buffer (`maxlen=500`), monotonic `seq` and pending `queue`.
2. **SDK options**: Explicitly sets `cli_path` to the verified local `claude` executable, passes `resume=session_id` (or `agent=role` for a new session), `setting_sources=["user", "project", "local"]`, `permission_mode="default"`, `include_partial_messages=True` and `can_use_tool=broker.await_sdk_approval`. If `claude_agent_sdk` is not installed, runtime methods return `503 sdk_unavailable` without affecting read-only status, transcript viewing or GitHub actions.
3. **Starting a new role session (linked-worktree rule)**: Continuing an existing session always reuses its recorded worktree `cwd`. Starting a new role session from the dashboard **never uses the project's main folder as `cwd`** (`docs/protection.md`, Section 7): the server verifies that neither folder holds the team's own files (`teamlib.loads_the_team`), creates or selects a linked worktree under `.claude/worktrees/<role>-<task>` (or `records` for Coordinator), launches `ClaudeSDKClient(agent=role, cwd=worktree)`, and ensures `eet role set <role> <task>` is recorded.
4. **Submission, idempotency, queueing and interruption**: Every send carries an `operation_id` checked against `OperationLedger`. Lines beginning with `/team-` bypass the model and execute directly via `actions.py`. If the slot is running or `is_busy_externally` / recorder state shows external activity, the message enters `slot.queue` (editable and cancellable) and auto-drains once the external turn ends and `.jsonl` stays quiet for 5 seconds. `interrupt()` calls `await client.interrupt()` and closes that turn's client instance; an idle reaper closes any `ClaudeSDKClient` inactive for 10 minutes.

### 4.4 Unified approval and `AskUserQuestion` broker (`broker.py`, 1.0)

`status/server/broker.py` unifies SDK `can_use_tool` turns and `status_bridge.py` desktop turns into one `PendingApproval` state machine (`pending` -> `allowed` / `denied` / `answered` / `fallback_local` / `expired`):

1. **Input integrity and deduplication**: Rejects tool inputs over `100 KB` so truncated commands are never approved; deduplicates by `(operation_id, tool_use_id)` fingerprint.
2. **Tool decisions**: Resolves with `PermissionResultAllow(updated_input=original_input)` (`allow` once, or `allow_session` adding `tool_name` to `slot.allow_tools`) or `PermissionResultDeny(message=...)`.
3. **Structured questions**: For `AskUserQuestion`, validates every question key against `input["questions"]` and resolves with `PermissionResultAllow(updated_input={**original_input, "answers": answers})` (exact multi-select serialization verified in M6 on Mac mini). For Desktop's `mcp__ccd_turn__wrap_up`, returns the author's answer to `status_bridge.py` for `exit(2)` + `stderr` delivery.

## 5. Status record, GitHub actions and HTTP API

### 5.1 The status record (`/status.json`)

`build.project_record` builds one record per project, and the server serves them together at `/status.json`. Version 1.0 keeps `RECORD_VERSION = 1` and adds new fields as backward-compatible optional keys so older browser tabs keep rendering cleanly until refreshed.

| Field | Version | From |
|---|---|---|
| `stages` | 0.2 | Headings `Stage <n>: <title>` of the plan, and the board: closed when every task is merged, closed or dropped; open when other tasks exist; ahead when none exist |
| `tasks` | 0.2 | The board from the branch that changed it last (`records` or default branch); for an in-work task its folder on its branch counts before the board (state, holder, round) |
| `tasks[].pr`, `checks` | 0.2 | GitHub via two `gh pr list` calls cached for 60 seconds (invalidated immediately on dashboard mutations in 1.0) |
| `waiting` | 0.2 | Open PRs that only the author merges (as `approve` or `merge`): by the project map of the default branch they change a reserved or a sealed path, by either name of a renamed file; they accept a stage note, touch a standing lesson, or change the delegations file beyond what the author approved. A PR whose commit could not be fetched waits as well, marked `not_read`, board `For the author` rows, and sessions in state `waiting` |
| `roles` | 0.2 / 1.0 | Each role's newest non-stale-ended session with state, task, whole last message and workers; 1.0 adds optional `queued_count` and `pending_approval_id` |
| `events`, `problems` | 0.2 | Newest 60 activity happenings and non-fatal read errors (e.g. GitHub unreachable), each sent as codes beside English words |
| `csrf`, `can_write`, `reach`, `projects[].approvals` | 1.0 | Top-level CSRF token, connection write permission flag, active reach level, and full pending approval / question payloads |

A local branch counts before the remote copy: sessions work in worktrees of the same repository, so the server sees commits before push. It moves no ref. From GitHub it fetches only the commits of open PRs, and the tip of the default branch that they are judged against, where they are not on this computer, as objects.

### 5.2 GitHub pull request and team control actions (`authorlib.py` and `actions.py`, 1.0)

Core logic from `hooks/author_command.py` moves into pure-stdlib `tools/authorlib.py` so slash commands and `status/server/actions.py` share one implementation and one audit trail:

- `inspect_pr(root, number)` and `diff_pr(root, number, max_bytes=131072)`: Returns PR metadata, changed files, reserved path classes (`R1` to `R6`), CI checks (by default `project-tests`, `project-integrity`), body and bounded `gh pr diff`.
- `merge_pr(root, number, expected_oid, confirm_reserved=False, actor="dashboard")`: Verifies PR is `OPEN` and not draft, verifies `headRefOid == expected_oid`, refuses `R1` or `R4` unless `confirm_reserved` is `True`, delivers it as the author's word through `delivery.deliver_for_the_author` (task workflow, Section 13.7), which keeps the approval where a check has not finished, logs to `<git-dir>/team-author/commands.jsonl` with `"via": "dashboard"`, and clears `Status._pulls[root]`.
- `comment_pr`, `approve_delegation_item`, `switch_mode` (returning the full autopilot decision report on return to `manual`) and `change_worker_limit` follow the same audit and cache-invalidation rules.

### 5.3 HTTP API contract

| Endpoint | Version | Purpose | Key request / response fields |
|---|---|---|---|
| `GET /status.json` | 0.2 / 1.0 | Global status poll | `v: 1`, `projects[]`, plus optional `csrf`, `can_write`, `reach`, `approvals[]`, `queued_count` |
| `GET /api/projects/<p>/sessions/<s>/messages` | 1.0 | Paginated history | `?before=<seq>&limit=60` -> `{messages, has_more, next_live_seq}` |
| `GET /api/projects/<p>/sessions/<s>/events` | 1.0 | Incremental live stream | `?after=<seq>` -> `{events, next_seq, state, queue}` |
| `GET /api/projects/<p>/sessions/<s>/tool-output/<id>` | 1.0 | Expand folded tool output | Full untruncated `tool_result` text |
| `POST /api/projects/<p>/sessions` | 1.0 | Start new native role session | `{role, task, worktree?, prompt, operation_id}` (linked worktree only) |
| `POST /api/projects/<p>/sessions/<s>/messages` | 1.0 | Send message to native session | `{operation_id, text, queue: true}` |
| `PATCH /api/projects/<p>/sessions/<s>/queue/<op>` | 1.0 | Edit or cancel queued prompt | `{action: "edit" \| "cancel", text?}` |
| `POST /api/projects/<p>/sessions/<s>/interrupt` | 1.0 | Interrupt active SDK turn | `{}` -> `{status: "interrupted"}` |
| `POST /api/projects/<p>/approvals/<id>/resolve` | 1.0 | Resolve approval or question | `{decision: "allow" \| "allow_session" \| "deny" \| "fallback_local", answers?, message?}` |
| `GET /api/projects/<p>/prs/<n>` | 1.0 | Inspect PR details and diff | `{files, reserved_classes, head_oid, checks, body, diff}` |
| `POST /api/projects/<p>/prs/<n>/merge` | 1.0 | Approve and merge PR | `{head_oid, confirm_reserved}` |
| `POST /api/projects/<p>/prs/<n>/comment` | 1.0 | Comment on or close PR | `{body, close: false}` |
| `POST /api/projects/<p>/delegations/<gid>/approve` | 1.0 | Approve delegation `G-<n>` | `{}` (SHA-256 pinned to text) |
| `POST /api/projects/<p>/mode` | 1.0 | Switch `manual` / `autopilot` and standing `allow-reserved` | `{mode, end?, allowed_reserved?}` (returns decision report on return to `manual`; `R1` and `R4` always refused) |
| `POST /api/projects/<p>/worker-limit` | 1.0 | Set writing-worker limit | `{limit}` |
| `POST /api/internal/wait` | 1.0 | Local `status_bridge.py` wait | `127.0.0.1` + `X-Team-Bridge` only |
| `GET /pair?c=<ticket>` | 0.18 | One-time QR pairing redirect | Consumes 90s ticket, sets 90-day `HttpOnly` device cookie (`Secure` on HTTPS), redirects `303` to `/?paired=1` or `/?pair_error=expired` |
| `GET /api/devices` | 0.18 | Pairing info and authorized devices | `{routes[], ticket, devices[], last_paired_name}` (requires auth + `can_write`) |
| `POST /api/pair/new` | 0.18 | Regenerate one-time pairing ticket | `{}` -> `{ticket}` (replaces any active ticket) |
| `POST /api/pair/verify` | 0.18 | Redeem 6-digit pairing code | `{code}` (reach + `Origin` checked; 5 attempts; sets 90-day device cookie) |
| `POST /api/devices/<id>/revoke` | 0.18 | Revoke one paired device | `{}` -> `{revoked, device}` (refuses `master` or current session) |
| `GET /api/nodes` | 0.20 | Connected machines and tunnel hints | `{machines[], next_tunnel_port, hub_host}` |
| `POST /api/nodes` | 0.20 | Register a remote peer node on the Hub | `{name, url, token, tunnel_port?}` -> `{node, probe}` (loopback, Tailscale or HTTPS URL only) |
| `PATCH /api/nodes/<id>` | 0.20 | Rename Hub or peer display name | `{name}` -> `{ok, id, name}` |
| `POST /api/nodes/<id>/test` | 0.20 | Probe peer connectivity and refresh cache | `{}` -> `{ok, rtt_ms, error, last_seen}` |
| `POST /api/nodes/<id>/remove` | 0.20 | Remove a remote peer and its snapshot | `{}` -> `{removed}` (refuses Hub) |
| `PATCH /api/workspace/projects/<p>` | 0.20 | Update dashboard-only project metadata | `{title?, pinned?, archived?}` persisted in `workspace.json` (never touches git repos) |
| `POST /api/workspace/reorder` | 0.20 | Persist drag-and-drop project order | `{group, ordered_labels[]}` |
| `POST /api/machines/<m>/projects` | 0.20 | Add a team project on Hub or online peer | `{path, title?}` (proxied over `X-Team-Peer`; returns `409 machine_offline` if peer is down) |
| `POST /api/machines/<m>/projects/<p>/forget` | 0.20 | Remove a project from board only | `{}` (records path for re-add discovery; git files and records stay intact) |

## 6. Commands and installation runtime

Run in the team's repository:

```
uv run python -m status.server add <project folder>      turn the tool on for a project, and put it on the list
uv run python -m status.server forget <project folder>   take it off the list; what was recorded stays
uv run python -m status.server list                      the projects on the list
uv run python -m status.server text [<project folder>]   the status as text
uv run python -m status.server build [<project folder>]  the status record, as JSON
uv run python -m status.server serve [--port 8765] [--reach local|lan|public] [--public-origin https://...] [--allow-lan-writes]
                                                         the page; prints its address for each way in
uv run python -m status.server start [--port …] [--reach …] [--public-origin …] [--allow-lan-writes]
                                                         the same in the background; run again, it finds the page that runs
uv run python -m status.server stop                      end the page that runs in the background
uv run python -m status.server pair                      mint a 90s one-time 6-digit code and QR pairing links
uv run python -m status.server peer-info                 print this node's machine id, name, port and peer token as JSON
uv run python -m status.server peer-add --name … --url … --token …
                                                         register a remote peer status server on this hub
uv run python -m status.server node-name "<name>"        set this machine's display name on the dashboard
```

The project list (`projects.json`), browser secret (`token`), paired devices (`devices.json`, `0600`), workspace preferences (`workspace.json`, `0600`), peer registry (`peers.json` and `peer_cache/`, `0600`), loopback bridge secret (`bridge.secret`, `0600`), running server metadata (`server.json`) and server log (`server.log`, `0600`) live in `~/.claude/team-status/`, outside every project. `start` runs the server in its own session until the computer restarts, and automatically restarts a server from an older `VERSION`. `serve` answers from `status/ui/dist`, built with `pnpm --dir status/ui build`.

**The author's command and installed runtime.** From any Claude Code session:

```
/team-dashboard ["<project folder>"] [local | lan | public | stop | forget] [--public-origin https://...] [--allow-lan-writes]
```

Inside a team project (0.10.0+), `hooks/author_command.py` carries it out; outside a project, the plugin's skill `author/skills/team-dashboard/SKILL.md` carries it out (`docs/deployment.md`; D-61, D-63). In 1.0, `tools/installed.py` and `hooks/author_command.py` ensure `<installed>/.venv` is synchronized via `uv sync --locked` before starting `status.server` with `<installed>/.venv/bin/python`; if `uv` is missing, the server falls back to system `python3` in degraded mode (status, stdlib transcript viewing and GitHub actions still work, while SDK message sending reports `503 sdk_unavailable`).

## 7. Server reach, `--reach public` and security

| Point | Behaviour |
|---|---|
| Whom it answers | As far as `--reach` says (table below); open-internet requests are refused at every level |
| The secret | The address `serve` prints ends in `?k=<secret>`. The first answer sets an `HttpOnly; SameSite=Strict` cookie (plus `Secure` on HTTPS `--public-origin`) and the page strips `?k=` from the URL; without it the server answers `403` |
| How fresh | A status record is rebuilt at most every 2 seconds; GitHub is asked at most every 60 seconds per project (and cleared immediately after a dashboard PR mutation) |
| Clean shutdown | `ThreadingHTTPServer` sets `daemon_threads = True` so blocked hook long-poll threads never hang `stop` or `SIGTERM` |
| Unreadable project | Named with the reason while other projects continue to render |

### 7.1 Reach levels and `--reach public` dual topologies

| `--reach` | Whom the server answers | Write permission (1.0) | Address form |
|---|---|---|---|
| `local` | This computer only (`127.0.0.1`) | Read and write | `http://127.0.0.1:8765/?k=<secret>` |
| `lan`, the default | Local network (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.0.0/16`) | Read-only by default (`403` on writes unless `--allow-lan-writes`) | `http://<lan ip>:8765/?k=<secret>` |
| `public` | Author's own devices over private network (`100.64.0.0/10`) or explicit HTTPS tunnel (`--public-origin`) | Read and write | `http://<tailscale ip or DNSName>:8765/?k=<secret>` or `https://<public-origin>/?k=<secret>` |

| `public` topology (1.0) | Socket addresses and headers | Server enforcement |
|---|---|---|
| Direct Tailscale IPv4 or MagicDNS | `client` and `dialed` both lie in `100.64.0.0/10` (`kind == "public"`); `Host` and `Origin` may carry the IPv4 or `Self.DNSName` | `answers("public", ...)` accepts matching `100.64.0.0/10` pairs; `allowed_origins` includes the Tailscale IP and `Self.DNSName` from `tailscale status --json` |
| HTTPS Tailscale Serve or reverse tunnel | Socket sees `127.0.0.1` (`local`); browser sends `Origin: https://<host>[:port]` | `--public-origin https://<host>[:port]` (must be `https://`, saved in `server.json`): admits exact matching `Origin` on loopback proxy requests and adds `Secure` to `Set-Cookie`; never trusts `X-Forwarded-For` |

Additional rules: `--no-token` beyond `local` is refused; IPv4 is judged uniformly so browsers trying IPv6 fall back cleanly; every `POST` and `PATCH` requires `Cookie`, `X-Team-CSRF` (`hmac_sha256(token, "team-status-csrf")[:32]`) and an `Origin` in `allowed_origins`; `/api/internal/*` requires `127.0.0.1` and `X-Team-Bridge`.

## 8. The page and its languages

| Screen | Address | Content (0.2 + 1.0) |
|---|---|---|
| Inbox | `/` | What needs the author across all projects: PR rows with checks (by default `project-tests`, `project-integrity`), `R1`–`R6` badges, GitHub link, diff sheet and commit-pinned approve/merge (`R1`/`R4` confirmation modal); permission rows with command/path and allow/deny/fallback buttons; `AskUserQuestion` option and text inputs; delegation `G-<n>` approvals |
| All projects | `/all` | Each project's stage progress bar, current stage, and counts of working, idle and waiting sessions |
| Board | `/p/<project>` | Plan stages, project header `manual` / `autopilot` mode capsule (with `allow-reserved` and worker-limit controls), read-only banner on `lan`, compact single-line waiting strip, and four-column task board |
| Roles | `/p/<project>/roles` | Pure role list (no duplicate waiting block): one lane per role with state, task, PR and checks, queued count, and inline amber request summary or newest message preview |
| Activity | `/p/<project>/activity` | Project happenings, newest first |
| Nodes & devices | `/devices` | Unified two-tab view: connected Hub and remote Peer machines (status, RTT test, SSH reverse-tunnel wizard) and authorized mobile/browser viewing devices |

Clicking a role opens the unified `RolePanel` beside the list (overview + full native conversation timeline with paginated history, live `text_delta` / `thinking_delta`, collapsible tool blocks, inline approval card, message composer, interrupt button and editable/cancellable queue strip). The page polls `/status.json` every 5 seconds, reports silence after 15 seconds, and supports `?sample` for offline UI preview.

**Languages (`status/ui/src/words.ts` and `status/ui/src/words.test.ts`).** A button in the sidebar (or top bar on phones) switches between English and Chinese, stored per device. Every UI string lives once per language in `WORDS.en` and `WORDS.zh`; `words.test.ts` requires identical key paths, non-empty strings, and zero 2+ letter Latin words in `WORDS.zh` except `GitHub` and `Claude` (so Chinese UI avoids bare `PR`, `Diff`, `ID` or `OK`).

## 9. Privacy and safety

| Point | Rule |
|---|---|
| What is stored | Event lines (`events.jsonl`), newest last message (`last/<id>.txt`), and session path index (`sessions/<id>.json`) inside the project's git folder; full conversation history stays in Claude Code's own `~/.claude/projects/*.jsonl`. Nothing is ever committed |
| Network exposure | `lan` traffic is unencrypted HTTP and therefore read-only by default in 1.0; remote read/write access uses Tailscale (`100.64.0.0/10`) or HTTPS (`--public-origin`) |
| Role isolation | `hooks/command_guard.py` and `hooks/write_guard.py` close `team-status` (protecting `token` and `bridge.secret`) alongside `team-author` and `team-roles`; every dashboard write is audited in `team-author/commands.jsonl` and surfaced on return to `manual` |
| Turning it off | `forget` removes a project from the page; deleting the `team-status` folder stops both `status_recorder.py` and `status_bridge.py` |

## 10. Testing architecture and `--reach public` verification

### 10.1 Four-layer test pyramid

| Layer | Execution venue | Coverage | Harness |
|---|---|---|---|
| L1 Backend offline unit and concurrency tests | MacBook & CI (`uv run pytest`) | Security/CSRF/`public` gate, GitHub and mode actions, `.jsonl` discovery/folding, SDK runtime queueing/idempotency/interrupt, `ApprovalBroker`, `status_bridge.py` fallback, `team-status` guard | `tmp_path` real git repos, loopback `ThreadingHTTPServer`, `fake_gh`, injected `FakeSDKClient`, `conftest.py` guard forbidding local `claude` |
| L2 Frontend interaction tests | MacBook & CI (`pnpm --dir status/ui test`) | CSRF header injection, `lan` read-only button disabling, `R1`/`R4` confirmation modal, approval double-click guard, `AskUserQuestion` form validation, message queue edit/cancel, `words.test.ts` | `vitest` + `jsdom` + `@testing-library/react` + mocked `fetch` |
| L3 Repository consistency gates | MacBook & CI (`uv run pytest tests/repo`) | Bilingual doc line-for-line isomorphism (including `status.md` and `status_ZH.md`), links, `hooks.json` parity, role files, credential scan, `VERSION` and `CHANGELOG.md` | Existing `tests/repo/` suite |
| L4 Live Claude Code, SDK and `--reach public` tests | **Mac mini only** (`scripts/verify_macmini_live.py --on-mac-mini`) | Real `claude` CLI + `claude-agent-sdk` end-to-end loop, real Tailscale / HTTPS `--reach public` access and mutations, real-model smoke test | Hostname + `--on-mac-mini` gate, loopback fake Anthropic server for zero-cost deterministic CLI tests, real remote device test for `public` |

### 10.2 Dedicated `--reach public` verification plan

1. **Offline contract suite (`tests/status/test_public_reach.py`, MacBook & CI)**: Verifies `answers("public", client, dialed)` on `100.64.0.0/10` pairs, open-internet (`8.8.8.8`) and cross-network (`192.168.x` to `100.64.x`) refusal, MagicDNS `Host` and `Origin` from `tailscale status --json`, `--public-origin https://...` loopback admission and `Secure` cookie, `403` on missing `?k=` or spoofed cross-port `Origin`, and `lan` read-only enforcement vs. `--allow-lan-writes`.
2. **Mac mini live `--reach public` verification (`scripts/verify_macmini_live.py --on-mac-mini --mode public-net`)**:
   - Starts `status.server start --reach public` on Mac mini (plus `--public-origin` when HTTPS Serve / tunnel is present) and verifies `tailscale status --json` resolves Mac mini's real `100.x.y.z` IP and `DNSName`.
   - Connects from a second device on the same private network: confirms `403` without `?k=`, `200` with `?k=` setting the `HttpOnly` cookie and stripping `?k=`, and confirms source addresses lie in `100.64.0.0/10` (or trusted `public-origin`).
   - Exercises authenticated mutations over the live `public` link with `X-Team-CSRF` (send message, approve tool, answer `AskUserQuestion`, execute a test PR action) and confirms spoofed `Origin` returns `403`.
   - Updates `docs/dependencies.md` (advancing entry 76 from untried to verified with date and Mac mini evidence, plus new SDK entries) and Section 11 below.

## 11. What is built (0.2), and milestones for 1.0

### 11.1 Built in 0.2

| Step | State from 0.2 |
|---|---|
| A try of the events in the desktop app | Done: `docs/dependencies.md`, entry 73 |
| The recorder, the builder, the server, the text form, with their tests | Built |
| The read-only page (five screens, record and bilingual word tests) | Built; interactive screen tests are added in 1.0 (M4) |
| The three levels of reach (`local`, `lan`, `public`) | `local` and `lan` tried on computer and phone; `public` verified live on Mac mini in 1.0 (M6: `100.64.0.0/10` Tailscale + MagicDNS + `--public-origin`) |
| Live session trial in a throwaway project | Done with one desktop role session; whole-team live trial pending |
| English and Chinese switching, `/team-dashboard` and background server | Built and tried |
| Open change requests in the inbox | Not built: a change request has no state the tool can read yet |

### 11.2 Implementation milestones for 1.0

| # | Milestone | Deliverables | Verification gate |
|---|---|---|---|
| M1 | Safety guards, `authorlib.py` extraction and `public` gateway (built in 0.17.0) | `tests/conftest.py` MacBook guard; `tools/authorlib.py` shared actions; `command_guard.py` / `write_guard.py` closing `team-status`; upgraded `status/server/web.py`, `background.py`, `__main__.py` with CSRF, write gate, `--reach public` dual topologies and `--public-origin`; `installed.py` `.venv` sync | `uv run pytest tests/status/test_public_reach.py tests/status/test_status.py tests/hooks/test_autopilot.py tests/hooks/test_command_guard.py tests/hooks/test_write_guard.py` |
| M2 | GitHub actions and native transcript reader (built in 0.17.0) | `status/server/actions.py`, `status/server/native_sessions.py` (with stdlib fallback), `hooks/status_recorder.py` `transcript_path` recording, `build.py` backward-compatible `RECORD_VERSION = 1` fields | `uv run pytest tests/status/test_actions.py tests/status/test_native_sessions.py tests/hooks/test_status_recorder.py` |
| M3 | Unified SDK runtime and approval broker (built in 0.17.0) | `pyproject.toml` `claude-agent-sdk`, `status/server/broker.py`, `status/server/sdk_runtime.py` (with linked-worktree enforcement for new sessions), `hooks/status_bridge.py` (`AskUserQuestion` + `mcp__ccd_turn__wrap_up`), `hooks/hooks.json`, `author/skills/team-dashboard/SKILL.md` | `uv run pytest tests/status/test_broker.py tests/status/test_sdk_runtime.py tests/hooks/test_status_bridge.py tests/plugin/test_package.py` |
| M4 | Interactive frontend and L2 tests (built in 0.17.0) | `status/ui/src/api.ts`, `conversation.tsx`, `pr-sheet.tsx`, updated `views.tsx`, `panel.tsx`, `App.tsx`, `model.ts`, `record.ts`, `words.ts`, `interaction.test.ts` | `pnpm --dir status/ui test && pnpm --dir status/ui build` |
| M5 | Documentation sync and full MacBook regression (built in 0.17.0) | Updated `docs/status.md` (`_ZH.md`), `docs/commands-and-modes.md`, `docs/deployment.md` (`_ZH.md`), `docs/DESIGN.md` (`_ZH.md` Sections 4.3, 10 and 11.4), `VERSION`, `CHANGELOG.md` | Full `uv run pytest` and `pnpm --dir status/ui test && pnpm --dir status/ui build` pass on MacBook with zero `claude` calls |
| M6 | Mac mini live SDK and `--reach public` verification (verified on 5 Dec 2026) | `scripts/verify_macmini_live.py --on-mac-mini` (fake-model CLI loop + live `public` network + real-model smoke) and two-device Tailscale + LAN cross-host trials; updated `docs/dependencies.md` (entries 76 and 90) and `docs/decision-log.md` | All L4 checks passed on Mac mini (`Claude Code 2.1.306`, `claude-agent-sdk==0.2.190`, `Tailscale 1.106.4`) and evidence is recorded in `docs/dependencies.md` |
