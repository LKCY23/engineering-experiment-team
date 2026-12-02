# Implementation plan

> **Draft 0.5, 28 Nov 2026, kept as it stood. AI-drafted by Claude.**
> Changes since 0.4: the author confirmed I5 as it was built (decision log, D-14), and approved the research plan of the fixture experiment, which completes P4-1. The points that the packages of Phases 1 to 3 raised and the maintainer settled are in the decision log, D-5 to D-13, still for the author's review.
> How the accepted design is built: the work packages, their order, their tests, and the state of the repository on 28 Nov 2026. What was built after it is in `CHANGELOG.md`, and what was decided in `docs/decision-log.md`. It turns Section 11 of `docs/DESIGN.md` into work that can be done and checked piece by piece. It changes nothing in the design.
> Section 9 lists the points to confirm.
> The Chinese version is `docs/implementation-plan_ZH.md`, section for section and table for table.

## 1. Where things stand

| Item | State on 28 Nov 2026 |
|---|---|
| Design | Accepted: `docs/DESIGN.md` and the seven part designs, each at version 1.0 or 1.1 |
| Built | Phases 1 to 3, with the first release, `v0.1.0` (P3-3): the ten templates, the seven skills, the seven role files, the settings fragment, the three guards and the lessons hook, `teamlib.py`, `role.py`, `check.py`, the CI workflow of a project, and `deploy.py`. Every package has its tests, and `uv run pytest` runs them all |
| Not built | Phase 4, the trial on the fixture experiment, except its first package: the fixture experiment's repository exists on the author's computer, and the author approved its research plan, version 1.0, on 28 Nov 2026 (P4-1). The deployment into it (P4-2) is done: it was carried out with `v0.1.0` on 28 Nov 2026 and found the faults of issue 7; release `v0.1.1` corrects them, the fixture was updated to it, and its deployment is merged with all three checks passing. The chains (P4-3) began on 28 Nov 2026 with the Coordinator's session and are not finished. Phase 5, the deployment into the first project. Both need the author (Sections 4.5 and 4.6) |
| Not yet shown | What only the trial can show: every entry of `docs/dependencies.md` marked "For the trial". Among them: that the hooks run inside subagents and in worktrees, that a session keeps its id, and that the CI workflow of a project runs on GitHub as it runs in the tests |
| For the trial | The author's two answers of 28 Nov 2026: the maintainer merges and releases its own corrections once the checks pass, and answers the author's routine decisions in the fixture experiment; a real choice still goes to the author. This sets aside "the author merges every time" (maintenance design, Section 4) for the trial only |
| On GitHub | Pull requests 1 to 4, one for the design and one for each phase, were merged on 28 Nov 2026, each into the branch it was stacked on. By them only the design reached `main`; the three phases reached the branch `build/phase-1`, and pull request 5 carried that branch into `main`. `main` is not protected yet (maintenance design, Section 10, step 3) |

## 2. The structure, as initialised

```
agents/                     the seven role files                                  P1-6
skills/                     team-protocol, team-coordinate, five review skills    P1-3 to P1-5
hooks/                      three guards, the lessons hook, the settings fragment P1-7, P2-2 to P2-6
ci/                         team-ci.yml, the CI workflow of a project             P2-9
templates/                  the ten templates                                     P1-2
tools/                      teamlib.py, role.py, check.py, deploy.py              P2-1, P2-2, P2-7, P2-8, P3-1, P3-2
tests/                      one folder for each of these, and the fixtures        from P1-1 on
migrations/                 empty                                                 at the first major release
.github/workflows/          ci.yml, the checks of this repository                 P1-1
pyproject.toml  uv.lock     the development environment: Python 3.12 and pytest, built by uv
.python-version             3.12
VERSION                     0.6.0
CHANGELOG.md                one line for each package under 0.1.0, the first release; the corrections of the trial under 0.1.1 to 0.6.0
docs/decision-log.md        D-1 to D-36
docs/dependencies.md        what the team relies on in Claude Code and GitHub, and what is confirmed
```

An empty folder holds one file, `.gitkeep`, so that git keeps the folder. No file that stands for a deliverable exists before it does its job.

## 3. Rules for building

