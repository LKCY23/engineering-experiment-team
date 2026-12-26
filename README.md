# Engineering Experiment Team

A team of Claude Code agents for planning, building, running and checking engineering experiments.

**Status, 26 Dec 2026:** the design is accepted, built and in use, with its tests. The team is a plugin of Claude Code: a session has it when it is started with it, and a project holds none of its files ([docs/plugin.md](docs/plugin.md)). [CHANGELOG.md](CHANGELOG.md) says what each release changed. What only a trial can show is listed in [docs/dependencies.md](docs/dependencies.md) as "For the trial". The design is in [docs/DESIGN.md](docs/DESIGN.md); its parts are designed in full in their own documents:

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
| [The team as a plugin](docs/plugin.md) | Built and tried in the desktop app, in English only: the team for one session, and none for the rest of the project |
| [A project's own checks](docs/project-ci.md) | Built, in English only |
| [Status tool](docs/status.md) | Built in part, in English only: the page that shows what waits for the author and what each role does |

Each design has a Chinese version beside it, with `_ZH` in its name. The decisions taken while building are in [docs/decision-log.md](docs/decision-log.md).

## Layout

| Folder | Holds |
|---|---|
| `agents/` | The seven role files |
| `skills/` | `team-protocol`, `team-coordinate`, the Reviewer's five configurations, and the commands the author types in a project: `team-mode`, `team-approve`, `team-update` and `team-worker-parallel` |
| `hooks/` | The guards, the hooks that carry out the author's commands and keep a worker's record, the lessons hook, the status recorder, and `hooks.json`, which registers them ([docs/DESIGN.md](docs/DESIGN.md), Section 11.4) |
| `.claude-plugin/`, `bin/` | What makes this repository the plugin `eet`: its manifest, and the command that runs the tools in a session ([docs/plugin.md](docs/plugin.md)) |
| `tools/` | `teamlib.py`, `authorlib.py`, `installed.py`, `role.py`, `slots.py` (who holds which role), `delivery.py` and `deliver.py` (how the team's work is merged), `bus.py` and `check.py`, which a session runs as `eet <name>`; `deploy.py`, which makes a project ready and puts it on a release; `selfupdate.py`, which `/team-update` runs; `release_page.sh`, which builds the status page for a release |
| `status/` | The status tool: a small server and a web page. Each release carries the built page, and it runs from the installed release ([docs/status.md](docs/status.md)) |
| `author/` | The author's command `/team-dashboard`, which starts the status page |
| `templates/` | The files a project receives once, its own checks in GitHub among them ([docs/project-ci.md](docs/project-ci.md)) |
| `tests/` | The tests of all of the above; they build small git repositories in a temporary folder and never call GitHub |
| `docs/` | The design, the implementation plan, the decision log, and the list of what the team relies on |

## Development

The development environment is built by [uv](https://docs.astral.sh/uv/), on Python 3.12:

```
uv sync          # build .venv from uv.lock
uv run pytest    # run the tests
```

Nothing in this environment reaches a session. The hooks and tools use only Python's standard library.

## A project for the team

A release is installed once on a computer, beside the others; then the project is made ready for it:

```
uv run python tools/installed.py install <tag> --repository <owner/name>
python3 <release>/tools/deploy.py setup  --project <path>    # writes the project's own files that are missing
python3 <release>/tools/deploy.py status --project <path>
```

`<release>` is `~/.local/share/engineering-experiment-team/versions/<version>`. `setup` never commits and prints how a session of the team is started. The steps are in [docs/deployment.md](docs/deployment.md), Section 9. `/team-update`, typed in a session of the team, takes the newest published release.
