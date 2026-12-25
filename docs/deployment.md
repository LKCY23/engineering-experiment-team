# Deployment

> **Version 1.15, 5 Dec 2026. Accepted by the author. AI-drafted by Claude.**
> Changes since 1.14: `status_bridge.py` is added to the deployed hooks and settings fragment (`PreToolUse` and `PermissionRequest`, timeout 600s) for Dashboard 1.0 manual-mode fallback, `team-status` is closed to role sessions alongside `team-author` and `team-roles`, and `installed.py` syncs `<installed>/.venv` via `uv sync --locked` (Sections 2, 6 and 8; `docs/status.md`, D-72). Changes in 1.14: the map's field `away` is called `autopilot`, and an update names it among the fields to add by hand where a map still has the old one; the guard is `autopilot_guard.py` (Sections 2, 4 and 6, D-70). Changes in 1.13: no sandbox setting is written, an update removes the one of an earlier release, and the deny rules close sealed paths alone (Sections 4, 5, 6, 8, 9 and 10, cases 15 to 19; `docs/protection.md`, D-66). Changes in 1.12: the status recorder among the deployed hooks, with its entries in the settings (Sections 2 and 6; `docs/status.md`, D-49). Changes in 1.11: the worker-life hook and the skill `team-worker-parallel` among the deployed files, and `status` notes a `.scratch/` or a `.claude/worktrees/` that git does not ignore (Sections 2, 6 and 7, D-42); the settings turn Claude Code's agent teams off in the project (Sections 5, 6, 7 and 10, D-44). Changes in 1.10: the main folder is brought up to date before any session starts, `status` reports one that differs, and no role is set while it does (Sections 7 to 9, D-32). Changes in 1.9: a sealed path inside the project is closed in the main folder and in the other worktrees as well (Section 6, D-31). Changes in 1.8: a worktree that exists when the sandbox is turned on (Section 8, D-29). Changes in 1.7: the sandbox of `docs/protection.md`: its boundary is the session's own worktree, nine `git` commands run outside it, every host is open, and no command is retried outside it; cases 15 to 18 (D-24, D-26). Changes in 1.6: the write guard refuses the settings to every session, as it does the map (D-24). Changes in 1.5: the sandbox refuses every write under Claude Code's own folders, so the maintainer brings each update into the open worktrees from outside it (D-20). Changes in 1.4: what the sandbox refuses whatever `write` says, `.git/config` and the folders of worktrees, and case 27 (D-18). Changes in 1.3: the first deployment is worked from a session outside the project; for a deployment that was never committed, `update` and `remove` are not refused because of its uncommitted files; and cases 20 to 26 test a really installed project (`docs/decision-log.md`, D-16). Changes in 1.2: the script also writes Claude Code's sandbox and deny rules from the project map, which gains the field `sandbox` (`docs/decision-log.md`, D-15); the lock records what the script had to create in the settings, and `status` leaves its exit code alone for gaps in the map (D-11). Changes in 1.1: `tools/teamlib.py`, Python 3.12, and the field `decision_log_form` (D-1, D-2 and D-4).
> The complete design for decision 6 of `docs/DESIGN.md`: how the team is put into a project.
> Section 11 lists the decisions.
> The Chinese version is `docs/deployment_ZH.md`, section for section and table for table.

## 1. What deployment does

The team is defined in this repository. A project uses it through a copy: one script, `tools/deploy.py`, copies the team's files into the project, records exactly what it copied, and can later check, update or remove that copy. The copy is committed to the project, so the project's history shows which version of the team produced each result.

## 2. What is deployed

The source, in this repository:

```
agents/        coordinator.md  developer.md  experimenter.md  reviewer.md
               mathematician.md  librarian.md  analyst.md
skills/        team-protocol/  team-coordinate/  team-mode/  team-approve/  team-update/
               team-worker-parallel/
               team-review-code/  team-review-runs/  team-review-results/
               team-review-math/  team-review-card/
hooks/         write_guard.py  sealed_guard.py  command_guard.py  worker_guard.py  worker_life.py
               lessons.py  status_recorder.py  status_bridge.py  author_command.py
               autopilot_guard.py  session_guard.py  mode_line.py
               hooks.json  settings-fragment.json
ci/            team-ci.yml, team-ci-check.yml, team-ci-default.yml
tools/         deploy.py  selfupdate.py  check.py  role.py  bus.py  slots.py  delivery.py  deliver.py  teamlib.py  authorlib.py  installed.py
templates/     project.json  board.md  delegations.md  research-plan.md
               decision-log.md  experiment-log.md  CLAUDE.block.md  CODEOWNERS.block  lessons.md
               models.json  project-ci
VERSION        CHANGELOG.md
bin/           eet
.claude-plugin/  plugin.json
```

