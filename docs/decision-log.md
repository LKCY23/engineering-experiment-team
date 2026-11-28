# Decision log of the team repository

Decisions taken after the design was accepted on 28 Nov 2026 are recorded here (`docs/maintenance.md`, Section 7). The decisions of the design itself are in Section 12 of `docs/DESIGN.md`.

| Rule | Detail |
|---|---|
| Append only | An entry is never rewritten. A correction is a new entry that names the one it corrects |
| Who writes | The maintainer, in the pull request that carries the change |
| What is recorded | Every choice that changes a document of the design, and every answer of the author to a point that a work package raised |

The form of an entry, from Section 8 of `docs/decision-rights.md`:

```
D-<number> · date · what it concerns · class 1, 2 or 3 · status
Trigger:    what raised the choice
Decision:   what was chosen, and by whom
Not taken:  each other option, with one line on why
Evidence:   a file, a test or a run that a reader can open
```

## Entries

```
D-1 · 2026-11-28 · shared code for the hooks and the tools · class 1 · decided by the author
Trigger:    the three guards, the lessons hook, check.py and role.py need the same code for the
            project map, the role markers and path patterns (implementation plan, I1)
Decision:   one module, tools/teamlib.py, deployed to .claude/team/ beside check.py. By the author
Not taken:  each script with its own copy: the write guard and the check at review could then
            disagree about what a role may write
Evidence:   docs/deployment.md, Sections 2 and 3, version 1.1; docs/implementation-plan.md, Section 9
```

```
D-2 · 2026-11-28 · the Python that the team's files need · class 1 · decided by the author
Trigger:    the hooks and tools run in the project with the python3 that a session finds
            (implementation plan, I4)
Decision:   Python 3.12 or later for everything that is deployed; development in a virtual
            environment built by uv from pyproject.toml and uv.lock. By the author
Not taken:  3.9, the version that macOS ships, as the lowest version: it was the proposal,
            and would have kept the system's Python usable as a fallback
Evidence:   docs/deployment.md, Sections 2 and 7, version 1.1; pyproject.toml; .python-version
```

```
D-3 · 2026-11-28 · how the packages of Phases 1 to 3 reach main · class 1 · decided by the author
Trigger:    the author asked for all packages to be built in one go, with attention to testing
Decision:   each package is built, tested and committed by itself; the packages of a phase reach
            main as one pull request, three in all, instead of one pull request for each package.
            No issue is opened for these packages. From Phase 4 on, the maintenance design applies
            as written. By the author's instruction; the grouping by phase is the maintainer's
Not taken:  nineteen pull requests, each waiting for the author's merge before the next is built
Evidence:   docs/implementation-plan.md, Section 3; the commits of the branches build/phase-1,
            build/phase-2 and build/phase-3, one for each package
```

```
D-4 · 2026-11-28 · the form of a project's decision log · class 1 · decided by the maintainer
Trigger:    the decision rights let a project keep the form of a log it already has, but team check
            must know whether it can read the entries (P1-2, P2-7)
Decision:   the project map gains the field decision_log_form: `default` or `own`. With `own`, the
            checks of the entries are not run, and team check says so in its output
Not taken:  guessing the form from the file: a guess that fails would either report false faults
            or skip the checks without saying so
Evidence:   docs/deployment.md, Section 4, version 1.1; templates/project.json
```

```
D-5 · 2026-11-28 · how the author's marks enter an append-only log · class 1 · decided by the maintainer
Trigger:    the decision rights have the author mark each class 2 entry at the close of a stage,
            and the design forbids rewriting a log entry (P1-2)
Decision:   the marks are recorded in a new entry with the field `Marks`, which names each entry
            and its mark. The first line of an entry keeps the status it was written with
Not taken:  changing the status in the old entry's first line: the check "lines are only added"
            would then have to allow edits inside the log
Evidence:   templates/decision-log.md; docs/decision-rights.md, Sections 7 and 8; docs/DESIGN.md, Section 7.3
```

```
D-6 · 2026-11-28 · what role.py set checks about the task · class 1 · decided by the maintainer
Trigger:    the task workflow had the command guard confirm that the task's folder exists, but an
            owner sets its role before it has cut the branch and saved the brief (P1-4, P2-2)
Decision:   the guard confirms that the task is on the board, read from the default branch or from
            the branch `records`. The Coordinator, which has no task, sets `records` in its place
Not taken:  keeping the folder check: every owner's first command of a task would be refused
Evidence:   docs/task-workflow.md, Section 3 and Section 5, step 5, version 1.1
```

```
D-7 · 2026-11-28 · what the settings fragment holds · class 1 · decided by the maintainer
Trigger:    Claude Code changes files with three tools, Edit, Write and NotebookEdit, and the
            fragment of the deployment design matched only the first two (P1-7)
Decision:   the write guard is registered for all three. The fragment of version 0.1.0 holds the
            hook entries and the setting autoMemoryEnabled, and no permission rule: the form of
            a path rule is not yet confirmed in the documentation, and a wrong rule is ignored
            without a word. deploy.py still merges and removes permission rules, for a later version
Not taken:  leaving notebooks unguarded; adding permission rules whose form is unconfirmed
Evidence:   docs/deployment.md, Section 6; hooks/settings-fragment.json; docs/dependencies.md, entry 26
```

```
D-8 · 2026-11-28 · how five checks of check.py read the records · class 1 · decided by the maintainer, for the author's review
Trigger:    building the checks of P2-7 against a project in which every check must pass showed five
            places where the words of the design do not settle what the tool does
Decision:   (1) Project check 2, "the folder's state agrees with the board": the board is written on
            the branch `records` and reaches a task's branch only when the default branch is merged
            in, so the folder may be ahead of the board; the check fails only where the board is
            ahead of the folder, or names a state that no task has.
            (2) Project check 4, for the experiment log: a run's row is opened and later completed,
            and `Results:` is filled once there is a note. So an empty cell may be filled and an
            empty label may gain its text; every other line must still be there, in its order. The
            decision log stays strict: the text of the default branch is the start of the new text.
            (3) Protocol check 1 and task check 4, "committed before": a squash merge adds all the
            records of a task in one commit. Records that arrive together count as in order when
            that commit is on the default branch; on a task's branch they do not.
            (4) Rights check 4 holds only at the close of a stage, so it fails only with the new
            option `--closing`; without it the unmarked entries are listed in a note.
            (5) Task check 8: the body of a pull request is refreshed before the push, not after
            it, so that the check GitHub runs on the push reads the body that belongs to it. The
            task-workflow design (Sections 5, 6 and 15) and the skill `team-protocol` say so now.
            A run counts as recorded by a file or folder named after it, or by a line for one in
            `SHA256SUMS`; a provenance file may carry the table's full name or its name without
            the ending.
Not taken:  (1) comparing the two states for equality: it fails on every task's branch after the
            first hand-over. (2) the strict rule for both logs: it forbids completing a row, which
            the log's own rules require. (3) asking for separate commits everywhere: it fails on
            the default branch for every merged task. (4) failing at all times: a class 2 entry is
            by design unmarked until the stage closes. (5) re-running CI when the body is edited
            and accepting one failed run at every hand-over.
Evidence:   tools/check.py; tests/tools/test_check_project.py; tests/tools/test_check_task.py
```
