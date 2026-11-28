# What the team relies on

Every field, hook event and behaviour of Claude Code and of GitHub that the team's files depend on, with where it was read and when it was last confirmed (`docs/maintenance.md`, Sections 7 and 8). A work package confirms its entries before it writes the first file that depends on them (`docs/implementation-plan.md`, Section 3).

The status of an entry is one of three:

| Status | Meaning |
|---|---|
| Confirmed | Read word for word in the documentation on the date given |
| To confirm | Read earlier, or only in a summary of the page. The package named confirms it before it builds on it |
| For the trial | The documentation does not settle it. The trial tries it (P4-4), and its design names a fallback |

## 1. Hooks

| # | What the team relies on | Used by | Source | Status |
|---|---|---|---|---|
| 1 | Every hook receives one JSON object on standard input, with `session_id`, `transcript_path`, `cwd`, `permission_mode` and `hook_event_name` | Every hook; the role markers | Hooks reference | Confirmed, 28 Nov 2026 |
| 2 | Inside a subagent, the input also carries `agent_id` and `agent_type` | Write guard; lessons hook | Hooks reference | Confirmed, 28 Nov 2026 |
| 3 | For a custom subagent, `agent_type` is the `name` of its role file, not the file's name | Write guard; lessons hook | Hooks reference | Confirmed, 28 Nov 2026 |
| 4 | A PreToolUse hook for `Bash` receives the whole command in `tool_input.command` | Command guard; sealed guard | Hooks reference | Confirmed, 28 Nov 2026 |
| 5 | A PreToolUse hook refuses a tool call by exiting with code 2, and its standard error reaches Claude. Any other exit code but 0, and a crash, let the call through | Every guard | Hooks reference | Confirmed, 28 Nov 2026 |
| 6 | What a SessionStart hook prints to standard output is added to the context | Lessons hook | Hooks reference | Confirmed, 28 Nov 2026 |
| 7 | The matcher of SessionStart takes the sources `startup`, `resume`, `clear`, `compact` and `fork` | Settings fragment | Hooks reference | Confirmed, 28 Nov 2026 |
| 8 | A SubagentStart hook adds text to the subagent with `hookSpecificOutput.additionalContext`, takes a matcher on the agent's type, and cannot stop the subagent | Lessons hook | Hooks reference | Confirmed, 28 Nov 2026 |
| 9 | `CLAUDE_PROJECT_DIR` is set for a hook's command | Settings fragment | Hooks reference | Confirmed, 28 Nov 2026 |
| 10 | The form of a hook entry in the settings: the event, a `matcher`, and `hooks` with `type` and `command`. A matcher of letters and `\|` only is a list of exact tool names | Settings fragment | Hooks reference | Confirmed, 28 Nov 2026 |
| 11 | Hooks of a project's settings run inside subagents and in sessions that work in a worktree | Every guard | — | For the trial (design, Section 13, item 2) |
| 12 | A session keeps its `session_id` after compaction and after it is resumed | The role markers | — | For the trial (design, Section 13, item 13) |
| 13 | In sessions of the desktop app, hook output reaches the context, and SessionStart runs after compaction | Lessons hook | — | For the trial (learning design, Section 10, item 4) |
| 26 | The tools that change files are `Edit`, `Write` and `NotebookEdit`; for `Edit`, `Write` and `Read` the input's `file_path` is absolute | Write guard; sealed guard | Hooks reference | Confirmed, 28 Nov 2026. The input field of `NotebookEdit`, `notebook_path`, is not on the page: it was read from the tool's own definition in a session of Claude Code 2.1.330, and the write guard reads it |

## 2. Settings and memory

| # | What the team relies on | Used by | Source | Status |
|---|---|---|---|---|
| 14 | `autoMemoryEnabled` may be set in a project's `.claude/settings.json`, and `false` turns auto memory off for that project | Settings fragment | Settings reference; memory page | Confirmed, 28 Nov 2026 |
| 15 | With auto memory off, Claude neither reads nor writes the memory folder | Learning design, Section 9 | Settings reference | To confirm, before P1-7 |
| 16 | The `memory` field of a role file has no effect while auto memory is off | Role files | Subagents page | To confirm, before P1-6 |
| 17 | `CLAUDE.md` and memory are context and are not enforced; a PreToolUse hook is the documented way to block an action | The guards, as a principle | Memory page | Confirmed, 28 Nov 2026 |

## 3. Role files, skills, models

