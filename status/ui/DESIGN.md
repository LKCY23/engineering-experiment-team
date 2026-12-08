# DESIGN.md

Team status: the page of the status tool. Fourth design round, 5 Dec 2026 (0.18.0 mobile device pairing refinement). Preserves the Round 3 Linear-inspired visual system and tokens while adding QR + 6-digit device pairing and per-device revocation.

## 1. Surface & Mode
- **Scenario**: 2. Product app & control plane (Refinement of 0.2)
- **Mode**: Operate
- **Delivery Stack**: Mode B: React + Vite + Tailwind + shadcn/ui, with live `/status.json` + `/api/*` and offline `?sample` stateful prototype mode
- **Visual Direction**: Linear's restrained craft. Dark first, cool neutral greys, small precise type, 1px hairline borders, colour only where it carries a state. One indigo accent for selection, focus and working sessions; amber dot/text (never a filled block) for items waiting on the author. High signal-to-noise ratio: controls live inline in hairline rows or quiet right-hand drawers, never nested cards.

## 2. Color Tokens (Semantic First)
Dark, then light.
- `--bg-canvas`: #0E0F11 / #FBFBFC (page, sidebar)
- `--bg-surface`: #16171A / #FFFFFF (lists, panels, drawers)
- `--bg-subtle`: #1E2024 / #F1F2F4 (hover, selected row, composer well)
- `--border-default`: #26282D / #E4E5E9 (1px hairlines)
- `--ink-primary`: #EDEEF0 / #17181B
- `--ink-secondary`: #9A9CA5 / #5F616A
- `--accent-primary`: #7C8CF8 / #4F5BD5 (selection, focus ring, working state, primary commit action)
- `--status-warning`: #E5A645 / #9A5B00 (needs the author, `review-gate` pending)
- `--status-positive` / `--status-danger`: #4CC38A / #1F8A5B and #F0736A / #C4372F
- Every state pairs a Lucide icon or dot with a word, never colour alone.

## 3. Typography & Rhythm
- **UI Sans**: `"Inter Variable", "Inter", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", system-ui, sans-serif`, features `cv11`, `ss01`
- **Data / Mono**: `"JetBrains Mono Variable", ui-monospace, SFMono-Regular, Menlo, monospace`, strictly for task ids, branches, commit SHAs, reserved class codes, shell commands, tool outputs and unified diffs
- **Scale**: 11px meta / 12px table & badge / 13px body / 14px row title / 16px sheet title
- **Numeric Rule**: `font-variant-numeric: tabular-nums` on all counts, times, diff `+add/-del` stats and steppers
- **Spacing Base**: 4 / 8 / 12 / 16 / 24 / 32; rows 36–44px high; minimum 40–44px touch targets on `<768px` mobile
- **Radius & Depth**: 6px controls, 8px panels/dialogs; 1px borders; soft shadow on sheets/dialogs only

## 4. Interactive Surfaces (0.2 + 1.0)
- **Shell & Reach**: Left sidebar (inbox, all projects, project list, theme & language switches); mobile bottom navigation bar; quiet `LAN · Read-only` indicator disabling mutating buttons whenever `canWrite` is false.
- **Inbox (`/`)**: Flat hairline rows (`border-b`) grouped by project with inline actions:
  - *Permission*: `<Mono>` command/path preview + `Allow once` / `Allow session` / `Deny` buttons.
  - *Question (`AskUserQuestion`)*: compact radio/multi-select option buttons + optional custom reply input + `Reply`.
  - *Pull request*: check triad (`tests`, `team-check`, `review-gate`), `R1`–`R6` badges, `Inspect diff` sheet button, and commit-pinned `Merge` (`R1`/`R4` opens confirmation `Dialog`).
  - *Delegation (`G-<n>`)*: bounds summary + `Approve` button.
- **Unified `RolePanel` (`Sheet`, `600px` desktop / `100vw` mobile)**: Header with role badge, live state, optional custom title, and `Conversation` | `Overview` tab toggle. Conversation timeline holds `Load earlier`, user/assistant turns, collapsible `Thinking` and `Tool` disclosures (`<Mono>` output + `Show full output`), live streaming indicator + `Interrupt`, pinned pending approval/question bar, editable/cancellable busy-session queue strip, and `Cmd/Ctrl+Enter` composer.
- **PR Diff Sheet (`Sheet`, `680px` desktop / `100vw` mobile)**: Head SHA, check triad (`tests`, `team-check`, `review-gate`), `R1`–`R6` badges, `+add/-del` file list, horizontally scrollable `<Mono>` unified diff (`bg-positive/10` / `bg-danger/10`), comment/close strip, and commit-pinned squash merge.
- **Project Controls, Board & Roles (`Board` / `Roles` / Header)**: Interactive `Manual` / `Autopilot` mode capsule opening `ModeDialog` (mode switch with natural stop phrase, return-to-manual summary report, standing `allow-reserved` toggles for `R2`/`R3`/`R5`/`R6` with `R1`/`R4` locked, parallel writing-worker stepper `0`–`6`), plus `+ New session` dialog (linked worktree). On `Board`, project waiting items collapse to a compact single-line strip (`~40px` per row, keeping the 4-column task board above the fold; `AskUserQuestion` rows open `RolePanel` on click). On `Roles`, the duplicate waiting section is omitted so the role list leads immediately, with waiting roles surfacing an inline amber request summary in their row.
- **Language & Keys**: `Cmd/Ctrl+K` command menu; Escape closes sheets/dialogs; every UI word lives in `src/words.ts` in both English and Chinese (`WORDS.zh` stays pure Chinese outside `GitHub` and `Claude`).
- **Device Pairing & Management (`PairDialog` & `PairingGate`, 0.18.0)**: Quiet `Devices <n>` hairline button in the top header beside `Jump to ⌘K` (plus `Cmd/Ctrl+K` entry; hidden on read-only LAN). `PairDialog` (`Dialog`, `490px`) separates sections by `1px border-t` hairlines: reachable route selector pills (`Public encrypted`, `Private network`, `Local network`), side-by-side high-contrast SVG QR code (`144×144px` on white pad) + copyable `<Mono>` origin + `tabular-nums` 6-digit one-time pairing code (`90s` live countdown with refresh), and flat `divide-y` authorized device rows with inline `Revoke` confirmation. Unauthenticated mobile/browser entry renders `PairingGate` (`390px`-friendly centered 6-cell numeric OTP input with `44px+` touch targets, auto-advance/paste, and 90-day session footer).

