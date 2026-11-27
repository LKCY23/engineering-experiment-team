# Engineering Experiment Team

A team of Claude Code agents for planning, building, running and checking engineering experiments.

**Status:** design accepted, version 1.0 of 28 Nov 2026. Nothing is built yet: the folders below are empty. What is built, in which order and how it is tested is in the [implementation plan](docs/implementation-plan.md). The design is in [docs/DESIGN.md](docs/DESIGN.md); its parts are designed in full in their own documents:

| Document | Status |
|---|---|
| [Checking protocol](docs/checking-protocol.md) | Accepted |
| [Decision rights](docs/decision-rights.md) | Accepted |
| [Models and effort](docs/models.md) | Accepted |
| [Maintenance](docs/maintenance.md) | Accepted |
| [Deployment](docs/deployment.md) | Accepted |
| [Task workflow](docs/task-workflow.md) | Accepted |
| [Learning loop](docs/learning.md) | Accepted |
| [Implementation plan](docs/implementation-plan.md) | Draft |

Each has a Chinese version beside it, with `_ZH` in its name. No agent is defined here yet.

## Layout

| Folder | Will hold | Now |
|---|---|---|
| `agents/` | The seven role files | Empty |
| `skills/` | `team-protocol`, `team-coordinate`, and the Reviewer's five configurations | Empty |
| `hooks/` | The three guards, the lessons hook, and the settings fragment | Empty |
| `tools/` | `deploy.py`, `check.py`, `role.py` | Empty |
| `templates/` | The files a project receives | Empty |
| `ci/` | The CI workflow that a project receives | Empty |
| `tests/` | The tests of all of the above | Empty |
| `migrations/` | One note for each major release | Empty |
| `docs/` | The design, the implementation plan, the decision log, and the list of what the team relies on | Written |

## Development

The development environment is built by [uv](https://docs.astral.sh/uv/), on Python 3.12:

```
uv sync          # build .venv from uv.lock
uv run pytest    # run the tests
```

Nothing in this environment is deployed. The hooks and tools that a project receives use only Python's standard library.