`write_guard.py` also holds the managed-file guard of the design (Section 4.3 of `docs/DESIGN.md`): both judge edits. `teamlib.py` holds the code that the hooks and the tools share: the project map, the role markers, path patterns and record headers. Everything that is deployed runs on Python 3.12 or later, with the standard library only.

## 3. Where each part lands

| Source | Target in the project | Kind |
|---|---|---|
| `agents/<role>.md` | `.claude/agents/<role>.md` | The team's |
| `skills/team-*/` | `.claude/skills/team-*/` | The team's |
| `hooks/*.py` | `.claude/hooks/team/*.py` | The team's |
| `ci/team-ci.yml` | `.github/workflows/team-ci.yml` | The team's |
| `ci/team-ci-check.yml` | `.github/workflows/team-ci-check.yml` | The team's |
| `ci/team-ci-default.yml` | `.github/workflows/team-ci-default.yml` | The team's |
| `tools/check.py`, `tools/role.py`, `tools/bus.py`, `tools/slots.py`, `tools/delivery.py`, `tools/deliver.py`, `tools/teamlib.py`, `tools/authorlib.py`, `tools/installed.py`, `VERSION` | `.claude/team/` | The team's |
| `hooks/settings-fragment.json` | Entries inside `.claude/settings.json` | Shared |
| `templates/CLAUDE.block.md` | One marked block inside `CLAUDE.md` | Shared |
| `templates/CODEOWNERS.block` | One marked block inside `.github/CODEOWNERS`, in machine-account mode only | Shared |
| `templates/project.json` | `team/project.json` | The project's |
| `templates/board.md`, `templates/delegations.md` | `team/board.md`, `team/delegations.md` | The project's |
| `templates/lessons.md` | `team/lessons/<role>.md` for each role, and `team/lessons/all.md` | The project's |
| `templates/models.json` | `team/models.json`, the model policy (`docs/models.md`, Section 4) | The project's |
| `templates/research-plan.md`, `decision-log.md`, `experiment-log.md` | The paths the project map names | The project's |
| Written by the script | `team/deploy-lock.json` | Lock |

A file's kind says whose content it is, the team's or the project's. That decides what the script may do to it later:

| Kind | Rule |
|---|---|
| The team's | The content is entirely the team's, and the project holds a copy. The script owns the whole file, nobody edits it in the project, and an update replaces it |
| Shared | The file is the project's, with a small part that is the team's. The script owns only its own entries or its marked block, and never touches the rest |
| The project's | The content is entirely the project's. The script creates the file once, only if it does not exist, and never changes or removes it afterwards |

`deploy.py` and `selfupdate.py` are not copied. They are run from this repository, or from the installed copy of a release (Section 8).

## 4. The project map

`team/project.json` is the one place where the generic team meets the specific project. Roles and hooks read it; no role file names a path.