| Rule | Detail |
|---|---|
| One package, one commit; one pull request for each phase | Each work package of Section 4 is built, tested and committed by itself. The packages of Phases 1 to 3 are built without waiting for a merge between them, as the author asked on 28 Nov 2026, and reach `main` as one pull request for each phase, which the author merges (decision log, D-3). From Phase 4 on, each change is one issue, one branch `c/<issue>-<short-name>` and one pull request (maintenance design, Section 4). Every package carries its tests and its line in `CHANGELOG.md` |
| Nothing is a placeholder | A file is added when it does its job and its test passes. There is no empty role file and no stub script |
| The design is the specification | A package builds what its documents say. Where a document is unclear or wrong, the package stops and the point goes to the author. The answer is recorded in `docs/decision-log.md`, and the document is corrected in the same pull request, in both languages |
| Facts about Claude Code are recorded | Every field, hook event and behaviour that a package relies on is entered in `docs/dependencies.md`, with its page and the date it was confirmed. What the documentation does not settle is marked for the trial |
| What is deployed has no dependencies | `check.py`, `role.py`, `deploy.py`, `teamlib.py` and the hooks use only Python's standard library, on Python 3.12 or later. Each script checks the version first, and says so plainly if the Python it was started with is older |
| Tests | Written with `pytest`. Every hook and every check is tested on small git repositories that the tests build fresh, in a temporary folder. GitHub is never called from a test: where a command needs `gh`, the test puts a script in its place that answers from a file |
| The development environment | A virtual environment that `uv` builds from `pyproject.toml` and `uv.lock`, on Python 3.12. `uv sync` builds it, and `uv run pytest` runs the tests. Nothing in it is deployed |
| The version | The first release is 0.1.0. From its tag, `v0.1.0`, the version check of the repository's CI applies: a change to a deployed file raises `VERSION` |

## 4. The work packages

### 4.1 Phase 0: the design reaches `main`

| # | Package | Who | Done when |
|---|---|---|---|
| P0-1 | This plan and the initial structure | Maintainer | The author has accepted this plan |
| P0-2 | Push the design branch with this plan, and open its pull request | Maintainer, on the author's word | The pull request is open |
| P0-3 | Merge it | Author | The design is on `main` |
| P0-4 | Protect `main`, and set the repository settings of Section 4 of the maintenance design | Author | A direct push to `main` is refused |

### 4.2 Phase 1: the repository's checks and the team's text

| # | Package | Files | Built from | Done when |
|---|---|---|---|---|
| P1-1 | The repository's checks | `tests/repo/`: the checks of documents, links, version and role files, written as tests. `.github/workflows/ci.yml`, which runs them | Maintenance design, Section 5 | The documents check fails when one line of a Chinese version is removed, and passes on the repository as it is. The workflow runs on a pull request |
| P1-2 | Templates | The ten files of `templates/` | Design, Sections 6 and 7; deployment design, Sections 4 and 6; learning design, Section 9; models design, Section 4 | The two JSON templates parse and hold every field that their designs name. Each record template carries the common header of Section 7.2 of the design. A test compares the templates with the examples in the documents |
| P1-3 | The skill `team-protocol` | `SKILL.md` and six reference files: hand-over, records, pull-request bodies, the close of a stage, a change of plan, closing worktrees | Design, Sections 5 to 8; checking protocol; task workflow, Sections 5, 6, 12 and 13 | The skill loads in Claude Code. From it alone, a fresh session writes a brief, a report and a review whose headers are complete |
| P1-4 | The skill `team-coordinate` | `SKILL.md` and reference files: the task list and briefs, gates and decision requests, delegations, lessons, requests to the team, merging, the stage review | Design, Sections 5 and 6; decision rights; task workflow, Sections 7, 8 and 13.5; learning design, Section 6; maintenance design, Section 3; models design, Section 7 | The skill loads. Each procedure names the records it writes and the checks it runs |
| P1-5 | The Reviewer's five configurations | `skills/team-review-code/`, `-runs/`, `-results/`, `-math/` and `-card/`, each a `SKILL.md` with its standing list | Checking protocol, Sections 5 to 7; task workflow, Section 10 | Each skill loads. Each standing list holds every check that its design names |
| P1-6 | Role files | The seven files of `agents/` | Design, Sections 3 and 4; decision rights; models design, Section 4 | The role-files check passes. Each file loads in Claude Code, which lists the seven. No file names a path of a project |
| P1-7 | Settings fragment | `hooks/settings-fragment.json` | Deployment design, Section 6 | It parses, and it names only hooks that Phase 2 builds |

### 4.3 Phase 2: the tools and the hooks

