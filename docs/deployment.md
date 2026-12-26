# Deployment

> **Version 2.0, 26 Dec 2026. Ordered by the author (D-80). AI-drafted by Claude.**
> Changes since 1.15: a project holds none of the team's files. The team is a plugin (`docs/plugin.md`), and what was said here of its copy in a project, the lock, the block in `CLAUDE.md`, the workflows and `/team-deploy` is gone with it. Version 1.15 is in this repository at the tag `v0.27.1`.
> The complete design for decision 6 of `docs/DESIGN.md`: how a project is made ready for the team, and what it holds of its own.
> Section 11 lists the decisions.
> The Chinese version is `docs/deployment_ZH.md`, section for section and table for table.

## 1. What deployment does

The team is defined in this repository and released as a plugin of Claude Code. A release is installed once on a computer, and its sessions load it from there. A project holds what is its own: its records, its map, and its checks in GitHub. One script, `tools/deploy.py`, writes those of these files that are missing, puts the project on a release, and says where it stands. It never writes a file of the team's code into a project.

## 2. What a release holds

This repository, at the tag of the release:

```
.claude-plugin/  plugin.json
agents/        coordinator.md  developer.md  experimenter.md  reviewer.md
               mathematician.md  librarian.md  analyst.md
skills/        team-protocol/  team-coordinate/  team-mode/  team-approve/  team-update/
               team-worker-parallel/
               team-review-code/  team-review-runs/  team-review-results/
               team-review-math/  team-review-card/
author/skills/ team-dashboard/
hooks/         hooks.json
               write_guard.py  sealed_guard.py  command_guard.py  worker_guard.py  worker_life.py
               lessons.py  status_recorder.py  status_bridge.py  author_command.py
               autopilot_guard.py  session_guard.py  mode_line.py
bin/           eet
tools/         deploy.py  installed.py  selfupdate.py  check.py  role.py  bus.py  slots.py
               delivery.py  deliver.py  teamlib.py  authorlib.py
status/        the server and the page (docs/status.md)
templates/     project.json  board.md  delegations.md  research-plan.md
               decision-log.md  experiment-log.md  lessons.md  models.json  project-ci
VERSION        CHANGELOG.md
```

`write_guard.py` also holds the managed-file guard of the design (Section 4.3 of `docs/DESIGN.md`): both judge edits. `teamlib.py` holds the code that the hooks and the tools share: the project map, the role markers, path patterns and record headers. The hooks and tools run on Python 3.12 or later, with the standard library only.

## 3. Who owns what

| Place | What lies there | Whose |
|---|---|---|
| `~/.local/share/engineering-experiment-team/versions/<version>/` | A release: the roles, the skills, the hooks, the tools and the server | The team's. It is never changed once it is there |
| The folders `team-roles`, `team-author`, `team-status` and `team-bus` in the project's git folder | Who holds which role, what the author typed, and the messages | The team's, on this computer alone |
| `team/`, the plan and the logs, on the project's default branch | The records of the work, and the project map | The project's. The roles write them as the map says |
| `.claude/settings.json` | The project's own settings, the deny rules on the sealed paths among them | The project's |
| `.github/workflows/project-ci.yml`, `ci/integrity.py`, `ci/integrity.json` | The project's checks (`docs/project-ci.md`) | The project's |
| `.github/CODEOWNERS`, where the team has an account of its own | The author as the owner of every path under `reserved` | The project's. The author writes it by hand, and changes it together with `reserved` |

## 4. The project map

`team/project.json` is the one place where the generic team meets the specific project. Roles and hooks read it; no role file names a path.

