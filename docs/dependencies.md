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
| 26 | The tools that change files are `Edit`, `Write` and `NotebookEdit`; for `Edit`, `Write` and `Read` the input's `file_path` is absolute | Write guard; sealed guard | Hooks reference | Confirmed, 28 Nov 2026. The input field of `NotebookEdit` is not on the page: to confirm, before P2-3 |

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

## 5. Python

| # | What the team relies on | Used by | Source | Status |
|---|---|---|---|---|
| 25 | The `python3` that a session finds, in the desktop app too, is 3.12 or later | Every hook and tool | — | For the trial (implementation plan, Section 8) |
