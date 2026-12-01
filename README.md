# Engineering Experiment Team

A team of Claude Code agents for planning, building, running and checking engineering experiments.

**Status, 1 Dec 2026:** the design is accepted. Phases 1 to 3 of the [implementation plan](docs/implementation-plan.md) are built and have their tests: the team's text, the hooks and tools, and the deployment script. The releases are `v0.1.0` to `v0.9.2`: most of the later ones are corrections from the trial on a small fixture experiment (Phase 4), which is under way, and 0.2.0 builds the protection of [docs/protection.md](docs/protection.md). Not done yet: that trial, and the first deployment into a project (Phase 5). What only the trial can show is listed in [docs/dependencies.md](docs/dependencies.md) as "For the trial". The design is in [docs/DESIGN.md](docs/DESIGN.md); its parts are designed in full in their own documents:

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
| [Implementation plan](docs/implementation-plan.md) | Draft |
| [Coordination](docs/coordination.md) | An analysis, in English only: why one planner, and no shared pool of work |
| [Commands and modes](docs/commands-and-modes.md) | Accepted, being built, in English only: the author's slash commands, and the modes here and away |
| [Status tool](docs/status.md) | Built in part, in English only: the page that shows what waits for the author and what each role does |

Each design has a Chinese version beside it, with `_ZH` in its name. The decisions taken while building are in [docs/decision-log.md](docs/decision-log.md).

## Layout

| Folder | Holds |
|---|---|
| `agents/` | The seven role files |
| `skills/` | `team-protocol`, `team-coordinate`, and the Reviewer's five configurations |
| `hooks/` | The three guards, the lessons hook, and the settings fragment |
| `tools/` | `teamlib.py`, `role.py` and `check.py`, which a project receives, and `deploy.py`, which is run from here |
| `status/` | The status tool: a small server and a web page, run from here and deployed nowhere |
| `author/` | The author's own commands: `/team-deploy`, which installs or updates the team in a project, and `/team-dashboard`, which starts the status page. No project receives them |
| `templates/` | The files a project receives once |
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

The script reads the files of the release tag from git, never commits, and never uses the network. The steps of a first deployment are in [docs/deployment.md](docs/deployment.md), Section 9.