| # | Package | Files | Built from | Done when |
|---|---|---|---|---|
| P2-1 | Shared code and test fixtures | `tools/teamlib.py`: the project map, record headers, role markers, git queries, path patterns. `tests/fixtures.py`: builds a small project with the team in it | Deployment design, Section 4; design, Section 7.2; task workflow, Section 3 | Each function has its tests. The fixture builds a project that the later packages test against |
| P2-2 | `role.py` and the role markers | `tools/role.py`, and the part of `hooks/command_guard.py` that records a role | Task workflow, Section 3 | Two sessions in one folder hold two roles. A session that set none has none. An unknown role and an unknown task are refused |
| P2-3 | Write guard | `hooks/write_guard.py` | Design, Section 4.3; task workflow, Section 14; learning design, Section 9 | Refused, one trial case each: an edit outside the role's folders; outside `may_write`; of another writer's file in a task folder; of a lessons file by a role other than the Coordinator; of a deployed file, the project map, the lock or a marker. The allowed edit of each kind passes, and so does any edit by a session without a role outside the managed files and the guarded and sealed paths |
| P2-4 | Sealed guard | `hooks/sealed_guard.py` | Design, Section 4.3 | A read, a search and a shell command that name a sealed path are each refused |
| P2-5 | Command guard | `hooks/command_guard.py`, complete | Task workflow, Sections 10 and 13.4; maintenance design, Section 3.5; models design, Section 3 | One trial case for each refusal and each exception in the table of Section 13.4 of the task workflow, for the launch rule, and for the team repository |
| P2-6 | Lessons hook | `hooks/lessons.py`, and `check.py --lessons` | Learning design, Sections 8 and 9 | The lessons in effect are printed for a session's role and for a worker's type, read from the default branch. Nothing is printed with `learning` off, or without a role |
| P2-7 | `check.py`: records and tasks | `tools/check.py` with `team check`, `--task` and `--pr-body` | Design, Section 8; task workflow, Sections 6 and 14; checking protocol, Section 8; decision rights, Section 8; learning design, Section 9 | Each of the 11 checks and each of the 8 task checks fails on a fixture built to break it, and all pass on a sound one. The body it prints equals the example of Section 6 of the task workflow |
| P2-8 | `check.py`: the workflow commands | `--leave`, `--ci`, `--launch`, `--reserved-merges`, `--learning-report`, `--request` with `--issue-body` | Task workflow, Sections 10, 12.6, 13.3 and 13.5; learning design, Section 8; maintenance design, Section 3.5; models design, Section 7 | Each command has a fixture that passes, and one for each way it must fail |
| P2-9 | The project's CI workflow | `ci/team-ci.yml` | Task workflow, Section 13.3 | The file is valid, and each of its jobs runs a command that P2-7 and P2-8 test. Its run on GitHub is confirmed in the trial |

### 4.4 Phase 3: the deployment script

| # | Package | Files | Built from | Done when |
|---|---|---|---|---|
| P3-1 | `deploy.py`: `plan`, `install`, `status` | `tools/deploy.py` | Deployment design, Sections 3 to 7 | Cases 1 to 4, 9 and 14 of Section 10 of the deployment design pass |
| P3-2 | `deploy.py`: `update`, `remove` | The same file | Deployment design, Sections 7 and 8 | Cases 5 to 8 and 10 to 13 pass |
| P3-3 | The first release | The entry in `CHANGELOG.md`, the tag `v0.1.0`, the release notes | Maintenance design, Section 6 | The tag exists, and `deploy.py install --to v0.1.0` succeeds on a fresh fixture |

### 4.5 Phase 4: the trial

| # | Package | What | Done when |
|---|---|---|---|
| P4-1 | The fixture experiment's repository | A new private repository, with a research plan written from the template for the question of Section 11.5 of the design | The author has approved its plan |
| P4-2 | Deployment into it | `install --to v0.1.0`, the project map completed, the repository settings of Section 13.6 of the task workflow | `status` reports no difference, and CI runs on its first pull request |
| P4-3 | The chains | A code chain, a run chain, a results chain, a mathematics item, a method card, one lesson and one request | Each reaches its merge through the roles, with its records complete |
| P4-4 | The untested assumptions | The 24 items of Section 11.6 of the design, each with a written test | Each is confirmed, or corrected in `docs/decision-log.md` |
| P4-5 | Corrections | The changes that P4-3 and P4-4 call for | A new release, with every finding of the trial closed |

### 4.6 Phase 5: the first deployment

| # | Package | Who | Done when |
|---|---|---|---|
| P5-1 | The step in the experiment repository's own plan | Author | Its plan names the deployment |
| P5-2 | The deployment, by the steps of Section 9 of the deployment design | A session in that repository, with the author | The author has merged its pull request |

### 4.7 Order

```
P0-1 ── P1-1 ── P1-2 ──┬── P1-3 ──┬── P1-4 ──┬── P1-6 ── P1-7
                       │          └── P1-5 ──┘
                       └── P2-1 ── P2-2 ──┬── P2-3
                                          ├── P2-4
                                          ├── P2-5
                                          ├── P2-6
                                          └── P2-7 ── P2-8 ── P2-9
all of Phase 1 and Phase 2 ── P3-1 ── P3-2 ── P3-3 ── Phase 4 ── Phase 5
```