| Field | Meaning |
|---|---|
| `record_format` | The form of the project's records, a number. A release reads one form, and an update needs a change in the project only where it changes (`docs/plugin.md`, Section 2). Without the field: 1 |
| `paths` | Where each record lives: `plan`, `decision_log`, `experiment_log`, `board`, `tasks`, `changes`, `delegations`, `math`, `references`, `configs`, `runs`, `results`, `lessons`, `requests`, `archive` |
| `writes` | For each role, the path patterns it may write. The write guard and the review check both read this |
| `sealed` | Path patterns that no role may read, such as held-out data |
| `guarded` | Path patterns that no session with a role edits with Claude Code's edit tools. A shell command is held by the checks before a merge, and not by this field. What the author's own sessions are to edit goes under `reserved` |
| `reserved` | Path patterns, by class R1 to R6, whose changes only the author may merge (task workflow, Section 13.2). Roles may still edit them in a task |
| `github_identity` | How the agents sign in to GitHub: `single`, the author's own account, or `machine`, a machine account (task workflow, Section 13.4) |
| `author_account`, `machine_account` | The GitHub login names. The machine account is used only in `machine` mode |
| `ci_tests` | The command that runs, for CI, the tests that need no licence and no data outside git. The project's workflow runs the same commands, and the two are changed together. The field also tells the roles that CI runs the tests: where it is set, a brief may say `CI` under `Runs on`, and nobody repeats the whole suite by hand. Where it is empty, a role runs the suite itself |
| `delivery` | `checks`: the names of GitHub's checks that a delivery of the team waits for, the project's tests first (without the field: `project-tests`, `project-integrity`; `[]`: none). `since`: a whole commit; every task merged after it is expected to have been delivered by the team, and one merged by hand is uncertified (empty: the commit that brought `team/project.json`; in a project that held the team's files before 0.28.0, the one that brought `.claude/team/delivery.py`, or else the bridge in `team/deploy-lock.json`, also after both are gone) |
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
| `request_filing` | `auto` or `manual`: whether the Coordinator files a drafted request to `team_repository` once `eet check --issue-body` screens it (`auto`, the default when omitted), or waits for the author's approval (`manual`, for confidential projects targeting a public team repository; maintenance design, Section 3.5) |

`setup` drafts this file (Section 7). It looks for files the project already has, fills in what it finds, and writes `TODO` where it cannot tell. The author completes and approves it. `status` reports every `TODO` and every path that does not exist.

```json
{
  "record_format": 1,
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
  "guarded": ["team/project.json"],
  "reserved": {
    "R1": [".claude/**", ".github/**", "ci/**", "CLAUDE.md", "team/project.json", "team/models.json"],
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
  "delivery": {"checks": ["project-tests", "project-integrity"], "since": ""},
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

## 5. The project's own files

`setup` creates each of these where it is missing. It changes none that is there, and nothing of the team's writes one again, but for the deny rules of Section 6.

| File | From | What it is |
|---|---|---|
| `team/project.json` | `templates/project.json` | The project map (Section 4), drafted |
| `team/board.md`, `team/delegations.md` | `templates/` | The board and the delegations |
| `team/lessons/<role>.md`, `team/lessons/all.md` | `templates/lessons.md` | The lessons of each role, and those of all |
| `team/models.json` | `templates/models.json` | The model policy (`docs/models.md`, Section 4) |
| `plan/research-plan.md`, `plan/decision-log.md`, `plan/experiment-log.md` | `templates/` | The plan and the two logs, at the paths that the map names. A project that has them already keeps them |
| `.github/workflows/project-ci.yml`, `ci/integrity.py`, `ci/integrity.json` | `templates/project-ci/` | The project's checks (`docs/project-ci.md`) |
| `.claude/settings.json` | The map's `sealed` | The deny rules on the sealed paths, where there are any (Section 6) |

## 6. The deny rules

For each path under `sealed` the settings hold a rule `Read(...)`, in the list `deny` under `permissions`. They hold every session of Claude Code in the project, with the team and without it (`docs/protection.md`, Section 5, rule 2).

| Sealed path | Rules |
|---|---|
| Inside the project, such as `data/test/**` | Three: in the session's own worktree (`./`), in the main folder by its whole path, and in the worktrees under `.claude/worktrees` |
| Outside the project, such as `~/heldout/p1/**` or `/Volumes/vault/p1` | One, with the path as it is; a whole path takes `//` |
| One that begins with a wildcard, or is as wide as the home folder or the computer | Refused: it does not tell which folder to close |

The script adds a rule that is missing, behind the project's own, and changes nothing else in the file: neither its order nor its indentation. Where a path leaves `sealed`, the author takes its rules out.

## 7. The script

It uses only Python's standard library, on Python 3.12 or later. Every command takes `--project <path>`, the top folder of a git repository. It is run from an installed release, by the author or by a session without a role.

| Command | What it does | When it refuses |
|---|---|---|
| `setup` | Drafts the map where there is none. Creates the files of Section 5 that are missing, and adds the deny rules. Puts a project that uses no release yet on the one that it runs from, and prints how a session of the team is started on each host. Run again after the map is complete, it adds what follows from it | The project still holds the team's own files; a file that it would write has a change that is not committed; the settings or the map cannot be read; a sealed path names no folder |
| `switch` | Puts the project on the release that `--to <tag>` names (`docs/plugin.md`, Section 2) | The release is not installed, or somebody changed it; somebody holds a role in the project; the records have another form; the project still holds the team's own files |
| `status` | Names the release, the fields of the map that are still to be filled, and the records that it names and that do not exist. A deny rule that is missing, a file of the team's own, and a release that somebody changed are differences. It notes a `.scratch/`, a `.claude/worktrees/` or a sealed path that git does not ignore | The project still holds the team's own files. It ends with code 2 where it found a difference, or where no release is chosen |

It works out everything first. If anything is refused, nothing is written. Each file is written to a temporary name and then renamed.

What it never does:

| Never |
|---|
| Makes a commit, pushes, or opens a pull request |
| Uses the network |
| Reads a data folder |
| Changes one of the project's files after it has created it, but for a deny rule that it adds |
| Writes a file of the team's code into a project |

## 8. Versions and updates

| Point | Rule |
|---|---|
| Version number | Three parts, in `VERSION`. The third part rises for wording. The second rises for a new ability that leaves the records as they are. The first rises when a record format or a rule changes (maintenance design, Section 6) |
| When a project updates | Only when the author says so. A new session of the Coordinator says in one line that a newer release exists, as far as GitHub was asked in the last twelve hours; the question is asked beside the session, which waits for nothing |
| What `/team-update` does | It installs the newest published release beside the others, uses it only where its tag lies on the default branch, and puts the project on it. No file of the project changes: there is no commit and no pull request. `/team-update show` only tells what is new |
| When it is refused | While anybody holds a role in the project, and where the release reads another form of the records (`record_format`). Then the project's records are brought to that form first, in a pull request of the project |
| A session that is open | Goes on with the release that it began with, and changes nothing once another is loaded |
| An improvement found in a project | It is made in this repository, gets a version, and returns by an update. No file of the team is edited in a project |

## 9. The first deployment, step by step

| Step | Who | What |
|---|---|---|
| 1 | Author | The project's own plan names the deployment as a step |
| 2 | Author | Installs the release: `tools/installed.py install <tag> --repository <owner/name>` |
| 3 | A session without a role, or the author | Creates a branch in the project, and runs `setup` there |
| 4 | That session, with the author | Completes `team/project.json`: points `plan`, `decision_log` and `experiment_log` at the project's existing files, and fills `writes`, `sealed`, `guarded`, `reserved` and `commands` from the project's rules |
| 5 | That session, with the author | Confirms that no held-out data and no credential lies in the project's folder or in its git history. Lists under `sealed` the place where held-out data will later lie, and the folders that hold credentials, inside the project or outside it; a sealed folder inside the project is ignored by git |
| 6 | That session, with the author | Writes the project's test commands into `project-ci.yml`, and the same into `ci_tests` |
| 7 | That session | Runs `setup` once more, and `status`, until it reports no difference and no gap. Commits, and opens a pull request |
| 8 | Author | Reads the map, the settings and the workflow, merges, and brings the main folder up to date. Sets the repository settings of Section 13.6 of the task workflow, once both checks have reported |
| 9 | Author | Starts the Coordinator's session, in a terminal or from the project's team environment in the app (`docs/plugin.md`, Sections 4 and 5) |

A project that still holds the team's own files, from a release before 0.28.0, is brought over as Section 7 of `docs/plugin.md` says.

## 10. How it is tested

| What | Where |
|---|---|
| What `setup` writes and leaves alone, the deny rules, the draft of the map, and what `status` says | `tests/deploy/test_deploy.py` |
| Releases side by side, the link, the update, and that nothing prunes or updates by itself | `tests/plugin/test_versions.py` |
| A project that still holds the team's own files, an old branch, and a file that comes back | `tests/plugin/test_old_files.py` |
| The project's checks | `tests/templates/test_project_ci.py` |
| That the forms of the skill `team-protocol` pass the checks, and that what the roles are told to run exists | `tests/skills/` |

## 11. Decisions

| # | Point | Design | Alternative |
|---|---|---|---|
| P1 | Which branch the script may write on | **Decided, 28 Nov 2026:** any branch, the default branch included | — |
| P2 | When a project changes version | **Decided, 28 Nov 2026:** only on the author's explicit instruction. Nothing updates by itself | — |
| P3 | Pull-request templates | **Decided, 28 Nov 2026:** no pull-request template is installed under `.github/`. The bodies come from templates inside the skill `team-protocol`, and a task's body is produced by the check tool (W6 of `docs/task-workflow.md`) | — |
| P4 | Whether a project holds the team's files | **Decided, 26 Dec 2026:** no. The team is a plugin, and its copy in a project, with the installer for it, is gone (D-80) | — |