| # | What the team relies on | Used by | Source | Status |
|---|---|---|---|---|
| 18 | The header fields of a role file: `name` and `description` are required; `tools`, `model`, `effort` and `skills` are among the optional ones; a name may not start with `-`, contain `:` or exceed 256 characters | Role files | Subagents page | Confirmed, 28 Nov 2026 |
| 19 | A skill is a folder with `SKILL.md`, whose header may give `name` and `description`; its other files are read only when `SKILL.md` points to them; `SKILL.md` stays under 500 lines | Every skill | Skills page | Confirmed, 28 Nov 2026 |
| 20 | The aliases of the models, the effort levels, and the order in which Claude Code chooses between them | Models design, Sections 2 and 3 | Model configuration pages | To confirm, before P1-6 |
| 21 | A session started from the desktop app is not bound to a role file | Design, Section 4.2 | Observed in the app | For the trial (design, Section 13, item 7) |
| 22 | The tool that starts a subagent accepts a model, and an effort where the tool has that setting | Models design, Section 3 | Observed in the app | For the trial (models design, Section 8) |
| 27 | The `skills` field of a role file puts the whole content of those skills into a subagent of that role at its start | Role files | Subagents page; skills page | Confirmed, 28 Nov 2026 |

## 4. GitHub

| # | What the team relies on | Used by | Source | Status |
|---|---|---|---|---|
| 23 | On a private repository of a personal account: draft pull requests, auto-merge, required checks, and review by code owners | Task workflow, Section 13 | GitHub documentation | For the trial (task workflow, Section 13.7) |
| 24 | `gh pr create --draft`, `gh pr merge --auto --squash`, `gh pr ready` and `gh issue create --body-file -` | Task workflow; maintenance design | GitHub CLI manual | To confirm, before P2-5 |
| 28 | A workflow started by `pull_request` runs by default for `opened`, `synchronize` and `reopened`; `edited` and `ready_for_review` are activity types too. For this event `GITHUB_SHA` is the merge commit, and the head commit is `github.event.pull_request.head.sha` | Project CI workflow | GitHub documentation, "Events that trigger workflows" | Confirmed, 28 Nov 2026 |
| 29 | `actions/checkout` with `ref` set to the head commit checks that commit out, detached; `fetch-depth: 0` fetches "all history for all branches and tags"; an empty `ref` gives the commit of the event | Project CI workflow; this repository's workflow | README of `actions/checkout` | Confirmed, 28 Nov 2026. The README's current release is v7; both workflows use v4, which ran on GitHub on 27 Nov 2026 |
| 30 | `gh pr comment` takes `--edit-last` with `--create-if-none`, and `--body-file` | Project CI workflow, the gate | GitHub CLI manual | Confirmed, 28 Nov 2026 |
| 31 | On GitHub's runner: `gh` is installed and signs in with `GH_TOKEN` set to `github.token`; the job's permissions `issues: write` and `pull-requests: write` allow a label and a comment; the runner's `python3` is 3.12 or later; the event file holds the pull request's title and body; `GITHUB_HEAD_REF` holds its branch | Project CI workflow | — | For the trial (P4-2) |
| 32 | A required check is matched by the name of the job, and `concurrency` with `cancel-in-progress` leaves the newest run of a pull request as the one that counts | Project CI workflow | — | For the trial (P4-2) |

## 4a. Claude Code's sandbox and permission rules

| # | What the team relies on | Used by | Source | Status |
|---|---|---|---|---|
| 33 | `sandbox.enabled` turns on a sandbox for shell commands on macOS, Linux and WSL2, enforced by the operating system; it "covers shell commands only", and Claude's file tools, MCP servers and hooks run outside it | Deployment script | Sandboxing page | Confirmed, 28 Nov 2026 |
| 34 | `sandbox.filesystem.denyRead` and `denyWrite` close paths to a sandboxed command whatever its text, and `allowWrite` opens a folder outside the project. Tried with Claude Code 2.1.330 on macOS: a Python one-liner and a link made on the spot could not read a closed file; a Python one-liner could not write one; `./` paths are taken from the project's folder | Deployment script | Sandboxing page; trial in a scratch folder | Confirmed, 28 Nov 2026 |
| 35 | `sandbox.allowUnsandboxedCommands: false` keeps a blocked command from being run again outside the sandbox | Deployment script | Sandboxing page | Confirmed, 28 Nov 2026 |
| 36 | `sandbox.network.allowedDomains` lets commands reach the listed hosts; another host was refused in the trial. On macOS `gh` fails inside the sandbox on a certificate error; with `sandbox.enableWeakerNetworkIsolation` it works, in a pipe too. Listing `gh *` under `excludedCommands` works only for `gh` as a plain command, not in a pipe or a chain | Deployment script; the project map's `sandbox` | Sandboxing page; trial in a scratch folder | Confirmed, 28 Nov 2026. What the setting weakens was read only in the settings index |
| 37 | `Read(...)` and `Edit(...)` deny rules hold against Claude's file tools, and are evaluated before every allow rule; an allow rule cannot open what a deny rule closes. Tried: the Read and the Edit tool were both refused | Deployment script | Permissions page; trial in a scratch folder | Confirmed, 28 Nov 2026 |
| 38 | A file in git's history is readable through git with the sandbox on: `git show HEAD:<sealed file>` printed it in the trial | Deployment design, Section 6: held-out data stays out of git | Trial in a scratch folder | Confirmed, 28 Nov 2026 |
| 39 | Under the sandbox, in sessions of the desktop app and in subagents: a role can commit, merge the default branch, make a worker's or a launch worktree, push, and run the project's tools, with `sandbox.write` and `sandbox.domains` filled in. A commit in a worktree and `git ls-remote` over https worked in the scratch trial; the rest is untried | Task workflow | — | For the trial (P4-2 and P4-3) |
| 40 | In a session started with `claude -p` (Claude Code 2.1.330, macOS), in a project that `deploy.py install` had just written: the team's hooks ran and the sealed guard refused a command; the deny rules refused the Read and the Edit tool; the sandbox refused a Python one-liner that wrote the map and one that wrote a guard script; an ordinary file was written; and `check.py` ran inside the sandbox | Every guard; deployment script | Trial in a scratch project, 28 Nov 2026 | Confirmed for a command-line session. The desktop app and subagents: for the trial (entries 11 to 13, 39) |

