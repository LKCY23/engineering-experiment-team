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

```
D-9 · 2026-11-28 · what the workflow commands of check.py add to the design · class 1 · decided by the maintainer, for the author's review
Trigger:    building the commands of P2-8 showed points that the design leaves open
Decision:   (1) The learning report must count defects found after a pass, blocked tasks and raises
            by rule E3 with no agent's judgment, and the design records them only as "a log
            entry". The entry that records one now carries a line `Event:` (`defect after pass,
            S1-T3`, `blocked, S1-T3`, `escalation E3, S1-T3`), read from the log whatever its form.
            The learning design (Section 8), the log template and the Coordinator's skill say so.
            (2) A commit of the default branch belongs to the stage its title names, by a task id
            or the words "stage <n>"; one that names none belongs to the stage of the last commit
            before it that names one. `--reserved-merges` and the lessons part of the learning
            report use this.
            (3) "Not applied in two stages": a lesson in effect whose `Applied` count is the same
            as at the start of the stage before the one reported.
            (4) The leave check: after a squash merge the branch's work counts as merged when the
            task's merge commit holds every file the branch changed, as the branch left it. A
            branch checked out in another worktree belongs to that worktree's leave check. The
            roles of a worktree are those whose markers were set in it; without a marker, the
            owner on the task's branch and the Reviewer on a detached checkout of it.
            (5) `--ci` for a task's pull request runs the eight checks of the task, a gate of two
            checks (the newest record is a passing review; it names the commit before it), and
            the eleven checks of the project. A deployment pull request is known by its files.
            (6) New options: `--reserved-gate` (the third job of CI), `--stage` (with the learning
            report), `--lessons-sent` (check 7 of the leave check). `team check` also holds the
            three rules for requests of the maintenance design, Section 3.5, under check 1.
            (7) The screen of `--issue-body` refuses a fenced block, a table of numbers, run ids, a
            link, the repository's name, and a path that is not one of the team's files.
Not taken:  (1) counting log entries by the words of their titles: that is a judgment, and it
            fails for a project's own form of log. (2) asking the Coordinator for a commit range:
            one more thing to get wrong at every close. (4) asking for force after a squash merge:
            the closing procedure forbids force.
Evidence:   tools/check.py; tests/tools/test_check_workflow.py
```

```
D-10 · 2026-11-28 · how the project's CI workflow is built · class 1 · decided by the maintainer, for the author's review
Trigger:    P2-9 builds `ci/team-ci.yml` from Section 13.3 of the task workflow, which names the
            three jobs and leaves the rest open
Decision:   (1) The workflow starts on `pull_request` (opened, synchronize, reopened, edited,
            ready_for_review) and on `push`; on a push its jobs run only for the default branch,
            which is read from the event and never written into the file. `edited` is there so
            that a body typed by hand is checked too. A newer event for the same pull request
            replaces the run of an older one.
            (2) A pull request is judged by what is already merged: the jobs take `check.py` and
            `teamlib.py`, the map's `reserved` and its `ci_tests` from the default branch, and
            fall back to the pull request's own copy only while the default branch has none,
            which is the first deployment. A pull request that weakens the tool, the reserved
            list or the test command is therefore still checked by the old ones.
            (3) The tests job runs `ci_tests` and nothing else: no set-up command, because the
            project's set-up also links data that GitHub does not have.
            (4) The gate's command always succeeds. Its job fails only when the label or the
            comment could not be written, so that a reserved pull request that could not be
            marked is seen. The job is not a required check.
            (5) The only action used is `actions/checkout`. The tool runs on the runner's own
            `python3` and stops with a message if it is older than 3.12.
Not taken:  (1) starting on every push to a task's branch, as the design words it: a push event
            carries no title and no body, and the required checks of a pull request are those of
            its head commit either way. (2) reading the tool from the pull request: a change to
            the tool would then check itself. (5) an action that installs Python: one more
            outside part to keep current.
Evidence:   ci/team-ci.yml; tests/ci/test_team_ci.py, which runs the shell steps of each job in a
            fixture project; docs/dependencies.md, entries 28 to 32. The run on GitHub itself is
            part of the trial (P4-2)
```

```
D-11 · 2026-11-28 · what deploy.py does where the deployment design leaves it open · class 1 · decided by the maintainer, for the author's review
Trigger:    building P3-1 and P3-2 against the fourteen cases of the deployment design
Decision:   (1) The settings file. The script reads it as JSON, changes only its own entries, and
            writes it back in the order and with the indent it had. A file in the usual form, as
            Claude Code writes it, comes back byte for byte after `remove`; a file in another
            form keeps its content and order, and is written in the usual form. The lock's
            `settings_entries` also lists, under `created`, the file and the lists that the script
            had to make, so that `remove` takes exactly those away again.
            (2) A file of the project that has the name of one of the team's files is replaced at
            `install`. `plan` shows it as "replace" beforehand, and it stays in git.
            (3) `status` ends with code 2 only for a difference between the lock and the files.
            Gaps of the project map (fields that say TODO, fields to add, records that do not
            exist) are listed, and the last line says so; they do not change the code.
            (4) The draft of the project map. For the plan and the two logs the script keeps the
            default path if it exists; otherwise it takes the one file of the project whose name
            fits, writes TODO when several fit, and the default when none does. A decision log it
            finds makes `decision_log_form` `own`. The author's account comes from the address of
            the project's remote, the team repository from this repository's. No template is
            written for a path that says TODO.
            (5) At `update`, a file of the team that is missing is written again; one that was
            edited refuses the update. `update` creates none of the project's files.
            (6) `remove` also takes away a shared file that the script made and that holds nothing
            else, and the folders it leaves empty.
            (7) `source_commit` in the lock is the whole commit id.
Not taken:  (1) editing the settings as text: every form a person can give a JSON file would need
            its own handling. Keeping the earlier text in the lock: it would bring back settings
            that the project had changed since. (2) refusing: the design gives the whole file to
            the team, and `plan` exists to show it first. (3) code 2 for a gap: a fresh
            installation would then never report "no difference".
Evidence:   tools/deploy.py; tests/deploy/test_deploy.py: the cases 1 to 14 by their numbers. The
            tests were also run against the script broken in six ways, and failed each time
```

```
D-12 · 2026-11-28 · how the guards place a path that runs through a symbolic link · class 1 · decided by the maintainer, for the author's review
Trigger:    a fault, found while showing the author what I5 does. The guards found the project of a
            path after following links, and the path's name inside it without following them. For
            a path through a link the two did not fit. The write guard then failed, and by I5
            refused every edit; the sealed guard read a link inside the project that led to sealed
            data as if it were open
Decision:   a path has a place under the name that was written, and a place under the name of the
            file it leads to (`teamlib.places`). The two may lie in one project or in two, such as
            a worktree and the main folder that its data is linked from. The write guard and the
            sealed guard judge every place by the map of its own project, and refuse the path if
            any place is refused
Not taken:  judging only the file the path leads to: a worktree whose data folder is a link would
            then be judged by the main folder's map alone, and the name that the worktree's map
            seals would not count. Judging only the name as written: the fault itself
Evidence:   tests/hooks/test_symlinks.py, 17 tests, of which 16 fail on the code as it was
```

```
D-13 · 2026-11-28 · what the sealed guard reads in a shell command · class 1 · decided by the maintainer, for the author's review
Trigger:    after D-12 a `Read` of a link to sealed data was refused, and `cat` of the same link in a
            shell command was not: the guard looked only for the sealed path's own name in the
            command's text
Decision:   the guard also takes the words of a command that name a file or folder that exists, as
            the shell would find it, the folder of a `cd` inside the command included, and judges
            each one by its places, as D-12 does for a tool call. For a word with a wildcard, the
            folder before the wildcard counts. A word that names nothing is left alone
Not taken:  reading the command as the shell does, with variables, substitutions and scripts: the
            guard stays a seat belt, as the design says. A command can still reach a sealed file
            without naming it; what holds is that held-out data stays out of the checkout until
            the author opens it
Evidence:   tests/hooks/test_symlinks.py, the tests of a shell command that names a link
```

```
D-14 · 2026-11-28 · what a guard does when it cannot decide (I5) · class 3 · decided by the author
Trigger:    I5 of the implementation plan. Claude Code blocks a tool call only when a hook ends with
            code 2, and lets the call through when a hook fails in any other way. A guard can fail:
            a fault in its code, a project map that is not valid, a Python that is too old
Decision:   a guard that cannot decide refuses the call and says why. The author, on 28 Nov 2026:
            "Confirm I5". It was built so from P2-1 on (`teamlib.run_guard`, and the version check
            at the top of every deployed script)
Not taken:  letting the call through, so that a broken guard never stops work: the protection
            would then switch off with nothing to show it, and a read of held-out data cannot be
            undone by a later review
Evidence:   tools/teamlib.py, `run_guard`; tests/hooks: a guard with a broken map and a guard under
            an older Python both refuse. The cost, shown to the author before the decision: while a
            guard is broken, every session in that project is refused until the cause is repaired
            outside Claude Code. A hook that is killed or runs out of time is still let through by
            Claude Code; no code of the team can change that
```

```
D-15 · 2026-11-28 · Claude Code's sandbox and deny rules, written by the deployment · class 3 · decided by the author
Trigger:    the author, after the faults of D-12 and D-13: a guard built on hooks cannot fully hold
            against a shell command, least of all a deliberate one. Shown beforehand: a shell command
            may rewrite the project map, a guard script, the lock or the settings, and the guards
            then follow what was rewritten
Decision:   the hooks stay what the design calls them, a seat belt against mistakes, and the
            protection that must hold is put where a command cannot reach it. (1) The deployment
            script writes Claude Code's `sandbox` setting and deny rules from the project map:
            sealed paths are closed to reading, and the team's files, the map, the lock and the
            settings file to writing; a blocked command is not run again outside. (2) The map gains
            the field `sandbox`: a switch, the outside folders the project's tools write, the hosts
            they reach, and a setting that lets `gh` work inside the sandbox on macOS. (3) Held-out
            data stays out of the folder and out of git until the author opens it. (4) Where the
            sandbox is on, `update` and `remove` are run from the team repository or a terminal. The
            author, on 28 Nov 2026, to the proposal: "Yes, build it"
Not taken:  reading the project map from the default branch in the guards: it protects the map only,
            and costs the rewriting of some 330 tests. A rule in the command guard against commands
            that write the team's files: it reads the command's text, like the rest of the guard.
            Running `gh` outside the sandbox: it works only as a plain command, and the team's
            commands pipe into it. Waiting for the trial: the trial is where this is tested
Evidence:   tools/deploy.py, `sandbox_settings`; tests/deploy/test_deploy.py, cases 15 to 19;
            docs/dependencies.md, entries 33 to 39, with what was tried in a scratch folder on
            Claude Code 2.1.330. Not yet shown: how the sandbox sits with a role's daily work in the
            desktop app and in subagents (entry 39); the trial shows it, and the switch turns it off
```