| Field | Meaning |
|---|---|
| `paths` | Where each record lives: `plan`, `decision_log`, `experiment_log`, `board`, `tasks`, `changes`, `delegations`, `math`, `references`, `configs`, `runs`, `results`, `lessons`, `requests`, `archive` |
| `writes` | For each role, the path patterns it may write. The write guard and the review check both read this |
| `sealed` | Path patterns that no role may read, such as held-out data |
| `guarded` | Path patterns that no session edits with Claude Code's edit tools, with a role or without one, beyond the team's files. A shell command is held by the checks before a merge, and not by this field. What the author's own sessions are to edit goes under `reserved` |
| `reserved` | Path patterns, by class R1 to R6, whose changes only the author may merge (task workflow, Section 13.2). Roles may still edit them in a task |
| `github_identity` | How the agents sign in to GitHub: `single`, the author's own account, or `machine`, a machine account (task workflow, Section 13.4) |
| `author_account`, `machine_account` | The GitHub login names. The machine account is used only in `machine` mode |
| `ci_tests` | The command that runs, for CI, the tests that need no licence and no data outside git |
| `config_tests` | Optional CI test command run instead of `ci_tests` when a pull request changes only non-executable files under `paths.configs` (and non-code records); empty runs `ci_tests` |
| `delivery` | `checks`: the names of GitHub's checks that a delivery of the team waits for, the project's tests first (without the field: `tests`, `team-check`, `review-gate`; `[]`: none). `since`: a whole commit; every task merged after it is expected to have been delivered by the team, and one merged by hand is uncertified (empty: the commit that brought `.claude/team/delivery.py`; where the project never held that file, the one that brought the bridge into `team/deploy-lock.json`; and in a project that began with the plugin, the one that brought `team/project.json`) |
| `commands` | `launch`: the commands that launch runs or send code to a compute host, allowed only in a launch worktree whose checkout is clean and is the pinned commit (task workflow, Section 10). `never`: commands that are always refused |
| `compute` | Optional remote compute configuration: `host` (SSH host name), `scratch` (per-session scratch root on that host, where `HOME` and `TMPDIR` are placed), `heavy` (module or command patterns refused locally unless sent to `host` or run through `launch`), and `host_tests` (tests that `ci_tests` skips or leaves out, run on `host` when touched) |
| `default_branch` | The branch that pull requests go into |
| `remote` | The project's own remote, to which task branches are pushed. No role pushes to any other remote |
| `team_repository` | The team repository on GitHub, as `owner/name`. The only other repository in which the Coordinator may do anything: open the issue of a request |
| `project_label` | A short label that names this project in the team repository's issues, in place of its repository name |
| `setup` | The command that prepares a fresh worktree: its environment and its links to data. Run when a worktree is created |
| `code_skill` | The skill a Developer loads before it changes experiment code, if the project has one |
| `tools` | Paths of outside tools, such as the folder of the `math-proof` plugin |
| `learning` | `on` or `off`: whether the roles read their lessons (learning design, Section 8) |
| `decision_log_form` | `default`: the decision log has the team's own form, and `team check` checks its entries. `own`: the project keeps the form it already has; those checks are not run, and `team check` says so (decision rights, Section 8). Of such a log it checks only that the text of a written entry stays as it is: headings, tables and code blocks, where a project may keep a status or an index, may change (D-53) |
| `autopilot` | What holds in autopilot (`docs/commands-and-modes.md`, Section 4). `wait`: reserved path patterns on which a pull request waits for the author then as well; R1 and R4 always wait. `off`: rules of A2 to A6 that do not hold in this project. A map without the field: every rule holds, and no further path waits. The older entry `merge` has no effect |
| `request_filing` | `auto` or `manual`: whether the Coordinator files a drafted request to `team_repository` once `check.py --issue-body` screens it (`auto`, the default when omitted), or waits for the author's approval (`manual`, for confidential projects targeting a public team repository; maintenance design, Section 3.5) |

At installation the script drafts this file. It looks for files the project already has, fills in what it finds, and writes `TODO` where it cannot tell. The author completes and approves it. `status` reports every `TODO` and every path that does not exist.

```json
{
  "paths": {
    "plan": "plan/research-plan.md",
    "decision_log": "plan/decision-log.md",
    "experiment_log": "plan/experiment-log.md",
    "board": "team/board.md",
    "tasks": "team/tasks",
    "changes": "team/changes",
    "delegations": "team/delegations.md",
    "math": "math",
    "references": "references",
    "configs": "configs",
    "runs": "runs",
    "results": "results",
    "lessons": "team/lessons",
    "requests": "team/requests",
    "archive": "archive"
  },
  "writes": {
    "coordinator": ["plan/decision-log.md", "plan/experiment-log.md", "team/board.md", "team/changes/**", "team/delegations.md", "team/lessons/**", "team/requests/**"],
    "developer": ["src/**", "tests/**"],
    "experimenter": ["configs/**"],
    "reviewer": ["tests/checks/**", "results/*/AUDIT.md"],
    "mathematician": ["math/**"],
    "librarian": ["references/**"],
    "analyst": ["results/*/NOTE.md", "results/*/analysis/**", "results/*/tables/**", "results/*/figures/**"]
  },
  "sealed": [],
  "guarded": ["team/project.json", "team/deploy-lock.json"],
  "reserved": {
    "R1": [".claude/**", ".github/**", "CLAUDE.md", "team/project.json", "team/models.json"],
    "R2": ["plan/research-plan.md"],
    "R3": [],
    "R4": [],
    "R5": ["data/**"],
    "R6": []
  },
  "github_identity": "single",
  "author_account": "",
  "machine_account": "",
  "ci_tests": "",
  "config_tests": "",
  "delivery": {"checks": ["tests", "team-check", "review-gate"], "since": ""},
  "commands": {"launch": [], "never": []},
  "compute": {"host": "", "scratch": "", "heavy": [], "host_tests": []},
  "default_branch": "main",
  "remote": "origin",
  "team_repository": "",
  "project_label": "",
  "setup": "",
  "code_skill": "",
  "tools": {"math_proof": ""},
  "learning": "on",
  "decision_log_form": "default",
  "autopilot": {"wait": [], "off": []},
  "request_filing": "auto"
}
```