## 5. Hard Bans for This Project
- No emoji or unicode glyphs as UI icons; Lucide only.
- No nested cards inside cards, no gradients, no decorative blur, no filled colour blocks for states.
- No monospace on prose labels.
- No hand-made dialogs, menus or drawers; `shadcn/ui` Radix primitives only.

## 0.20 Multi-machine workspace & Round 5 Craft UI

- **Inset-Surface App Shell:** Deep canvas (`#0B0C0F` dark / `#F3F4F7` light) behind the `252px` sidebar; elevated `rounded-xl` main workspace panel (`#12141A` / `#FFFFFF`) with subtle top hairline highlight, high-contrast `#0B0C0F` ink on `#7C8CF8` dark primary buttons, and recessed `.seg-track` segmented controls.
- **Multi-machine navigation & workspace project management (`workspace.json`):** Dynamic machine scope segmented switcher (`All` + full machine names, never cryptic abbreviations), `Pinned` section (machine name in tooltip, never an inline badge), collapsible per-machine project groups with `+` add-project trigger and live breathing indigo dots on active projects, HTML5 drag-and-drop reorder within Pinned and each machine group (no Move up / Move down items in menus), inline sidebar rename, 4-item `⋯` menu (Pin/Unpin, Rename, Archive/Unarchive, Remove from board), and collapsible `Archived` drawer excluded from active Inbox counts.
- **Upgraded Overview & Unified Nodes/Devices (`/devices`):** Interactive filter pills (`All` / `Waiting on you` / `Running`), machine group headers with `+ Add project` and `Machine view`, proportional stage progress bars, expandable inline quick-approvals inside Overview, offline read-only snapshot banners when a peer disconnects, and a 2-tab `Nodes & devices` view combining `Machines` (Hub/Peer status, RTT connection test, SSH reverse-tunnel wizard) with `Viewing devices` (QR + 6-digit OTP pairing & device revocation).

## 0.21.1 Mobile Functional Parity & Multi-Session Control

- **Scenario & Mode:** Scenario 2 (`Operate` Control Plane — Refinement). Preserves the exact Linear-inspired semantic tokens (`--background`, `--card`, `--primary`, `--warning`, `--positive`, `--danger`), type scale (`11/12/13/14/16px`), `tabular-nums`, and `40–44px` mobile touch targets.
- **1-Tap Mobile Conversation & Navigation Parity:** 5-item mobile `BottomBar` (`Inbox`, `All projects`, `Board`, `Roles`, `Devices`) gives 1-tap access to project sessions/conversations from any screen, paired with a 1-tap `Coordinator` chat trigger in `ProjectControlBar` and multi-session + `Coordinator` / `+ Start session` actions inside `TaskPanel`.
- **Multi-Session Role Addressing:** `build.roles_of()` retains concurrent live sessions of the same role (working, waiting, queued, pending approval, or open-task sessions) alongside the newest session per role; the UI addresses sessions by `sessionId` (`roleKey`) so parallel workers/reviewers open and message independently.
- **Complete Question/Approval & Mobile Composer Parity:** `InlineAskBar` renders multi-question (`1/N`) and `multiSelect` `AskUserQuestion` prompts, offers `Answer locally` (`fallback_local`) on live approvals, falls back gracefully to `sendMessage` when an `answer` waiting row has no active `approvalId`, and replaces dead buttons on expired desktop-only permissions with a clear notice + `Open conversation` link. `ConversationView` hides desktop keyboard hints on `<768px` and adds a toggleable `/team-*` quick-command bar.
- **Mobile Workspace, Heartbeat & Kanban Ergonomics:** Mobile `Header` displays the live connection dot and active project's machine badge; `MobileProjectSheet` gains machine scope switcher, collapsible machine groups, per-row `ProjectActionMenu` with `<768px`-only `Move up` / `Move down` touch reordering (keeping desktop menus uncluttered per HTML5 drag-and-drop), `<Live />` heartbeat + node summary footer, and `?sample` selector. `BoardView` adds a `<1024px` recessed `.seg-track` column filter pill bar with `tabular-nums` counts while preserving the 4-column desktop grid.