```
D-16 · 2026-11-28 · the faults of the first real deployment, and tests on a real install · class 2 · decided by the maintainer, on the author's word
Trigger:    P4-2 deployed v0.1.0 into the fixture experiment. Its first pull request failed
            `team-check`, and the step order of Section 9 of the deployment design got stuck
            (issue 7). The author asked whether the problems could be found sufficiently. A sweep
            followed: the existing tests of the hooks and tools were run on a project that
            `deploy.py install` had written, and with the installed copies. Cause of the faults
            going unseen: those tests built their project by hand, never by the script
Decision:   by the maintainer; the author, on 28 Nov 2026, to the list of faults: "Yes, fix now".
            (1) A deployment's pull request may create the plan and the two logs, where the
            default branch has none. (2) `update` and `remove` are not refused for uncommitted
            files while the deployment itself was never committed; this reverses the refusal that
            a test of P3-2 held for `update` right after an install, and a file of the team that
            was edited by hand still refuses both. (3) Check 8 passes where the
            team is removed; a removal's pull request gets no CI run, so the author takes the
            required checks off first. (4) Section 9: the first deployment is worked from a
            session outside the project, because the write guard and the deny rules close the
            map to every session inside it. (5) A deployed file sets `sys.dont_write_bytecode`.
            (6) A stage begins with the commit that deployed the team. (7) A set of tests starts
            from a real install, and one test holds the hand-built project to it
Not taken:  Section 9 with a commit between `install` and the map: it leaves the trap for `remove`
            and for everyone who does not read the step. Building every test's project by a real
            install: the suite would take about twice as long, and the one comparison holds the
            two together. Adding `__pycache__/` to the project's `.gitignore`: the script does not
            write that file, and the folder would still lie inside the team's own. Left for the
            corrections of the trial (P4-5), because each needs a choice of design: the template's
            overlap of the Developer's `tests/**` with the Reviewer's `tests/checks/**`; folders
            outside the project that must stay unreadable; a project's own files under
            `.claude/agents/`, which the guards take for the team's
Evidence:   tests/deploy/test_real_install.py: seven of its tests fail on the files of v0.1.0 and
            pass on this change. docs/deployment.md, version 1.3, Sections 7, 9 and 10;
            docs/task-workflow.md, version 1.2. docs/dependencies.md, entries 41 and 42. Not
            shown: a removal's pull request on GitHub (entry 42)
```

```
D-17 · 2026-11-28 · who merges and who answers for the author, during the trial · class 3 · decided by the author
Trigger:    on 28 Nov 2026 every fix waited for the author twice, for the merge and for the tag,
            and the fixture's Coordinator would wait for the author at every routine step. The
            author: "Only block when there's something you need me to clarify or decide"
Decision:   by the author, to two questions put on 28 Nov 2026, for the trial only. In the team
            repository: "Merge and tag myself": the maintainer merges its own correction once the
            checks pass, tags and publishes the release, updates the fixture, and reports. In the
            fixture experiment: "I answer routine ones": the maintainer acts for the author where
            the answer follows from the approved research plan (a task list that matches it, a
            reserved pull request whose checks pass, a stage review with no open finding). A real
            choice still goes to the author: a change of the plan, a disputed finding, anything
            the plan does not settle. The author's own word in a session always comes first
Not taken:  the maintainer merges but asks before each tag: one stop for each release. The
            maintainer answers every author decision in the fixture: the research choices would
            then not be the author's. No change: what the author found too slow
Evidence:   docs/implementation-plan.md, Section 1, the row "For the trial". This sets aside, for
            the trial only, "Merge: by the author, every time" of the maintenance design,
            Section 4, and the author's part in Sections 13.2 and 13.6 of the task workflow where
            the decision is routine. The designs themselves are unchanged
```

```
D-18 · 2026-11-28 · git under the sandbox: no upstream, no worktree made or removed by a session · class 2 · decided by the maintainer, under D-17
Trigger:    the fixture's Coordinator, in its first session, reported two faults with their output:
            TR-1, `git push -u` cannot record the upstream under the sandbox, so the protocol's
            bare `git push` and `git pull --ff-only` fail; TR-2, the command guard read `2>&1`
            after a push as the remote `2`. Tried again in a `claude -p` session with the
            sandbox on: the owner's `git switch -c <branch> origin/main` also fails, and a
            session can neither create nor remove a worktree
Decision:   by the maintainer, under D-17. Every push and pull of the protocol names its remote
            and its branch, none uses `-u`, and a branch made from `origin/...` takes
            `--no-track`; the Coordinator is given the commands for its branch `records`. The
            command guard drops redirections, and the number of a file descriptor written
            before them, before it reads arguments by position; the check for the folder of
            the role markers still reads every word. A session runs no `git worktree add`,
            `remove` or `prune`; the author removes a worktree in a terminal. How a launch
            worktree is made under the sandbox is left open, for the author to decide before
            the first run chain
Not taken:  setting `push.autoSetupRemote` or the upstreams by the deployment: the session still
            cannot write the configuration, and `git pull` still needs an upstream. Asking the
            author to set each upstream by hand: a stop for every branch. Listing `.git/config`
            under `sandbox.write`: the sandbox refuses it whatever the list says
Evidence:   tests/deploy/test_real_install.py, case 27, which fails on the text of v0.1.1;
            tests/hooks/test_command_guard.py, the tests of redirections after a push;
            docs/dependencies.md, entries 43 and 44, with the session's output
```

```
D-19 · 2026-11-28 · how a launch worktree is made under the sandbox · class 3 · decided by the author
Trigger:    D-18: under the sandbox a session can neither make nor remove a worktree, and
            `check.py --launch` told the Experimenter to make the launch worktree with
            `git worktree add --detach`. Put to the author on 28 Nov 2026, before any run chain
Decision:   by the author, to the question put that day: "Claude Code makes it". The
            Experimenter's launch session starts in a worktree that Claude Code makes for it,
            and there runs `git fetch origin` and `git switch --detach <pinned commit>`, then the
            project's set-up command. The author archives the launch session to remove it. The
            command guard's launch check is unchanged: detached, at the pinned commit, clean
Not taken:  excluding `git worktree add` and `remove` from the sandbox, with the command guard
            limiting their paths: two commands would escape the operating system's sandbox,
            held only by a hook. Launch sessions with the sandbox off: the strongest protection
            would be off where held-out data and compute are closest
Evidence:   tools/check.py, `command_launch`; hooks/command_guard.py, `check_launch`;
            tests/tools/test_check_workflow.py, the test of `--launch`; docs/dependencies.md,
            entry 44: `git switch --detach` at a given commit in a worktree made outside the
            sandbox worked in a sandboxed `claude -p` session. Not shown: a launch session
            started by the desktop app, with a real launch command
```

```
D-20 · 2026-11-28 · how an update of the team reaches open worktrees under the sandbox · class 3 · decided by the author
Trigger:    request TR-3 of the fixture experiment: after updates 0.1.2 and 0.1.3 were merged, the
            Coordinator's `git merge origin/main` on `records` failed with "unable to unlink old
            '.claude/team/check.py': Operation not permitted" for nine of the team's files. In a
            sandboxed session the owner's first command, `git switch -c <task> --no-track
            origin/main`, also exits 0 and leaves the old team files as local changes
Decision:   by the author, in two answers of 28 Nov 2026. First, to the question whether the
            sandbox should stop write-protecting the team's tracked files: "Detect, don't block".
            Then tried: even with only `.claude/settings.json` left closed, Claude Code's sandbox
            refused every write under `.claude/agents`, `.claude/hooks` and `.claude/skills`, and
            applied the Edit deny rules to shell commands too, so that answer could not let a
            session merge an update. Put to the author again with this fact: "I sync them for
            you". So the protection of D-15 stays as built. After every update is merged in a
            project, the maintainer, outside the sandbox, fast-forwards the main folder and merges
            the default branch into each open role worktree, and tells those sessions. Every
            session runs `check.py` after each `git switch` and `git merge`; check 8 catches a
            worktree that was missed
Not taken:  restarting every session whose worktree predates an update: each update would end all
            open role sessions. The author merging by hand: every release would wait. Turning the
            sandbox's write protection off: Claude Code keeps its own folders closed regardless
Evidence:   docs/dependencies.md, entry 45, probed path by path in a sandboxed session; the merge
            into `records` of the fixture on 28 Nov 2026, from outside the sandbox, after which
            `check.py` passed 11 of 11 there
```

```
D-21 · 2026-11-28 · requests TR-4 to TR-6 of the fixture experiment · class 2 · decided by the maintainer, under D-17
Trigger:    TR-4: `gh issue create --label fault` failed, the labels did not exist, and the command
            guard had already noted the request as filed, so it could not be filed again. TR-5: a
            condition of "Done when" written over two lines became two commands in the pull
            request's body. TR-6: an item may be called proved only after the Reviewer's pass, and
            no commit may follow a pass, so no item could ever say "proved"
Decision:   by the maintainer. The labels of the maintenance design are created in the team
            repository. The guard judges a filing by GitHub's list of issues of the team
            repository, matching the request's file and the project's label, and keeps no note of
            its own. A line indented under a condition without a dash continues it. The status
            section of an item is written before the hand-over; "proved" holds once the review
            says "pass", which is where the pass is recorded; the fresh worker's file is `type:
            check`
Not taken:  for TR-4, a note written after `gh` succeeds: it needs a hook after the tool call, and
            the list of issues is the fact itself. For TR-6, the Coordinator writing the status
            after the merge: the item lies in the Mathematician's folder, which the Coordinator
            does not write
Evidence:   tests/hooks/test_command_guard.py, the tests of filing; tests/tools/test_check_task.py,
            the tests of a condition over two lines; skills/team-protocol/reference/records.md,
            Section 4; agents/mathematician.md
```

```
D-22 · 2026-11-28 · the branch of the Reviewer's detached checkout · class 2 · decided by the maintainer, under D-17
Trigger:    request TR-7 of the fixture experiment (issue 19): the protocol has the Reviewer refresh
            the pull request's body before `git push origin HEAD:<branch>`. Its checkout is detached
            and one commit ahead of the remote branch, so `current_branch` found no branch, check 1
            of `--task` failed, and the body said "7 of 8" where CI's body after the push says
            "8 of 8"
Decision:   by the maintainer. A detached checkout is read as the nearest remote branch it stands
            on, its own unpushed commits on top, among those the default branch does not already
            hold. The protocol's order, refresh and then push, stays
Not taken:  pushing first and refreshing after: the checks GitHub runs on the push would read the
            old body and fail check 8 until the edit runs them again. Naming the branch on the
            command line: a second way for the body and CI to disagree
Evidence:   tests/tools/test_check_task.py: the body from the Reviewer's checkout before the push
            equals CI's after it, and says 8 of 8 (it said 7 of 8 on v0.1.4); a detached checkout of
            the default branch names no branch merged into it
```

```
D-23 · 2026-11-28 · requests TR-8 and TR-9 of the fixture experiment · class 2 · decided by the maintainer, under D-17
Trigger:    TR-8 (issue 20): check 6 of `--task` compared the branch with the present tip of the
            default branch, so any merge of another task between a hand-over and its review failed
            the brief's command `check.py --task <id>` when the Reviewer ran it, and only a round of
            "changes requested" got out of it. TR-9 (issue 21): the procedure of a plan change has
            the plan changed and the old version copied to the archive, but no role's writes held
            the plan or the archive, so the write guard refused the Coordinator; records.md says
            anyone copies a superseded file there
Decision:   by the maintainer. Check 6 judges the branch against the default branch as it was when
            the newest report was committed: a hand-over that was behind still fails. The write
            guard lets the Coordinator write the plan the map names and its translation beside it;
            the plan stays reserved, so the author merges its pull request. Every role may add a
            new file under the archive, the copy of what it supersedes; no role changes a file
            there. The procedure names the Coordinator as the one who applies a change
Not taken:  for TR-8, passing check 6 when the commits the branch lacks touch none of its files: it
            needs a second notion of a conflict beside git's. For TR-9, adding the plan to the
            Coordinator's `writes` in the template: a project's map is the project's, so existing
            projects would need the author to edit theirs
Evidence:   tests/tools/test_check_task.py, the tests of check 6 (the first fails on v0.1.4);
            tests/hooks/test_write_guard.py, the tests of the plan and the archive
```

```
D-24 · 2026-11-29 · protection: the design of docs/protection.md is accepted, to be tried before it is built; the write guard refuses the settings now · class 3 · decided by the author
Trigger:    on the first day of the trial about half of the faults came from the sandbox of D-15
            (issues 13 and 18; D-18 to D-20). The author: "I think it overly restricts the agent
            team's network access. It's very common for different roles to look up papers, data,
            posts, and so on during the experiment, and many of them do it through the shell. And I
            definitely don't have the time to approve them one by one"; and: "The key thing is that
            we need to review the sandbox design and how, within reasonable boundaries, we protect
            the necessary files or the workspace state". On 28 Nov the author first chose to switch
            the sandbox off by default; the fixture experiment switched it off as a stopgap (its
            pull request 12), and that default was drafted but never released. The maintainer then
            drafted docs/protection.md, which keeps the sandbox on with the role's own worktree as
            its boundary, and tried it in real sessions started from the command line
Decision:   by the author, 29 Nov 2026: in the trial's session, "Accept all four"; and to the
            maintainer's "Which should the team ship?": "protection.md, tested first
            (Recommended)". The four decisions of its Section 9 are taken as proposed: the sandbox is on by
            default, its boundary the role's own worktree; shell commands reach every web host;
            nine `git` commands run outside the sandbox (`merge`, `pull`, `switch`, `checkout`,
            `restore`, `reset`, `push`, `branch`, `worktree`); a refused command is not retried
            outside it. Before the release that builds it, the points its tests did not reach are
            tried: sessions started from the desktop app, and subagents. The document lands with
            that release. Its first part ships at once: the write guard refuses
            `.claude/settings.json` and `.claude/settings.local.json` to every session, since the
            settings carry the team's hooks
Not taken:  the sandbox off by default, the author's first choice of 28 Nov: nothing would then stop
            a shell command from reading a sealed path or writing outside the project. Building the
            design at once, with the untried points left as known limits
Evidence:   tests/hooks/test_write_guard.py, the test of the settings files
```

```
D-25 · 2026-11-29 · requests TR-11 and TR-13 of the fixture experiment · class 2 · decided by the maintainer, under D-17
Trigger:    TR-11 (issue 24): since 0.1.5 the Coordinator applies a plan change on `records`, writing
            the plan, its translation and their copies in the archive, which the write guard allows
            (D-23). Check 5 on `records` allowed only the Coordinator's `writes` and the tasks
            folder, so it failed once for each of those files, locally and in CI, and the reserved
            pull request of a plan change could not pass `team-check`. TR-13 (issue 27): check 4 compared the
            logs and the archive with the tip of the default branch, and CI checks out the pull
            request's head. A records pull request that merged while a task was in review made the
            task's unchanged log read as "rewritten", and no push may follow a pass, so the task's
            pull request could not merge
Decision:   by the maintainer. On `records`, check 5 also allows the plan the map names and its
            translations, and a file in the archive that the default branch does not have. A file
            the archive already has stays refused here, as check 4 refuses it. Check 4 judges the
            logs and the archive from where the branch left the default branch, their merge base,
            as check 6 judges a hand-over by the default branch of its time (D-23). Checks 10 and
            11 compared the delegations and the lessons with the tip in the same way, and a records
            pull request adds both; they are judged from the merge base too
Not taken:  for TR-11, the plan and the archive in the Coordinator's `writes` of the template: a
            project's map is the project's, so existing projects would need the author to edit theirs
            (as for D-23). For TR-13, checking out GitHub's merge of the pull request in CI: the
            gate and check 8 of the task read the head, which the Reviewer's pass names
Evidence:   tests/tools/test_check_task.py and tests/tools/test_check_workflow.py, the tests of a plan
            change on `records`, and of a log, a delegation and a lesson that the default branch
            gained during a review, locally and under `--ci` (each fails on v0.1.5)
```

```
D-26 · 2026-11-29 · building the protection of D-24 · class 2 · decided by the maintainer, under D-17
Trigger:    D-24 accepted docs/protection.md, to be tried before it is built. A session of the desktop
            app and one of its subagents were held as the sessions of the command line had been
            (docs/dependencies.md, entry 52). The build left choices that the document does not settle
Decision:   by the maintainer. The write block names the team's CI workflow file, not the whole folder
            `.github/workflows`, so that a project's own workflows stay open to its commands; the role
            files, skills, hooks and settings are left to the sandbox, which closes them by itself, and
            the deny rules still name every file of the team. The run folder of the main folder goes
            into `allowWrite` as a full path, found from the repository's shared git folder. The command
            guard refuses any variable set in front of the nine `git` commands, beside the options of
            `pull` and `push` that start a program, and a call with `dangerouslyDisableSandbox` while
            `retry` is false; it judges these only where the map has the sandbox on. `role.py set` is
            refused in the main folder whatever the sandbox's mode. A map of the first design keeps its
            values; `status` names the fields of `sandbox` that it lacks
Not taken:  the whole of `.github/workflows` closed, as tried: it would close a project's own CI to the
            Developer's commands. A list of dangerous variables: any variable may change what git runs,
            and the protocol sets none. Refusing the main folder only with the sandbox on: each role
            works in its own worktree either way
Evidence:   tests/deploy/test_deploy.py, cases 15 to 18; tests/hooks/test_command_guard.py, the tests of
            the nine commands and of the retry; tests/hooks/test_role_set.py, the test of the main folder
```

```
D-27 · 2026-11-29 · the maintainer of the team repository from 29 Nov, and request TR-14 · class 3 · decided by the author
Trigger:    on 29 Nov 2026 the author made the session "Repository management" the maintainer of the
            team repository, in place of the session that drives the trial. D-17 lets "the maintainer"
            merge and tag its own corrections during the trial; the new session asked whether that
            holds for it. TR-14 (issue 30): item 11 of the close of a stage asks the Coordinator to
            remove the role markers, but `role.py` has only `set`, no tool removes a marker, and both
            guards refuse any command or edit that names them
Decision:   by the author, 29 Nov 2026, to three questions. "Does that hold for this session too?":
            "Yes, merge and tag (Recommended)": D-17 holds for this session, for the rest of the trial.
            "How should it be fixed?": "Drop it from item 11, in 0.2.0 (Recommended)": the markers
            stay. They lie in git's own folder, outside every worktree, and each names only its own
            session, so a marker of an ended session gives no role to any later one
Not taken:  a command of `role.py`, carried out by the command guard, that removes the markers of
            ended sessions: a new way to change what the guards protect, for no harm that the markers
            do. D-17 for the earlier session only: every correction would wait for the author twice
Evidence:   skills/team-protocol/reference/stage-close.md, item 11; docs/task-workflow.md, Section 12
```

```
D-28 · 2026-11-29 · what was tried of docs/protection.md, and the tag of 0.2.0 · class 3 · decided by the author
Trigger:    issue 32. After 0.2.0 was merged and before it was tagged, the maintainer found that the
            settings `deploy.py` generates are not those that were tried, against what pull request 29
            and the maintainer's reports had said: `.git` against `runs` in `allowWrite`, the folder
            `.github/workflows` against one file closed, `ssh *` outside, and one deny rule against 21.
            The session that had made the first tries then reported that its hand-over called "tested"
            what was partly design: the retry was permitted by the settings, every remote was local, and
            the hosts and `ssh` were tried under the dropped form. The author had accepted the design
            (D-24) with the older text, and the condition of D-24, to try it first, was met only for
            hand-written settings
Decision:   by the author, 29 Nov 2026, to "What should happen to the v0.2.0 tag?": "Try it first, then
            tag (Recommended)": the generated settings run in a session of the desktop app, with `git
            fetch` and a write to the run folder, before 0.2.0 is tagged. By the maintainer: Sections 6
            and 8 of the document say under which settings each point was tried, and what was not. This
            corrects the evidence named in D-24 and D-26. By the author, to "Do your four protection
            decisions still stand on the corrected evidence, or do you want to decide after the try?":
            "Decide after the try". The try ran on 29 Nov 2026; auto mode itself refused three of its
            items, and the author had those and five more run in the mode that asks ("Run them, I
            approve each (Recommended)"). All eight were refused by the sandbox. Then, to "Do your four
            decisions stand": "They stand: merge 33 and tag (Recommended)". The author asked to be
            reminded of P4, and, told what a retry is, what it did in the try and what its absence
            costs, answered: "Keep no retry, merge and tag (Recommended)"
Not taken:  tagging at once with the gap in the release notes; tagging with the sandbox left off in the
            fixture experiment
Evidence:   docs/protection.md, version 1.1, Section 8; the settings of the scratch worktrees
```

```
D-29 · 2026-11-29 · the branch `records`: started again after each merge, and merged at the gates · class 3 · decided by the author
Trigger:    issue 25. W4 made `records` permanent and merged it whenever there were new records; W2 lets
            only squash merges in, so git cannot see that the default branch holds what `records` sent,
            and W8 deletes the branch on GitHub at each merge. A merge of the default branch into
            `records` conflicted as soon as one commit was newer, `git pull --ff-only origin records`
            failed, and once a check-and-push ran against a half-done merge. In the fixture experiment
            19 of 32 merged pull requests were records, four of them for the states of one task, and each
            moved the default branch under the tasks in work (issue 27; issue 20 is the same race with
            any merge). The maintainer
            reproduced the conflict and tried the ways out in throwaway repositories
Decision:   by the author, to "Should I build step 1 for issue 25, or only option A?": "Build step 1".
            `records` starts again from the default branch after each merge, and what is newer is
            replayed; `check.py --records` verifies and prints the commands. A records pull request is
            opened at a gate, or when a lesson or a delegation must take effect; a plan change is a
            gate. No check runs and no role pushes while a merge or a replay is unfinished. A worktree
            that exists when a project turns the sandbox on merges the default branch before its next
            session starts. This changes W4
Not taken:  merging with the side of `records` (`-X ours`): it silently drops what someone else changed.
            Merge commits for records: the setting is for the whole repository (W2). A branch for each
            pull request: the same replay, with the name `records` built into the guards, the checks and
            CI. One file for each entry and no hand-written board, without a restart: it merged cleanly,
            and it changes the form of the records. Generating the board is left for after the fixture's
            stage 2, and is not decided
Evidence:   tests/tools/test_check_records.py; tests/deploy/test_real_install.py, two records pull
            requests in a row; not tried in a session under the sandbox (docs/dependencies.md, entry 54)
```

```
D-30 · 2026-11-29 · request TR-12 of the fixture experiment · class 2 · decided by the maintainer, under D-27
Trigger:    TR-12 (issue 31): no `type` names the reference index, and nothing says what it holds. The
            Librarian of the fixture experiment gave it `type: note`, the type of a stage note. No check
            read the index at all. The list of types also lacked `check`, which the records' form gives
            a mathematics item's `check-<n>.md`. The author: "fix issue 31"
Decision:   by the maintainer. The index has the type `index` and the id `reference-index`; its form is
            the one the Librarian used: one row for each source on file, with key, source, copy, cards
            and answers. It grows in place and takes no new revision. Checks 1 and 7 read it. An index
            that says `type: note` passes with a note, until its next change. `check` joins the list
Not taken:  no header for the index: every other file a role writes has one. Failing the older form at
            once: every pull request of the fixture experiment would fail at its next update
Evidence:   tests/tools/test_check_project.py, the tests of the index; the check tool run, reading only,
            on the fixture experiment's own index: 11 of 11, with the note
```

```
D-31 · 2026-11-29 · issue 39 · class 2 · decided by the maintainer, under D-27; the author: "Yes, fix both"
Trigger:    the try for issue 38. A session whose worktree the app made read the dummy secret of the main
            folder: the settings closed `./secrets`, which means the session's own worktree. A file that
            git ignores normally lies in the main folder. docs/protection.md claimed that the sandbox
            refuses such reads; every earlier try had the file in the session's own worktree
Decision:   by the maintainer. A sealed path inside the project is written three times, for the sandbox and
            as a deny rule: as `./`, by its full path in the main folder, and by a pattern for the
            worktrees under `.claude/worktrees`
Not taken:  a pattern for the whole main folder: it would close folders of that name that are not sealed.
            Closing reads of the whole main folder but for the worktree: roles read the raw outputs under
            `runs` there. Listing each worktree: the app makes them after the settings are written
Evidence:   tests/deploy/test_deploy.py, case 16; docs/protection.md, Section 8, the last two rows: the
            read worked under the old settings, and was refused under the new in two sessions
```

```
D-32 · 2026-11-29 · issues 38 and 41 · class 2 · decided by the maintainer, under D-27; the author: "Yes, fix both"
Trigger:    issue 38. A session whose worktree the app makes takes its settings, skills and hooks from the
            main folder. Three roles of the fixture experiment started outside any sandbox, because that
            folder was at 0.1.5, and nothing said so. 0.2.0 had ended the maintainer's duty to keep it
            current (D-20) and put nothing in its place
Decision:   by the maintainer. After every update and before any session starts, the author brings the main
            folder up to date and the app is restarted. The command guard refuses `role.py set` where the
            lock, the team's files or the team's entries in the settings differ between the main folder
            and the worktree, whichever is behind, and `role.py` says the same, since the guard that runs
            may be the main folder's older copy. `status` notes the difference and does not change its code
Not taken:  comparing the whole settings: what the project itself adds there would stop every role. A role
            that updates the main folder: its commands cannot write there, and the settings are the
            author's. A failure in `status`: while an update is being prepared the two always differ
Evidence:   tests/hooks/test_role_set.py; tests/deploy/test_deploy.py, case 17; docs/protection.md, Section 7
```

```
D-33 · 2026-11-29 · issues 45 and 46 · class 3 · proposed by the maintainer; it is decided when the author merges it
Trigger:    the launch of counted runs in the fixture experiment. The author gave the word for gate 4 in the
            session that drives the trial; it was passed to the Coordinator, and the Coordinator tried to pass
            it on to the launch session. Claude Code's automatic permission mode refused that message. The
            rules said that the Coordinator brings the author's word, and not in which session it is given.
            The Coordinator had also logged the message as sent before it had the result. The author, on
            filing both points: "Yes, file both"
Decision:   proposed. For a hard limit the Coordinator asks and prepares, and the author gives the word in the
            session that takes the step. A word passed on by another session is a report. An entry, a board
            state and a report say that something was done only after its result was read. The entry of a
            choice is still written before anything is done about it, and says what is to be done
Not taken:  a word given in the Coordinator's session and passed on: the acting session cannot tell it from
            one that was made up, and the permission mode refuses it. A check by a hook: a hook sees no word
            of the author
Evidence:   the Coordinator's transcript, 29 Nov 2026, 13:52:16 UTC: the message and its refusal. The entry
            logged too early is as reported by the session that drives the trial
```

```
D-34 · 2026-11-30 · issues 48 and 49 · class 3 · decided by the author, on the text of the change: "Yes, build it"
Trigger:    issue 49: in stage 2 of the fixture experiment the roles reported four incidents and asked
            whether each was a breach, and no file of the team says what a breach is. Issue 48: Claude Code
            refuses a `sed` on one of the team's files unless it prints by line numbers, and gives no
            reason, so two roles took it for a fault. The session that drives the trial reports the
            author's answer to it: "open a issue, let the agent develop team repo to decide; keep doing
            your job". The author saw the maintainer's judgement of the four in the maintainer's session
            and did not change it
Decision:   A breach is a step that a hard limit covers, taken without the author's word, or a refusal got
            around on purpose. Anything else is a slip, which the role names in one line of its report or
            review, and which needs no entry and no question to the author. A refused call is told apart by its message, and
            the protocol says what follows for each. No condition of a brief deletes anything. The four,
            by the maintainer: (1) a read by the Read tool, after a shell read was refused by a permission
            rule: neither. (2) A session ran a condition of its own brief that had been part of a call
            refused to its worker: no breach; the condition should not have deleted a folder. (3) A
            made-up value that a language counts as equal to a held-out item's number, with nothing
            generated or read: no breach; running it again after the point was raised: a slip. (4) A
            listing of result files with their sizes before the review passed: a slip against the
            project's own rule
Not taken:  six rules, as first proposed. Two of them, on values that equal a held-out item and on file
            sizes, would have made cautions of one project into rules of every project; they stay with
            the project. A new field of the report for slips: a message to the Coordinator is enough
Evidence:   docs/dependencies.md, entries 58 and 59; tests/skills; the fixture experiment's transcripts
            of 28 and 29 Nov 2026, read by the maintainer
```

```
D-35 · 2026-11-30 · issues 50 and 52 to 58, the requests of the fixture experiment's stage 2 · class 3 · decided by the author
Trigger:    requests TR-15, TR-16 and TR-18 to TR-23 of the fixture experiment, filed after the author's
            approval at its gate 3. The author, in the maintainer's session: "Wait for all eight"; on the
            maintainer's questions, "Let it read (Recommended)" for 53, "Coordinator, by a tool
            (Recommended)" for 55, "Add a checksum (Recommended)" for 57 and "Yes, in auto mode
            (Recommended)" for a try of 52; then "I want to settle all these issues in one go and then
            merge them into the 0.6.0 release", and on the list of changes, "Yes, build as listed"
Decision:   53: the command guard lets the Coordinator read the team repository with `gh release view`,
            `gh release list` and `gh issue view`. 54: a branch, or a checkout with no branch, counts as
            merged when a later commit of the default branch holds every file it changed as it left it.
            55: `check.py --accept-note` sets a stage note to accepted on `records`; check 5 allows that one
            line, the guard lets only the Coordinator run it, and the pull request is reserved. 56: the
            learning report reads the rule from the field `Models`. 57: no new field; the records' form
            says where the commit is found. 50, 52 and 58: texts, and the field `Ran` of the inner check.
            Issues 48 to 58 are one release, 0.6.0
Not taken:  57, a checksum of the script in the provenance file, which the maintainer first recommended
            and the author first chose: the Reviewer makes every table again in the results review, each
            project would change its own script for it, and every later edit of a script would fail the
            check. 54, turning the unsaved branches of others into a note: it weakens the check, and the
            comparison by content answers what was reported. 53, shipping the release notes with the
            update: it has no place for an issue that was declined. 55, leaving the note `submitted`, or a
            task of the Analyst's for one word
Evidence:   tests/tools/test_check_accept.py; tests/tools/test_check_workflow.py, the leave check and the
            learning report; tests/hooks/test_command_guard.py; docs/dependencies.md, entries 58 to 60;
            docs/protection.md, Section 8
```

```
D-36 · 2026-11-30 · the maintainer shows a change before it is merged, and releases are not made one by one · class 3 · decided by the author
Trigger:    14 releases in two days, each merge its own release, of which 0.3.1 to 0.5.0 never ran in a
            project, and 0.4.1 corrected 0.4.0 within minutes. The author: "your pace to release a big
            version like 0.5.0 -> 0.6.0 is so fast, is that normal or right for the development standard?"
            and "publish the change to me before you really do that; I need to review these stuff"
Decision:   by the author. The maintainer shows the author each change, its exact text or its diff, before
            it is merged, and merges and tags on the author's word. The merge and tag of the maintainer's
            own corrections once the checks pass (D-27) ends. Changes are gathered into one release at the
            point where a project updates
Not taken:  a release for each merged pull request, as until now
Evidence:   the tags v0.1.0 to v0.5.0 and their dates
```

```
D-37 · 2026-11-30 · issue 62: a worker has the role of its session · class 3 · decided by the author: "Session's role, refuse, and hook (Recommended)"
Trigger:    issue 62, from the trial's test of design item 5: nothing held the rules "of the role's own
            kind" and "one level deep" but the prompt. Reading the guards for it, the maintainer found more:
            `role_of` took a worker's role from the kind its caller named, so a session of any role could
            start a worker of the kind `coordinator`, and the guards let that worker write any file of a
            task folder, a review among them, switch on auto-merge and run `--accept-note`. Read in the
            code; not tried in a session
Decision:   by the author, after the maintainer's analysis of how an actor gets its role. Rights flow
            downward only: a worker has the role and the task of the session that started it, and its kind
            gives it nothing. A worker of a role's kind in a session that did not set that role is refused
            at every write and every command, with the reason. A new hook, the worker guard, refuses the
            start of such a worker, and any start from inside a worker of a role's session. Kinds that are
            no role stay allowed, since the guards hold them to the session's role. A session with no role
            starts no worker of a role's kind either; until now the guards held such a worker to that role's
            folders
Not taken:  the guards' change alone, which leaves "one level deep" to the prompt and refuses a wrong worker
            only at its first write; the hook alone, which is open again if the hook does not fire; taking
            the tool from the role files, which would take it from a terminal session bound to a role file
            as well. Narrowing what the Coordinator itself may write in a task folder: named to the author,
            not part of this
Limit:      a session still names its own role, once; the author starts each session
Evidence:   tests/hooks/test_worker_guard.py; tests/hooks/test_write_guard.py and test_command_guard.py, the
            cases on workers; docs/dependencies.md, entry 62; docs/protection.md, Section 7
```

```
D-38 · 2026-11-30 · issues 61 and 64: a writing worker's worktree · class 3 · decided by the author: "Isolated worktree, named branch (Recommended)"
Trigger:    issue 61: in the worktree the protocol prescribed for a writing worker, `.scratch/w<n>`, nothing
            can be committed under the sandbox. Issue 64: the leave check passed while workers' branches
            that named no task held commits that were nowhere else. The author: "Try first, then design"
Decision:   by the author, after two runs: the trial's in a role's session of the app, and the maintainer's
            from the command line. A writing worker is started with `isolation: "worktree"` and works in the
            worktree Claude Code makes for it; its first command makes the branch `<task branch>-w<n>` from
            the task's branch, which check 5 of the leave check already sees. Check 4 now also fails on a
            branch that Claude Code made for a worker, `worktree-agent-<id>`, when it holds commits that are
            neither pushed nor merged into the checkout, wherever it is checked out. The protocol no longer
            names `.scratch/w<n>`
Not taken:  the name rule alone, which leaves a worker that commits without making the named branch unseen;
            no writing workers at all; listing every worktree whatever its name, which would hold one role's
            leave check to another role's running worker
Evidence:   docs/dependencies.md, entry 61; docs/protection.md, Section 8;
            tests/tools/test_check_workflow.py, the two cases on a worker's worktree. Not tried: a read of a
            sealed file from a worker's worktree
```

```
D-39 · 2026-11-30 · issues 63, 65, 66 and 67 · class 3 · decided by the author for 65 and 66; 63 and 67 on the text of the change
Trigger:    the trial's tests of 30 Nov 2026 and the Coordinator's reading of the texts of 0.6.0
Decision:   63: the protocol says that a worker's report is its last message, that a worker is taken up
            again only after the notice that its run has ended, and that a missing report is asked for once.
            65, by the author, "Record it as weak (Recommended)": the learning design says that the screen
            catches only its own words and that its fallback is the rule; no word is added. 66, by the
            author, "Fold the gate in, if it fits (Recommended)": the reserved gate runs as steps of the job
            `team-check`, which runs its check whatever the gate did; the required names `tests` and `team-
            check` are unchanged, and a run counts two minutes where it counted three. 67: the twelve places
            are settled in the texts. Of them, four are more than wording. (4) A slip alone carries no
            lesson; a second one goes to the task's Reviewer. (7) A slip is a line at the end of a report or
            a review, and no field. (8) A command of a role's own "done when" is the role's to run, whoever
            else was refused it. (6) The statement that a worktree outside a session's own is refused
            stands: tried again, it fails even as a call of its own. Two messages of the tools that cited
            documents a project does not hold now cite the deployed texts
Not taken:  65: more words for the screen, with no real lesson to measure them on. 66: one job for all
            three, which would change the required names in every project and hide the project's tests
            behind the team's check
Evidence:   tests/ci/test_team_ci.py; docs/dependencies.md, entries 61, 63 and 64; the fixture experiment's
            notes of 30 Nov 2026
```

```
D-40 · 2026-11-30 · the trial's results for the 24 untested assumptions (P4-4) · class 3 · recorded on the author's word
Trigger:    P4-4 of the implementation plan: each of the 24 items is confirmed, or corrected here. The
            session that drives the fixture experiment tried them on 30 Nov 2026 under 0.6.0, Claude Code
            2.1.330, macOS; most rows are one run. It reports the author's answers in its session: "Start
            them", and for design 12 and workflow 1 and 3, "Record as not tried (Recommended)"
Decision:   Design, Section 13. Confirmed: 1, 2, 3 (from the command line; in the app a worker had the
            project's protocol preloaded), 7, 8 (documentation), 11, 13. Confirmed within a limit: 6, for
            the worktree Claude Code makes and not for one the session makes (D-38); 9, for 36 minutes and a
            gap under a minute. Confirmed, and the team changed: 5 (D-37). Corrected: 10, a session starts
            only in a turn the author began. Not relied on: 4. Not tried: 12, the fixture has no mathematics
            tool. Task workflow, Section 13.7. Partly: 2, drafts and auto-merge confirmed, code owners not
            set; 4, the use was read and the allowance was not (D-39). Not tried: 1 and 3, which need a
            machine account. Models, Section 8. Confirmed: 2. Confirmed in part: 1, the tool accepts an
            effort, and that the worker ran at it was not shown; 3, a role can count the usage lines of its
            own transcript, and the learning report has none. Learning, Section 10. Confirmed: 3, for stages
            1 and 2; 4. Corrected: 2 (D-39). Not testable yet: 1, no lesson was in effect for any report
Evidence:   the trial session's notes of 30 Nov 2026, read by the maintainer; issues 61 to 67
```

```
D-41 · 2026-11-30 · issues 70 to 73 and 75, from the trial of 0.7.0 · class 3 · decided by the author, as the trial session reports: "File four, fix in 0.7.1 (Recommended)" and, for 75, "File it"
Trigger:    the trial of 0.7.0 in the fixture experiment and in a throwaway project, 30 Nov 2026 (P4-5).
            Everything 0.7.0 changed worked: the worker guard, the writing worker's whole path, the leave
            check's two failures, the sealed stand-in from a worker's worktree, CI with two jobs. Five
            issues followed. They were first drafted as 0.7.1; the author then asked for the essence behind
            70 and 71, and they are released with the life of a worker, as 0.8.0
Decision:   70 and 71 are settled by D-42: the leave check reads the records of a session's workers, a
            worker that would leave work uncommitted is sent back at its end, and a worker is given its own
            rules at its start, among them that it sets no role. 72: the check before a push is for the push
            of a hand-over, not for the first push, which comes before the pull request exists. 73: four
            places in the texts; one of them is a rule: the Coordinator names its own slip in a line of the
            decision log. 75: the command line of `math-proof` names a run folder under `.scratch/`, and the
            review quotes what it rests on. Tests now hold the rules that two texts state to the same words
Not taken:  70: a check that fails on every worker's worktree whoever started it, as first drafted; the
            records tell whose it is. 71: letting the guard pass a worker's `role.py set` as a call that
            does nothing. 72: letting check 1 pass over a missing pull request
Evidence:   tests/skills/test_one_rule_in_two_places.py; tests/hooks/test_worker_life.py; the trial
            session's notes of 30 Nov 2026, read in its messages. The `DIR=` form of 75 is read in the
            plugin's own file and was not run
```

```
D-42 · 2026-11-30 · the life of a worker · class 3 · decided by the author: "I approve of this design of yours"
Trigger:    issues 61 to 64, 70 and 71 are one fault seen from six sides: the team has a complete, enforced
            path for a session and for a task, and none for a worker. A worker had no record, no rules
            written for it, no check at its end, and nobody named to clean up after it; and the leave check
            found a worker's work only where the worker had named its branch as told. The author asked for
            the essence behind the issues, then for the design, then for its faults
Decision:   by the author, on the improved design. Wherever the first design told a worker or a session to
            do something, the system does it or checks it. Where a worker works decides what it may do: in
            its session's folder it changes no file of the project; in a worktree of its own, which Claude
            Code makes, it writes. At its start the worker guard checks kind and depth and, for a writing
            worker, that the brief allows it and that the session's work is committed. At its birth a hook
            writes a record, puts a writing worker's worktree on its branch, and gives the worker its own
            rules. At its end the hook saves its last message and what git shows, and sends it back once if
            work is uncommitted. `check.py --workers` lists a session's workers and prints the commands to
            merge and close; the leave check reads the records, with the names as a fallback. The team's
            files are closed for writing in every worktree, and for a worker the guards read the map from
            its session's folder
Not taken:  checking whether a worker's report is true: the Reviewer's check stands behind it. Committing or
            cleaning up for a worker. Records for sub-sessions, which are sessions the author starts.
            Workers that only read and check, with no writing worker at all: simpler, and set aside because
            the author keeps parallel writing as a justified exception (D-43)
Found:      on the way, by a try: until 0.7.0 a worker in its own worktree could change the check tool, the
            map, the lock and the CI workflow there by a shell command, because the sandbox closed them only
            in the session's own folder. Nothing of it could reach the default branch unseen
Evidence:   docs/protection.md, Section 8, the tries of 30 Nov 2026: from the command line, and two sessions
            of the desktop app. The first app session found that a worker's run ends there with a hand-back
            call, before the hook at its stop runs; the hook now acts at the hand-back, and the second app
            session passed. Not tried: the limit above 2 and the command in a session; Linux
```

```
D-43 · 2026-11-30 · the scheduling rule: no parallel work unless it is necessary · class 3 · decided by the author
Trigger:    the author, on approving the worker design: "our principle is no parallelism unless
            necessary—only turn it on when the task clearly requires it and it can significantly improve
            efficiency and throughput; otherwise, just do it directly in the session", and "my principle is
            a scheduling strategy for roles". Until now each role decided alone to start workers "when it
            helps", and the block in a project's `CLAUDE.md` called parallel pieces the author's standing
            instruction
Decision:   by the author. Three levels. 0: a role holds one task and does it in its session; the default.
            1: within a limit of writing workers for one task, the Coordinator decides in the brief, which
            names the pieces and the gain, and the Reviewer reads it in the contract check. 2: above the
            limit, the author decides with the stage's task list. The author's words: "make A the default
            and set B to a higher permission level". The limit is a delegation with a number; the team ships
            with 2 (the author's choice); the author sets it with the command `/team-worker-parallel
            <number>` (the author's name for it), typed in the Coordinator's session, and the merge of the
            reserved pull request puts it in force. The worker guard enforces it at every start of a writing
            worker. The inner check and a reading worker are no parallel work and are not counted. A role's
            worker takes no second task
Changed:    from what the maintainer first said: the limit lives in the delegations file and not in the
            project map, because no session can change the map and the Coordinator may write a delegation
Not taken:  the limit alone, or the author's approval alone; a command that changes the limit with no pull
            request, which would keep the limit out of the repository's history
Open:       whether a scheduled prompt can set off the command: not stated in the documentation, not tried.
            A message from another session cannot, by what was seen for another command (docs/checking-
            protocol.md, Section 7). That the maintainer reads the principle as leaving the inner check and
            reading workers alone: put to the author, who approved the design text that says so
Evidence:   Claude Code's documentation of skills and hooks, read 30 Nov 2026, in part through a summary
```

```
D-44 · 2026-11-30 · agent teams are turned off in a project of the team · class 3 · decided by the author: "Into 0.8.0"
Trigger:    issue 77, filed by the trial session on the author's word. The author's user settings turn Claude
            Code's experimental agent teams on, and the team set nothing. By the documentation, a worker that
            an interactive terminal session starts by name, without `isolation` on the call, is then a
            teammate and not a subagent: it gets none of the skills its role file preloads, and the
            documentation does not say that the events of a worker's life fire for it
Decision:   by the author, from three options. The deployed settings set
            `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` to "0" under `env`. The deployment script adds that one
            variable among a project's own, records it in the lock, and refuses where the project sets it
            otherwise; `status` notes a local settings file that sets it otherwise
Not taken:  a later release. The documents alone, which would have kept agent teams for the author inside a
            project of the team, and left the gap for terminal sessions
Cost:       the author uses no agent teams inside a project of the team, unless a local settings file turns
            them on again
Evidence:   docs/dependencies.md, entries 70 and 71. Not tried: a teammate itself; no start in the trial was
            one. Seen: the project's value wins over the user's; a value exported in the shell that starts a
            session reached that session's shell commands in spite of the setting
```

```
D-45 · 2026-11-30 · one planner: no shared pool of work, and no framework for dependencies · class 3 · analysis by the maintainer, kept on the author's word
Trigger:    the author, after the trial session's comparison of the board with Claude Code's shared task list
            and with four outside tools: "do you think we really need a dependency framework?", and whether
            the team would be better as a dynamic, decentralized workflow in which whoever is free takes the
            next piece of work from a common pool
Decision:   the maintainer's analysis, which the author asked to keep: "Archive this part of the analysis into
            the repository—this is a very key piece of knowledge and choice". The team keeps one planner, the
            Coordinator. It takes no shared pool of work, no dependency graph with a list of ready tasks, and
            none of the outside tools (Beads, Backlog.md, Vibe Kanban, Task Master). The reasons are the four
            assumptions of a pool, which do not hold for the team: workers that are alike, many tasks, tasks
            that can be done again, and rightness that does not depend on who did the work
Not taken:  a check that refuses "in progress" while a dependency is not merged, and a command that lists the
            ready tasks, both of which the maintainer had first suggested
Open:       a column on the board that names what a task waits for. The maintainer put it to the author as
            "column only, or nothing at all"; the author has not answered
Again when: a project is one large coding job with a strong test suite; a role needs several sessions at
            once; a stage has far more than ten tasks
Evidence:   docs/coordination.md, with its sources. They were read through summaries from a web search on
            30 Nov 2026 and not in full; no study was found that compares the two designs on research work
```

```
D-46 · 2026-11-30 · a Chinese version is written only on the author's order · class 3 · decided by the author
Trigger:    the maintainer wrote a Chinese copy of docs/coordination.md unasked and said the repository
            required one. The author: "When did I ever ask for Chinese copy to be a must? Only write ZH
            version when I order that, It's typically needed for sharing to Chinese professor in NTU". The
            rule that every document has a Chinese version dates from the first commits of 28 Nov 2026, in
            docs/maintenance.md and its test; no entry of this log decided it
Decision:   by the author: "Keep as it is". The ten Chinese versions that exist stay in step with their
            English documents, as the test holds them. A new document is written in English only, and gets
            a Chinese version when the author orders one
Not taken:  to freeze the ten copies, each marked with the version it follows; to remove them
Done:       the Chinese copy of docs/coordination.md is removed, and that document is listed as English only
```

```
D-47 · 2026-12-01 · 0.8.1: how the faults of the trial of 0.8.0 are repaired · class 3 · decided by the author: "Yes, as recommended"
Trigger:    the session that drives the trial tested 0.8.0 and filed issues 78 to 82. The author had them analysed
            first, with a repair proposed for each and nothing changed, and then answered the question "Do you
            accept the recommended repair for each issue?" with "Yes, as recommended", and "Build here"
Decision:   by the author, on the maintainer's proposals. (1) Issue 79: `role.py` finds the record of its own
            session by the worktree, the role and the task; the record that all sessions shared is gone.
            (2) Issue 80: a worker makes no branch with `git switch` or `git checkout` either, and the rule
            on a worker's branches and worktrees holds with the sandbox on or off. (3) Issue 81: the check
            tool prints a kept report, and a worker is refused that command. (4) Issue 82, point 2: a build
            that rule E1 raised runs in a writing worker that a new brief allows, with `workers: 1`.
            (5) Issue 82, point 11: a role deletes the attempt of its own worker that it has given up, with
            `git branch -D`, and names it in its report. (6) Issue 82, point 1: the worker guard reads the
            author's decision above the limit in the log as the default branch or `records` has it.
            (7) Issue 78 is repaired apart, in a pull request of its own, and tried in the fixture first
Not taken:  (1) reading the session's id from the variable `CLAUDE_CODE_SESSION_ID`: seen in a session of the
            desktop app, and not known to be set from the command line or to equal the id the hooks receive.
            (3) keeping the reports outside the markers' folder: any worker could then read them. (4) a rule
            of its own in the worker guard, which allows one writing worker once a task has two reviews with
            "changes requested": a new rule in a guard, for a release of fixes. (5) the author's word for
            every attempt that is given up: the task workflow already had the role delete it. (6) a records
            pull request for the entry, and a merge of the default branch by the owner, before the workers
            start: two more merges under the tasks in work, and a branch that vouches for itself
Found:      at the build, by the test of point 4 of issue 82: the check tool failed the records of a dropped
            task that reach `records` in one commit, because the inner check and the report then have the
            same commit. It passes them where the folder holds the note of a dropped task
Evidence:   issues 78 to 82; tests/hooks/test_role_set.py, test_command_guard.py, test_worker_life.py and
            test_write_guard.py; tests/tools/test_check_task.py; tests/skills/test_one_rule_in_two_places.py
```

```
D-48 · 2026-12-01 · the project's CI is two workflow files, so that no required check is met by a skipped job · class 3 · decided by the author: "Yes, as recommended"
Trigger:    issue 78. The one workflow of D-10 started on every push, and on a task's branch its jobs `tests`
            and `team-check` skipped themselves. GitHub reports a job that a condition skips as passed, under
            the job's name, also where that name is required. Pull request 45 of the fixture read as `CLEAN`
            for about five seconds, on the two skipped checks of the push, before its own run began. At every
            later push both runs report the same two names for one commit, and the documentation does not
            say which result counts
Decision:   by the author, on the maintainer's proposal; it replaces point (1) of D-10. `team-ci.yml` starts
            on pull requests only, and neither of its jobs has a condition. A second file,
            `team-ci-default.yml`, starts on a push and checks the default branch after each merge, in one
            job named `default-branch`, which skips itself on every other branch. No rule requires that
            name. The required names stay, so the author changes no setting on GitHub
Not taken:  (1) dropping the push run: the default branch would no longer be checked after a merge, and the
            protection does not require a branch to be up to date, so that run is the only thing that shows
            two pull requests that pass alone and fail together. (2) the deployment script writing the
            default branch's name into the trigger: the workflow would differ from project to project, and
            the lock and `status` would have to learn that. (3) a reusable workflow, or a job name computed
            from the event: each rests on behaviour of GitHub that would itself need a try
To try:     in the fixture, before the release: after a push to a task's branch no check named `tests` or
            `team-check` is on the commit; a new pull request is held until its own run reports; auto-merge
            switched on at once waits. Not tried yet
Evidence:   ci/team-ci.yml; ci/team-ci-default.yml; tests/ci/test_team_ci.py; docs/dependencies.md, entry 72
```

```
D-49 · 2026-12-01 · the status tool: one page for what waits for the author, the plan's progress and the live state of the roles · class 3 · decided by the author
Trigger:    the author: "we have team orchestration now, but we don't have a easy way to let human supervisor
            could take a charge of there work, and could see their work easily", and later "I want a new
            tool, and combine the work state with live session, support both of them"
Decision:   by the author, step by step, in the author's words: the phone reaches it over a "Private
            network"; "keep the whole last message; off until start; part of team repo; only show the team
            project and sessions, and I need the functionality to check different project and different
            team; start from try"; the look of "Linear", the "Inbox first", a "Coded prototype"; and, on
            the second prototype with the plan's stages and a board, "Yes, build from it". The tool reads
            and changes nothing. What is deployed into a project is one hook, the status recorder, which
            writes only where the author turned the tool on; the server and the page are an app in the
            team's repository and run from there
Changed:    from the maintainer's first proposals: a pinned issue on GitHub kept by CI, then one hand-written
            page; the author asked for one tool with live state, for several projects, and for a design to
            look at first. The first prototype was plain and had no view of the whole project; the second
            was built with the real parts and gained the stages and the board on the author's question
Not taken:  the outside tools Beads, Backlog.md, Vibe Kanban and Task Master (D-45); a hosted service; a
            database; any request that changes something; a `Depends on` column on the board, which the
            page does not need
Open:       the private network for the phone, and a trial in the fixture, are the next steps. The page has
            no tests of its own beyond its build and one of its record; the server and the recorder have
Evidence:   docs/status.md; docs/dependencies.md, entries 73 to 75; tests/status and
            tests/hooks/test_status_recorder.py; the page seen on 1 Dec 2026 against the fixture and the
            throwaway project, with one real session recorded
```

```
D-50 · 2026-12-01 · the status server reaches as far as one of three levels says, and the local network is the default · class 3 · decided by the author
Trigger:    the author, at the step of the phone: "I need a way to connect both within the LAN and over the
            public internet", and then "we also need to support local connections; that is, three types:
            local only, allow LAN, and allow public network; the default is to allow only local and LAN"
Decision:   by the author: three levels of `serve`, named `local`, `lan` and `public`, with `lan` as the
            default; and, on the maintainer's design, "Build all three". The level `public` reaches the
            author's own devices through a private network made by Tailscale, and no level answers a
            request over an address of the open internet. Beyond `local` the secret in the address cannot
            be left out
Changed:    from D-49, where the server listened on this computer only and a private-network app was to
            carry its one port to the phone. With the levels the server itself judges each request by the
            address it came from and the address it was sent to, and no command of Tailscale is needed
Not taken:  Tailscale's own command for passing one port, with or without HTTPS: one more thing to set, and
            the HTTPS form publishes the computer's name in a public log of certificates; a server of the
            author's own with a public address as coordinator and relay; a way in from the open internet
            that the secret alone would guard
Open:       the default sends the secret and the page unencrypted over the local network, which the author
            was told before deciding. No phone has opened the page yet, on either way
Evidence:   docs/status.md, Section 7; docs/dependencies.md, entry 76; tests/status; `local` and `lan`
            tried on 1 Dec 2026 on the author's computer from its own two addresses. Not tried: the level
            `public`, since Tailscale is not installed there
```

```
D-51 · 2026-12-01 · the status page switches between Chinese and English · class 3 · decided by the author
Trigger:    the author: "both the computer and mobile versions also need to support switching between
            Chinese and English"
Decision:   by the author: the switch, on both. By the maintainer, within it: the page begins in the
            browser's language and keeps the choice on each device; the page's own words are translated,
            and what the team wrote is shown as it was written; the Chinese terms are those of the team's
            own Chinese documents
Not taken:  a library for translation, since a typed list of words is enough for two languages and the
            compiler then finds a missing word; translating the sessions' messages, which would need a
            model or a service
Note:       this orders Chinese for the page. Documents stay English only unless the author orders a
            copy (D-46)
Evidence:   docs/status.md, Section 8; status/ui/src/words.ts and its tests; tests/status
```

```
D-52 · 2026-12-01 · 0.8.1 and the status tool are one release, 0.9.0; the CI repair is tried before it · class 3 · decided by the author
Trigger:    the author: "keep pushing, I need to deploy our agent team on IEEE TIA as fast as we can". The
            two pull requests of 0.8.1 and the one of the status tool were ready at the same time
Decision:   by the author: "Merge, one release 0.9.0"; the review of the status tool requested at once; the
            CI repair of D-48 tried in a "Throwaway repository now", in place of the try in the fixture that
            D-48 names. The level `public` of the status server (D-50) is released untried, on the author's
            word: "no test for tailscale"
Not taken:  a tag for 0.8.1 of its own; the try in the fixture after the release
Done:       the try: docs/dependencies.md, entry 72. Each of its steps held. The repository is private and
            holds nothing but the two workflow files and stubs; its deletion is the author's
Evidence:   the try's record of times in docs/dependencies.md, entry 72. The release candidate was also
            installed into a throwaway copy of the project it is for, whose folder has a space in its name:
            one session there set its role, edited and committed; four ways of reading a sealed file and
            two of writing a closed one were refused
```

```
D-53 · 2026-12-01 · 0.9.1: what preparing the first deployment into a project found in the check tool · class 2 · by the maintainer, shown to the author
Trigger:    the first run of `team-check` on the deployment pull request of the experiment repository ended in
            an error: its `archive/` holds compiled papers, and check 4 read every archived file as text. The
            fixture's archive holds text only. A second reading of check 4 showed that it refuses every entry
            of that project's log, whose index and table of open questions stand at its top
Decision:   the archive is compared by git. For `decision_log_form` `own`, check 4 judges the lines of the
            entries' text: each stays, in its order. Headings, tables and code blocks are not judged, since the
            team does not know the form and a project may keep there what changes with every entry
Not taken:  no check at all of a log in the project's own form: that a written entry stays is what the log is
            for; a field of the map that describes the form, for one project that needs less; reading the
            archive as bytes in the tool, which would need its own handling of links and of other names
Evidence:   tests/tools/test_check_project.py, the tests of check 4; tests/deploy/test_deploy.py; the corrected
            check run on that project's deployment branch, where check 4 passes. The branch was not merged:
            the author stopped the deployment to give the project a new plan first
```

```
D-54 · 2026-12-01 · the author deploys the team with a command of their own, /team-deploy · class 3 · decided by the author
Trigger:    the author, on the steps of a deployment written out as a message to a new session: "why I need to
            do like this, can't I deploy agent team using slash command???"; then "yes, build it"; and, on the
            update of the main folder after the merge, "can [it] be done automatically? like build into the
            team-deploy"
Decision:   by the author: the command, with the update of the main folder built in. By the maintainer, within
            it: a personal skill that only the author starts, kept in this repository under `author/` and
            linked into the personal skills folder; it stops for the project map and for the merge, and asks
            before each setting on GitHub. What follows the merge is a script with tests, which moves the main
            folder only where it is simply behind, and otherwise changes nothing and says why
Not taken:  a skill under `skills/`, since everything there is copied into projects; a plugin; a merge by the
            command; a pull that resets, stashes or switches the author's folder
Not tried:  the command with GitHub itself, in the desktop app, and for an update
Evidence:   author/skills/team-deploy; tests/author; a try from beginning to end on a copy of the experiment
            repository, with a stand-in for `gh` and for the author's merge: the folder was brought up to
            date, the status page connected and the worktree removed
```

```
D-55 · 2026-12-01 · the team's deployed files are known by place, and a release adds no file at a place the one before does not know · class 2 · by the maintainer, shown to the author
Trigger:    issue 87, from the fixture: the update from 0.8.0 to 0.9.0 failed `team-check`, since the check tool
            of the default branch judges a deployment and did not know the workflow that 0.9.0 adds
Decision:   the list of the deployed files names places only: `.github/workflows/team-ci`, as the script deploys
            them, in place of the two file names. A test runs the list of the release before against the
            files of this one, so that a release with a file at a new place cannot be made unseen: the place
            is made known by one release and used by a later one
Not taken:  (1) reading the new paths from the lock of the pull request itself: the pull request would then say
            what it may change. (2) judging a deployment with the pull request's own tool: the same. (3) a
            list that takes in all of `.github/workflows/`: a project's own workflows are the project's
Effect:     the update from 0.8.0 stays as the fixture did it: the workflow first, in a reserved pull request
Evidence:   tests/repo/test_version.py; tests/tools/test_teamlib.py; pull requests 46 and 47 of the fixture
```

```
D-56 · 2026-12-01 · a session that was moved into a project takes the team's hooks from the project's main folder · class 3 · decided by the author
Trigger:    a session of the trial was moved by the app into the fixture, and every Bash and Read call was refused
            from then on. The author: "Why exactly does this kind of problem occur, and is there any way to make
            the migration compatible?"; on the maintainer's proposal: "Yes, build it"
Decision:   by the author, as proposed. A hook's command takes the hook from the start folder, which
            `CLAUDE_PROJECT_DIR` names, and only where it is not there from the main folder, whose path the
            deployment writes into the command. Where neither holds it, the call is refused as before. The
            author's command /team-deploy is told to stay out of the project
Corrects:   docs/dependencies.md, entry 9, which said that the variable is set and not which folder it names. Every
            try of the team had started its sessions in the project's folder or a worktree of it
Not taken:  (1) finding the hooks from the folder a call is made in: a session chooses that folder, and could choose
            one with hooks of its own. (2) the main folder always: a role in a worktree would no longer run the
            hooks of its worktree, and in a clone on another computer every call would be refused. (3) telling
            people to start a new session and changing nothing
Limits:     docs/protection.md, Section 7. Not tried: a move in the desktop app with this release, and the sandbox
            after one
Evidence:   tests/deploy/test_deploy.py, the tests of a moved session; a real session in the state after a move, on
            a copy of the experiment repository: without the change all its calls were refused, with it the
            session set its role, edited and committed, and the guards refused what they refuse
```

```
D-57 · 2026-12-01 · what the first run of /team-deploy showed: the command, and what `guarded` means · class 3 · decided by the author: "Yes, fix them"
Trigger:    the report of the session that ran the command on the experiment repository, sent on the author's word.
            The author, at the map: "I don't quite understand what the project map is, and what exactly is question
            one?" and "I've completely lost track of what's going on!!!!!"
Decision:   (1) the command is run from outside the project also the first time: the team's guards refuse the
            settings on GitHub to a session in it. (2) it looks for a branch or a worktree that exists already,
            and for a branch whose name begins with `records/`, which stops git from making `records`; such a
            branch was the maintainer's own mistake in preparing that project. (3) at every stop it says where
            the author is, what the thing is and what a yes does, one question at a time; an approved map is
            kept only after the yes. (4) it changes named fields of an installed map. (5) the texts follow the
            code: `guarded` holds the edit tools, for every session
Not taken:  (1) making `guarded` hold roles only, as the maintainer first proposed: a test expects the stricter
            rule, which also holds a session that set no role, and `reserved` serves a path that the author's
            sessions edit. (2) a list of paths closed to shell commands: a role copies the file and changes the
            copy. (3) a list of the hosts that shell commands may reach, which the maintainer proposed against
            D-24 and took back when the author asked: "didn't we allow the role to access the network through
            shell commands? Didn't I make that decision?" D-24 holds: every web host
Evidence:   the try on a copy of that repository, 1 Dec 2026: the edit tool was refused a guarded file and a shell
            command changed the worktree's copy. With every host open, a project's own deny rule for one host refused
            that host to curl and Python, and two others answered. Not tried: whether a changed copy reaches the
            physical machine
```

```
D-58 · 2026-12-01 · the author starts the status page with a command of their own, /team-dashboard · class 3 · decided by the author: "Yes, build it"
Trigger:    the author, on the terminal commands of the status tool: "Why is it like this?" and "aren't I starting the
            agent team in IEEE TIA?????"
Decision:   by the author: the command. By the maintainer, within it: the server also starts in the background, as a
            process of its own that a later call finds again; a project is connected only where the author names
            it, so that it stays off until then (D-49); the reach is as before, `lan` unless the author says
            otherwise (D-50); the command stops inside a project of the team, whose sandbox would refuse it
Not taken:  a start with the computer, or with a session of the team: the author starts the page when they want it;
            an exception of the sandbox for the page
Evidence:   tests/status, the page in the background; tests/author/test_team_dashboard.py; a try from the command
            line: started, found alive after its session had ended, refused from inside a project, stopped. Not
            tried: the desktop app
```

```
D-59 · 2026-12-01 · slash commands that act where they are typed, and the two modes · class 3 · decided by the author: "Yes, build it (Recommended)"
Trigger:    the first night of the team in a project. The author: "Why can't team-dashboard be opened in the target
            session?", "this agent team should be able to easily switch modes with slash commands", and "Am I supposed
            to be the agent team's external verifier 24/7?". Read from that night's transcripts: the typed words "I'm
            authorizing you to do the GitHub merge" reached no guard; a records pull request waited because it held the
            delegations file; a pull request that the map did not reserve waited 7.5 hours, because its subject sounded
            reserved; two tasks stopped on statistics in the project's own notes; four questions had no "for now"
Decision:   by the author: the design of docs/commands-and-modes.md, with three answers: a gap in the plan goes on with
            the recommended option ("Go on (Recommended)"), the next stage starts after a clean one ("Start it
            (Recommended)"), and a project may open paths such as new packages for the time the author is away ("Yes,
            after review (Recommended)"). Also by the author, on the way: an end of the away mode in free words, and
            "PR 14" as the name of a pull request. The decisions it changes are listed in the design, Section 12
Not taken:  an exception of the sandbox for the page (as D-58); a mode that also changes the plan, the team's rules,
            frozen settings or data; an approval given by a role's reading of the author's chat
Found:      the sandbox did not close the role markers in the git folder: a folder there without a closing entry was
            written by a sandboxed shell, from the main folder and from a worktree. The write guard and the command
            guard refused only what named it. Tried on a throwaway folder, not on a project. Closed with step 1
Evidence:   docs/commands-and-modes.md; the tries of 1 Dec 2026 with Claude Code 2.1.330 from the command line, under a
            sandbox as a project has it: the event UserPromptExpansion on a typed command, also fed as the desktop app
            feeds the engine; not on a command in a message, from the model, from a subagent; a second Claude Code
            started from a sandboxed shell could write nothing. Not tried: the desktop app itself, the phone
```

```
D-60 · 2026-12-01 · how the commands and the modes are built · class 2 · by the maintainer, shown to the author
Trigger:    building D-59
Decision:   the hook itself merges what the author approves, so no guard is opened for a role. Approvals of delegations
            are kept as the sum of the approved text. Words of the author on the end of the mode are read by the
            Coordinator into fixed parts that can only narrow it, and until then no rule of the mode holds. The second
            key is recorded by the command guard, which knows the calling session. The limit of writing workers stays an
            entry on the default branch (D-43); only the second yes goes. A path of R1 is never open, whatever the map
            says. Two spare sessions are started with the hand-over, because a session refused to start one at another
            session's request
Not taken:  approvals that a role may use for itself to merge; a mode that ends by any message of the author's, which a
            hook cannot tell from a message of another session
Evidence:   tests/hooks/test_away.py; a try in the desktop app, 1 Dec 2026, in the automatic mode: the hook fired on three
            typed commands, refused a question and a permission question without hanging, and saw the tools that start
            and message sessions; a message whose whole text was the command fired nothing; a one-time prompt fired. Not
            tried: the command typed from a phone for certain, a command typed in the middle of a turn, a started session
            whose whole prompt is a command (the app's tool asked for a background text, which comes first), clearing a
            session, Linux
```

```
D-61 · 2026-12-01 · the status page is started from the project itself · class 2 · by the maintainer, shown to the author; changes D-58 on the author's word ("Why can't team-dashboard be opened in the target session?")
Trigger:    the command was refused twice in the author's project on the first night
Decision:   inside a project the hook carries /team-dashboard out: it finds the team repository through the author's own
            command, which is a link into it, connects the project in which it was typed, and starts the page. Typing it
            there names the project, so D-49's rule that the tool is off until the author turns it on still holds. Inside
            a project only this project is connected or taken off. The secret of the address is shown and not kept
Not taken:  an exception of the sandbox (as D-58); a copy of the page in each project
Evidence:   tests/hooks/test_away.py; a try in a throwaway project from a session with a role
```

```
D-62 · 2026-12-01 · /team-deploy works inside the project · class 3 · ordered by the author; by the maintainer, shown to the author; changes D-54 and D-57
Trigger:    the author, on being told to type the command in the team repository "for the last time": "what are you
            [...] telling"; and that morning: "Having to go back to the agent team's dev session to open it"
Decision:   the command brings a hook in its header, which Claude Code registers when the author types it and runs outside
            the sandbox. The hook does six fixed steps on a fixed form of call: look, prepare, open, merge, settings,
            finish. So the command works in every session, also in a project with an older release, whose own hooks know
            nothing of it. Merging and setting need the author's typed line, read from the session's transcript
Not taken:  a hook in the author's own settings, which works as well and changes them; a script that the command's text
            runs (Claude Code runs it inside the sandbox, as tried); an exception of the project's sandbox
Evidence:   tests/author/test_team_deploy_act.py; a try of the two mechanisms in a throwaway project, 1 Dec 2026, Claude Code
            2.1.330, from the command line. Not tried: the desktop app
```

```
D-63 · 2026-12-01 · a project updates itself, from an installed copy of a published release · class 3 · decided by the author: "Everything (Recommended)", "One line tells me (Recommended)", "Yes, all of them (Recommended)", "Yes, build it (Recommended)"
Trigger:    three tries to update a project failed: the personal command was still the old one, and then it stood inside
            a message and did not run. The author: "I still want to implement a self-update mechanism—I don't want to have
            to go to the development directory every time; that really doesn't fit the design philosophy of software
            development"
Decision:   by the author. `/team-update`, typed in the project, does the whole way; the typed command is the yes to the
            merge of that release. One line at the start of a session tells of a newer release. The status page, a first
            installation and the personal commands come from the installed copy as well
            By the maintainer, within it: the copy is a clone at the tag of a published release, in
            ~/.local/share/engineering-experiment-team; a tag outside the default branch, a copy that somebody changed and
            a copy of another repository are not used; the new release's own script does the update; the built page is a
            file of the release
Kept:       P2 (28 Nov 2026), that nothing updates by itself: the author was offered an update without asking, and did not
            take it. The copy into the project, and no plugin (decision 6)
Not taken:  an update from the folder of development; a hook in the author's own settings
Evidence:   tests/deploy/test_selfupdate.py; a clone of the repository took 3 seconds and 4.6 MB, 1 Dec 2026
```

```
D-64 · 2026-12-01 · while the author is away the Coordinator decides; the network in the texts · class 3 · decided by the author: "Only hard limits (Recommended)", "Coordinator decides (Recommended)"
Trigger:    the first evening with the away mode of D-59 in a project. In 25 minutes nothing had been decided in the
            author's place: none of six open questions was a gap in the plan, so each waited. A pull request that only
            wrote in what the author had decided waited for a typed command, after the author had written "fix PR 14, then
            merge when pass CI test". The author: "in away mode, the coordinator has to be able to choose the ideal solution
            on its own based on the task situation ... limited to things within its permissions, but that obviously should
            include PRs, and also plan changes during execution. Otherwise, what did I design that decision log for? It's so
            the agent can record the decisions it makes, and then I can review and check them"; and: "how exactly do you
            define network connectivity in the framework? ... Why are there still so many restrictions on reasonable network
            connectivity?"
Decision:   by the author, to the question what stays outside the Coordinator's permissions while away: the four hard limits
            and nothing else, frozen settings included in what is the Coordinator's; and public web sources are the
            Coordinator's. Built as: every class 3 decision is the Coordinator's, logged with what was not taken, recorded
            with `role.py decided` and listed at the return; a reserved pull request merges at the named commit, R1, R4 and
            sealed paths excepted; the Reviewer's view is asked before a change of the plan and holds nothing; a closing box
            with a question is refused like a question. Looking up and downloading what is public needs no word in either
            mode, which is D-24 carried into the texts
Changes:    D-59: the list of what waits (W1 to W5), the second key, `away.merge`, and "a mode that also changes the plan ...
            frozen settings or data" under its Not taken; the team's rules stay out. D-34, for the time away: an unclear case
            is sorted by the Coordinator. Decision rights, limit 3: "a download" goes
Kept:       D-33 for held-out data, money and what leaves the machine: the word is given in the session that takes the step.
            D-43, D-45. The author's review of stage notes and lessons
Found:      the network was open in the settings since D-24 (in the project, every host and no refusal by the list of hosts),
            and closed in three sentences: limit 3, the protocol's table, and the Librarian's "copies on file"
Not taken:  frozen settings waiting as well, which was offered; the narrower list of six rules that the maintainer proposed
            the same evening; a guard on what a role may look up
Limits:     with a machine account GitHub holds a reserved pull request in every mode. A change of the project map that
            freezes paths (R3) is R1 and waits
Evidence:   tests/hooks/test_away.py; tests/hooks/test_write_guard.py. A real Coordinator session from the command line in a
            throwaway project, 1 Dec 2026: told `/team-mode away`, it settled the task list and filled a gap in the plan;
            given two sentences of the plan that contradict each other, it wrote a new version of the plan with a change
            request and the archive copy; given a wish to upload, it let that wait, and the download beside it not. Each
            decision was logged, recorded and listed at `/team-mode here`. Not tried: the desktop app, the closing box, a
            merge on GitHub, a Reviewer that answers, a night
```

```
D-65 · 2026-12-01 · protection that stood in the way: certificates in the sandbox, what held-out data are, where a role looks · class 3 for (3), class 2 for the rest · proposed by the maintainer; the author's with the merge
Trigger:    the author: "your earlier setup even messed with the agent's normal work. Didn't I keep reminding you that the
            sandbox design must be rigorous? Don't let the protection work get in the way of normal work-data that even
            Gemini can find, our agent team can't find". A search of the Librarian for one published number had ended with
            nothing
Found:      every refusal that the roles of the project met from 30 Nov 20:30 to 1 Dec 12:23 UTC: 14 calls, of which 6
            by the app's own permission check, 4 by a guard or a check of the team, 3 on certificates, 1 by the sandbox. In the
            search itself: (1) two hosts failed on their certificates inside the sandbox and answered outside it; a like
            case stood in docs/protection.md as "not explained". (2) All of its 33 searches were limited to lists of
            named sites. (3) Its brief withheld every figure of a period that holds a test day
Decision:   (1) a hook at the start of a session writes the Mac's own roots to a file that no sandboxed shell can write,
            and names it to the programs of the session. (2) A brief says what a statement must rest on and does not
            narrow where a role looks. (3) Held-out data are the sealed items and what is taken from them; a published
            figure is not, unless its value is known to be of a held-out item. The project's author had decided the
            same for its own notes
Not taken:  the sandbox off, or `curl` outside it (D-24 keeps it on); certificates unchecked; GIT_SSL_CAINFO as well,
            since git reaches its hosts and a company's own root may be set there
Evidence:   tests/hooks/test_session_env.py; the same check outside the sandbox and inside it, before and after, in a
            project the deployment script installed, 1 Dec 2026. A real Librarian session there, asked the same question in
            about 15 calls and asking nobody, found a national output of 2024 with its date and the capacity for it, and said
            that no source states the maximum
```

```
D-66 · 2026-12-02 · no system sandbox, and two rules on what is not a role's own · class 3 · proposed by the maintainer, reviewed twice by Gemini at the author's wish; the author: "Build it on a branch (Recommended)", "On top of 96 (Recommended)"; the author's with the merge
Trigger:    the author: "We introduced the sandbox mechanism mainly for resource isolation within the agent team ... To
            prevent a role from touching parts that don't belong to it"; "the agent team runs into a lot of sandbox friction
            while working, including git commands that should be executable and network access that should be available. My
            protection of shell commands and network access is restrained ... we absolutely must not sacrifice the agent
            team's usability and efficiency to chase that low-probability security boundary"
Found:      in 3,411 shell calls of role sessions, part of them with the sandbox off: about 15 refusals of real work, each
            harmless, and none of a role that reached into another's part. D-15's reason was not role isolation, and the
            sandbox cannot tell roles apart. It sends every request through a proxy, so the network of D-24 could not be
            fully open. The guards let an edit and `git reset --hard` in another role's worktree through. Failed
            connections to GitHub were as frequent in sessions without a sandbox
Decision:   the five rules of docs/protection.md 2.0, Section 5. No sandbox setting is written, and an update removes it. A
            role's edit tools and its `git` change only its own worktrees. Sealed paths are closed by `Read` deny rules and,
            in a shell, by the sealed guard, which also knows places outside the project. An entry of `never` counts where
            it is run. Where the command guard cannot tell where a command acts, it refuses nothing
Changes:    D-15, parts (1) and (2). D-24, P1 reversed, P3 and P4 without object. D-18, the forms of push and branch. D-19,
            D-20, D-26, D-28 and D-31, what they say of the sandbox. D-42, the closing of the team's files in a worker's
            worktree to shell commands. D-59, what closes the author's record. D-65, part (1), the certificate hook
Kept:       D-15, part (3), held-out data outside the folder and outside git. D-24, P2, the open network. D-14. D-26, no role
            in the main folder. D-32. D-38 and the rest of D-42
Accepts:    a script can write into another role's part, anywhere on this computer, into the role markers and the author's
            record, and can read a sealed file without naming it. `/team-mode here` lists what the record holds as typed
            while the author was away
Not taken:  the sandbox with more exceptions; a switch that is off by default; a wrapper around each shell call that closes
            other roles' parts, which when missing lets a write through that a guard refuses, against D-14; no edits outside
            the project for a role, which would have refused 117 of 333 edits in the fixture, all notes and temporary files;
            a rule on branches, which git has already; `Edit` deny rules, which refuse harmless forms of `sed`
Evidence:   docs/protection.md, Section 8; tests/hooks/test_own_worktrees.py; tests/hooks/test_random_lines.py, 18,000 lines
            without a refusal of work at home; tests/deploy/test_deploy.py, cases 15 to 19. Not tried: the desktop app, real
            workers, `/clear` with a live worker, an ordinary day of a role. Asked when to try them, the author on 2 Dec 2026:
            "no trial, we are working on optimizing the framework"
```

```
D-67 · 2026-12-02 · what a check of the whole framework after 0.12.0 found · class 2 · decided by the author: "All on one branch (Recommended)"
Trigger:    the author: "please check whether the whole framework currently has any self-contradictory points, including
            whether the documentation's wording has been updated"
Found:      two contradictions. The procedure for closing a worktree told the Coordinator to commit and push what a
            leftover worktree holds, which rule 4 of D-66 refuses to every role. `/team-deploy` described the map's `away`
            as the paths the Coordinator may merge, which was `merge` until 0.11.0. And wording that had not followed:
            designs that called themselves proposed after their merge, or not built; a README of 1 Dec; a pointer of the
            design to a section of docs/protection.md that version 2.0 replaced
Decision:   nobody changes a leftover. The role whose work it holds, or the Coordinator for the team's records and for
            work of no role, copies what is worth keeping into its own worktree and commits it there. The author removes
            the worktree, to whom the Coordinator names it. The wording is brought up to date, the Chinese copies with it
Not taken:  an exception of rule 4 for the Coordinator: it would let one role change every worktree, which D-66 refused;
            leaving a leftover to the author whole, which would put the saving of a role's work on the author
Evidence:   docs/task-workflow.md, Section 12.3; skills/team-protocol/reference/closing-worktrees.md; tests/repo
```

```
D-68 · 2026-12-02 · the worker machinery, made smaller · class 3 · decided by the author, on the maintainer's review, Gemini's review of it and two versions of the design: "Agree to cut a branch and build the PR"
Trigger:    the author, on Gemini's list of parts to consider: "If it is, we'll review and redesign them one by one"; "Workers
            first (Recommended)"
Found:      in the fixture (4,111 calls of role sessions) and IEEE TIA (1,524), every worker that did real work read or
            checked; no brief of ten allowed a writing worker, rule E1 never fired, no limit was ever set, and the worker
            machinery refused nothing in real work. Its writing-worker parts had only run in deliberate tests
Decision:   kept: every protection that every worker uses, and the writing worker's branch, its allowance by the brief,
            the commit before its start and its ban on making branches. The limit: `/team-worker-parallel <number>` holds
            when typed, from the author's record, as the mode does; no delegation entry, no pull request, no
            `workers_decision`; the author's record is its history, with no log entry and no reminder to the Coordinator
            (the author: "author's record is enough"). A raised build keeps its one writing worker whatever the limit.
            Removed: the lock and the files of passed starts; the send-back at a worker's end, the hand-back hook keeping
            only the report. Added: the listing's commands for a worker's uncommitted work; a locked worktree whose work is
            merged and clean is a note of the leave check. The writing worker's rules stay in the protocol, shortened
Changes:    D-42: the counting of starts, the send-back. D-43: how the limit is set and where it lives, and the raised build
            outside it. It reverses D-43's "Not taken: a command that changes the limit with no pull request", on the
            author's word
Not taken:  no writing workers at all, which D-42 set aside; the limit removed, every parallel piece the author's decision
            with the task list (version 1 of the design), since the author keeps the command; the writing worker's rules
            in a reference file, about 170 words; removing the hand-back hook, which keeps the report in the app
Evidence:   .scratch/worker-review/ (the review and the design, not tracked); tests/hooks/test_worker_life.py;
            tests/hooks/test_away.py; tests/skills/test_one_rule_in_two_places.py
```

```
D-69 · 2026-12-02 · the check tool and the branch `records`, reviewed · class 3 · decided by the author: "Build all six (Recommended)"
Trigger:    the author: "now review check.py and records", after Gemini's list of parts to reconsider
Found:      the tool blocked ordinary work nine times in its first three days, each a fault of the tool, all fixed (D-16,
            D-22, D-23, D-25, D-29, D-38, D-53, D-55). Since, the only failure in real work was a stale pull request body:
            8 times in sessions and 10 in CI, 9 of those before the review. The leave check caught 20 real loose ends in the
            fixture. 36 of 41 failed CI runs were the gate waiting for a review. `records` needed its restart once in 104
            runs of its check. Gemini showed that this record covers the early stages only, and found three faults for the
            later ones, each tried: an archive copy on a task's branch fails checks 5 and 2; the lessons screen refuses
            "CI" and "expected value" in their statistical sense and any lesson that names data or the plan; a run listed
            in `SHA256SUMS` in a folder of its own is not found
Decision:   K1: check 8 of a task fails only once the task has passed. K2: a file that is not text in UTF-8 fails the
            checks that read it and stops nothing. K3: the leave check reminds of lessons and holds nothing for them; check 7
            and `--lessons-sent` go. F1: a new archive copy passes on a task's branch. F2: the screen matches the words of
            checking, and refuses the paths of class R1 only (the author: "Build all six (Recommended)", over keeping every
            reserved path); the learning design, Section 9, says so. F3: a run is named by the first part of its path
Changes:    D-25, for the archive on a task's branch. The learning design's screen, Section 9
Kept:       every check of the project and of a task; the gate in CI; the branch `records` and its restart (D-29)
Not taken:  removing checks that never failed in real work, which hold the form and integrity of what the author
            reviews; splitting the tool; merge commits for records pull requests; skipping CI on drafts, which would lose
            the owner's early test run
Evidence:   .scratch/check-review/review.md (not tracked); tests/tools/test_check_task.py; tests/tools/test_check_project.py;
            tests/tools/test_check_workflow.py
```

```
D-70 · 2026-12-02 · the modes called manual and autopilot, and three faults of the mode · class 3 · decided by the author: "everywhere, and don't support old wording"; "手动 / 自动驾驶 (Recommended)"; "Together, one PR (Recommended)"
Trigger:    Gemini's review of the mode and the chain of approvals, three faults and two rough edges; the author: "Also,
            I want to change here/away to manual / autopilot."
Found:      Gemini's first fault does not hold: gh 2.106.0 merges at once with `--auto` a pull request whose checks have
            passed (IEEE TIA, pull request 12; dependencies, entry 89). The second holds: the return fetched from GitHub
            for up to 60 seconds after the mode was already "here", so a fetch that hung lost the report and the start
            of that time, and the refusal said that nothing was changed. The third holds: in the mode away the
            Coordinator could accept a stage note, which makes the records pull request reserved, so every record after
            it waited for the author's merge. Rough edges: a reason in Chinese was refused as fewer than four words; the
            permission guard told the Coordinator that the Coordinator decides
Decision:   the modes are manual and autopilot, in Chinese 手动 and 自动驾驶: in the commands, the author's record, the map's
            field, the log's field, the status page, the guard's file and every text. The old words are refused, and a
            record or field in them is not read. The return builds its report first, gives GitHub 20 seconds and says
            where it could not reach it, then sets the mode and keeps the last autopilot's start, so that the command
            typed again shows the report. In autopilot `check.py --accept-note` is refused: the note stays submitted,
            its acceptance on the author's list. A reason counts four words or twelve characters. The permission guard
            tells the Coordinator to decide itself
Changes:    D-59 and D-64: the names of the modes and the words of their commands and records
Not taken:  taking the old words beside the new (the author: "don't support old wording"); the fixes and the renaming in
            separate pull requests; a change of the merge for Gemini's first fault, which is no fault
Evidence:   tests/hooks/test_autopilot.py; tests/status/test_status.py; status/ui/src/record.test.ts;
            docs/dependencies.md, entry 89
```

```
D-71 · 2026-12-05 · field hardening from the first live project (issues 102 to 107) · class 3 · decided by the author: "可以按照你推荐的来"
Trigger:    stages 1 and 2 of the first live research project (`project tia`, running v0.15.0) surfaced six team
            requests (#102–#107), a natural-language `/team-mode autopilot work until 1:00` parsing gap (`F-1`), and
            author friction from approving each de-identified `TR-*` issue individually (`I-1`). The author decided to
            ship this field-hardening pass as v0.16.0 before Dashboard 1.0 (`docs/status.md`, parked on
            `draft/status-1.0`)
Decision:   all eight items across four clusters (`docs/field-hardening.md`), shipped together as v0.16.0:
            (C1, Mode & guard) `authorlib.plain_end` accepts leading English and Chinese verbs (`work until 1:00`,
            `工作到 1:00`) and `role.py mode-reading` refreshes `caffeinate -t` (`F-1`); `command_guard` stages
            `role.py decided|mode-reading|approval-reading` into a pending envelope that `role.py` commits only when
            executed so host-refused calls leave author state untouched (`F-2`, #106); `/team-mode allow-reserved` and
            `/team-mode clear-reserved` grant standing manual-mode permission for reserved classes (excluding R1, R4,
            sealed paths, `autopilot.wait`, delegations changes beyond proposal/withdrawal, stage-note acceptance, and
            Option A: `records` pull requests changing `paths.plan`) persisted across mode switches (`I-4`, #102).
            (C2, Checks & CI) `teamlib.findings` parses historical inline `F<n> · <weight>` headers while `check.py --task`
            rejects inline headers and empty `verdict: changes requested` on active tasks (`F-3`, #107); `check.py --task`
            expands to ten checks (adding protocol/project checks, strict `Inner check` answer form, `in progress`
            freshness, and PR `tests` CI status, plus `--offline`) and the Reviewer runs it before a `pass` (`I-3`, #104);
            CI splits `team-check` (green on sound pre-review PRs, red on record or post-pass gate faults) from a new
            required commit status `review-gate` (`pending` before pass, `success` after valid pass or on non-task PRs,
            `failure` on gate faults), keeping two CI jobs (`I-2`, #105).
            (C3, Role boundary) Option `(b)` for #103 (`F-4`): remove Reviewer-owned `S<stage>-V<number>` tasks; independent
            stage checks run as standard `S<stage>-T<number>` tasks owned by another role and reviewed at the normal gate,
            while `TASK_ID` keeps reading historical dropped `S<n>-V<n>` folders.
            (C4, Feedback loop) Default `request_filing: "auto"` in `team/project.json` lets the Coordinator file
            de-identified `TR-*` issues directly from `drafted` once checked; `"author"` restores pre-filing approval (`I-1`)
Changes:    docs/DESIGN.md (Section 3.1, 5.2), docs/task-workflow.md (Sections 13–14), docs/commands-and-modes.md,
            docs/deployment.md (Section 4), docs/maintenance.md (Section 3)
Not taken:  allowing the Reviewer to review its own `S<stage>-V<number>` tasks (option a of #103); bundling Dashboard 1.0
            with field hardening; adding a third CI job for `review-gate` (would add an extra billed minute per run, D-39);
            letting `allow-reserved R2` merge `records` edits to the research plan in `manual` mode
Evidence:   docs/field-hardening.md; tests/hooks/test_autopilot.py; tests/hooks/test_role_set.py;
            tests/hooks/test_command_guard.py; tests/tools/test_check_task.py; tests/tools/test_check_project.py;
            tests/tools/test_check_workflow.py; tests/ci/test_team_ci.py; tests/author/test_team_deploy_act.py
```

```
D-72 · 2026-12-05 · status tool 1.0 interactive control plane and unified native sessions · class 3 · decided by the author
Trigger:    after shipping v0.16.0 field hardening, the author approved extending the read-only 0.2 status page into
            an authenticated 1.0 control plane (docs/status.md) so native Claude Code sessions, tool permissions,
            AskUserQuestion prompts, GitHub pull requests, delegations, and manual/autopilot modes can be operated
            locally or remotely over `--reach public`
Decision:   implemented as v0.17.0 (M1–M5 built and verified offline on MacBook; M6 live verifier scripted for Mac mini):
            (1) UI architecture (Approach A + Option A cross-view IA, approved by author): Inbox (`/`) is the full
            inline workbench (permission command preview + Allow once/Allow session/Deny, AskUserQuestion radio +
            custom reply, PR check triad `tests`/`team-check`/`review-gate` + `R1`–`R6` pills + diff sheet +
            commit-pinned merge with `R1`/`R4` confirmation modal, `G-<n>` delegation approval); Board (`/p/<project>`)
            uses a compact single-line waiting strip keeping the four-column board above the fold; Roles
            (`/p/<project>/roles`) drops duplicate waiting blocks and starts directly with the role list and inline
            amber request summaries.
            (2) Unified native sessions: `native_sessions.py` reads `~/.claude/projects/<slug>/<session_id>.jsonl`
            (with stdlib fallback, `16 KB` tool-output folding, noise filtering, Desktop `local_*.json` custom title
            discovery, and 5s `is_busy_externally` guard); `sdk_runtime.py` runs `ClaudeSDKClient` with `resume`,
            idempotent `OperationLedger`, editable/cancellable queue with auto-drain, `/team-*` slash bypass,
            `interrupt()`, 10-minute idle reaper, and linked-worktree enforcement for new role sessions.
            (3) Unified approvals & security: `broker.py` unifies SDK `can_use_tool` and deployed stdlib
            `hooks/status_bridge.py` (`PermissionRequest`, `AskUserQuestion`, `mcp__ccd_turn__wrap_up`); `web.py`
            enforces `daemon_threads = True`, `Cookie` + `Origin` + `X-Team-CSRF` on mutations, dual `--reach public`
            topologies (Tailscale `100.64.0.0/10` + `--public-origin https://...` with `Secure` cookie), read-only
            default on unencrypted `lan` (`--allow-lan-writes` opt-in), and `team-status` protection in `write_guard.py`
            and `command_guard.py`.
            (4) Machine boundary (Invariant I1): `tests/conftest.py` isolates `TEAM_STATUS_HOME` / `TEAM_CLAUDE_HOME`
            and sets `TEAM_FORBID_LIVE_CLAUDE=1`; live `claude` CLI / SDK / Tailscale verification runs exclusively on
            Mac mini via `scripts/verify_macmini_live.py --on-mac-mini`.
Changes:    docs/status.md (`_ZH.md`), docs/deployment.md (`_ZH.md`), docs/DESIGN.md (`_ZH.md`),
            docs/commands-and-modes.md, docs/dependencies.md, author/skills/team-dashboard/SKILL.md
Not taken:  splitting sessions into observed vs. hosted tiers; patching Claude Desktop `app.asar`; enabling writes over
            unencrypted `lan` by default; executing live `claude` CLI tests on the MacBook development machine
Evidence:   status/server/{web.py,background.py,__main__.py,build.py,actions.py,native_sessions.py,broker.py,sdk_runtime.py};
            hooks/{status_bridge.py,status_recorder.py,write_guard.py,command_guard.py,author_command.py,settings-fragment.json};
            tools/{authorlib.py,installed.py,teamlib.py}; status/ui/src/; scripts/verify_macmini_live.py;
            tests/status/{test_public_reach.py,test_actions.py,test_native_sessions.py,test_broker.py,test_sdk_runtime.py};
            tests/hooks/test_status_bridge.py; status/ui/src/{prototype.test.ts,interaction.test.ts}
```

```
D-73 · 2026-12-06 · workflow slimming: single pipeline, in-session self-check, diff-driven review depth and direct round-1 session routing (v0.19.0) · class 3 · decided by the author
Trigger:    in Stage 2 of `project tia` (`D-558`, `D-561`, `D-582`, `D-589`, `D-590`, `S2-T4`–`S2-T8`), 4 merged tasks
            took 2 to 3.5 hours each (~930 lines of code vs ~52,000 words of records and 43 log entries): fresh-worker
            inner checks missed a real voltage-unbalance formula error caught by the independent Reviewer (`S2-T7`),
            writing `report-1.md` alone took 20 minutes (`S2-T5`), five hand-over checkpoints inside one task hit
            `MAX_ROUNDS = 3` (`S2-T8`), and Coordinator courier relays slowed routine round-1 turns
Decision:   shipped in two releases per `docs/workflow-slimming.md` (PR #118 approved and merged by the author):
            (1) `v0.18.3` independent bugfix patch: `/team-deploy settings` (`author/skills/team-deploy/act.py`) checks
            `project.installed` and requires `review-gate` only on fresh installs or `>= 0.16.0` (`D-582`), plus fixes
            `"request_filing": "manual"` in `CHANGELOG.md`.
            (2) `v0.19.0` workflow slimming, revising four settled protocol items while keeping one pipeline (`VERDICTS`,
            `BOARD_STATES`, `MAX_ROUNDS = 3`, `D-43` no parallel work unless necessary, and `R1`/`R4`/`sealed` limits):
            - Contract check: every `brief.md` states `Numbers: yes | no` with a one-line reason; `yes` runs the upfront
              Reviewer contract check (`S2-T4`), `no` dispatches directly.
            - Owner in-session self-check: routine rounds spawn no fresh worker and write no `inner-<n>.md` or
              `check-<n>.md`; `tools/check.py` makes `inner-<n>.md` optional while validating commit order and finding
              answers whenever `inner-<n>.md` is present on historical tasks. Unit-test mutation assertions in `tests/`
              are encouraged; planted-defect drills against checkers remain forbidden.
            - Diff-driven Reviewer depth: the Reviewer inspects `git diff` first and runs the full check (reference
              values, re-derivation) whenever the diff can alter numbers or claims regardless of the brief's `Numbers`
              line, taking a light pass otherwise.
            - One task, one hand-over, anti-bloat logging, and direct round-1 session routing: verified empirically on
              `mac-mini` isolated `Claude-3p` Desktop (`SendMessage` by `local_<id>` and session name both deliver from
              a sibling session and wake an idle sibling session automatically when sessions share the same permission
              mode); `Owner -> Reviewer` hand-overs and round-1 `"changes requested"` go directly between sessions, while
              `"pass"`, round-2 `"changes requested"` (rule `E1`), round-3 `"blocked"`, non-empty `Not checked`, disputes
              and class 2/3 choices go to the Coordinator.
Changes:    docs/workflow-slimming.md (`_ZH.md`), docs/DESIGN.md (`_ZH.md`), docs/checking-protocol.md (`_ZH.md`),
            docs/task-workflow.md (`_ZH.md`), docs/deployment.md (`_ZH.md`), docs/models.md (`_ZH.md`),
            tools/check.py, templates/CLAUDE.block.md, agents/*.md, skills/team-protocol/, skills/team-coordinate/,
            skills/team-review-*/