Every role may also write the files of its own task folder; that rule is built into the guard and needs no entry here.

## 5. The lock file

`team/deploy-lock.json` records one deployment. The script writes it, and `status`, `update` and `remove` work from it.

| Field | Content |
|---|---|
| `team_version`, `source_tag` | The release: its version, and the tag the files were read from |
| `source_commit` | The commit that the tag points to |
| `deployed_on` | The date |
| `files` | For each of the team's files, its path and a SHA-256 checksum |
| `settings_entries` | The hook entries, permission rules and settings the script added to `.claude/settings.json`, word for word. Under `created`, what it had to make for them: the file itself, or a list inside it, so that a removal takes exactly those away again |
| `claude_md_block` | A checksum of the marked block |
| `bridge` | Only in a project whose sessions load the team as a plugin: `true`. The lock then names the files that GitHub's checks run, and neither entries nor a block (`docs/plugin.md`, Section 7) |

```json
{
  "team_version": "0.1.0",
  "source_tag": "v0.1.0",
  "source_commit": "4f2c9e1",
  "deployed_on": "2026-12-01",
  "files": {
    ".claude/agents/developer.md": "sha256:9b1d...",
    ".claude/hooks/team/write_guard.py": "sha256:53aa..."
  },
  "settings_entries": {"hooks": ["..."], "deny": ["..."], "settings": {"autoMemoryEnabled": false}, "env": {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "0"}, "created": ["hooks"]},
  "claude_md_block": "sha256:c07e..."
}
```

## 6. The shared files

**`.claude/settings.json`.** The fragment holds hook entries, permission rules, one setting, `autoMemoryEnabled: false` (learning design, Section 9), and one variable under `env`, `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` set to `"0"`. That variable turns Claude Code's experimental agent teams off in the project: with them on, a worker that a terminal session starts by name would be a teammate and not a subagent, without the skills that its role file preloads (`docs/dependencies.md`, entries 70 and 71; D-44). The script adds the variable among the project's own and touches no other. Ten of the hook entries run the status recorder, which writes down what a session does for the status tool, and writes nothing in a project where the author has not turned that tool on (`docs/status.md`). The script adds each one that is not already there, and lists what it added in the lock. At an update or a removal it takes out exactly the entries in the lock and nothing else. It never reorders the file. If the file is not valid JSON, the script stops and changes nothing. If the project's settings already give `autoMemoryEnabled` or that variable another value, the script stops as well and names it, for the author to decide. A hook's command takes the hook from the folder that the session started in, and where that folder does not hold it, from the project's main folder, whose path the script writes in place of `<main folder>`: a session that was moved into the project starts its hooks so (`docs/protection.md`, Section 7; D-56).

**The deny rules, inside the same file.** For each path under `sealed` the script writes `Read(...)` deny rules, which Claude Code enforces by itself: they close the path to its own tools, `Grep`, `Glob` and `Write` among them, and to the shell commands that it recognises (`docs/protection.md`, Section 5, rule 2). A path inside the project is named three times: as `./`, which means the session's own worktree; by its full path in the main folder, where a file that git ignores lies; and by a pattern for the worktrees under `.claude/worktrees`. A sealed folder outside the project is named by its full path. A pattern that begins with a wildcard, or is as wide as the home folder or the computer, is refused. The rules are recorded in the lock, and written again by `update` when the map changes; `status` reports when they no longer match, and a sealed path inside the project that git does not ignore. No rule is written for the team's own files: the write guard refuses an edit of them, and check 8 stands behind it. No sandbox setting is written: an update removes the one that a release before 0.12.0 wrote, the map's field `sandbox` has no effect, and `status` says so. A `sandbox` setting of the project's own stays as it is, and `status` names one that is on. What no rule covers: a script that opens a file by itself, and a file that is in git's history. Held-out data therefore stays out of the folder and out of git until the author opens it (Section 9).

The fragment, in outline:

```json
{
  "autoMemoryEnabled": false,
  "env": {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "0"},
  "hooks": {
    "PreToolUse": [
      {"matcher": "Edit|Write|NotebookEdit", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/write_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/write_guard.py; python3 \"$H\""}]},
      {"matcher": "Read|Bash", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/sealed_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/sealed_guard.py; python3 \"$H\""}]},
      {"matcher": "Bash", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/command_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/command_guard.py; python3 \"$H\""}]},
      {"matcher": "Agent|Task|TeamCreate|TeamDelete", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/worker_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/worker_guard.py; python3 \"$H\""}]},
      {"matcher": "SubagentHandback", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/worker_life.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/worker_life.py; python3 \"$H\""}]},
      {"matcher": "AskUserQuestion|mcp__ccd_turn__wrap_up", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/autopilot_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/autopilot_guard.py; python3 \"$H\""}]},
      {"matcher": "AskUserQuestion|mcp__ccd_turn__wrap_up", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_bridge.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_bridge.py; python3 \"$H\"", "timeout": 600}]},
      {"matcher": "SendMessage|SendToProject|CronCreate|RemoteTrigger|ScheduleWakeup|mcp__ccd_session__start_session|mcp__ccd_session__hand_off_to_session|mcp__ccd_session_mgmt__send_message|mcp__scheduled-tasks__.*|mcp__terminal__.*|mcp__computer-use__.*|mcp__Claude_Browser__.*|mcp__claude-in-chrome__.*", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/session_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/session_guard.py; python3 \"$H\""}]}
    ],
    "SessionStart": [
      {"matcher": "resume|compact", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/lessons.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/lessons.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/mode_line.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/mode_line.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\""}]}
    ],
    "SubagentStart": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/lessons.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/lessons.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/worker_life.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/worker_life.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "SubagentStop": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/worker_life.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/worker_life.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "UserPromptExpansion": [
      {"matcher": "team-mode|team-approve|team-worker-parallel|team-dashboard|team-update", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/author_command.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/author_command.py; python3 \"$H\"", "timeout": 600}]}
    ],
    "UserPromptSubmit": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/mode_line.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/mode_line.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "PostToolBatch": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "PermissionRequest": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/autopilot_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/autopilot_guard.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_bridge.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_bridge.py; python3 \"$H\"", "timeout": 600}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "Notification": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "Stop": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "StopFailure": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "SessionEnd": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ]
  }
}
```

**`CLAUDE.md`.** The script inserts one block between two marker lines, at the end of the file, and creates the file if there is none. At an update it replaces the text between the markers. Text outside them is never touched.

```
<!-- engineering-experiment-team: begin (the team's block; do not edit between these lines) -->
## Engineering Experiment Team

This project is worked by the Engineering Experiment Team. Its version is in `team/deploy-lock.json`.

- Your role is the one that your brief or the author names. Its rules are in `.claude/agents/<role>.md`; read that file before you start. Without a role you are not part of the team: change nothing under `team/` and none of the deployed files.
- Where things live in this project, and who may write where: `team/project.json`.
- `role.py set` and the team's hooks give you your role's lessons. Follow them: a lesson only adds to the rules. If one seems to conflict with a rule, follow the rule and tell the Coordinator.
- How work is handed over, checked and recorded: the skill `team-protocol`.
- A role does its work in its own session. It checks its own work there before handing over, and starts a worker of its own kind for wide reading: this is the author's standing instruction. Work runs in parallel only where a task's brief turns it on.
- The files under `.claude/agents/`, `.claude/skills/team-*`, `.claude/hooks/team/` and `.claude/team/` come from the team repository. Never edit them here.
<!-- engineering-experiment-team: end -->
```

**`.github/CODEOWNERS`, in machine-account mode only.** The script writes one marked block that assigns every path of `reserved` to `author_account`, and creates the file if there is none. Text outside the block is never touched. `status` reports when the block no longer matches `reserved`, and `update` writes it again. In `single` mode the script writes no block, and removes one that is there.

## 7. The script

It uses only Python's standard library, on Python 3.12 or later. Every command takes `--project <path>`.

Before any command that writes, the script checks three things, and refuses if one fails:

| # | Condition | Why |
|---|---|---|
| 1 | The project is a git repository | The copy must be committed |
| 2 | For `install` and `update`: the named release tag exists in this repository. For `setup`, `bridge` and `switch`: the release is installed, and whole | The first two read the files from that tag in git, never from the working folder, so the state of the folder does not matter. The others take them from the installed release (`docs/plugin.md`, Section 2) |
| 3 | The project has no uncommitted change in a file the script would write | So that nothing unsaved is overwritten |

The script does not care which branch the project is on, and it never commits or pushes. Where the default branch is protected, the session moves the uncommitted files to a new branch before it commits, and the change arrives by a pull request.

The commands:

| Command | What it does | When it refuses |
|---|---|---|
| `plan` | Lists every path it would touch, with the action: create, replace, merge, keep or skip. Writes nothing | Never |
| `install` | Copies the team's files; a file of the project that has the name of one of them is replaced, and `plan` shows that beforehand. Merges the settings fragment. Inserts the block. Creates those of the project's files that are missing, and drafts the project map. Writes the lock | A lock already exists, that of a bridge as well; or the project loads the team as a plugin |
| `status` | Recomputes every checksum and compares it with the lock. Reports the deployed version against this repository's version, any of the team's files that was edited by hand or is missing, any of the team's entries that is gone from a shared file, and gaps in the project map. Notes a main folder whose lock differs from this worktree's, or from the default branch's as last fetched, a local settings file that sets the team's variable otherwise, and a `.scratch/` or a `.claude/worktrees/` that git does not ignore: the roles keep trial outputs in the first, and Claude Code makes a worker's worktree in the second, which `git add -A` in the main folder would otherwise put into a commit as a link | Never. It ends with code 2 if it found a difference. Gaps in the project map are listed and do not change the code |
| `update` | Replaces each of the team's files whose checksum still equals the lock. Deletes those that the new version no longer has. Swaps the team's entries and block in the shared files. Rewrites the lock | One of the team's files was edited by hand. It names the files and changes nothing. Or the release crosses a major version and `--migrate` is not given: it then shows the migration note. Or the project loads the team as a plugin (`bridge` in the lock) |
| `bridge` | Brings a project that holds the team's files over to the plugin: they leave, but for those that GitHub's checks run, and so do the team's entries and block. The deny rules on the sealed paths stay, as the project's own. `--show` writes nothing. It runs from an installed release, and takes the files from there (`docs/plugin.md`, Section 7) | One of the team's files was edited by hand; the settings name a hook of the team that the lock does not hold; another file of the team's is there that the lock does not name; the project's release is a later one, or of another major version |
| `remove` | Deletes the team's files, the team's entries and block in the shared files, and the lock. Leaves all of the project's files and every record. Behind a bridge the code owners stay where the team has an account of its own | One of the team's files was edited by hand |

`install` and `update` take `--to <tag>`, naming the release. Without it they take the newest release. A commit that carries no release tag is refused.

How it writes: it works out every action first. If any one is refused, nothing is written. Each file is written to a temporary name and then renamed. A file that holds a change git has not committed is not overwritten: the command is refused and names the file. The one exception is a deployment that was never committed: `update` and `remove` then rewrite what the script itself wrote, so that the map can be completed and applied before the first commit (Section 9).

The write guard refuses the team's files, the project map and the settings to every session inside the project: the settings carry the team's hooks (D-24). So the script is run, and the map is completed, from a session outside the project, such as one in the team repository, or by the author in a terminal.

A removal takes the CI workflow with it, so GitHub runs no check on the pull request that removes the team. Before the author merges it, the author takes `tests` and `team-check` off the required checks of the default branch. This has not been shown on GitHub yet (`docs/dependencies.md`, entry 42).

What it never does:

| Never |
|---|
| Makes a commit, pushes, or opens a pull request |
| Uses the network |
| Reads a data folder, or any file outside the lists of Section 3 |
| Changes one of the project's files after it has created it |
| Fills a new field into an existing project map. It reports the field for the author to add |

## 8. Versions and updates

