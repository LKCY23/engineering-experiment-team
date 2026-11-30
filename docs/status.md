# The status tool

> **Version 0.1, 1 Dec 2026. Built in part, on the author's decisions. AI-drafted by Claude.**
> One page that shows the author what waits for them, how far each project's plan is, and what each role's session does right now (`docs/decision-log.md`, D-47).
> Section 10 says what is built and what is not. Written in English only.

## 1. What it is for

| Question of the author | Where the page answers it |
|---|---|
| What needs me? | The inbox: pull requests to merge or approve, and sessions that wait for an answer, across all projects |
| Where does the project stand? | The plan's stages, and a board of the tasks of one stage |
| Who is doing what right now? | The roles: each role's session, its task and its last message |
| What happened? | The activity of a project, newest first |

It joins two kinds of state. The work state lies in the team's records and on GitHub. The live state of a session lies only inside Claude Code, on the computer that runs it.

| Decided by the author | |
|---|---|
| Read-only | The page shows and links; it merges nothing, approves nothing and sends nothing to a session |
| Private | It runs on the author's computer. The phone reaches it over a private network; no service is used |
| Several projects | One page for every project the author turned the tool on for, each with its own team |
| The team's sessions only | A session that set no role is not shown |
| Off until turned on | Nothing is recorded in a project until the author adds it |
| The whole last message | Of each session the newest last message is kept whole, and no earlier one |

## 2. The parts

```
 role sessions ──hooks──▶ recorder ──▶ events file ───────────┐
 (desktop app, terminal)                (in the git folder)    │
                                                               ▼
 board, task folders, role markers, worker records ───────▶ builder ──▶ status record (JSON)
 GitHub: pull requests, checks, labels ───────────────────────▲              │
                                                                             ├──▶ text, in a terminal
                                                                             └──▶ server ──▶ page
```

| Part | Where | What it is |
|---|---|---|
| Recorder | `hooks/status_recorder.py`, deployed into every project | A hook that writes down what a session does. Python's standard library only |
| Builder | `status/server/events.py`, `status/server/build.py` | Reads the recorder's lines and the team's records, and makes the status record |
| Server | `status/server/web.py` | Python's own HTTP server, on `127.0.0.1` only, with two kinds of answer: the record, and the files of the page |
| Page | `status/ui/` | A web app in TypeScript with React, Tailwind and shadcn/ui. Its look is fixed in `status/ui/DESIGN.md` |

The recorder is the only part a project receives. The builder, the server and the page are an app in the team's repository and run from there, so one copy serves every project.

## 3. The recorder

At ten events of a session it appends one line of JSON to `<the project's git folder>/team-status/events.jsonl`. Every worktree of a project shares that folder, as it shares the role markers, and nothing in it is ever committed.

| Event | What it tells | Kept from it |
|---|---|---|
| SessionStart | A session exists | how it started |
| UserPromptSubmit | A turn began. It also fires when a background task wakes the session | the session's title, where it has one. No text of the prompt |
| PostToolBatch | The session is still working | nothing |
| PermissionRequest | The session asks for a permission | the tool's name, and not what the tool was asked to do |
| Notification | The session waits, or tells something | its kind and its one line |
| Stop | The turn ended | the first line of the last message in the events file; the whole message in `team-status/last/<session id>.txt`, written over at every turn |
| StopFailure | The turn ended in an error | nothing |
| SubagentStart, SubagentStop | A worker started or ended | the worker's id and kind |
| SessionEnd | The session is gone | the reason |

| Rule | Why |
|---|---|
| It writes only where the folder `team-status` exists | That folder is made when the author adds the project; until then the tool is off |
| One line of at most 3,500 bytes, appended | Two sessions that write at the same moment do not mix their lines |
| It runs in the background, refuses nothing, and ends with success whatever happens | A session never feels it |
| A last message is cut at 64 kB | |

## 4. From events to a session's state

| State | Entered when |
|---|---|
| working | a turn began, or a heartbeat came; or the turn ended and a worker of the session still runs |
| waiting | a permission request of the session or of a worker of its; or a notification that the session needs a permission or an answer. The next event of any other kind ends it |
| idle | the turn ended, and no worker of the session runs |
| failed | the turn ended in an error |
| ended | the session ended. It is shown for a day |
| stale | it was working, and nothing came for 15 minutes. A session that crashed sends no end |

A session is joined to its role and task by the role marker that `role.py set` wrote for it. Its workers are the writing workers of the worker records that have not ended, and the reading workers whose start came and whose end did not.

## 5. The record