Not taken:  splitting tasks into separate `path: light` / `high-risk` schemas; adding a `checkpoint` verdict or raising
            `MAX_ROUNDS`; relaxing `D-43` into parallel-by-default work; adding a `role.py sessions` CLI command (role
            markers store internal CLI UUIDs rather than Desktop `local_<id>` session identifiers)
Evidence:   docs/workflow-slimming.md; tools/check.py; tests/tools/{test_check_task.py,test_check_project.py};
            tests/roles/test_roles.py; tests/skills/; tests/repo/
```

```
D-74 · 2026-12-14 · CI runner protection: split light PR workflow, draft `ci_tests` deferral, `config_tests` narrowing, and non-cancelling body edits (issue 141 / TR-13) · class 3 · decided by the author (D-754)
Trigger:    in Stage 6 of `project tia` (`D-754`, `TR-13`, `#141`), two self-hosted Mac mini CI runners (`TEAM_CI_RUNNER`)
            had their queue choked: frequent `records` pushes and a draft `runs` pull request (`PR 142`, configs only) each
            started the full 3,731-test suite while a critical code pull request (`PR 139`) waited behind them, `gh pr edit`
            body refreshes cancelled and restarted active `tests` runs, and lightweight `team-check` / `review-gate` jobs
            occupied the same two self-hosted runners