## 5. Python

| # | What the team relies on | Used by | Source | Status |
|---|---|---|---|---|
| 25 | The `python3` that a session finds, in the desktop app too, is 3.12 or later | Every hook and tool | — | For the trial (implementation plan, Section 8) |
| 41 | The shell of a Claude Code session sets `PYTHONDONTWRITEBYTECODE=1`, so a tool run there writes no compiled file; a terminal of the author's does not set it. Whether a hook's process has it was not looked at | Every hook and tool: they set `sys.dont_write_bytecode` themselves, so nothing depends on the variable | Observed in a session of Claude Code 2.1.330, macOS, 28 Nov 2026: the variable is in the session's shell and in none of the profile files | Observed, not documented. The team's files no longer depend on it |
| 42 | A pull request that deletes a workflow file gets no run of that workflow, so required checks that the workflow reports never arrive | Deployment design, Section 7: before a removal is merged, the author takes `tests` and `team-check` off the required checks | Not read in the documentation, and not tried | To confirm, before the first removal from a project with required checks |
| 43 | Under the sandbox a session cannot write the repository's `.git/config`, even where `sandbox.write` lists the `.git` folder. `git push -u` pushes, prints "could not lock config file … Operation not permitted", and exits 0 with no upstream; `git switch -c <b> origin/<x>` exits 1 and leaves the session on the branch it was on; `git branch -d` deletes the branch with a warning; a push or pull that names its remote and branch works | Protocol: every push and pull (D-18) | Request TR-1 of the fixture experiment, 28 Nov 2026; tried again in a `claude -p` session with the sandbox on, Claude Code 2.1.330, macOS, 28 Nov 2026 | Observed, not documented |
| 44 | Under the sandbox a session cannot create or remove a worktree: `git worktree add` fails with "could not create directory of '<repository>/.git/worktrees/<name>': Operation not permitted", and `git worktree remove` deletes the worktree's files, then fails to delete its folder under `.git/worktrees`, which leaves it "prunable". Work inside a worktree that Claude Code made, a commit and a merge of the default branch included, works | Protocol: closing worktrees, step 4; the launch worktree of a run (task workflow, Section 10), which `check.py --launch` tells the Experimenter to make with `git worktree add` | Tried in a `claude -p` session with the sandbox on, Claude Code 2.1.330, macOS, 28 Nov 2026 | Observed, not documented. A launch worktree is therefore made by Claude Code and detached by the session (D-19); `git switch --detach` in such a worktree worked in a sandboxed `claude -p` session, 28 Nov 2026 |
| 45 | Under the sandbox a session cannot write under `.claude/agents`, `.claude/hooks` or `.claude/skills`, a new file of the project's own included, even where neither the sandbox's `denyWrite` nor any deny rule names the path; `.claude/team/` and `.claude/` itself stay writable. A deny rule `Edit(<path>)` is applied to sandboxed shell commands as well. So `git merge` and `git switch` fail on any team file there that changed: a merge stops with "unable to unlink old ... Operation not permitted", and a switch exits 0 and leaves the old files as local changes | Every update of the team: the maintainer brings it into open worktrees from outside the sandbox (D-20) | Request TR-3 of the fixture experiment, 28 Nov 2026; probed path by path in a `claude -p` session with the sandbox on, Claude Code 2.1.330, macOS | Observed, not documented |