After P1-2 the text of Phase 1 and the code of Phase 2 do not depend on each other, and can be built side by side.

## 5. The contract of each kind of file

| Kind | Contract |
|---|---|
| Role file | Markdown with a header of Claude Code's fields: `name`, `description`, `tools`, `effort`. The body gives the role's mission, what it owns, what it never does, how it decides, and which skill to load. It names no path: paths come from the project map |
| Skill | A folder with `SKILL.md`: a header with `name` and `description`, a short body, and reference files that are read when needed |
| Guard | A script that reads Claude Code's hook input, one JSON object, on standard input. To refuse, it writes the reason to standard error and exits with code 2. To allow, it exits with 0 and writes nothing. It changes no file; the one exception is the command guard, which writes a role marker |
| Lessons hook | Reads the same input, prints the lessons to standard output, and exits with 0 |
| Tool | A command with fixed exit codes: 0 when everything passes, 2 when a check fails, 1 for a wrong call. Its output names each failed check by its number in the design |
| Template | The complete file that a project receives, with the common header where it is a record |
| Test | One file for each script. Its cases are a table: the input, and whether it must be refused |

The way a guard refuses, and the fields of the role files and the skills, are confirmed against Claude Code's documentation and entered in `docs/dependencies.md` before the first file of that kind is written.

## 6. Tests and fixtures

| Folder | Holds |
|---|---|
| `tests/repo/` | The checks of this repository: documents, links, version, role files |
| `tests/hooks/` | The trial cases of each hook |
| `tests/tools/` | The cases of `check.py` and `role.py` |
| `tests/deploy/` | The cases of Section 10 of the deployment design |
| `tests/fixtures.py` | Builds a project in a temporary folder: a git repository with a default branch, a second repository as its remote, the team's files, a project map, a board, and tasks in chosen states |

## 7. Where each part of the design is built

| Design | Packages |
|---|---|
| Design, Sections 3 and 4.1 to 4.2: the roles | P1-6 |
| Design, Section 4.3: the hooks | P1-7, P2-2 to P2-6 |
| Design, Sections 5 and 7: hand-over and records | P1-2, P1-3, P2-7 |
| Design, Section 6: the research plan | P1-2, P1-4 |
| Design, Section 8: upkeep | P2-7 |
| Design, Section 9; deployment design | P3-1 to P3-3 |
| Design, Sections 11.5 and 11.6: the trial | P4-1 to P4-5 |
| Checking protocol | P1-3, P1-5, P2-7 |
| Decision rights | P1-4, P1-6, P2-7 |
| Models design | P1-2, P1-4, P1-6, P2-5, P2-8 |
| Maintenance design | P1-1, P2-5, P2-8, P3-3 |
| Task workflow | P1-3, P1-4, P2-2 to P2-9 |
| Learning design | P1-2, P1-4, P2-3, P2-6 to P2-8 |

## 8. Risks

| Risk | Where it is met |
|---|---|
| Claude Code behaves differently from its documentation | `docs/dependencies.md` marks what is not confirmed, P4-4 tries each item, and each item has a fallback in its design |
| The text of the roles and skills is too long to be followed | P1-3 to P1-6 keep each `SKILL.md` and each role file short, and move detail into reference files. The trial shows whether the roles follow them |
| A feature of GitHub is missing on the author's plan | Listed in Section 13.7 of the task workflow, and confirmed at P4-2 |
| The hooks slow every tool call | Each hook is one short script. Phase 2 measures the time of one call |
| A defect in a guard blocks the author's own sessions | A session without a role is held only by the rules that apply to everyone. Trial cases cover a session with no role |
| A session starts the hooks with a Python older than 3.12 | Each deployed script checks the version first and names the Python it found. The trial confirms which `python3` a session of the desktop app finds |

## 9. Points to confirm

| # | Point | Proposed | Alternative |
|---|---|---|---|
| I1 | Shared code for the hooks and the tools | **Decided, 28 Nov 2026:** one module, `tools/teamlib.py`, deployed beside `check.py` (decision log, D-1) | — |
| I2 | Building before `main` is protected | **Decided, 28 Nov 2026:** Phase 0 first. The design branch is pushed with this plan, and every package is a pull request from the start | — |
| I3 | The test framework | **Decided, 28 Nov 2026:** `pytest` | — |
| I4 | The Python version | **Decided, 28 Nov 2026:** 3.12 or later for what is deployed, and development in a virtual environment built by `uv` (decision log, D-2) | — |
| I5 | What a guard does when it cannot decide: an error inside it, or a Python that is too old | **Decided, 28 Nov 2026:** it refuses the call and says why, so that a broken guard is noticed at once and the protection never switches off unseen. Claude Code itself lets a call through when a hook fails in any other way (decision log, D-14) | — |