Decision:   four runner protections shipped in v0.24.0, amending `D-69` (draft CI) and `D-39` / `D-48` (PR workflow split):
            (1) Split pull-request checks into `ci/team-ci.yml` (`tests` only; triggers `[opened, synchronize, reopened,
            ready_for_review]`, omitting `edited` so PR title/body edits never cancel or re-queue `tests`) and
            `ci/team-ci-check.yml` (`team-check` + `review-gate`; triggers include `edited` and `runs-on` resolves
            `${{ vars.TEAM_CI_LIGHT_RUNNER || vars.TEAM_CI_RUNNER || 'ubuntu-latest' }}`). Code pushes still run two jobs
            total; body edits drop from two jobs to one.
            (2) Defer `ci_tests` when `pull_request.draft` is `true`, tagging the check-run via the Checks annotation
            `::notice title=team-ci-scope::draft-deferred`. Neither `team-ci.yml` (on `ready_for_review` or later commits)
            nor `team-ci-default.yml` (on merge) reuses a `draft-deferred` check-run, and `check.py --task` Check 10 refuses
            `verdict: pass` while `isDraft` is `true`.
            (3) Add optional `config_tests` in `team/project.json`: when configured, pull requests whose diff against the
            default branch touches only non-executable files under `paths.configs` (and non-code records/documentation) run
            `config_tests` instead of `ci_tests`, tagged `::notice title=team-ci-scope::config-only` so any code or script
            change forces the full `ci_tests` suite.