| Point | Rule |
|---|---|
| Version number | Three parts, in `VERSION`. The third part rises for wording. The second rises for a new ability that leaves the records as they are. The first rises when a record format or a rule changes; such a release carries a migration note, `migrations/<from>-to-<to>.md` (maintenance design, Section 6) |
| What a deployment names | The release tag, its version and its commit, in the lock |
| When a project updates | Only when the author says so. Nothing updates by itself: the author types `/team-update` in any session of the project. A new session says in one line that a newer release exists, as far as GitHub was asked in the last twelve hours; the question is asked beside the session, which waits for nothing |
| What `/team-update` does | The project's hook fetches the newest published release from GitHub into an installed copy on this computer, `~/.local/share/engineering-experiment-team`, as a package manager does, and uses it only where its tag lies on the default branch and nobody changed the copy. The new release's own `selfupdate.py` then does the rest: a worktree on a branch of its own beside the project's folder, `deploy.py update`, the checks, the pull request, the merge of exactly that commit once GitHub's checks are green, and in the background the main folder. The typed command is the author's yes. It stops before the pull request where a check fails, where the map needs the author, and where the release changes a record format (`/team-update migrate`). `/team-update show` only tells what is new (D-63) |
| What needs the folder the team is developed in | Nothing that a project or its author uses. The status page, with its built page, and `/team-deploy` come from the installed copy; the author's two personal commands are links into it |
| Who approves | The author. The team's own rules are a hard limit of the decision rights, so an installation or an update happens only on the author's word. Where the default branch is protected, it arrives by a pull request that the author merges |
| After every update | A session keeps the settings it finds when it starts: those of the main folder where the app makes its worktree, and those of its worktree where that exists already. So, after the merge and before any session starts, the author brings the main folder up to date with the default branch (`git pull --ff-only` there), and each worktree that exists, the Coordinator's among them, merges the default branch. The app is then restarted, or fresh sessions are started. Otherwise a session runs with the older rules, and after the update to 0.12.0 with the sandbox of the release before. While the main folder and a worktree hold the team differently, `role.py set` is refused there |
| Every open task branch, after every update | GitHub runs a push with the workflow files that the pushed branch holds. A task's branch that was cut before the update still holds the older ones, and a push there runs them, whatever the default branch holds by then. So each open task branch takes in the new default branch before its next push (`git fetch origin`, then `git merge origin/<default branch>`); for a branch that has a worktree, the merge of the row above is this step. Until then an older workflow can still report under the name of a required check |
| A file at a new place | An update's pull request is judged by the check tool that is already installed, so a release deploys a file only at a place that the release before it knows as the team's. A new place is made known by one release and used by a later one. A test compares the two (D-55) |
| An improvement found in a project | It is made in this repository, gets a version, and returns to the project by `update`. A deployed file is never edited in place |

## 9. The first deployment, step by step

| Step | Who | What |
|---|---|---|
| 1 | Author | The project's own plan names the deployment as a step |
| 2 | A session outside the project, in the team repository | In the project's folder, creates a branch for the deployment, where the default branch is protected |
| 3 | That session | Runs `plan` and shows the list |
| 4 | That session | Runs `install` |
| 5 | That session, with the author | Completes `team/project.json`: points `plan`, `decision_log` and `experiment_log` at the project's existing files, and fills `writes`, `sealed`, `guarded` and `commands` from the project's rules. Once the team is installed, no session inside the project may edit this file |
| 6 | That session, with the author | Lists the notes in the project's auto-memory folder. The author moves those that still hold into `CLAUDE.md`, or into the author's own user-level instructions, before the merge turns auto memory off |
| 7 | That session, with the author | Confirms that no held-out data and no credential lies in the project's folder or in its git history. Lists under `sealed` the place where held-out data will later lie, and the folders that hold credentials, inside the project or outside it; a sealed folder inside the project is ignored by git. |
| 8 | That session | Runs `status`. Where it reports that the deny rules no longer match the map, runs `update`, which is allowed before the first commit, and `status` again, until it reports no difference and no `TODO` |
| 9 | That session | Commits, and opens a pull request whose title begins with "Team: " |
| 10 | Author | Reads the project map and the settings entries, merges, brings the main folder up to date with the default branch (Section 8), and sets the repository settings of Section 13.6 of the task workflow |
| 11 | Author | Starts the Coordinator's session |

A project that already has a plan and logs keeps them. The script creates a template only where the project map's path does not exist yet.

**The author's command.** The steps above are one command, which the author types in any session of Claude Code, in the project itself or anywhere else:

```
/team-deploy [release | what to change in the map | merge | settings] ["<project folder>"]
```

It looks where the project stands, prepares the installation or the update in a worktree of the project beside its main folder, in the team repository's `.scratch/deploy`, runs the checks, and opens the pull request. The author merges it with `/team-deploy merge`, or on GitHub; the main folder is then brought up to date by itself, the worktrees that are behind are named, and the project is connected to the status page. The steps that a session's shell may not do inside a project are done by a hook that the command brings with it (`author/skills/team-deploy/act.py`; D-62): Claude Code registers it when the author types the command, and it does six fixed steps and nothing else. It merges, and sets the repository's settings, only where the author's own typed line says so. It moves no data. The folder is named only where the session is not in the project. Its files are in `author/skills/team-deploy/`; they are the author's own and no project receives them. The author installs it once, with a link in the personal skills folder:

```
ln -s <team repository>/author/skills/team-deploy ~/.claude/skills/team-deploy
```

## 10. How the script is tested

The tests run on a small fixture project, built fresh for each case. Cases 20 to 27 start from a project that `install` itself wrote, and run the hooks and tools from the copies in it.

