# Changelog

Every change to the team's files has an entry here, newest first. A release turns its entry into the release notes (`docs/maintenance.md`, Section 6).

## 0.1.0, not yet released

- The design, version 1.0, and the seven part designs, each with its Chinese version.
- The implementation plan, draft 0.1.
- The initial structure of the repository. No part of the team is built yet.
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