Changes:    ci/team-ci.yml, ci/team-ci-check.yml, ci/team-ci-default.yml, templates/project.json, tools/teamlib.py,
            tools/check.py, docs/task-workflow.md (`_ZH.md`), docs/deployment.md (`_ZH.md`), docs/DESIGN.md (`_ZH.md`)
Not taken:  job-level `if: !github.event.pull_request.draft` on `tests` (GitHub marks a skipped required job as passed, `D-48`);
            hardcoding `ubuntu-latest` on `team-check` without `TEAM_CI_LIGHT_RUNNER` fallback (private repositories pay for
            hosted minutes beyond plan allowance); reusing a draft-deferred `tests` run after `gh pr ready`
Evidence:   ci/{team-ci.yml,team-ci-check.yml,team-ci-default.yml}; tests/ci/test_team_ci.py; tests/deploy/test_deploy.py;
            tests/tools/test_check_task.py
```

```
D-75 · 2026-12-24 · The team's boundary, Phase 1: hardened identity, one holder for each role, and guarded deliveries · class 3 · decided by the author
Trigger:    using the team for a part of a project held the ordinary work in the same repository as well. Reading the code
            showed on the way: a released session could still push and send; a marker cut short let its session pass as an
            outsider; and a task that was not reviewed merged under a branch name that no task has