`build.project_record` makes one record per project, and the server sends them together at `/status.json`. The record's form has a number, `v`; the page refuses a form it does not know and says so.

| Field | From |
|---|---|
| `stages` | The headings `Stage <n>: <title>` of the plan, and the board: a stage is closed when every task of it is merged, closed or dropped, open when it has other tasks, and ahead when it has none |
| `tasks` | The board, as the branch that changed it last has it: the Coordinator's `records` or the default branch. For a task in work, its folder on its branch counts before the board: the state, who holds the branch, the round |
| `tasks[].pr`, `checks` | GitHub, through one `gh pr list` call that the server keeps for 60 seconds |
| `waiting` | Open pull requests that CI labelled `needs-author`, as "approve" where the records pull request's occasion is a task list or the close of a stage and as "merge" otherwise; and sessions in the state waiting |
| `roles` | For each role, its newest session that is not long ended, with its state, its task, its whole last message and its workers |
| `events` | What the recorder saw that is worth a line: a start, a question, the first line of what a role said, a worker |
| `problems` | What could not be read, such as GitHub not answering. The rest is shown all the same |

A local branch counts before the remote's copy of it: the sessions work in worktrees of the same repository, so the server sees their commits before they are pushed, and it never fetches.

## 6. The commands

Run in the team's repository.

```
uv run python -m status.server add <project folder>      turn the tool on for a project, and put it on the list
uv run python -m status.server forget <project folder>   take it off the list; what was recorded stays
uv run python -m status.server list                      the projects on the list
uv run python -m status.server text [<project folder>]   the status as text
uv run python -m status.server build [<project folder>]  the status record, as JSON
uv run python -m status.server serve [--port 8765]       the page; prints its address
```

The list of projects and the secret of the page's address are kept in `~/.claude/team-status/`, outside every project. `serve` answers from `status/ui/dist`, which `pnpm --dir status/ui build` makes and git does not keep.

## 7. The server

| Point | |
|---|---|
| Where it listens | `127.0.0.1` only |
| What it answers | `GET /status.json`, and the files of the page; an address it does not know gets the page, which finds its own screen. Nothing else: there is no request that changes anything |
| The secret | The address `serve` prints ends in `?k=<secret>`. The first answer puts the secret into a cookie, and the page takes it out of the address. Without it the server answers 403 |
| How fresh | A record is rebuilt at most every 2 seconds; GitHub is asked at most every 60 seconds for each project |
| A project that cannot be read | Is named with the reason, and the others are shown |

## 8. The page

| Screen | Address | Content |
|---|---|---|
| Inbox | `/` | What needs the author, grouped by project, each with its one action: open the pull request, or copy the session's name |
| All projects | `/all` | Each project's stages as a bar, its current stage, and how many sessions work, are idle or need the author |
| Board | `/p/<project>` | The plan's stages; what needs the author; the tasks of the chosen stage in four columns, each card with what its role's session does now |
| Roles | `/p/<project>/roles` | One lane per role: its state, its task with pull request and checks, the end of its last message |
| Activity | `/p/<project>/activity` | What happened, newest first |

A role or a task opens in a panel beside the list. The page asks the server every 5 seconds, and says when the server has not answered for 15. With `?sample` in the address it shows invented data and asks no server.

## 9. Privacy and safety

| Point | |
|---|---|
| What is stored | Times, session ids, states, a tool's name at a permission request, a notification's one line, and each session's newest last message. No prompt, and no earlier message |
| Where | In the project's git folder on the author's computer. Never committed, never sent |
| A role that writes false events | Possible, and harmless to the work: no role, guard or check reads the status. It could only mislead the author, as a false report could |
| Turning it off | `forget` takes the project off the page. Removing the folder `team-status` stops the recorder |

## 10. What is built, and what is not

| Step | State on 1 Dec 2026 |
|---|---|
| A try of the events in the desktop app | Done: `docs/dependencies.md`, entry 72 |
| The recorder, the builder, the server, the text form, with their tests | Built |
| The page | Built, and seen against the fixture and a throwaway project with one real session recorded. It has one test of its record and none of its screens |
| The phone, over a private network | Not built. The server stays on `127.0.0.1`; a private-network app is to carry that one port to the author's phone |
| A trial with a live session | Done in a throwaway project, with one role session of the desktop app: it asked for a permission, worked, started a worker, ended its turn while the worker ran, and asked again. The page followed each within seconds. Not yet done in a project with a whole team at work |
| Open change requests in the inbox | Not built: a change request has no state the tool can read yet |