| # | Case | Expected |
|---|---|---|
| 1 | `install` into an empty project | Every file of Section 3 is present, and `status` reports no difference |
| 2 | `install` a second time | Refused; nothing changes |
| 3 | `install` where `CLAUDE.md` and `.claude/settings.json` already hold other content | That content is unchanged, byte for byte, outside the block and the added entries |
| 4 | One of the team's files is edited by hand, then `status` | The file is named, and the exit code is 2 |
| 5 | The same, then `update` | Refused; nothing changes |
| 6 | `update` to a version that drops one file and adds another | The dropped file is gone, the new one is present, and the lock matches |
| 7 | `remove` | None of the team's files, entries or blocks is left; all of the project's files and every record are untouched |
| 8 | `install`, then `remove`, in a project that had settings before | The settings file equals its state before the installation |
| 9 | `install` or `update` naming a tag that does not exist, or a commit that carries no release tag | Refused |
| 10 | A refusal in the middle of an update | No file was changed |
| 11 | `install` with `github_identity` set to `single`, then a change to `machine` and `update` | The CODEOWNERS block is absent in `single` mode, present in `machine` mode, and matches `reserved` |
| 12 | `update` while the team repository's working folder holds uncommitted changes | The files of the tag are deployed, unaffected by the folder |
| 13 | `update` to a release that crosses a major version, first without and then with `--migrate` | First refused, with the migration note shown; then done, and the lock matches |
| 14 | `install` where the project's settings already set `autoMemoryEnabled` to `true`, or the variable `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` to `"1"` | Refused; the setting is named, and nothing changes |
| 15 | `install` with the template's map | The settings hold no sandbox and no deny rule, and no deployed file speaks of the sandbox |
| 16 | The same, with paths under `sealed` | Each sealed path is closed to reading by a deny rule: a path inside the project in the session's own worktree, in the main folder and in the other worktrees, also when the script runs on a worktree; a folder outside the project by its full path. A sealed pattern that begins with a wildcard, or is as wide as the home folder or the computer, is refused |
| 17 | A change of `sealed` in the map, or a deny rule taken out of the settings, then `status` and `update`; and a sealed path that git does not ignore | `status` reports that the rules no longer match and ends with code 2; `update` writes them again. `status` names the sealed path that git does not ignore. It notes, with code 0, a main folder whose lock is not this worktree's or the default branch's |
| 18 | `update` of a project whose settings and lock hold the sandbox and the `Edit` rules of an older release; and a map with the old field `sandbox` | The sandbox and the `Edit` rules are gone, the `Read` rules stay, and the map keeps its field, which has no effect; `status` notes it |
| 19 | `install` where the project's settings hold a `sandbox` setting and deny rules of their own | They stay as they are, before the team's rules, also after `remove`; `status` names a sandbox that is on |
| 20 | The project that the other tests build by hand, against a real install | The team's files are the same, path for path and byte for byte |
| 21 | The pull request of a first deployment: where `install` created the plan and the logs, and where the project had its own | `check.py --ci` passes both. A change to a log that the default branch already holds is refused |
| 22 | `install`, then `sealed` filled in the map, then `status`, `update` and `status`, with nothing committed | `status` asks for `update`, `update` runs, and `status` then reports no difference. `remove` runs as well. After a commit, an uncommitted change refuses the update again |
| 23 | The pull request of an update, and that of a removal | `check.py --ci` passes both; the removal with the tool of the default branch. A lock deleted by hand, with the team's files still there, fails check 8 |
| 24 | One task whose brief, inner check, report and review are the forms of the skill `team-protocol` | The 8 checks of the task, the 11 checks of the project and the leave check pass |
| 25 | Every deployed hook and tool, run where Python may write compiled files | No `__pycache__` appears in the project |
| 26 | Every option that the installed role files, skills and workflow give `check.py` | The tool has it |
| 27 | Every `git push`, `git pull`, and `git switch -c` from `origin/...` that the installed role files and skills give a role | Each names its remote and its branch, none uses `-u`, and a branch made from `origin/...` takes `--no-track` |

## 11. Decisions

| # | Point | Design | Alternative |
|---|---|---|---|
| P1 | Which branch the script may write on | **Decided, 28 Nov 2026:** any branch, the default branch included | — |
| P2 | When a project changes version | **Decided, 28 Nov 2026:** only on the author's explicit instruction. Nothing updates by itself | — |
| P3 | Pull-request templates | **Decided, 28 Nov 2026:** no pull-request template is installed under `.github/`. The bodies come from templates inside the skill `team-protocol`, and a task's body is produced by the check tool (W6 of `docs/task-workflow.md`) | — |
