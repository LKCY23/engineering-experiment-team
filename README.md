# Engineering Experiment Team

A team of Claude Code agents for planning, building, running and checking engineering experiments.

**Status, 2 Dec 2026:** the design is accepted and built, with its tests: the team's text, the hooks and tools, the deployment script, the author's commands and the status tool. The releases are `v0.1.0` to `v0.12.0`; [CHANGELOG.md](CHANGELOG.md) says what each changed. Most of the corrections up to 0.9.2 came from the trial on a small fixture experiment (Phase 4 of the [implementation plan](docs/implementation-plan.md)). The first deployment into a project (Phase 5) was made on 1 Dec 2026, and since 0.11.0 a project updates itself. Since 0.12.0 the team uses no system sandbox ([docs/protection.md](docs/protection.md)). What only the trial can show is listed in [docs/dependencies.md](docs/dependencies.md) as "For the trial". The design is in [docs/DESIGN.md](docs/DESIGN.md); its parts are designed in full in their own documents:

| Document | Status |
|---|---|
| [Checking protocol](docs/checking-protocol.md) | Accepted |
| [Decision rights](docs/decision-rights.md) | Accepted |
| [Models and effort](docs/models.md) | Accepted |
| [Maintenance](docs/maintenance.md) | Accepted |
| [Deployment](docs/deployment.md) | Accepted |
| [Task workflow](docs/task-workflow.md) | Accepted |
| [Learning loop](docs/learning.md) | Accepted |
| [Protection](docs/protection.md) | Accepted |
| [Implementation plan](docs/implementation-plan.md) | Draft, kept as it stood on 28 Nov 2026 |
| [Coordination](docs/coordination.md) | An analysis, in English only: why one planner, and no shared pool of work |
| [Commands and modes](docs/commands-and-modes.md) | Accepted and built, in English only: the author's slash commands, and the modes manual and autopilot |
| [The team as a plugin](docs/plugin.md) | Built, in English only: the team for one session, and none for the rest of the project. Not yet tried in the desktop app |
| [A project's own checks](docs/project-ci.md) | Built, in English only |
| [Status tool](docs/status.md) | Built in part, in English only: the page that shows what waits for the author and what each role does |

Each design has a Chinese version beside it, with `_ZH` in its name. The decisions taken while building are in [docs/decision-log.md](docs/decision-log.md).

## Layout

| Folder | Holds |
|---|---|
| `agents/` | The seven role files |
| `skills/` | `team-protocol`, `team-coordinate`, the Reviewer's five configurations, and the commands the author types in a project: `team-mode`, `team-approve`, `team-update` and `team-worker-parallel` |
| `hooks/` | The guards, the hooks that carry out the author's commands and keep a worker's record, the lessons hook, the status recorder, and the two lists that register them: `settings-fragment.json` for a project that holds the files, and `hooks.json` for the plugin ([docs/DESIGN.md](docs/DESIGN.md), Section 11.4) |
| `.claude-plugin/`, `bin/` | What makes this repository the plugin `eet`: its manifest, and the command that runs the tools in a session ([docs/plugin.md](docs/plugin.md)) |
| `tools/` | `teamlib.py`, `authorlib.py`, `installed.py`, `role.py`, `slots.py` (who holds which role), `delivery.py` and `deliver.py` (how the team's work is merged), `bus.py` and `check.py`, which a project receives; `deploy.py` and `selfupdate.py`, which install and update a project; `release_page.sh`, which builds the status page for a release |
| `status/` | The status tool: a small server and a web page. Each release carries the built page, and it runs from the installed copy of the release ([docs/status.md](docs/status.md)) |
| `author/` | The author's own commands: `/team-deploy`, which installs or updates the team in a project, and `/team-dashboard`, which starts the status page. No project receives them |
| `templates/` | The files a project receives once, its own checks in GitHub among them ([docs/project-ci.md](docs/project-ci.md)) |
| `ci/` | The CI workflow that a project receives |
| `tests/` | The tests of all of the above; they build small git repositories in a temporary folder and never call GitHub |
| `migrations/` | One note for each major release; none yet |
| `docs/` | The design, the implementation plan, the decision log, and the list of what the team relies on |

## Development

The development environment is built by [uv](https://docs.astral.sh/uv/), on Python 3.12:

```
uv sync          # build .venv from uv.lock
uv run pytest    # run the tests
```

Nothing in this environment is deployed. The hooks and tools that a project receives use only Python's standard library.

## Deploying into a project

From this repository, for the newest release, or for the one that `--to` names:

```
uv run python tools/deploy.py plan    --project <path>    # what would be written; writes nothing
uv run python tools/deploy.py install --project <path>
uv run python tools/deploy.py status  --project <path>
```

The script reads the files of the release tag from git, never commits, and never uses the network. The steps of a first deployment are in [docs/deployment.md](docs/deployment.md), Section 9. In a session, the author's command `/team-deploy` does the same, and `/team-update`, typed in a project, takes the newest published release (Section 8 there).