Decision:   the author approved three principles. The team is installed and versioned outside the project, and only a
            session that is chosen for it loads it. Independent review is mandatory for the team's own work, and no rule
            for the project's other merges. Checks of scientific integrity are optional parts of their own, which a project
            takes or leaves. Decision 6 of the design (`docs/DESIGN.md`, Section 9.4) holds until the first of them is
            built. How that is done, and in which steps, is proposed and not decided: a plugin, the way over from the
            tracked files, the project's own CI. The author approved Phase 1, which hardens what is there and moves nothing:
            (1) one reading of the plugin's names and the bare ones; markers that are whole or not there; a damaged marker
            allows nothing. (2) `tools/slots.py`: one session holds a role on a task, on both hosts; a released session does
            not come back. (3) `tools/delivery.py` and `tools/deliver.py`: every merge of the team is checked, made at one
            commit without `--auto`, and compared with what landed; a ticket binds it to the session, the slot, the pull
            request and the commit. (4) A task that was merged by hand is uncertified, and what rests on it waits.
            After an independent review of Phase 1 the author approved four corrections: the newest run of a check decides,
            and what landed is judged by its files; the guards read `gh` and `git` as these programs do, and a task does
            not begin on uncertified work; only the author frees the Coordinator's role, after `/clear` as well; the page
            and the hooks accept in one way, and the Coordinator is reminded to log what was accepted
