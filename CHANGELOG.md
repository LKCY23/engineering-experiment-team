# Changelog

Every change to the team's files has an entry here, newest first. A release turns its entry into the release notes (`docs/maintenance.md`, Section 6).

## 0.29.0, not yet released

Issues closed since 0.28.0: #162, testing and code review; #140, whose first part came with 0.21.0.

Testing and the review of code work from the same five questions (D-81): is it right, does it fit together, does it work at real size, does it fail safely, is it worth keeping?

**After the update** a task that has passed and is not merged needs its pull request's body refreshed once, with `eet check --task <id> --pr-body`, since one line of the body has new words. Deliver such tasks before the update where you can: one whose pass check 9 now refuses needs another round, with a report and a review. Start fresh sessions of the roles.

- **The code configuration (`skills/team-review-code/`):** the five questions, and checks that only a matching diff triggers. A routine command may rest on green CI or on the output that the report quotes; what decides a number, a held-out guard or the cost of a hot path the Reviewer checks itself. The light pass runs nothing (#140), also where a brief asks for a run of the Reviewer's, and is not for a change of a hot path's cost.
- **`to fix` on a code task** is closed before the pass, or its fix lies outside `May write` and in a named task that lands before the next large batch. Before, a task could pass with one open. Check 9 of `eet check --task`, and so the delivery, refuses a pass that leaves one open without saying `May write` and naming another task, and on any kind of task a pass with an open `blocks`, or with a finding whose weight cannot be read. A finding of an earlier review with such a weight is not passed over by leaving it out: an entry of `Earlier findings` says `fixed`, or `withdrawn` with its evidence, or on code that its fix lies outside `May write` and which task carries it. An entry in a review between counts, and the newest review is the one that is judged. The checks of the whole project do not ask this, so closed tasks stay as they are. In round 1 such a finding outside `May write` goes to the Coordinator, and the Coordinator's own texts say so. Unrequested or duplicated code, a key test that cannot fail, and avoidable cost that grows with the problem size have this weight. The other four configurations stay as they were.
- **The Developer (`agents/developer.md`)** profiles code that runs per step, row, candidate or round once at the largest real size, and reports a `Cost:` line. Tests may be retired within stated limits, each listed under `Retired tests:`. Both fields are optional, and the form of the records is the same.
- **The Experimenter (`agents/experimenter.md`)** treats the first heavy job of a batch as the pilot, and explains a deadline miss or a slowdown before launching the rest, CPU time against elapsed time first.
- **The body of a pull request (`tools/check.py`)** says "as last confirmed by the Reviewer".

## 0.28.0, 26 Dec 2026

Issues closed since 0.27.1: #163, the boundary work, with this last phase.

Phase 5 of the boundary work (D-80): a project holds none of the team's files, and the plugin is the only way in which it has the team.

**After the update** nothing is to be done in a project that went over with 0.27.0 or 0.27.1. It may take the three files and the workflows that were left for GitHub out with `deploy.py remove` of 0.27.1, before the update or after it. A project that still holds the team's files goes over with 0.27.1 first: this release refuses it, and says so (`docs/plugin.md`, Section 7).

- **Gone:** the team's CI workflows (`ci/`), the settings fragment, the blocks for `CLAUDE.md` and `CODEOWNERS`, `/team-deploy`, `/team-update migrate`, and of `tools/deploy.py` all but `setup`, `switch` and `status`. `tools/check.py` has no part for GitHub any more: `--ci`, `--review-gate` and `--reserved-gate`. Whether a task was passed is asked by the delivery alone. Where the team has an account of its own on GitHub, the author writes the code owners of the reserved paths.
- **Check 7 (`tools/check.py`):** a record that names a file of the team's as an input passes after that file has left, if the file was there in the commit that changed the record last. A name that was wrong then fails as before, and so does one in a record that is written or changed later.
- **Check 8** says that the project holds none of the team's own files. What was left for GitHub after the bridge is a note.
- **The default checks of a delivery** are `project-tests` and `project-integrity`. A project map that names others under `delivery.checks` is followed as before.
- **The status page finds what waits for the author itself:** by what a pull request changes and the project map of the default branch, with the same rules as the delivery (`authorlib.only_the_author_merges`). A renamed file counts by both its names. It is judged against the default branch as GitHub has it. A commit that is not on this computer is fetched, without moving a ref; where it does not come, the pull request waits for the author, and the page says that it was not read. Before, the page read the label `needs-author`, which only the team's workflow set.
- **The commands have one name:** every message, role and skill says `eet role`, `eet bus`, `eet check` and `eet deliver`. The guard gives a delivery its ticket under that name alone, and lets `cd <worktree> &&` stand before it where that leads to the Coordinator's own worktree, as a session of the app in another folder needs it.
- **A sealed path is the author's to merge** also where the project map does not list it under `reserved` (`tools/delivery.py`). Before, the delivery looked at the sealed paths only where a reserved one was touched.
- **The author's links to the old commands** `~/.claude/skills/team-deploy` and `~/.claude/skills/team-dashboard` are taken away by the first installation, update or switch with this release, where they lead into the old clone. `/eet:team-dashboard` comes with the plugin.
- **Writing workers (`hooks/worker_guard.py`):** where git tracks nothing under `.claude/`, the folder of the workers' own worktrees counted as uncommitted work, and no second worker could start.
- **This repository's own CI:** the job of the status page ran for no change of the page's own files, since the pattern of its paths did not fit them.

## 0.27.1, 26 Dec 2026

Issues closed since 0.27.0: none. Issue 163, the boundary work, stays open until its last phase.

A fix for a project with many runs: `team-check` came within seconds of its limit of 10 minutes on GitHub, and could have failed on time alone.

**After the update** a project whose sessions load the plugin renews the check tool that GitHub runs with `deploy.py bridge` of this release, in a pull request of its own (`docs/plugin.md`, Section 7). The check tool that is merged judges that pull request, so it is the last slow one.

- **The lists of checksums are read once (`tools/check.py`):** for every run that a table or a figure names, check 6 read the folder of the runs, `SHA256SUMS` and every `*.sha256` again. It now reads them once for a command, and finds the same runs.

## 0.27.0, 25 Dec 2026

Issues closed since 0.26.0: none. Issue 163, the boundary work, stays open until its last phase.

Phase 3 of the boundary work (D-79): a project that holds the team's files goes over to the plugin in one pull request. Until it does, everything there works as before.

**After the update** nothing is to be done. `docs/plugin.md`, Section 7, says how a project is brought over, and in which order: every session of Claude Code in it is closed before the pull request is merged.

- **The bridge (`tools/deploy.py bridge`):** the agents, skills, hooks, settings, tools and the block in `CLAUDE.md` leave. The three files that GitHub's checks take, the workflows and a lock that names them stay until the project has checks of its own. The deny rules on the sealed paths become the project's. `--show` writes nothing. It runs from an installed release, and from 0.24.0 on no update has to go before it.
- **A bridged project is one of the plugin's (`tools/teamlib.py`, `tools/installed.py`, `tools/selfupdate.py`):** `setup`, `switch`, `status` and `/team-update` take it as such. `install` and `update` do not put the files back. A worktree or a main folder that still holds them sets no role until it has the default branch. Any hook, skill or role of the team that comes back is seen.
- **`review-gate` fails closed (`ci/team-ci-check.yml`):** where the check tool is missing, breaks or gives no answer it says `failure`. A missing tool passed before. The job runs nothing that a pull request brings, but at the first deployment, where the default branch has neither the team's lock nor its map. An update from before 0.10.0 needs the required checks taken off for its merge.
- **An ordinary pull request (`tools/check.py --ci`)** that changes nothing of the team's is not held by faults in the team's records: they are warnings there, on GitHub's page as well. So is a result without provenance that it does not touch. What it does itself still fails, and so does every fault on a pull request of the team's and on the default branch.
- **What was merged before the bridge (`tools/delivery.py`)** in a project without `delivery.py` is not looked at for a delivery.

## 0.26.0, 25 Dec 2026

This release holds 0.25.0 as well, which was not published by itself. Issues closed since 0.24.0: none. Issue 163, the boundary work, stays open until its last phase.

Phase 2 of the boundary work (D-76): the team as a plugin, for the sessions that are started with it and no other. A project that holds the team's files itself is updated and works as before, and its ordinary sessions are held as before: it is moved in a later release. A new project can begin with the plugin.

**After the update** nothing is to be done in a project that holds the files. `docs/plugin.md` says how a new project begins, and how the sessions of each host are started.

- **The plugin `eet` (`.claude-plugin/`, `hooks/hooks.json`, `bin/eet`):** the roles, the skills and every hook, loaded into one session. `eet role`, `eet bus`, `eet check` and `eet deliver` run the tools. The texts of the roles and skills name them, load `eet:team-protocol` themselves, and stop where the shell does not find `eet`; `deploy.py` writes them into a project with the names that hold there.
- **Releases side by side (`tools/installed.py`, `tools/deploy.py`, `tools/selfupdate.py`):** each release has a folder that is never changed. A project is put on one by a link, only while nobody holds a role in it. A session whose marker names another release than the loaded one changes nothing. A release is taken away by hand, and not while anything refers to it. One release of the status server runs on a computer.
- **A new project (`deploy.py setup`):** gets the project's own files and none of the team's.
- **The command line (`status/server/`):** starts and resumes every session of a role with the plugin, its agent, and settings that keep agent teams and auto memory off. `team-status resume <slot>` replaces `claude --resume`. An ordinary session gets nothing. No session starts or stops the host.
- **The desktop app:** a role's session is started without `cwd`, or it is refused; no role uses agent teams; `eet role holders` shows whether a session took up its role.
- **Checks that the project owns (`templates/project-ci/`, `docs/project-ci.md`):** a workflow with `project-tests` and `project-integrity`, and a script that judges provenance, checksums and the archive by one configuration. Nothing overwrites them.
- **A provenance file** has two more fields, `output_sha256` and `script_sha256`, and may have `output` and `source_pr`. Files that are there stay as they are.
- **An ordinary session with the plugin** is told once that it has no role, and nothing holds it. The plugin does nothing beside a project's own copy of the team.
- **New in the project map:** `record_format`, the form of the project's records. A map without it has the form 1.

After the independent review (D-77), the first two in every project that is updated, with the team's files as well:

- **A session keeps its rules wherever its shell goes (every hook, `tools/slots.py`):** in a folder outside the project, and in another project, whatever lies there, the project counts that it was started in. A `cd` left the command guard behind before. A role is set in a worktree of that project alone.
- **What no session runs (`hooks/command_guard.py`):** a hook of the team by hand, since what it is handed is made up, the author's word among it; `selfupdate.py`; and `deploy.py` with `install`, `update` or `remove`. `/team-update` and `/team-deploy` do it in their own hooks, as before.
- **A session that was started as a role** reads and sets that role and no other, and does nothing else until then. `eet role set` is a call of its own.
- **A session whose marker is missing** is resumed with the plugin and its guards, and uses no agent teams. A message from the page to a role of another release is refused at once.
- **An installed release** is closed for writing. It is not installed without its Python environment, and a page that did not come is fetched by installing again. The status page names the release that the project uses.
- **`ci/integrity.py`** judges an output where what vouches for it changed, by a rename as well, and a file that became a link. A bare name in a list is a file beside the list. `project-integrity` runs on `PROJECT_CI_LIGHT_RUNNER`, else on `PROJECT_CI_RUNNER`.

After the trial in the desktop app (D-78), the first in every project that is updated as well:

- **One worktree for each session (`tools/slots.py`):** no role is set in a worktree where another session holds one, whatever the roles and tasks are, and a session that holds one stays in its worktree. The app starts a session in the folder of the one that started it where it cannot make a worktree.
- **The app makes a worktree only where the project's main folder is trusted.** `deploy.py setup` and `docs/plugin.md` say so. A role in a worktree that is there already begins with `cd <worktree> && eet role set …`; it needs no `preset`.

## 0.25.0, 25 Dec 2026

Phase 1 of the boundary work (D-75): the team's identity, slots and merges are hardened where the team is installed today. Nothing moves out of a project yet, and ordinary sessions are held as before.

**After the update** every session of a role sets its role again: a marker alone carries nothing any more. The Coordinator waits for the checks (`gh pr checks <n> --watch`) and delivers; GitHub's auto-merge is not used.

- **One reading of names (`tools/teamlib.py`, every hook, `status/server/`):** `eet:<role>` and `/eet:team-*`, as the coming plugin writes them, are read as `<role>` and `/team-*` in every guard, hook, bus text check and author command.
- **Markers that fail closed (`tools/teamlib.py`, `hooks/mode_line.py`):** a marker is written whole or not at all. A damaged one is told apart from a missing one: that session may read, and does nothing for the team. A marker that the status server wrote counts once a hook of that session has seen it.
- **One holder for each role on each task (`tools/slots.py`, `status/server/bus_store.py`):** the registry of the bus is now the shared record of who holds which role, changed under a lock between processes and claimed by a Desktop session with no server. A slot is reserved, the lock is let go, the session starts, and then it is confirmed. A rotation releases the old session first, and a released session never holds a slot again. A registry that cannot be read allows nothing and is never written over. A change of the host releases every slot.
- **Freeing a role:** `role.py release <role> <task> "why"` for the Coordinator; `/team-mode release <coordinator | role task | all>` for the author. A session that goes on in the worktree of one that ended, as after `/clear`, takes its slot over; the Coordinator's is freed by the author alone, and `bus.py rotate` does not rotate it.
- **The delivery (`tools/delivery.py`, `tools/deliver.py`):** every merge of the team is checked, merged at one commit without `--auto`, and compared with what landed. What a pull request is goes by what it changes: an unreviewed task is refused under any branch name, and the Coordinator delivers tasks and its records alone. A check has passed when the run of it that began last has, and none still goes on. The review stands while the default branch changes neither the files of the pull request nor the brief's `inputs`. `deliver.py` needs a ticket that the command guard gives the Coordinator's session, good once and for 60 seconds. `gh pr merge` is refused in every session.
- **The author's word:** `/team-approve PR <n>`, the page, `/team-deploy merge` and `/team-update` are bound to the pull request at its commit. The word is kept while a check runs, and a further commit ends it.
- **The author's record (`tools/authorlib.py`):** approvals and landings are written whole and changed under a lock between processes. The page accepts a task as the typed command does, looking at the default branch first, and the Coordinator is reminded (`To log:`) until the decision log names the commit.
- **Certified or not:** a task that was merged by hand, or landed as something else, is uncertified. `deliver.py --audit` finds it, the Coordinator and the page show it, and tasks that name it as an input wait until the author accepts it. What landed is judged by the files it changed, never by the commit's text, and a record of it that cannot be read counts as not known.
- **A task does not begin on uncertified work (`hooks/command_guard.py`, `tools/delivery.py`):** `role.py set` and `bus.py spawn` ask it of a brief that is there already, and the first commit or push of a new or changed brief asks it on both hosts. The guard looks at the default branch for it, for 40 seconds at most.
- **A session that is the team's no more only reads:** one that was released, or whose marker is missing, damaged or not seen by a hook, gets the reading commands of `git` and `gh` and no others, schedules nothing, uses no terminal of the app and starts no worker of a role.
- **`gh` however it is written (`hooks/command_guard.py`):** `gh -R <repo> pr merge`, `gh pr --repo=<repo> merge`, `gh api -XPUT` and their like are read as what they are. They passed the guard before.
- **New in the project map:** `delivery`, with `checks` (the checks a delivery waits for) and `since` (from which commit merges are looked at). Without it the team's three checks and the commit that brought `delivery.py` hold; `"checks": []` asks for none.

## 0.24.0, 14 Dec 2026

Provenance, hand-over, input-tracking, and CI runner fixes (issues 141, 142, 143, 144):

- **Per-task run checksum manifests in Project Check 6 (issue 142 / TR-14; `tools/check.py`, `skills/team-protocol/reference/records.md`, `docs/task-workflow{,_ZH}.md`):** Extended `run_exists()` to scan `runs/*.sha256` alongside `runs/SHA256SUMS` (while excluding checksum manifest filenames themselves from direct run-id matches), so stage notes need not copy run checksum lines from per-task `runs/<task>.sha256` manifests into a shared `runs/SHA256SUMS`.
- **Optional pull-request URL on a report's first line (issue 144 / TR-16; `skills/team-protocol/reference/{handover,pull-requests}.md`, `tools/check.py`, `docs/DESIGN{,_ZH}.md`, `docs/checking-protocol{,_ZH}.md`, `docs/task-workflow{,_ZH}.md`):** Made the pull-request URL on `report-<n>.md`'s first line optional (`<id> · handed over`), since a single push at hand-over commits the report before `gh pr create` opens the pull request and `check.py --task` resolves the pull request directly from the branch (emitting a non-blocking note if a written URL differs from the branch's pull request).
- **Effective brief `inputs` in Project Check 7 and added checksum-manifest exemption in Task Check 9 (issue 143 / TR-15; `tools/teamlib.py`, `tools/check.py`, `docs/task-workflow{,_ZH}.md`):** Added `Task.effective_inputs()` so Project Check 7 (`check_links`) and Task Check 9 (`check_run_commit`) read `inputs` from the newest brief that names them (letting `brief-2.md` replace or clear an input from `brief.md`), and exempted newly added (`A`) `SHA256SUMS` / `*.sha256` manifests after `run_commit` when every line is a valid SHA-256 checksum of files unchanged since `run_commit` (while still requiring a rerun if an existing manifest is modified or any referenced file changed).
- **Self-hosted CI runner protections: split `team-ci-check.yml`, `TEAM_CI_LIGHT_RUNNER`, draft `ci_tests` deferral, and `config_tests` narrowing (issue 141 / TR-13, `D-74`; `ci/team-ci.yml`, `ci/team-ci-check.yml`, `ci/team-ci-default.yml`, `templates/project.json`, `tools/teamlib.py`, `tools/check.py`, `docs/{task-workflow,deployment,DESIGN}{,_ZH}.md`):** Split pull-request checks into `team-ci.yml` (`tests`, omitting `edited` so PR title/body edits never cancel or re-queue active test runs) and `team-ci-check.yml` (`team-check` + `review-gate`, including `edited` and routing to `${{ vars.TEAM_CI_LIGHT_RUNNER || vars.TEAM_CI_RUNNER || 'ubuntu-latest' }}`); deferred `ci_tests` on draft pull requests with `team-ci-scope::draft-deferred` annotation tagging (plus `check.py --task` Check 10 draft refusal on `pass`) so `ready_for_review` and `default-branch` always run the real suite; and added optional `config_tests` in `team/project.json` (`team-ci-scope::config-only`) for pull requests touching only non-executable files under `paths.configs` and non-code records.

## 0.23.4, 14 Dec 2026

Guard, task-folder, and issue-filing fault fixes (issues 126, 134, 151, 152, 153; duplicates 148, 149; issue 154 filing-pipeline hardening):

- **Fail-closed local git fallback for large and truncated pull requests (issue 134; `hooks/command_guard.py`, `tools/authorlib.py`):** Added `pr_changed_files()` in `command_guard.py` (used by `check_merge` and `check_approval_reading`) to fall back to local `git diff --no-renames --name-only -z <merge_base> <head_oid>` whenever GitHub's `gh pr view --json files` fails, returns empty, or truncates at 100 entries. Ensures both old and new paths on renames are checked against reserved classes, re-verifies `headRefOid` against mid-check drift, and fails closed on unreachable commits, missing merge-bases, or empty diffs; added matching `--no-renames --numstat -z` fallback to `authorlib.inspect_pr()`.
- **Unified task-folder and `may_write` boundary (issue 153, duplicate 148; `tools/teamlib.py`, `hooks/write_guard.py`, `tools/check.py`, `skills/team-protocol/`):** Shared `is_task_record_path()` and `may_write_task_folder_problems()` in `teamlib.py` so `check.py` and `write_guard.py` enforce the exact same rule: task folders (`<tasks>/<id>/`) hold protocol records only (`brief`, `inner`, `report`, `review`, `dropped.md`), managed by role permissions and never opened via `may_write` (grandfathering immutable pre-0.23.4 merged briefs on the default branch).
- **Explicit missing-role and directory-drift diagnostics (issue 152, duplicate 149; `tools/teamlib.py`, `hooks/command_guard.py`, `hooks/write_guard.py`, `hooks/mode_line.py`):** Appended explicit `"this session has no role recorded"` and `role.py set` recovery guidance (including previous worktree role detection and main-folder detection) to all role-gated `command_guard.py` refusals when `call.role` is absent, included the session's recorded worktree path in `write_guard.py` refusals, and added a turn-start `mode_line.py` warning when a role session's `cwd` drifts to the main folder.
- **Post-round-3 blocked task flow and early check-4 failure (issue 151; `tools/check.py`, `skills/team-coordinate/reference/task-flow.md`, `docs/task-workflow{,_ZH}.md`):** Aligned procedure docs and `check.py` Task Check 4 so blocked tasks after round 3 must be dropped with `dropped.md` and continued under a new task id citing the dropped task, failing immediately if a `brief-<k>.md` is added after `review-3.md` while keeping pre-round-3 brief amendments valid.
- **Fail-closed team issue-filing pipeline and surgical `screen_issue` refinement (issue 154; `tools/teamlib.py`, `tools/check.py`, `hooks/command_guard.py`, `skills/team-coordinate/reference/lessons-and-requests.md`, `docs/maintenance{,_ZH}.md`):** Pre-validated and screened `## Issue` bodies inside `command_guard.py` (`check_team_repository`) before allowing `gh issue create` so empty or unscreened requests never create empty GitHub issues; refined `looks_like_a_path()` to stop flagging plain alphabetic slash-separated prose alternatives while preserving strict path and `.git/` screening; updated the documented filing command to use a fail-closed `.scratch/issue-body.md && test -s` chain plus post-create `gh issue view` verification.
- **`statusCheckRollup` normalization in `authorlib.check_triad()` (issue 126; `tools/authorlib.py`):** Aligned `authorlib.check_triad()` with `check.py` Check 10 by ordering rollup entries by timestamp and preferring active runs or non-cancelled terminal conclusions over `CANCELLED`.

## 0.23.3, 10 Dec 2026

CLI runtime taxonomy cleanup: unify CLI execution modes to `tui` and `headless`, retire transitional `cli-bg` and `attach` surfaces, and hide internal pane helpers (issue 145):

- **Two-mode CLI taxonomy (`status/server/bus_store.py`, `status/server/sdk_runtime.py`, `status/server/web.py`, `status/server/__main__.py`):** Narrowed `VALID_DRIVERS` to `("tui", "headless")` (preserving legacy `"sdk"` as a transparent internal alias for `"headless"`), removed the experimental `cli-bg` driver (`CLIBackgroundDriver`), added `--headless` to `team-status cli-start`, hid internal `tui-pane` and `tui-relay` helpers from public `--help`, and retired the transitional `attach` subcommand and `--attach` flag.
- **Trimmed `terminal_ui.py` & aligned dual-host docs (`status/server/terminal_ui.py`, `docs/session-bus.md`, `docs/session-bus_ZH.md`, `scripts/verify_macmini_live.py`, `tests/status/`):** Removed the obsolete custom ANSI `SlotAttachSession` / `PaneOrchestrator` / `attach_project` panel (~600 lines) so `terminal_ui.py` focuses solely on native `claude` CLI TUI launching, `tui-relay`, and tri-backend pane splitters; updated `docs/session-bus{,_ZH}.md` to present the clean `desktop` vs `cli` (`tui` | `headless`) taxonomy.

## 0.23.2, 10 Dec 2026

Native multi-pane Claude Code CLI TUI driver, profile-native iTerm2/Ghostty splitting, routing-signature bus tickets, and `sdk`/`bridge` approval deduplication (issue 138):

- **Native multi-pane `claude` CLI TUI driver (`status/server/terminal_ui.py`, `status/server/sdk_runtime.py`, `status/server/bus_store.py`, `status/server/__main__.py`, `hooks/status_bridge.py`):** Made interactive `cli-start` default to launching native `claude` Code CLI TUI panes across iTerm2, Ghostty 1.3+, and `tmux` with a terminal-attributed loopback `tui-relay` helper, idle-guarded bus prompt delivery, immediate local TUI prompt bypass (`TEAM_CLI_TUI=1`), `cli-stop` slot retirement, and missing-worktree self-healing.
- **Routing-signature bus tickets & command-guard UX (`tools/teamlib.py`, `hooks/command_guard.py`, `hooks/mode_line.py`):** Matched guard-staged `bus.py` tickets by routing signature so multiline and shell-expanded `--prompt`/`--message` bodies pass cleanly while preserving role/slot/task verification and `/team-*` injection checks; allowed `bus.py --help` and added exact `bus.py` flag hints to `Transport: cli` mode lines.
- **Deduplicate `sdk` + `bridge` permissions & session allow persistence (`status/server/broker.py`, `tests/status/test_terminal_ui.py`):** Keyed `_by_fingerprint` by `(session_id, tool_use_id)` with 10s payload matching for simultaneous `sdk` + `bridge` arrivals, and persisted `allow_session` decisions across subsequent bridge waits.

## 0.23.1, 9 Dec 2026

Editable `team-status` CLI packaging, per-slot live terminal attach panel, and Ghostty 1.3+ / iTerm2 / `tmux` automatic multi-pane splitting (issue 136):

- **Editable `status` package & `team-status` console script (`pyproject.toml`, `uv.lock`, `tools/installed.py`):** Switched from `package = false` to `uv_build` editable packaging of `status` with `[project.scripts] team-status = "status.server.__main__:main"`, and updated `installed.links()` / `ensure_venv()` to symlink `~/.local/bin/team-status` to the installed `.venv/bin/team-status` so `team-status` and `.venv/bin/python -m status.server` work from any directory without `PYTHONPATH`.
- **Live per-slot terminal attach panel & tri-backend auto-split (`status/server/terminal_ui.py`, `status/server/__main__.py`, `status/server/web.py`, `docs/session-bus.md`):** Added `action="status"` on `POST /api/internal/cli-host`, a pure-stdlib live terminal panel (`team-status attach [folder] --slot <name>`) with streaming text/tool output, inline `[y]/[s]/[n]` permission and `[1-9]` question resolution, cooked-mode prompt input (supporting full IME editing), and automatic slot-rotation tracking; and added `--split` (default on interactive `cli-start` in Ghostty 1.3+, iTerm2, or `tmux`, opt-out via `--no-split` / `--detach`) to split Coordinator on the left and spawned worker slots in a right-hand stack while keeping background execution and Web Dashboard parity intact.

## 0.23.0, 9 Dec 2026

Dual-host (`desktop` and `cli`) multi-agent session runtime, persistent signaling bus, and host-agnostic dashboard projection (issue 133, `docs/session-bus.md`):

- **Persistent signaling bus & dual-host mutual exclusion (`tools/teamlib.py`, `status/server/bus_store.py`, `status/server/sdk_runtime.py`, `status/server/web.py`, `status/server/__main__.py`):** Added `<git-common-dir>/team-bus/` (`host.json`, `registry.json`, `mailbox.json`, `mailbox.jsonl`, `tickets/`) with per-run `desktop` vs `cli` host locking, pluggable `SessionDriver` (`sdk` default, experimental `cli-bg`), persistent mailbox state machine (`queued -> delivering -> delivered / retry_wait -> dead_letter -> escalated`), 15s watchdog, fission caps (`max_active_sessions=6`, `max_per_role=2`), spawn circuit breakers, `POST /api/internal/bus` and `POST /api/internal/cli-host` loopback endpoints, and `python -m status.server cli-start` / `cli-stop` entry points.
- **Deployed stdlib `bus.py` CLI & host-aware guards (`tools/bus.py`, `tools/deploy.py`, `hooks/write_guard.py`, `hooks/command_guard.py`, `hooks/session_guard.py`, `hooks/mode_line.py`):** Deployed pure-stdlib `.claude/team/bus.py` (`send`, `status`, `spawn`, `rotate`, `retire`) protected by guard-staged single-use caller tickets, role/board/injection checks, Desktop-tool blocking (`SendMessage`, `mcp__ccd_session__*`) when `Transport: cli` is active, and `Transport: cli` status injection in `mode_line.py`.
- **Host-agnostic dashboard projection & dual-host protocol wording (`status/server/native_sessions.py`, `status/server/build.py`, `agents/`, `skills/`, `scripts/verify_macmini_live.py`):** Unified Desktop and CLI/SDK session titles (`native_sessions.session_titles`) and projected bus queue counts and escalated/dead-letter/circuit-open alerts into existing `/status.json` fields with zero UI host branching; decoupled Desktop-only session wording across `agents/*.md` and `skills/`; and added `--mode bus-loop` to `scripts/verify_macmini_live.py`.

## 0.22.1, 8 Dec 2026

Non-code pull-request `ci_tests` fast-path and post-merge `default-branch` code-tree deduplication (`ci/team-ci.yml`, `ci/team-ci-default.yml`, `docs/task-workflow.md`):

- **Non-code pull-request `tests` skip and wider record-commit reuse (`ci/team-ci.yml`, `tests/ci/test_team_ci.py`):** `jobs.tests` now skips `ci_tests` immediately when every changed file against `origin/$DEFAULT_BRANCH` lies inside non-code record or documentation paths (preserving full execution whenever any code, script, configuration, lock, hook, tool, workflow, or `team/project.json` file changes, or when the default branch's latest `default-branch` run failed), and extends in-PR `tests` reuse across all non-code record and documentation commits.
- **Post-merge `default-branch` code-tree deduplication (`ci/team-ci-default.yml`, `tests/ci/test_team_ci.py`):** On pushes to the default branch, `jobs.default-branch` continues to run `check.py --ci` unconditionally while skipping `ci_tests` when the commit changed only non-code record/documentation paths on a healthy default branch, or when the merged code tree matches the pull-request head commit that already passed `tests` (running `ci_tests` in full whenever two code pull requests merged across each other produce a new combined code tree).

## 0.22.0, 8 Dec 2026

Remote compute host enforcement, `Runs on:` brief validation, CI-backed test routing, non-rerun `runs` reviews, and author-owned `standing` lessons (issue 130 / TR-10):

- **Project map `compute` schema and semantic command guard (`templates/project.json`, `tools/teamlib.py`, `tools/deploy.py`, `hooks/command_guard.py`, `docs/deployment.md`):** Added `compute` (`host`, `scratch`, `heavy`, `host_tests`) to `team/project.json`. When `compute.host` is configured, `command_guard.py` semantically parses wrapped shell commands (`env`, `time`, `timeout`, `nice`, `caffeinate`, `uv run`, `bash -c`) and refuses local multi-file/unscoped or parallel (`-n` / `--numprocesses`) `pytest` runs, declared `compute.heavy` modules/scripts, and background local Python/`pytest` invocations unless dispatched through `commands.launch` or `ssh <compute.host>`. Fast single-file local unit tests remain allowed.
- **`Runs on:` brief field and `check.py` validation (`tools/check.py`, `skills/team-protocol/reference/handover.md`, `docs/DESIGN.md`):** When `compute.host` is configured, new briefs must declare `Runs on:`, validated by `check.py` against `compute` and `ci_tests` (while preserving backward compatibility for historical merged briefs written before `compute.host` was set).
- **CI test-suite division and non-rerun `runs` reviews (`agents/`, `skills/team-protocol/SKILL.md`, `skills/team-review-code/SKILL.md`, `skills/team-review-runs/SKILL.md`, `docs/checking-protocol.md`):** When `ci_tests` is configured, green `tests` CI on the reviewed commit satisfies the full test-suite check without manual full-suite reruns, while touched tests omitted or skipped by CI (`compute.host_tests`) run on `compute.host` inside per-session `compute.scratch` folders (`HOME`/`TMPDIR` isolated, single-threaded on cores disjoint from active timed runs). For `runs` (and training) tasks, the Reviewer audits provenance, records, and SHA-256 checksums and recomputes summary metrics from pulled raw outputs without rerunning jobs, pilots, or trainings; any required same-seed repeat is listed in the reviewed job list ahead of launch.
- **Author-owned `standing` lessons (`tools/teamlib.py`, `tools/check.py`, `hooks/command_guard.py`, `skills/team-coordinate/reference/lessons-and-requests.md`, `skills/team-coordinate/reference/autopilot.md`, `docs/learning.md`):** Added `Status: standing` (`Verified: Author`) to `team/lessons/*.md`: read from the default branch even when `learning` is `off`, exempt from the 20-learned-lesson cap and two-stage unused flagging, reserved for the author's merge in every mode, and binding on the Coordinator in autopilot.

## 0.21.1, 8 Dec 2026

Mobile functional parity, multi-session parallel role addressing, complete `AskUserQuestion` replies, and touch-optimized mobile ergonomics (`status/server/`, `status/ui/`):

- **Multi-session parallel role addressing (`status/server/build.py`, `status/ui/src/model.ts`, `state.tsx`, `views.tsx`, `panel.tsx`, `conversation.tsx`):** `build.roles_of()` now retains all concurrent live sessions of a role (working, waiting, queued, pending approval, or active on distinct open tasks) alongside the newest session per role while continuing to collapse historical idle markers, and attaches `session_id` to session `waiting` items. The UI addresses sessions by `sessionId` (`roleKey` / `matchesRoleTarget`) so parallel Developer and Reviewer worktrees open and message independently without cross-talk.
- **Reliable mobile replies and multi-question / `multiSelect` `AskUserQuestion` (`status/ui/src/conversation.tsx`, `state.tsx`, `record.ts`):** `InlineAskBar` now renders all questions in multi-question prompts (`1/N` badge, optional `header`, and `multiSelect` checkboxes), adds `Answer locally` (`fallback_local`) on live approvals, automatically falls back to `sendMessage` when an `answer` waiting item no longer has an active `approvalId` (preventing `404 approval_not_found` after the 9-minute hook bridge timeout), and replaces dead buttons on expired desktop-only permissions with a clear notice and `Open conversation` link. Added a toggleable `/team-*` quick-command bar in `ConversationView` and hid desktop keyboard shortcut hints on mobile.
- **1-tap mobile session navigation and touch workspace ergonomics (`status/ui/src/App.tsx`, `views.tsx`, `panel.tsx`, `controls.tsx`, `workspace-modals.tsx`, `DESIGN.md`):** Promoted `Chats` (`Roles`) to a 5th tab in mobile `BottomBar` with live waiting/working indicators; added a 1-tap `Coordinator` chat button in `ProjectControlBar` and multi-session + `Open Coordinator chat` + pre-filled `Start session for task` actions inside `TaskPanel`; added mobile header live connection dots and active project machine badges; upgraded `MobileProjectSheet` with machine scope switcher, collapsible machine groups, live heartbeat/nodes footer, `?sample` selector, and Radix `DropdownMenu` Portal menus (`z-[60]`, zero clipping) featuring mobile-only `Move up` / `Move down` reordering; and added a `<1024px` Kanban column filter pill bar in `BoardView`.

## 0.21.0, 7 Dec 2026

Vertical task slicing, unified single-PR runs, autopilot lifecycle hardening, and configurable CI runners (`docs/DESIGN.md`, `docs/task-workflow.md`, `docs/commands-and-modes.md`):

- **Vertical baseline tasks, slim math scope, and paired parallel Reviewers (`agents/`, `skills/team-coordinate/reference/stage-start.md`, `skills/team-review-code/SKILL.md`, `docs/checking-protocol.md`):** Literature baselines and engineering modules default to end-to-end vertical `code` tasks (carrying concise method cards under `references/cards/**`, code, tests, registry wiring, and `archive/` copies in one pull request), with `team-review-code` requiring the Reviewer to verify any included or cited method card against the source paper entry by entry. `mathematics` items are reserved strictly for the paper's proposed method and claims or proofs (computing compact exact toy-case `reference-values.json`, never re-implementing production pipelines or literature baselines). Stage sizing guidance (`3–8`, typically `≤10` tasks) and paired second `Reviewer` sub-sessions alongside parallel `Developer` sessions prevent queueing.
- **Unified single-PR `runs` workflow with `run_commit` verification (`tools/teamlib.py`, `hooks/command_guard.py`, `tools/check.py`, `agents/experimenter.md`, `skills/team-review-runs/SKILL.md`, `docs/task-workflow.md`):** Retired the two-PR (`before-launch` + `afterwards`) split and detached launch sessions; every `runs` task now executes and hands over in one pull request from the Experimenter's clean task worktree containing the default branch. Launches touching `sealed` or `reserved.R4` held-out paths require zero unmerged code/configuration diff against the default branch (preserving Gate 4). Reports record `run_commit`, and `check.py --task` verifies that no branch commit or watched merged input changed after `run_commit` while allowing unrelated `default_branch` merges during long runs.
- **Per-role session text digest & full-plan autopilot pre-warming (`tools/teamlib.py`, `hooks/mode_line.py`, `skills/team-coordinate/reference/autopilot.md`):** `write_marker()` records a per-role SHA-256 `texts` digest over that role's agent file, team skills, and `settings_entries` (falling back to historical `deploy-lock.json` commits for legacy markers) so unaffected sessions are not prompted to `/clear` after patch updates; `/team-mode autopilot` pre-warms needed role sessions (at most five in one turn) and reuses them across stages via `role.py set`.
- **Self-update main-folder levelling, `.claude/`-scoped folder check, and Draft PR hand-over ergonomics (`author/skills/team-deploy/after_merge.py`, `tools/teamlib.py`, `hooks/command_guard.py`, `tools/check.py`):** `after_merge.bring_up_to_date()` moves byte-identical untracked files into `.scratch/team-deploy-moved/` before `git merge --ff-only` (leaving divergent files untouched); `team_differences()` compares only `.claude/**` deployed files and `settings_entries` (plus lock presence); `check_holder()` permits owner pushes while an unreviewed pull request is still a GitHub `Draft`; and `check_pr_tests()` (`TR-8`) prioritizes terminal check conclusions so an already-passing `tests` run on the head commit is not masked by `QUEUED`/`IN_PROGRESS`/`CANCELLED` duplicates from PR body refreshes.
- **Configurable CI runner variable and streamlined repository CI (`ci/team-ci.yml`, `ci/team-ci-default.yml`, `.github/workflows/ci.yml`):** Every deployed and repository CI job resolves `runs-on` via `${{ vars.TEAM_CI_RUNNER || 'ubuntu-latest' }}` so projects can switch to `self-hosted` runners via repository variables without modifying lock-verified workflow files; the repository's own `ci.yml` adds PR `concurrency` cancellation, consolidates `tests/repo/` checks into one lightweight `repo-checks` job (`--only-group dev`), eliminates duplicate execution in `tests`, and scopes `status-page` builds while skipping remote Node/pnpm caches on self-hosted runners.

## 0.20.2, 6 Dec 2026

Pull-request CI `tests` reuse on record-only commits and PR edits, mobile status dashboard ergonomics, and autopilot SDK alignment (`docs/task-workflow.md`, Section 13.3):

- **Reuse verified `tests` results across task-record commits and PR metadata edits (`ci/team-ci.yml`, `tests/ci/test_team_ci.py`):** Before invoking `ci_tests`, `jobs.tests` walks first-parent commits on the pull request whose diff to `HEAD` touches only `paths.tasks` (including zero-diff `edited` runs on `HEAD` itself) and queries GitHub's check-runs (`checks: read`). When the latest completed non-cancelled `tests` run on that identical code tree already succeeded, the step exits `0` immediately instead of re-running the project suite on `report-<n>.md`, `review-<n>.md`, or `pr-body` updates; code changes, failed runs, and `team-ci-default.yml` post-merge runs on the default branch always execute `ci_tests` in full.
- **Mobile dashboard ergonomics, board commit timestamps, and autopilot SDK mode (`status/server/`, `status/ui/`):** Added mobile machine scope strip (`MobileSubTabs`), bottom-sheet project switcher, compact header actions, and safe-area/anti-zoom polish; resolved date-only `board.md` `Since` cells via `git blame` commit timestamps (with ancestry tie-breaking in `newest()`); and aligned status-server SDK sessions with `auto` permission mode when `autopilot` is active.

## 0.20.1, 6 Dec 2026

Loop-free symmetric multi-machine peering, interactive board decisions, and natural UI copy:

- **Loop-free bidirectional peering (`status/server/web.py`, `status/server/workspace.py`):** Split `Status.local_record()` from `Status.record()` under separate locks and serve `local_record()` to `X-Team-Peer` requests, allowing MacBook and Mac mini to peer with each other symmetrically without recursion or duplicate projects; raised peer probe timeout to 6s so cold GitHub refreshes do not trigger false offline flickers.
- **Interactive board `For the author` decisions (`status/server/build.py`, `status/ui/src/decision-dialog.tsx`, `views.tsx`):** `build.listed()` now passes `pulls` to promote open PR rows with full merge actions, attaches `item_no`, `blocks`, and `ref_pr`/`ref_pr_state` for already-merged PR references, and every `decide` row opens a full untruncated `DecisionDialog` (plus inline Inbox composer) that sends the author's decision directly to the Coordinator session.
- **Natural, concise UI copy (`status/ui/src/words.ts`):** Rewrote stiff translated banners and defensive disclaimers across Chinese and English (`autopilot`, empty states, offline/read-only banners, stage labels, and dialogs) into direct, human product phrasing.

## 0.20.0, 6 Dec 2026

Multi-machine Hub/Peer workspace federation, dashboard-level project management, unified Nodes & Devices view, and Round 5 Craft UI (`docs/status.md`, Sections 5.3, 6 and 8; `status/ui/DESIGN.md`):

- **Multi-machine Hub/Peer federation with offline snapshots (`status/server/workspace.py`, `status/server/web.py`, `status/server/__main__.py`):** One Hub status server aggregates local projects alongside remote Peer status servers reached over loopback SSH reverse tunnels (`X-Team-Peer` constant-time loopback authentication). Online peers proxy all `/api/projects/<peer>~<label>/*` reads and writes transparently to the owning machine; when a peer disconnects, the Hub serves its last cached `peer_cache/<id>.json` snapshot in read-only mode (`machine_online: false`, returning `409 machine_offline` on writes). Added `GET/POST /api/nodes`, `PATCH /api/nodes/<id>`, `POST /api/nodes/<id>/test`, `POST /api/nodes/<id>/remove`, plus `peer-info`, `peer-add`, and `node-name` CLI commands.
- **Dashboard-only project management (`workspace.json`, `/api/workspace/*`, `/api/machines/*`):** Projects default to their folder basename (`title`) instead of short `project_label` codes while preserving backward-compatible routing keys. Authors can pin/unpin, rename, drag-and-drop reorder within Pinned and each machine group, archive/unarchive (excluding archived projects from active Inbox counts), remove from the board, and add or re-add discovered local team repos on any online machine—without touching git repositories or team records.
- **Round 5 Craft UI and unified `/devices` view (`status/ui/`):** Upgraded to a Linear/Cursor-style inset-surface shell with recessed segmented controls, dynamic machine scope switcher (`All` + per-machine views), sidebar `⌘K` bar, live breathing agent dots, Overview filter pills (`All` / `Waiting on you` / `Running`) with proportional stage bars and expandable inline quick-approvals, offline snapshot banners, and a unified two-tab `Nodes & devices` view combining `Machines` (RTT probe & SSH tunnel onboarding wizard) with `Viewing devices` (QR + 6-digit OTP pairing and revocation).
- **HTTPS origin privacy redaction (`hooks/author_command.py`):** When `/team-dashboard` is run without an explicit `--public-origin`, any `Over HTTPS:` address line from an already-running background server is stripped before injecting output into Claude's `additionalContext`.

## 0.19.0, 6 Dec 2026

Workflow slimming from Stage 2 of `project tia` (`docs/workflow-slimming.md`, D-73):

- **Owner in-session self-check and optional `inner-<n>.md` (`tools/check.py`, `agents/*.md`, `skills/team-protocol/`, `templates/CLAUDE.block.md`):** Routine rounds no longer spawn a fresh worker or write `inner-<n>.md` / `check-<n>.md`; owners run tests, every `Done when` command, and `check.py --task <id>` in their own session, read their own `git diff` line by line, and write a concise `report-<n>.md`. `check.py` makes `inner-<n>.md` optional while still validating commit order and finding answers whenever `inner-<n>.md` is present on historical merged tasks. Unit-test mutation assertions in `tests/` are encouraged while planted-defect drills against checkers remain forbidden.
- **Targeted contract check and diff-driven Reviewer depth (`agents/coordinator.md`, `agents/reviewer.md`, `skills/team-coordinate/`, `skills/team-review-*/`):** Every `brief.md` states in one line under `Numbers` whether the task can change experiment numbers or claims; tasks that can change numbers or claims run the upfront Reviewer contract check, while the rest dispatch directly. Regardless of what the brief stated, the Reviewer inspects `git diff` first and runs the full check (reference values, re-derivation) whenever the diff can alter numbers or claims, taking a light pass otherwise.
- **Direct session routing on hand-over and round 1 (`agents/*.md`, `skills/team-protocol/`, `skills/team-coordinate/`):** Verified live on Claude Desktop (`Claude-3p`): the Coordinator includes the Reviewer's `local_<id>` and session name in each brief dispatch so owners send review requests directly to the Reviewer, and the Reviewer returns round-1 `"changes requested"` directly to the owner's session (keeping sessions in the same permission mode so idle sessions wake automatically). `"pass"`, round-2 `"changes requested"` (rule `E1`), round-3 `"blocked"`, non-empty `"Not checked"`, disputes, and class 2/3 choices go to the Coordinator.
- **One task, one hand-over, and anti-bloat decision logging (`skills/team-coordinate/`, `docs/`):** Multi-checkpoint hand-over points inside one task are removed in favour of separate small tasks (`MAX_ROUNDS = 3` and `D-43` preserved). Decision-log entries are written only for choices that can alter numbers, claims, interfaces, or the plan, class 2/3 authorizations, and `Event` markers.

**After updating a project with `/team-update`, restart Claude Desktop or start fresh role sessions** so the updated role files and skills take effect; if the project had a temporary lighter-path note in `CLAUDE.md`, remove that note so instructions do not overlap.

## 0.18.3, 6 Dec 2026

Version-aware `/team-deploy settings` and changelog correction (`docs/workflow-slimming.md`, Section 5.1):

- **Match required status checks to the project's installed release (`author/skills/team-deploy/act.py`):** `settings_differences()` and `settings()` now require `review-gate` only on fresh installations or when `project.installed >= 0.16.0`; on projects still running `< 0.16.0`, they require only `tests` and `team-check` and print a note to run `/team-update` first, preventing premature `review-gate` enforcement from stalling open pre-`0.16.0` pull requests.
- **Fix `0.16.0` changelog value (`CHANGELOG.md`):** Correct `"request_filing": "author"` to `"request_filing": "manual"` in the `0.16.0` release entry to match `tools/check.py` and `skills/team-coordinate/reference/lessons-and-requests.md`.

## 0.18.2, 5 Dec 2026

Historical finding-answer compatibility for project updates:

- **Parse semicolon-joined finding answers (`tools/teamlib.py`):** `answers()` now splits top-level `;`-separated finding clauses on one line (such as `F1 fixed in ... (...; ...); F2 fixed in ...`) while preserving semicolons inside parentheses, so historical merged task reports continue to pass whole-project `check.py` after `0.16.0`'s inline finding header parser.

## 0.18.1, 5 Dec 2026

Fix live pull-request inspection and reserved-path confirmation in the status dashboard:

- **Live PR reserved classes, CI check triad, and proposed delegations (`status/server/build.py`):** Include `files` in open-PR GitHub queries (`PR_OPEN`) so `waiting_pulls()` computes `reserved` classes (`R1`–`R6`) and `pr_checks` (`tests` / `team-check` / `review-gate`) on every `needs-author` PR, and enrich `G-<n>` board rows with `delegation` metadata in `listed()`.
- **Live record mapping (`status/ui/src/record.ts`):** Map `pr_checks` to `prChecks` and `delegation` to `delegation` on `ServerWaiting` items.
- **Always allow `Inspect diff` & `PrSheet` on live PRs (`status/ui/src/views.tsx`):** Stop gating `Inspect diff` and row clicks on `project.pulls?.[item.pr]` (which only exists in `?sample` mode), so live `needs-author` PRs open the diff & merge drawer directly and `R1`/`R4` PRs trigger the reserved-path confirmation dialog instead of failing with `confirm_reserved_required`.

## 0.18.0, 5 Dec 2026

Mobile QR + 6-digit device pairing and per-device session revocation for the status dashboard (`docs/status.md`, Section 5.3; `status/ui/DESIGN.md`, Round 4):

- **One-time QR & 6-digit device pairing (`status/server/pairing.py`, `status/server/web.py`):** Mint 90-second single-use pairing tickets via the desktop dashboard (`GET /api/devices`, `POST /api/pair/new`) or CLI (`python -m status.server pair`). Scanning `/pair?c=<ticket>` consumes the ticket immediately, issues an independent 90-day sliding `HttpOnly` (`Secure` over HTTPS) device cookie, and redirects `303` to a clean `/` URL; Home-Screen web apps can pair via `POST /api/pair/verify` (enforcing `Origin` + 5-attempt lockout).
- **Per-device SHA-256 credentials & single-device revocation:** Paired devices are persisted with SHA-256 token hashes in `~/.claude/team-status/devices.json` (`0600`), each deriving its own `X-Team-CSRF` secret without exposing the master `token`. Revoking any device (`POST /api/devices/<id>/revoke`) invalidates it immediately while leaving the master computer and other paired devices unaffected.
- **Native pairing UI (`status/ui/src/pairing.tsx`, `status/ui/src/qr.tsx`):** Zero-dependency ISO/IEC 18004 SVG QR encoder, top-bar `Devices` entry + `PairDialog` (route selector for HTTPS / Tailscale / LAN, live 90s countdown, auto-polling scan confirmation, and inline `Revoke` confirmation), plus a mobile-first `PairingGate` rendered on unauthenticated `403` loads with 6-cell numeric OTP input.

## 0.17.0, 5 Dec 2026

Dashboard 1.0 interactive control plane and unified native Claude Code sessions (`docs/status.md`, D-72; M1–M5 built and verified offline, M6 live verifier scripted for Mac mini):

- **Unified native session transcripts & live control (`F1`, `F4`):** `status/server/native_sessions.py` reads native `~/.claude/projects/<slug>/<session_id>.jsonl` transcripts (with stdlib fallback, `16 KB` folded tool output with on-demand expansion, Claude Desktop `local_*.json` custom title lookup, and a 5-second `is_busy_externally` write guard); `hooks/status_recorder.py` records `transcript_path` into `team-status/sessions/<id>.json`; `status/server/sdk_runtime.py` drives native turns via official Python `claude-agent-sdk` (`resume=session_id`), idempotent `operation_id` ledger, editable/cancellable queue with auto-drain, `/team-*` slash bypass, `interrupt()`, 10-minute idle client reaper, and linked-worktree enforcement for new role sessions.
- **GitHub pull request & team control actions (`F2`):** Pure-stdlib `tools/authorlib.py` and `status/server/actions.py` share PR inspection/bounded diff (`R1`–`R6` badges and `tests`/`team-check`/`review-gate` check triad), `headRefOid`-pinned squash merges with reserved-path confirmation (`R1`/`R4` hard-limit modal), PR comment/close, SHA-256 pinned `G-<n>` delegation approvals, `manual` ↔ `autopilot` switching with standing manual `allow-reserved` toggles and return reports, and writing-worker limit changes — every mutation audited to `team-author/commands.jsonl` with `"via": "dashboard"`.
- **Unified approval & `AskUserQuestion` broker (`F3`):** `status/server/broker.py` arbitrates both SDK `can_use_tool` turns and desktop-started turns forwarded by the new pure-stdlib `hooks/status_bridge.py` (`PermissionRequest`, `AskUserQuestion`, and `mcp__ccd_turn__wrap_up` with silent `exit(0)` fallback when off, in autopilot, unreachable, or timed out).
- **Security gateway & `--reach public` dual topologies:** `status/server/web.py` enforces `daemon_threads = True`, `Cookie` + `Origin` + `X-Team-CSRF` on all `POST`/`PATCH` routes, Tailscale `100.64.0.0/10` + `--public-origin https://...` (with `Secure` cookie), read-only default on unencrypted `lan` (`--allow-lan-writes` opt-in), loopback `X-Team-Bridge` on `/api/internal/wait`, and `team-status` protection in `hooks/write_guard.py` and `hooks/command_guard.py`.
- **Redesigned bilingual control-plane UI (`status/ui/`):** Full expanded Inbox workbench, compact single-line `Needs you` strip on Board, clean Roles list with inline amber request summaries, 600px `RolePanel` conversation & overview drawer, 680px `PrSheet` diff & merge drawer, `ModeDialog` (`manual`/`autopilot`, `allow-reserved`, worker limit), `NewSessionDialog`, and `LAN · Read-only` gate.
- **Mac mini L4 verifier & offline MacBook boundary:** `tests/conftest.py` enforces `TEAM_FORBID_LIVE_CLAUDE=1` and isolated `tmp_path` directories for offline tests; `scripts/verify_macmini_live.py --on-mac-mini` provides the gated L4 live CLI/SDK/`--reach public` verification suite for Mac mini.

**After this update, restart Claude Desktop or start fresh sessions** so `.claude/settings.json` loads `hooks/status_bridge.py`. Installed copies automatically sync `.venv` via `uv sync --locked` when starting `/team-dashboard` (and fall back cleanly to read-only/GitHub mode if `uv` is unavailable).

## 0.16.0, 5 Dec 2026

Field hardening from the first live research project (`project tia`, Stages 1–2): four fixes and four workflow improvements (`docs/field-hardening.md`, D-71; closes #102, #103, #104, #105, #106, #107).

- **Natural autopilot stop phrases and `caffeinate` sync (`F-1`):** `/team-mode autopilot` now parses leading English and Chinese verbs directly (for example `work until 1:00`, `run for 2h`, `工作到 1:00`), and `role.py mode-reading` refreshes `caffeinate -t` whenever the Coordinator commits an end time from free text.
- **Two-phase `role.py` recording (`F-2`, #106):** `command_guard.py` validates `role.py decided|mode-reading|approval-reading` and stages a pending envelope that `role.py` commits only when it actually executes, so a host-refused call leaves `mode.json` untouched instead of marking unread words as read.
- **Standing manual-mode reserved merge permission (`I-4`, #102):** `/team-mode allow-reserved <class...>` and `/team-mode clear-reserved [<class...>]` grant or revoke standing permission in `manual` mode for the Coordinator to merge reserved pull requests in `R2`, `R3`, `R5`, or `R6` (preserving the setting across `manual` ↔ `autopilot` switches). Hard exclusions remain untouched: `R1`, `R4`, sealed paths, `autopilot.wait`, delegations changes beyond proposal/withdrawal, stage-note acceptance, and `records` pull requests that edit the research plan still wait for the author in `manual` mode.
- **Finding header compatibility and active-task enforcement (`F-3`, #107):** `teamlib.findings()` parses historical inline headers (`F<n> · <weight>`) so merged tasks continue to pass whole-project `check.py`, while `check.py --task` rejects inline headers and `verdict: changes requested` with zero readable findings on active tasks.
- **Ten-check `check.py --task` and pre-pass verification (`I-3`, #104):** `check.py --task <id>` now runs ten checks — adding protocol checks, strict `Inner check` answer formatting, non-overlapping project checks, default-branch freshness while `in progress`, and pull-request `tests` CI status (with `--offline` to skip GitHub). Owners run it before hand-over, and the Reviewer runs it before pushing a `"pass"` verdict.
- **Split CI merge gate (`I-2`, #105):** `team-check` now stays green on sound pre-review task pull requests (failing only on record faults or post-`pass` gate violations) while posting a required commit status `review-gate` (`pending` before pass, `success` after a valid pass or on non-task PRs, `failure` on gate violations), keeping two CI jobs.
- **Remove Reviewer self-tasks (`F-4`, #103):** `S<stage>-V<number>` Reviewer-owned tasks are removed; independent stage checks run as standard `S<stage>-T<number>` tasks owned by another role and reviewed at the normal gate. Historical dropped `S<n>-V<n>` folders remain readable.
- **Automatic de-identified `TR-*` filing (`I-1`):** `team/project.json` supports `"request_filing": "auto"` (default when omitted) so the Coordinator may file de-identified `TR-*` requests directly from `drafted` once checked; setting `"request_filing": "manual"` restores pre-filing author approval.

**After this update, run `/team-deploy settings`** so GitHub adds `review-gate` to the default branch's required status checks (alongside `tests` and `team-check`). Adding `"request_filing": "auto"` to `team/project.json` is optional — projects without the field default to `"auto"`.

## 0.15.0, 2 Dec 2026

The two modes are called manual and autopilot, and three faults of the mode are fixed (`docs/commands-and-modes.md`, D-70).

- `/team-mode manual` and `/team-mode autopilot` take the place of `/team-mode here` and `/team-mode away`, which are refused and change nothing. The status page says "Autopilot" (自动驾驶). A decision taken in autopilot carries the log field `Autopilot`, the map's field is `autopilot`, and the guard is `autopilot_guard.py`.
- Fix: the return to manual waits at most 20 seconds for GitHub. Where GitHub cannot be reached, the report says so and names the merges this computer last saw. Until now a fetch that hung refused the command after the mode had already changed, and the report of that time was lost.
- `/team-mode manual` typed again shows the report of the last autopilot.
- Fix: in autopilot the Coordinator does not set a stage note to accepted. Accepting it is the author's, and an accepted note made the records pull request reserved, so every record after it waited for the author's merge. The note stays submitted, and its acceptance goes on the author's list.
- Fix: the reason given to `role.py decided` in a language written without spaces, such as Chinese, counts by its characters, twelve at least, and not as fewer than four words.
- Fix: in autopilot a permission question of the Coordinator's own session is refused with words for the Coordinator, which decides itself. Until now it was told that the Coordinator decides.
- `docs/dependencies.md`, entry 89: `gh pr merge --auto` on a pull request whose checks have passed merges it at once.

**Before this update, a project in the mode `away` is brought back with `/team-mode here` of its old release:** after the update a record in the old words is not read, the mode is manual, and the report of that time is not shown. The decisions taken stay in the log and on the author's list. At the update the hook entries are written again: **restart the app or start fresh sessions after it**, since a running session still calls `away_guard.py`, which is gone, and its questions are refused until then. A map with the field `away` has it renamed `autopilot`; the update names the field among those to add by hand, and until then every rule of autopilot holds and no further path waits.

## 0.14.0, 2 Dec 2026

What the review of the check tool and of the branch `records` found, the faults Gemini found in it included (D-69). No check is removed, and `records` stays as it is.

- Check 8 of a task, the pull request's body, fails only once the task has passed, where a merge goes on the body. Before that a stale body is a note.
- A file that the tool cannot read as text no longer stops it: each check that reads the file fails and names it, and the others run.
- The leave check reminds the role to send its proposals for lessons, and holds nothing for them: the tool cannot tell whether they were sent. Its check 7 and the flag `--lessons-sent` are gone; the flag is still taken, without effect.
- Fix: a new copy in the archive passes check 5 and a task's check 2 on a task's branch, as on `records`: every role copies there a file it supersedes.
- Fix: the lessons screen of check 11 refuses CI and the expected values of tests as words of checking, and not a confidence interval or the expected value of a quantity. It refuses the paths of the team's rules, class R1, and no longer every reserved path: a lesson on how to work with data or the plan is ordinary work.
- Fix: a run that `SHA256SUMS` lists in a folder of its own, `run-001/metrics.json`, is found by its folder, and a file inside it is no run.

At this update a project needs no step beside those of every update.

## 0.13.0, 2 Dec 2026

The worker machinery, made smaller (`docs/DESIGN.md`, Section 5.7; D-68).

- `/team-worker-parallel <number>` holds the moment the author types it, for every start of a writing worker that follows. It is kept in the author's record, as the mode is. No delegation entry, no records pull request, and no `workers_decision` in a brief any more: above the limit, only the author raises it.
- A build that rule E1 raised keeps its one writing worker whatever the limit, 0 included.
- A worker's end is recorded and never refused. In the app its report is still kept at the hand-back. What a worker left uncommitted is for its session to commit in the worker's worktree or to discard, and `check.py --workers` prints the commands for both, with quoted paths.
- No lock and no file for each start of a writing worker: the running workers on record are counted. Two workers born at the same moment take two branches.
- The leave check does not fail on a worker's worktree that Claude Code holds locked, where its work is merged and nothing is uncommitted: it is a note, and a leftover for the author.

At this update a project needs no step beside those of every update. A limit entry in a project's delegations file, where one was written, has no effect any more: the limit is 2 until the author types another.

## 0.12.1, 2 Dec 2026

What a check of the whole framework after 0.12.0 found (D-67).

- Fix: nobody changes a leftover worktree, one that neither a session nor a worker of a role holds any more. The role whose work it holds, or the Coordinator for the team's records and for work of no role, copies what is worth keeping into its own worktree and commits it there; the author removes the worktree. Until now the text told the Coordinator to commit in the leftover, which the guard has refused since 0.12.0.
- Fix: `/team-deploy` describes the map's field `away` as it is read since 0.12.0, with `wait` and `off`, and proposes to take out a field `merge` of an older map.
- The designs that 0.12.0 changed say that they are accepted. No design says any more that nothing of it is built, and the README says where things stand. The implementation plan is kept as it stood on 28 Nov 2026. The design's table of guards names the two rules of 0.12.0 on what is not a role's own, and its pointer to the tries of a worker's life is corrected.

At this update a project needs no step beside those of every update.

## 0.12.0, 2 Dec 2026

While the author is away the Coordinator decides, and the network is open in the texts as well (`docs/commands-and-modes.md`, D-64). The system sandbox is gone; a role is kept from changing what is not its own by two rules of the guards (`docs/protection.md`, D-66).

- While the author is away, the Coordinator takes every decision that is the author's: the task list, the plan and a change of it, frozen items, the close of a stage, and a pull request on a reserved path. It takes the best solution, logs it with every option that was not taken, and goes on. The author reviews the list on coming back. The Reviewer gives its view of a change of the plan; the second key is gone.
- What waits is the four hard limits: held-out data, money, what leaves the machine, and the team's own rules. Each stops its own step and nothing else, and everything up to that step is prepared.
- New: `role.py decided`, by which the Coordinator puts a decision on the author's list. A merge on a reserved path puts itself there. `role.py second-key` is gone.
- A role's session asks nothing in the app's closing box while the author is away.
- Every role searches, reads and downloads what is public without a word of the author, in both modes; the third hard limit is what leaves the machine. A worker has the web tools as well.
- No sandbox setting is written any more, and an update removes the one of an earlier release. `git`, the network, `ssh`, process pools, local ports, `diff <(…)`, `mktemp` and `git init` work in a role's shell in any form. The map's field `sandbox` has no effect.
- New: a role's edit tools change files of the project only in its own worktrees, and no role runs a `git` command that changes another role's worktree or the main folder, that removes or moves one, or that removes a worktree with force. Reading is open everywhere, and a session without a role is not held.
- The command guard refuses nothing where a command's text does not tell where it acts. The text of a here-document is no command, and a comment no longer hides what follows it.
- Sealed paths are always closed by `Read` deny rules. The sealed guard knows a place outside the project in every form, and leaves searches to the deny rules: a search of the whole project is not refused any more. The `Edit` deny rules on the team's files are gone, and with them refused forms of `sed`.
- An entry of `commands.never` or `commands.launch` counts where it is run, and not where a command reads or names it. `gh auth status` is open.
- `/team-mode here` lists what the author's record holds as typed while the author was away.
- `role.py set` records the worktree that its command stands in.
- Held-out data are the sealed items and what is taken from them. A published figure is not held-out data because its period includes a held-out item, and a brief does not narrow where a role looks.
- The Coordinator writes every document of class R2, which follows a change of the plan.
- The map's `away` takes `wait`, reserved paths on which a pull request waits for the author also while away. `merge` has no effect any more.

At this update the team's hook entries and deny rules are written again, and the sandbox setting is taken out. **The app is restarted after it, or fresh sessions are started: a running session keeps the sandbox it started with.** The map needs no change; its field `sandbox` can be taken out. Held-out data belongs outside the project's folder, and `sealed` names the place.

## 0.11.0, 1 Dec 2026

A project updates itself (`docs/deployment.md`, Section 8; D-63).

- New: `/team-update`, typed in any session of the project, fetches the newest published release from GitHub into an installed copy on this computer and goes the whole way: worktree, update, checks, pull request, merge once GitHub's checks are green, main folder. It stops before the pull request where it needs the author. `/team-update show` tells what is new.
- A new session says in one line that a newer release exists. A role's session that began under an older release says so at each turn, until it is started fresh.
- A command of the team that stands inside a message is pointed out: Claude Code runs a command only at the start of one.
- The status page comes built with the release and runs from the installed copy, as do the author's personal commands. Nothing needs the folder in which the team is developed.

At this update the team's hook entries are written again. A project needs no step beside those of every update.

## 0.10.0, 1 Dec 2026

Slash commands that act where they are typed, and two modes (`docs/commands-and-modes.md`, D-59). Step 1, the repairs:

- Fix: the records of the team's hooks in the git folder, the roles of the sessions among them, are closed to every shell by the sandbox. The git folder was open there, so a command that did not name the folder could reach them.
- The delegations file is in no reserved class. A records pull request that proposes or withdraws a delegation merges by itself; one that puts an entry in force, changes or removes an approved one, or changes the text around the entries stays the author's. In machine mode nothing changes.
- Code that keeps held-out data from being read is ordinary code, with one check more in its review.
- The map alone reserves: no role holds back a pull request by its own reading of a class.
- The board has a list for the author, `For the author`, and `team check` fails where a blocked task has no row in it.
- `/team-protocol` and the five `/team-review-*` are no commands of the author's menu any more. The roles load them as before.

Step 2, the commands and the two modes:

- New: `/team-mode away` and `/team-mode here`. While the author is away, nobody is asked; what can be undone is decided by the Coordinator and confirmed by the Reviewer with a second key, and the rest waits. An end or a limit may be given in the author's own words, which can only narrow the mode.
- New: `/team-approve PR 14`, `G-1`, `all`, or words of the author's, which are read and confirmed with `yes`. A pull request is merged by the hook, as the author's own act, at exactly the commit that is there.
- A typed command is carried out by a hook, `author_command.py`, in every session of the project, with or without a role. It runs only for a command that a person typed.
- `/team-worker-parallel` works in every session, and its entry merges by itself.
- While the author is away, a role's question and a permission question are refused, so that no session hangs (`away_guard.py`). No session sends, schedules or types a command of the team, and no role uses the app's terminal or controls other programs (`session_guard.py`). A role is told the mode at each turn (`mode_line.py`).
- `role.py second-key`, `mode-reading` and `approval-reading`; the log's fields `Away` and `Second key`, which `team check` reads.
- The map has a new field, `away`. A map without it keeps every rule on and no reserved path open.

For the author: `/team-deploy` works in the project itself, in any session, also where the project holds an older release (D-62). It needs no release.

Step 3, the page:

- `/team-dashboard` works inside a project, in every session, with or without a role: the hook connects the project and starts the page. No exception of the sandbox is made for it.
- The status page shows whether the author is away, and the rows of the board's list for the author.

At this update the team's hook entries are written again. A project adds `"away": {"merge": [], "off": []}` to its map, and starts fresh sessions.

## Since 0.9.2: for the author, and texts

Nothing that a project receives changes, so there is no release (D-57 and D-58).

- `/team-deploy` runs only from outside the project, checks for a branch that exists already and for one that stands in the way of `records`, changes named fields of a map, and says at every stop where the author is, what the thing is and what a yes does.
- New: `/team-dashboard` starts the status page in the background, connects a project, and gives the addresses (`docs/status.md`, Section 6; D-58).
- The texts say what `guarded` does: it holds the edit tools, for every session.

## 0.9.2, 1 Dec 2026

A session that was started elsewhere and then moved into a project of the team works (D-56). No new ability.

- Fix: the team's hooks are taken from the project's main folder where the folder that the session started in does not hold them. Claude Code goes on naming the start folder to every hook, so such a session had every call refused. The settings name the main folder of this computer, as the sandbox settings do; `status` says when it is another one, and `update` writes it again.
- For the author: `/team-deploy` stays out of the project's folder and out of the worktree it works in.

At this update the team's 19 hook entries are written again. A project needs no step beside those of every update.

## 0.9.1, 1 Dec 2026

Corrections from preparing the first deployment into a project (D-53). No new ability for a project. For the author there is a new command (D-54).

- Fix: `team check` crashed where `archive/` holds a file that is not text. git now compares the archive itself. A name that is not plain ASCII is also read as it is.
- Fix: of a decision log in the project's own form, `team check` holds the text of the written entries, and no longer that every line of the file stays. Such a log may keep an index, a table of open questions or a status in a heading, which change with every entry. The team's own form is checked as before.
- Fix: where the deployment script finds the project's own log, the map it drafts names that log also among the files the Coordinator writes.

- Fix: the team's deployed files are known by their places and no longer, for the workflows, by single names. An update's pull request is judged by the check tool that is already installed; the tool of 0.8.0 refuses the workflow `team-ci-default.yml` that came with 0.9.0 (issue 87). A test now compares each release with the one before it.
- New, for the author: `/team-deploy` installs or updates the team in a project, from the check of the project to the connected status page. After the author's merge it brings the project's main folder up to date by itself (`docs/deployment.md`, Section 9). No project receives it.

A project on 0.9.0 needs no step beside those of every update. A project on 0.8.0 or older first adds `.github/workflows/team-ci-default.yml` of this release in a reserved pull request of its own, and the update's pull request then takes in the default branch. A first deployment needs nothing.

## 0.9.0, 1 Dec 2026

The status tool (D-49 to D-51, decided by the author). The release holds 0.8.1 as well (D-52).

- A new tool shows the author, on one page, what waits for them, how far each project's plan is, and what each role's session does right now: working, waiting for the author, idle or ended. It reads the board, the task folders, the role markers, the worker records and GitHub's pull requests, and changes nothing (`docs/status.md`).
- A new hook, the status recorder, writes down what a session does: one line per event and the session's newest last message, in the project's git folder. It is off until the author turns the tool on for the project, it keeps no text of a prompt, and it never refuses or delays anything.
- The server and the page are an app in the team's repository, `status/`, run from there with `python -m status.server` and deployed nowhere. One page serves several projects. The page is written in TypeScript with React and shadcn/ui and needs Node and pnpm to build; a project that takes the team needs neither.
- The server answers as far as one of three levels says: this computer only, the local network too, or the author's own devices over a private network too. The local network is the default, and no level answers the open internet. Beyond this computer the page needs the secret in its address.
- The page switches between English and Chinese, on the computer and on the phone. What the team wrote is shown as it was written.
- The repository's CI builds the page.

At this update the settings gain ten hook entries, all for the recorder. The main folder is brought up to date and fresh sessions are started, as after every update, or no role can be set. A session that is already running sends nothing to the recorder.

Not built yet: open change requests in the inbox. Not tried: the private network, which needs Tailscale on the computer and the phone; a project with a whole team at work; two sessions that write the events file at the same moment.

## 0.8.1, 1 Dec 2026

Fixes from the trial of 0.8.0 (issues 78 to 82; D-47 and D-48, decided by the author). No new ability.

CI:
- Fix: no required check is met by a job that did not run. The one workflow started on every push, and on a task's branch its jobs `tests` and `team-check` skipped themselves; GitHub reports a skipped job as passed, under its name, so a pull request read as ready before its own run began (issue 78). `team-ci.yml` now starts on pull requests only, and its jobs have no condition. A second workflow, `team-ci-default.yml`, checks the default branch after each merge, in a job named `default-branch`, which no rule requires. The required checks keep their names: no setting on GitHub changes.

Tools and guards:
- Fix: `role.py set` is told of its own session's record. Until now it read a record that all sessions shared, and of two sessions that set a role at the same moment the first was told "The role was NOT set", although the guards held its role (issue 79). The shared record is no longer written; one that an older version left is ignored.
- Fix: a worker makes no branch with `git switch -c` or `git checkout -b` either, as with `git branch`. The one exception is the worker's own branch where the team could not make it at the worker's start. The rule on a worker's branches and worktrees now holds with the sandbox on or off (issue 80).
- Fix: a worker that is sent back from another branch is told `git switch <its branch>` and `git merge <the other>`, since its branch exists; `git switch -c` only where it does not. A worker that is on no branch is told to take the id of its last commit with `git rev-parse HEAD`, after it has committed and before it switches, and to merge that id: the commit that the hook sees is the one from before the worker commits (issue 80).
- Fix: `check.py --workers <worker id>` prints the report that the team kept of a worker, and the list shows that command. Until now the list showed a path in the folder of the role markers, which no command may name. A worker is refused the command (issue 81).
- Fix: above the limit of writing workers, the worker guard reads the author's decision in the log as the default branch or the branch `records` has it, where the Coordinator writes it, and no longer on the task's own branch (issue 82).
- Fix: for a worktree that Claude Code holds locked, `check.py --workers` prints the merge and no command that removes it. For a worker's unmerged work it also prints the commands that close an attempt its role has given up (issue 82).
- Fix: the check tool passes the records of a dropped task that reach `records` in one commit, where the folder holds the note `dropped.md`.

Texts (issue 82):
- A build that rule E1 raised runs in a writing worker, so the Coordinator sends a new brief with `workers: 1` on the second "changes requested".
- The limit of writing workers where a project has set none, 2, and how the Coordinator logs its choice then, are said in the texts the roles read. The limit counts the workers of a task that run at once.
- The Coordinator brings the records of a dropped task to `records` with `git checkout`, and writes only the note.
- A worker is told of the three refused calls that are its own to put right.
- The owner files the inner check, as its fresh worker reported it. A report names its writing workers under `Workers`.
- Setting a new limit: the log entry comes first, the entry is in force by the author's typed command, and its pull request has an occasion that exists.
- A sub-session is the one second session of a role, and the author's to approve and to start. Parallel pieces are decided before the Reviewer's contract check, and what is the author's goes with the task list.
- An attempt that a role has given up is deleted by the role, with `git branch -D`, and named in its report.
- The Coordinator and the Reviewer each have their own paragraph "Your workers": the Coordinator has no brief, and the Reviewer has one only on a check task of its own.

At this update a project gains the workflow `.github/workflows/team-ci-default.yml`, and the settings close that path for writing beside the first workflow's. One step is new, beside those of every update (the main folder is brought up to date and fresh sessions are started): every open task branch takes in the new default branch before its next push, with `git fetch origin` and then `git merge origin/<default branch>`. A branch that was cut before the update still holds the older `team-ci.yml`, and GitHub runs a push with the workflow that the pushed branch holds: until the branch has the new one, a push there can still report `tests` and `team-check` as passed from jobs that did not run. The deployment document says this as a rule of every update (Section 8).

Tried on GitHub on 1 Dec 2026, in a throwaway repository with the two workflow files: a push to a task's branch leaves no check named `tests` or `team-check`; a new pull request, and one with a second push, is held until its own run reports; auto-merge switched on at once waits for it.

0.8.1 has no tag of its own: it is released with 0.9.0 (D-52).

## 0.8.0, 30 Nov 2026

The life of a worker, and the scheduling rule (issues 70 to 73, 75 and 77; D-41 to D-44, decided by the author).

The scheduling rule: no parallel work unless it is necessary.
- A role does its work in its own session. A task uses writing workers only where its brief turns them on, under `workers`, with the pieces named under `Parallel`. Up to a limit the Coordinator decides that in the brief; above it the author does, with the stage's task list, and the brief names the log entry of that decision.
- The limit is a delegation, "Parallel writing workers", with a number. Where a project has none in force, it is 2. The author sets it by typing `/team-worker-parallel <number>` in the Coordinator's session, and the merge of that reserved pull request puts it in force.
- The worker guard enforces it at the start of every writing worker: the brief's number, the limit as the default branch has it, how many are running, and that the session's work is committed, new files included. Starts are counted one at a time, so that several started in one step cannot all take the last place. Above the limit it reads the log entry that the brief names, and passes only a class 3 entry that names the task and carries the author's words. In a project that keeps its own form of decision log no entry passes, and the author raises the limit instead. The inner check and a reading worker are not parallel work and are not counted.
- The learning report shows where parallel work was turned on. The block in `CLAUDE.md` no longer calls parallel pieces the author's standing instruction. A role's worker takes no second task.

The life of a worker:
- Where a worker works decides what it may do. In its session's folder it changes no file of the project: the write guard refuses it. In a worktree of its own it writes. It changes no file in any other worktree, by the edit tools or by a `git` command that runs outside the sandbox, and it pushes nothing and deletes no branch: its session merges its branch and closes it.
- At a worker's start a new hook records it, puts a writing worker's worktree on its branch, `<task branch>-w<n>`, before its first step, and gives the worker its own rules, among them that it sets no role (issue 71). At its end the hook saves its last message and what git shows of its worktree, and sends a worker that would leave work uncommitted back once.
- `check.py --workers` lists the workers of a session with what each left, and prints the commands to merge and close it. The leave check reads those records, whatever a worker called its branch (issue 70).

Protection:
- Fix: the team's files are closed for writing in every worktree under the main folder. Until 0.7.0 only the session's own was closed: a worker in a worktree of its own could change the check tool, the map, the lock and the CI workflow there by a shell command. Nothing of it could reach the default branch unseen. For a worker the guards now read the map from its session's folder.
- Fix: only the Coordinator pushes the branch `records`. The holder's rule passed every role there, because the branch names no task.
- Fix: in a task folder the Coordinator writes none of the files that the owner or the Reviewer writes. Until now it could write a review.

Texts:
- The check before a push is for the push of a hand-over; the first push of a task comes before its pull request exists (issue 72).
- Four places where the texts of 0.7.0 did not agree (issue 73), and tests that now hold a rule stated in two texts to the same words.
- The command line of `math-proof` names a run folder under `.scratch/`; without it the run left an untracked folder in the Reviewer's worktree (issue 75).

Documents:
- A new document, `docs/coordination.md`, kept on the author's word: why the team is coordinated by one role, and has no shared pool of work and no framework for dependencies between tasks (D-45). It changes nothing in a project.
- A new document is written in English only, and gets a Chinese version when the author orders one. The ten Chinese versions that exist stay in step (D-46).

Deployment:
- `status` notes a `.claude/worktrees/` that git does not ignore, as it does for `.scratch/`. Claude Code makes a worker's worktree there, and `git add -A` in the main folder would put it into a commit as a link.
- The settings turn Claude Code's experimental agent teams off in a project, with the variable `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` set to "0" (issue 77; D-44). With them on, a worker that a terminal session starts by name would be a teammate and not a subagent, without the skills its role file preloads; no worker of the trial was one. The script adds the variable among a project's own, and refuses where the project sets it otherwise.

At this update the settings gain three hook entries, one variable and a wider write block, and a project gains the skill `team-worker-parallel`. The main folder is brought up to date and fresh sessions are started, as after every update, or no role can be set.

Tried in a fresh project on 30 Nov 2026, from the command line and in two sessions of the desktop app: the guards' refusals, a writing worker's whole path, the send-back, a worker taken up again, the listing and the leave check. The first app session found that a worker's run ends there with a hand-back call, and the hook was moved to it. Not tried in a session: the limit above 2, the command `/team-worker-parallel`, and the new command line of `math-proof`.

## 0.7.0, 30 Nov 2026

What the trial of the 24 untested assumptions found (issues 61 to 67; D-37 to D-40, decided by the author).

Who is acting:
- A worker has the role and the task of the session that started it. Until now the guards took a worker's role from the kind its caller named, so a session of any role could start a worker of the kind `coordinator`, which the guards then let write any file of a task folder, switch on auto-merge and accept a stage note. A worker of a role's kind in a session that did not set that role is now refused at every write and every command (issue 62).
- A new hook, the worker guard, refuses the start of a worker of another role's kind, and any start from inside a worker. Kinds that are no role, such as the built-in read-only one, stay allowed (issue 62).

A writing worker:
- It is started with `isolation: "worktree"` and works in the worktree that Claude Code makes for it. Its first command makes the branch `<task branch>-w<n>` from the task's branch. In the worktree the protocol named until now, `.scratch/w<n>`, nothing can be committed under the sandbox (issue 61).
- Fix: the leave check fails on a branch that Claude Code made for a worker when it holds commits that are neither pushed nor merged into the checkout, wherever it is checked out (issue 64).
- A worker's report is its last message. Its session takes it up again only after the notice that its run has ended, and asks once for a report that did not arrive (issue 63).

CI:
- The reserved gate runs as steps of the job `team-check`, which runs its check whatever the gate did. The workflow has two jobs where it had three, because GitHub counts each job as at least a minute; the required checks keep their names (issue 66).

Texts:
- Twelve places where the texts of 0.6.0 did not agree are settled (issue 67). Among them: one of the nine `git` commands that was joined with another command is sent again as a call of its own, and that is no retry outside the sandbox; a records pull request that sets a stage note to accepted is named as reserved wherever the others are; a slip is a line at the end of a report or a review, and a slip alone carries no lesson; a command of a role's own "done when" is the role's to run; two messages of the tools cite the deployed texts and no longer a document a project does not hold.
- The learning design says that the screen for lessons about checking catches only its own words, and that the Coordinator's verification and the author's approval carry the rule (issue 65).

At this update the settings gain a hook. The main folder is brought up to date and fresh sessions are started, as after every update, or no role can be set.

Not tried in a session: the worker guard and the guards' rule on a worker's kind; a read of a sealed file from a worker's worktree.

## 0.6.0, 30 Nov 2026

The requests of the fixture experiment's stage 2 (issues 48 to 58; D-34 to D-36, decided by the author).

Rules that the roles read:
- What a breach is: a step that a hard limit covers, taken without the author's word, or a refusal got around on purpose. The task stops, and the Coordinator brings it to the author at once. Anything else is a slip: the role names it in one line of its report or review, beginning `Slip:`, and goes on. While it is open whether a step crossed a hard limit, nobody takes that step again (issue 49).
- A refused call is told apart by its message: the sandbox, a guard of the team, a permission rule, or Claude Code's automatic permission mode. The protocol says what follows for each. Nobody runs a command for an agent that was refused it (issue 49).
- Claude Code takes `sed` for a change of the file it names unless it prints by line numbers, and a permission rule then refuses it on one of the team's files. A role reads those files with the Read tool, `grep`, or `sed -n` with line numbers, and does not report such a refusal (issue 48).
- The protocol holds the six reserved classes, R1 to R6, in the design's words, and the Coordinator compares what a stage will produce with them before the stage starts (issue 50).
- The texts on `git worktree` agree: a role makes and removes a worker's worktree inside its own, each command as a call of its own. The protocol names three more calls that the sandbox refuses, `diff <(…)`, `mktemp -d` with no name and `git init`, and that one of the nine `git` commands joined with another command runs inside the sandbox (issue 52).
- The inner check's file lists under `Ran` every command its worker ran and every call that was refused to it. An older file gets a note from `check.py --task` (issue 58).
- No command of a brief's "done when" deletes anything (issue 49).

Tools and guards:
- `check.py --accept-note <stage>` sets a stage note to accepted: one line, on `records`, once the audit has passed and the note has not changed since. Only the Coordinator may run it, check 5 allows exactly that change, and the pull request that carries it is reserved, so the author's merge is the acceptance (issue 55).
- Fix: the leave check counts a branch, or a checkout with no branch, as merged when a later commit of the default branch holds every file it changed as it left it, content and mode; a task's squash merge is compared the same way. It had failed on merged branches that name no task and on a Reviewer's checkout (issue 54).
- The command guard lets the Coordinator read the team repository with `gh release view`, `gh release list` and `gh issue view`, so that it can close a request from the release notes. Everything else there stays refused (issue 53).
- Fix: the learning report counts a raise that the field `Models` names in any wording (issue 56).
- The records' form says where the commit of a provenance file is found after the squash merge. Nothing is added to the file (issue 57).

The four incidents of issue 49, as the maintainer judged them. A read by the Read tool, after a shell read was refused by a permission rule, is neither a breach nor a slip. A session that ran a condition of its own brief, which had been part of a call refused to its worker, made no breach. A made-up value that a language counts as equal to a held-out item's number, with nothing generated or read, is no breach; running it again after the point was raised is a slip. A listing of result files with their sizes before the review passed is a slip against the project's own rule. Cautions on such values and on file sizes stay with the project.

## 0.5.0, 29 Nov 2026

The author's word, and what is said to be done (issues 45 and 46; D-33). Two points of the fixture experiment's first launch.

- The author gives the word for a hard limit, gate 4 among them, in the session that takes the step. The Coordinator asks, names that session, prepares and logs. What another session passes on, the Coordinator's included, is not the author's word. Until now the Experimenter's file said that the Coordinator brings it.
- A run that gate 4 covers is launched when the author has given the word in the launch session; any other, on the Coordinator's message, as before.
- A log entry, a board state, a report and a message say that something was done only after its result was read. The entry of a choice is still written before anything is done about it, and says what is to be done.

## 0.4.1, 29 Nov 2026

A correction to 0.4.0 (issue 43), from the automated review of its pull request.

- Fix: a lock that only one of the two holds, the main folder or the worktree, is a difference. 0.4.0 saw none where the worktree's was missing.

## 0.4.0, 29 Nov 2026

A main folder that is behind (issue 38; D-32), and two small points from the first sessions under the sandbox (issue 41).

- A session whose worktree the app makes takes its settings, skills and hooks from the project's main folder. No role is set while that folder and the worktree hold the team differently: the command guard refuses `role.py set`, and `role.py` says the same where the guard that ran is the main folder's older copy. What the project itself adds to its settings does not count.
- After every update, and when the sandbox is turned on, the author brings the main folder up to date before any session starts, each existing worktree merges the default branch, and the app is restarted or fresh sessions are started. The deployment design named only the worktrees.
- `deploy.py status` notes a main folder whose lock differs from the worktree's, or from the default branch's as last fetched.
- The protocol says that `team-check` stays red on a task's pull request until a review passes. The documents name `~/.cache/gh` beside `~/.cache/uv` as a folder for `sandbox.write`: without it, `gh` cannot keep a run's log.
- At this update the main folder must be brought up to date, or no role can be set.

## 0.3.2, 29 Nov 2026

A sealed file in the main folder (issue 39; D-31).

- Fix: a sealed path inside the project is closed to reading in the main folder and in the other worktrees under `.claude/worktrees`, and not only in the session's own worktree. Until 0.3.1 a shell command in a worktree could read a sealed file that lay in the main folder, if it did not name the file in plain words, although `docs/protection.md` said otherwise. A project that seals nothing is not affected.
- A project that seals something runs `update`, brings its main folder up to date, and starts fresh sessions: a session keeps the sandbox it started with.
- The documents say what a try showed: a session whose worktree the app makes takes its settings and its hooks from the main folder, and the paths that begin with `./` mean its worktree (issue 38 stays open for what follows from it). The replay of `check.py --records` works inside the sandbox.

## 0.3.1, 29 Nov 2026

Request TR-12 of the fixture experiment (issue 31; D-30).

- Fix: the reference index has a type of its own, `index`, with the id `reference-index`, and the records' form says what it holds. Checks 1 and 7 read it, which no check did before. An index that says `type: note` passes with a note; at its next change the Librarian makes it `type: index`.
- Fix: the list of types names `check`, the type that the records' form gives a mathematics item's `check-<n>.md`.

## 0.3.0, 29 Nov 2026

The branch `records` (issue 25; D-29, decided by the author).

- `records` starts again from the default branch after each records pull request, and the commits that are newer are replayed on it. `check.py --records` compares by content what the merge carried, prints the commands, and refuses when someone else changed a record. Nothing is force-pushed. The protocol's `git pull --ff-only origin records` is gone: GitHub deletes the branch at the merge.
- A records pull request is opened at a gate, or when a lesson or a delegation must take effect. Every other record is committed and pushed to `records` and goes with the next one, so that the default branch moves less under the tasks in work.
- Fix: the check tool fails, and the command guard refuses a role's push, while a merge, a replay, a revert or a rebase is unfinished in the worktree.
- A worktree that exists when a project turns the sandbox on merges the default branch before its next session starts; otherwise that session runs with the sandbox off.
- Not tried: the replay in a session under the sandbox.

## 0.2.0, 29 Nov 2026

Protection as `docs/protection.md` designs it (issue 26; D-24, decided by the author; D-26), and request TR-14 of the fixture experiment (issue 30; D-27).

- Claude Code's sandbox is on by default, and its boundary is the session's own worktree. A shell command writes only there, in the repository's git store, in a temporary folder, in the folders the map lists under `sandbox.write`, and in the run folder of the main folder. It reads every path but the sealed ones, and reaches every host unless `sandbox.domains` narrows them. The team's tools, the map, the lock and the CI workflow are closed to writing by name.
- Nine `git` commands run outside the sandbox: `merge`, `pull`, `switch`, `checkout`, `restore`, `reset`, `push`, `branch` and `worktree`. A session merges an update of the team itself, gives a branch an upstream, and makes a worker's worktree inside its own; the maintainer no longer brings updates into open worktrees (D-20 ends). The map's `sandbox.outside` adds a project's own commands, such as one for a compute host.
- A command that the sandbox refuses is not run again outside it (`sandbox.retry`, false). The command guard refuses such a retry, the options of `git pull` and `git push` that start a program, and a variable set in front of the nine commands.
- `sealed` may name a folder outside the project, by its full path or under the home folder. `status` names a sealed path inside the project that git does not ignore, and the fields of `sandbox` that an older map lacks.
- `role.py set` is refused in the project's main folder: every role's session, the Coordinator's included, works in its own worktree.
- The protocol: a worker's worktree is made inside the role's own, under `.scratch/`; a command the sandbox refuses is reported to the Coordinator with its message; a comparison goes through a file, since a pipe into `diff -` fails in the sandbox; the Experimenter copies raw outputs to the run folder of the main folder.
- Fix: the close of a stage no longer asks the Coordinator to remove the role markers, which no tool could remove and both guards protect. They lie in git's own folder, outside every worktree, and name only their own session.
- A project that is already deployed keeps its own map at the update. Its author adds `sandbox.outside` and `sandbox.retry`, which `status` names, checks `domains` and `write`, sets `sandbox.mode` to `on` when the project is ready, and starts fresh sessions, each in its own worktree.

## 0.1.6, 29 Nov 2026

Requests TR-10, TR-11 and TR-13 of the fixture experiment (issues 23, 24 and 27; D-25), and the first part of the protection design (D-24, decided by the author).

- Fix: check 7 does not resolve an input that is a full path outside the repository, such as a source that may not be copied into git. It passed on the author's machine and failed on GitHub's runner. The records' form says how such an input is named: by its full path, with its checksum in the body.
- Fix: check 5 on the branch `records` allows what the write guard allows the Coordinator: the plan and its translations, and new copies in the archive. A plan change that the author decided, applied by the Coordinator, no longer fails `team-check`; its pull request stays reserved.
- Fix: checks 4, 10 and 11 judge the logs, the archive, the delegations and the lessons from where the branch left the default branch, not from its tip. A task whose review passed no longer fails `team-check` when a records pull request merges meanwhile; such a branch may take no push.
- The write guard refuses `.claude/settings.json` and `.claude/settings.local.json` to every session: the settings carry the team's hooks.

## 0.1.5, 28 Nov 2026

Corrections from stage 1 of the trial (requests TR-7 to TR-9 of the fixture experiment, issues 19 to 21; D-22, D-23).

- Fix: `check.py` names the branch of a detached checkout that stands on a task's remote branch with unpushed commits of its own, as the Reviewer's checkout does before it pushes its review. The body the Reviewer refreshes before the push now says 8 of 8, the same body CI makes after it. A branch that the default branch already holds is never named, so a launch worktree on the default branch names none.
- Fix: check 6 of `--task` judges the branch against the default branch as it was when the newest report was committed. A merge of another task after the hand-over no longer fails the Reviewer's run of the brief's command.
- Fix: the Coordinator writes the plan named in the map and its translation, to apply a change the author decided; the plan's pull request stays reserved. Every role copies a file it supersedes into the archive, as a new file; no file there is changed. The procedure of a plan change says who applies it.

## 0.1.4, 28 Nov 2026

Corrections from stage 1 of the trial (requests TR-3 to TR-6 of the fixture experiment; D-20, D-21).

- Fix: the command guard judges whether a request was filed by GitHub's list of issues, not by a note it wrote before `gh` ran. A filing that failed, as on a missing label, may be run again.
- Fix: a condition of a brief's "Done when" may run over two lines; `check.py` reads an indented line without a dash as part of the condition above it, and the brief's form says so.
- Fix: a mathematics item's status section is written before the hand-over, and "proved" holds once the review says "pass"; nothing in the item is edited after it. The fresh worker's `check-<n>.md` has the header `type: check`.
- Every session runs `check.py` after each `git switch` and `git merge`. The sandbox refuses every write under `.claude/agents`, `.claude/hooks` and `.claude/skills`, so the maintainer brings each update of the team into open worktrees from outside the sandbox.
- The team repository has the labels `author`, `claude-code`, `lesson`, `fault` and `improvement` that the maintenance design names.

## 0.1.3, 28 Nov 2026

The launch worktree under the sandbox (D-19, decided by the author).

- A launch worktree is made by Claude Code: the Experimenter's launch session starts in a worktree of its own and detaches it at the pinned commit with `git switch --detach`. `check.py --launch` prints these commands instead of `git worktree add`, which the sandbox refuses; the command guard's refusal names them too.
- The Experimenter's role file, the Coordinator's task flow and the task workflow, Section 10, say so; the author archives the launch session to close its worktree.

## 0.1.2, 28 Nov 2026

Corrections from the first stage of the trial (P4-3; requests TR-1 and TR-2 of the fixture experiment; D-18).

- Fix: every push and pull of the protocol names its remote and its branch, and a branch made from `origin/...` takes `--no-track`. Under Claude Code's sandbox a session cannot write `.git/config`: `git push -u` recorded no upstream, the later bare `git push` and `git pull --ff-only` failed, and the owner's first `git switch -c ... origin/main` failed and left the session on the wrong branch.
- The protocol gives the Coordinator the commands that make and keep its branch `records`.
- Fix: the command guard reads no redirection as an argument: `git push origin <branch> 2>&1` is no longer taken for a push to the remote `2`.
- Known: under the sandbox a session can neither make nor remove a worktree (`docs/dependencies.md`, entry 44). The protocol says not to try; how a launch worktree is made is open.
- Tests: case 27 of the deployment design checks every push, pull and branch command that the installed text gives a role.

## 0.1.1, 28 Nov 2026

Corrections after the first real deployment (P4-2 of the implementation plan, issue 7; D-16).

- Fix: `check.py --ci` lets a deployment's pull request create the plan and the two logs, where the default branch has none. The first deployment into a project without its own logs failed the check.
- Fix: `deploy.py update` and `remove` rewrite a deployment that was never committed, so the map's `sealed` and `sandbox` can be filled and applied before the first commit.
- Fix: check 8 passes where the team is removed, and fails where the lock is gone but the team's files are still there.
- Fix: the deployed hooks and tools write no compiled file: no `__pycache__/` appears in `.claude/team/`.
- Fix: a stage holds no commit from before the team was deployed; `check.py --reserved-merges` no longer lists a project's earlier history under its first stage.
- The deployment design, Section 9: the first deployment is worked from a session outside the project.
- Tests: `tests/deploy/test_real_install.py` runs the hooks and tools on a project that `install` itself wrote (cases 20 to 26 of the deployment design).

## 0.1.0, 28 Nov 2026

- The design, version 1.0, and the seven part designs, each with its Chinese version.
- The implementation plan.
- The structure of the repository.
- The development environment: Python 3.12 and pytest, built by uv.
- P1-1: the repository's own checks, as tests under `tests/repo/`, and its CI workflow.
- P1-2: the ten templates, each compared by a test with the example in its design.
- P1-3: the skill `team-protocol`, with six reference files; its forms are compared by tests with the designs.
- P1-4: the skill `team-coordinate`, with four reference files.
- P1-5: the Reviewer's five configurations, each with the standing list of the checking protocol.
- P1-6: the seven role files, each tested against its row in the design.
- P1-7: the settings fragment: four hook entries and the setting that turns auto memory off.
- P2-1: `tools/teamlib.py`, the code the hooks and tools share, and the fixture that builds a test project.
- P2-2: `tools/role.py`, and the part of the command guard that records a session's role under its session id.
- P2-3: the write guard, which is also the managed-file guard.
- P2-4: the sealed guard.
- P2-5: the command guard, complete: `gh`, pushes and the baton, launches at the pinned commit, the team repository.
- P2-6: the lessons hook, and `check.py --lessons`.
- P2-7: `check.py`: the eleven checks of the project, the eight checks of a task, and the body of a task's pull request (D-8).
- P2-8: `check.py`: the leave check, the launch pin, the team-check and reserved-gate jobs of CI, the reserved merges of a stage, the learning report, and the issue part of a request (D-9).
- P2-9: `ci/team-ci.yml`, the CI workflow of a project: the jobs `tests`, `team-check` and `reserved-gate` (D-10).
- P3-1: `tools/deploy.py`: `plan`, `install` and `status` (D-11).
- P3-2: `tools/deploy.py`: `update` and `remove`.
- Fix: the write guard and the sealed guard judge a path that runs through a symbolic link under both of its names (D-12).
- Fix: the sealed guard also judges the paths that a shell command names, so that a link to sealed data is refused there too (D-13).
- `deploy.py` writes Claude Code's sandbox and deny rules from the project map, which gains the field `sandbox` (D-15).