Changes:    tools/{slots,delivery,deliver,teamlib,authorlib,check,role,deploy,selfupdate}.py, hooks/*.py, status/server/,
            author/skills/team-deploy/, agents/coordinator.md, skills/{team-coordinate,team-protocol,team-mode,team-approve}/,
            templates/project.json, docs/session-bus.md (`_ZH.md`), docs/task-workflow.md (`_ZH.md`), docs/deployment.md
            (`_ZH.md`), docs/commands-and-modes.md, docs/dependencies.md
Not taken:  records of assignments, runs or enrolment beside the slot; a branch of its own for the team's state; tasks without
            a stage; holding ordinary pull requests by the team's records; a lock that is held while a session starts;
            asking for GitHub's `mergeable`, which it works out later: the delivery computes the merge itself
Evidence:   tests/tools/{test_slots.py,test_delivery.py,test_delivery_rules.py,test_certification.py};
            tests/hooks/test_names_and_markers.py; tests/ci/test_three_files.py; docs/dependencies.md, rows 91 and 92
```

```
D-76 · 2026-12-24 · The team's boundary, Phase 2: the team as a plugin, and checks that the project owns · class 3 · decided by the author
Trigger:    the first principle of D-75: the team is installed and versioned outside the project, and only a session that is
            chosen for it loads it. After the independent review of Phase 1 the author ordered Phase 2, in six parts
Decision:   (1) this repository is the plugin `eet`: manifest, `hooks/hooks.json`, `bin/eet`; one text of the roles and skills,
            which `deploy.py` turns into the words of a project that holds the files. (2) A release has a folder that is
            never changed; a link says which one a project uses, and moves only while nobody holds a role; every hook
            compares the loaded release with the marker's; a release is taken away by hand alone; one release of the
            server on a computer; `record_format` numbers the form of the records. (3) The launchers and the SDK give the
            plugin, the agent and `--settings` on every start and resume, and an ordinary session nothing; no agent starts
            or stops the host. (4) In the app `cwd` needs `preset`, agent teams are refused, and a role counts once it holds
            its slot. (5) `templates/project-ci/`: written once, the project's own, one form for every project; a rule that
            is not configured does nothing, and a configuration that is not understood fails. (6) A session with the
            plugin that never had a role is told so once and is held by nothing but the rule on typed commands; beside a
            project's own copy of the team the plugin takes nothing up
Changes:    .claude-plugin/, bin/, hooks/, agents/, skills/, tools/{teamlib,slots,installed,deploy,selfupdate,role,bus,check,
            delivery}.py, status/server/, templates/project-ci/, scripts/verify_plugin_cli.py, docs/plugin.md,
            docs/project-ci.md, docs/session-bus.md (`_ZH.md`), docs/deployment.md (`_ZH.md`), docs/DESIGN.md (`_ZH.md`),
            docs/dependencies.md
Not taken:  lifting the rules on ordinary sessions in a project that holds the team's files: it is moved over first, in a
            later phase; holding an ordinary session to the sealed paths by a hook: the project's deny rules do that; a
            plugin loaded from the clone that an update moves
Evidence:   tests/plugin/; tests/templates/test_project_ci.py; scripts/verify_plugin_cli.py with Claude Code 2.1.355. The
            desktop app was not tried: what it does with an environment was read from it
```

```
D-77 · 2026-12-25 · The team's boundary, Phase 2 after its review: whose call it is, and what a list of checksums is for · class 3 · decided by the author
Trigger:    the independent review of D-76 found twelve faults, and the trials of them two more: a session's shell that went to a
            folder outside left the command guard behind, and a hook that was run by hand with a made-up input did what the
            author alone may order. Both are in projects that hold the team's files as well
Decision:   (1) A call is judged by the project that knows the session: the one it stands in, or the one it was started in. A
            session that was started as `eet:<role>` is none of the author's own, and reads until it has set the role. (2) No
            session runs a hook of the team by hand, nor what updates, installs or removes the team. (1) and (2) hold in every
            project. (3) `eet role set` is a call of its own. (4) The server goes by the slot where a marker is missing.
            (5) An installed release is whole, and closed for writing. (6) An output is judged where what vouches for it changed.
            (7) A line of a list of checksums is checked when it is written, and not when a file in git that it names changes
            later: it says what was there at that time. What must stay is kept by `archive.paths`. A bare name in a list is a
            file beside it
Changes:    hooks/, tools/{slots,teamlib,installed,deploy}.py, status/server/{team_plugin,terminal_ui,build}.py,
            templates/project-ci/, scripts/verify_plugin_cli.py, docs/plugin.md, docs/project-ci.md, docs/protection.md
            (`_ZH.md`), docs/DESIGN.md (`_ZH.md`), docs/deployment.md (`_ZH.md`), docs/dependencies.md
Not taken:  comparing every list with the files in git at each pull request: it asks for old evidence to be rewritten, and a
            change on purpose rewrites the line as well; judging a list that was only moved
Evidence:   tests/plugin/; tests/hooks/test_command_guard.py; tests/templates/test_project_ci.py; docs/dependencies.md, row 95;
            scripts/verify_plugin_cli.py with Claude Code 2.1.355. A session of the app that was not started as an agent of the
            plugin, and has not set its role, is held by the project's deny rules alone
```

```
D-78 · 2026-12-25 · The team's boundary, Phase 2 after the trial in the app: one worktree for each session · class 3 · decided by the author
Trigger:    the author ran Phase 2 in the desktop app with a throwaway project. 22 of 23 points held. The app refused `preset`
            beside `cwd`, which the guard had asked for. A role that was started with `use_worktree: true` landed in the
            Coordinator's worktree, and the team gave it its role there: only role and task were compared
Found:      the app makes a worktree from the project's main folder, and only where that folder is trusted. The author had
            trusted the worktree of `records` alone. The app asks nothing then, and tells the calling session afterwards
Decision:   (1) two sessions that hold a slot never stand in one worktree, whatever their roles are. One whose session has ended
            still counts, and only its own role on its own task goes on there. A holder stays in its worktree.
            (2) A role is started without `cwd`, always, and needs no `preset`: it has the environment of the session that
            starts it.
            (3) The main folder is trusted in the app first: `deploy.py setup` says so
Changes:    tools/{slots,deploy}.py, hooks/session_guard.py, status/server/sdk_runtime.py, skills/, docs/plugin.md,
            docs/session-bus.md (`_ZH.md`), docs/task-workflow.md (`_ZH.md`), docs/dependencies.md
Not taken:  a hook that reads the app's list of trusted folders before a start: the list is Claude Code's own file, and (1) holds
            without it
Evidence:   tests/tools/test_slots.py; tests/plugin/test_desktop.py; docs/dependencies.md, rows 96 and 97
```

```
D-79 · 2026-12-25 · The team's boundary, Phase 3: a bridge for a project that holds the team's files · class 3 · decided by the author
Trigger:    0.26.0 is published, and a project that holds the team's files has no way to the plugin. Its ordinary sessions go on
            being held by the team, and its ordinary pull requests by faults in the team's records
Decision:   (1) `deploy.py bridge`: one pull request takes the agents, skills, hooks, settings, tools and the block in CLAUDE.md
            out. The three files that GitHub's checks take, and the workflows, stay until the project has checks of its own. The
            deny rules on the sealed paths become the project's. The lock says `bridge`, and such a project is one of the
            plugin's in everything. (2) `review-gate` says `failure` where the check tool is missing, breaks or gives no answer;
            before, a missing tool passed. What a pull request brings runs only at the first deployment, where nothing of
            the team is merged. (3) On a pull request that changes nothing of the team's, faults in the team's records only
            warn, and so do results that it does not touch. (4) Merges are looked at from the bridge on, where there was no
            delivery before
Changes:    tools/{deploy,teamlib,installed,selfupdate,delivery,check}.py, hooks/command_guard.py, ci/team-ci-check.yml,
            docs/plugin.md, docs/deployment.md (`_ZH.md`), docs/task-workflow.md (`_ZH.md`)
Not taken:  taking the code owners out where the team has an account of its own: no hook takes the place of what GitHub holds;
            an open door for a pull request that repairs a missing check tool: the author takes the required checks off for it;
            warnings on a pull request that changes a record as well
Evidence:   tests/plugin/test_bridge.py, with a project that 0.24.0 itself wrote and judged; tests/ci/test_team_ci.py. No real
            project was brought over yet
```

```
D-80 · 2026-12-26 · The team's boundary, Phases 4 and 5: the plugin is the only way, and a project holds none of the team's files · class 3 · decided by the author
Trigger:    the one project in use went over the bridge with 0.27.0, runs its own checks in GitHub, and has a pull request that
            takes the last of the team's files out. What wrote, checked and renewed such files in a project serves nobody any more
Decision:   (1) The team reaches a project as the plugin alone. This changes decision 6 of the design, of 28 Nov 2026: a copy with
            a lock. (2) GitHub runs the project's own checks, `project-tests` and `project-integrity`. That a task was passed is
            asked by the delivery, and by nothing in GitHub. (3) `deploy.py` has `setup`, `switch` and `status`. A project that
            still holds the files goes over with 0.27.1. (4) Check 8 says that the project holds none of the team's own files.
            (5) A record stays as it was written. Where it names a file of the team's as an input, check 7 takes the name as good
            if the file was there in the commit that changed the record last. A record that is written or changed later is not
            excused.
            (6) 0.28.0 is the one release of Phase 5
Changes:    ci/ and author/skills/team-deploy/ are gone, with the settings fragment and the two blocks in templates/; tools/, hooks/,
            status/, skills/, agents/, templates/project.json, docs/ (`_ZH.md`)
Not taken:  changing the old briefs: they are records of what was given. Naming the old files in a list of exceptions of the
            project: git knows already whether they were there. Keeping `bridge` and `remove` for a project that has not gone
            over: 0.27.1 has them, and stays installed as it is
Evidence:   the project in use, before and after its pull request: 11 of 11 checks; tests/deploy/, tests/plugin/, tests/tools/;
            scripts/verify_plugin_cli.py
```

```
D-81 · 2026-12-26 · Testing and the review of code share five questions, cost at real size among them (issues 162 and 140) · class 3 · decided by the author
Trigger:    in the project in use, slow code passed review again and again, and the author found it, not a role. The lists for
            testing and for review asked almost only whether numbers are right on a small case. `S7-T44`'s review named both causes
            of a slowdown and left the fix optional. Four code tasks passed with a `to fix` open, since nothing said what that
            weight does
Decision:   (1) The Developer and the Reviewer work from the same five questions: is it right, does it fit together, does it work
            at real size, does it fail safely, is it worth keeping? The nine rows of the code configuration become these five and
            the checks that a diff triggers.
            (2) On a code task a routine command may rest on green CI or on the output that the report quotes. What decides a
            number, a held-out guard or the cost of a hot path the Reviewer checks itself. The light pass runs nothing, also
            where a brief asks for a run of the Reviewer's, and is not for a change of a hot path's cost.
            (3) Unrequested or duplicated code, a key test that cannot fail, and avoidable cost that grows with the problem size
            are `to fix`. Style is a `note`. A cost finding stays `to fix` when outputs agree, when the estimate is longer, when
            its fix lies outside `May write`, and when the Reviewer's run did not reach it.
            (4) On a code task a `to fix` is closed before the pass, or its fix lies outside `May write` and in a named task that
            lands before the next large batch. `eet check --task` refuses a pass otherwise (check 9), and on any task an open
            `blocks` or a weight that cannot be read. A finding of an earlier review that no entry of `Earlier findings` closes
            or carries counts as open. The project's checks do not ask this, so records from before stay as they are. The other
            four configurations stay as they are: mathematics alone had over 80 such findings, and three rounds would not hold
            them.
            (5) Tests may be retired within the limits of `reference/handover.md`, each listed in the report.
            (6) The first heavy job of a batch is the pilot
Corrects:   D-73 and `docs/workflow-slimming.md` said that `S2-T7`'s review caught a wrong voltage-unbalance formula. That review
            (F3) says "No number is wrong today": the code was right, and no test could have told it from the wrong formula
Changes:    skills/team-review-code/, skills/team-protocol/, skills/team-coordinate/,
            agents/{coordinator,developer,reviewer,experimenter}.md, tools/check.py, docs/{checking-protocol,DESIGN,task-workflow,
            workflow-slimming}.md (`_ZH.md`); the skill `research-engineering-code` 0.5.0, in its own repository
Not taken:  a new role, record file or round; limits of time in CI, since times change with the machine; a benchmark for every
            pull request; tiers of review (issue 150)
Evidence:   issue 162; tests/skills/{test_team_review.py,test_one_rule_in_two_places.py}; the replay, in the pull request
```
