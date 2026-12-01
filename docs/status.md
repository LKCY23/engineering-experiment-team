# The status tool

> **Version 0.2, 1 Dec 2026. Built in part, on the author's decisions. AI-drafted by Claude.**
> One page that shows the author what waits for them, how far each project's plan is, and what each role's session does right now (`docs/decision-log.md`, D-49 to D-51 and D-58).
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
| On the author's computer | The server runs there and nowhere else. No outside service receives the status in a form it can read |
| As far as the author lets it reach | Three levels: this computer only; the local network too, which is the default; the author's own devices over a private network too. No level answers the open internet (Section 7) |
| Several projects | One page for every project the author turned the tool on for, each with its own team |
| The team's sessions only | A session that set no role is not shown |
| Off until turned on | Nothing is recorded in a project until the author adds it |
| In English or Chinese | The page switches between the two, on the computer and on the phone |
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
| Server | `status/server/web.py` | Python's own HTTP server, with two kinds of answer: the record, and the files of the page. It answers as far as the author lets it reach |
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
| `tasks[].pr`, `checks` | GitHub, through two `gh pr list` calls that the server keeps for 60 seconds: every open pull request with its checks and its text, and every pull request with its number and link |
| `waiting` | Open pull requests that CI labelled `needs-author`, as "approve" where the records pull request's occasion is a task list or the close of a stage and as "merge" otherwise; and sessions in the state waiting |
| `roles` | For each role, its newest session that is not long ended, with its state, its task, its whole last message and its workers |
| `events` | What the recorder saw that is worth a line: a start, a question, the first line of what a role said, a worker |
| `problems` | What could not be read, such as GitHub not answering. The rest is shown all the same |

What a session asks for (`asks`), what happened (`events[].code`) and what could not be read (`problems[].code`) are sent as codes beside their English words. The page words the codes in its language; the text form in a terminal uses the English words.

A local branch counts before the remote's copy of it: the sessions work in worktrees of the same repository, so the server sees their commits before they are pushed, and it never fetches.

## 6. The commands

Run in the team's repository.

```
uv run python -m status.server add <project folder>      turn the tool on for a project, and put it on the list
uv run python -m status.server forget <project folder>   take it off the list; what was recorded stays
uv run python -m status.server list                      the projects on the list
uv run python -m status.server text [<project folder>]   the status as text
uv run python -m status.server build [<project folder>]  the status record, as JSON
uv run python -m status.server serve [--port 8765] [--reach local|lan|public]
                                                         the page; prints its address for each way in
uv run python -m status.server start [--port …] [--reach …]
                                                         the same in the background; run again, it finds the page that runs
uv run python -m status.server stop                      end the page that runs in the background
```

The list of projects and the secret of the page's address are kept in `~/.claude/team-status/`, outside every project. `start` runs the server as a process of its own: it goes on when the terminal or the session is closed, and ends with the computer. What runs is kept in `server.json` beside the list, and what it said in `server.log`, which only the author's account can read. A page of another version is started again. `serve` answers from `status/ui/dist`, which `pnpm --dir status/ui build` makes and git does not keep.

**The author's command.** The same as one command, which the author types in any session of Claude Code. Inside a project of the team (0.10.0 or later) the project's hook carries it out, whatever the session's role, and connects that project; outside, the session does, and the folder is named (D-61):

```
/team-dashboard ["<project folder>"] [local | lan | public | stop | forget]
```

It connects the project that is named, starts the page in the background, and gives its addresses. The page and its program come from the installed copy of the team's release, with the page already built (`docs/deployment.md`, Section 8; D-63); the first use in a project fetches it. Outside a project the command is a link in the personal skills folder into that copy, `~/.local/share/engineering-experiment-team/author/skills/team-dashboard`, which the first `/team-update` or `/team-dashboard` in a project sets.

## 7. The server

| Point | |
|---|---|
| Whom it answers | As far as `--reach` says: the table below |
| What it answers | `GET /status.json`, and the files of the page; an address it does not know gets the page, which finds its own screen. Nothing else: there is no request that changes anything |
| The secret | The address `serve` prints ends in `?k=<secret>`. The first answer puts the secret into a cookie, and the page takes it out of the address. Without it the server answers 403 |
| How fresh | A record is rebuilt at most every 2 seconds; GitHub is asked at most every 60 seconds for each project |
| A project that cannot be read | Is named with the reason, and the others are shown |

**How far the server reaches.** Each level answers what the level before it answers, and one kind of address more.

| `--reach` | Whom the server answers | The page's address |
|---|---|---|
| `local` | This computer only. The server listens on `127.0.0.1` | `http://127.0.0.1:8765/?k=<secret>` |
| `lan`, the default | Devices on the same local network too | `http://<the computer's address on that network>:8765/?k=<secret>` |
| `public` | The author's own devices too, wherever they are, over a private network | `http://<the computer's address in the private network>:8765/?k=<secret>` |

| Rule | Why |
|---|---|
| At `lan` and `public` the server listens on every network of the computer, and answers a request only where the address it came from and the address it was sent to are of one allowed kind: of this computer, of a local network (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.0.0/16`), or of the private network (`100.64.0.0/10`) | A computer may also have an address of the open internet, as on some campus networks. A request over it is refused at every level |
| `public` does not mean open to everyone | The way over the internet exists only through the private network, which carries the traffic encrypted between the author's own devices |
| Beyond `local` the secret cannot be left out | `--no-token` with `lan` or `public` is refused |
| IPv4 only | One kind of address to judge. A browser that tries IPv6 first falls back |

**The phone, on the same local network.** Start `serve`, and open on the phone the address it prints after "On the local network". On this way the traffic is not encrypted: on a network shared with strangers, someone who listens can read the secret and the page. Where that matters, start with `--reach local`, or use the private network.

**The phone, from anywhere.** The private network is made by Tailscale, an app that the author installs on the computer and on the phone and signs in to with one account. Then:

```
uv run python -m status.server serve --reach public
```

and the phone opens the address printed after "Over the private network". Tailscale finds a way between the two devices through the routers in between and, where it finds no direct one, passes the encrypted traffic through relay servers of its own, which cannot read it. The author opens no port and runs no server for it. The same address works at home and away.

## 8. The page

| Screen | Address | Content |
|---|---|---|
| Inbox | `/` | What needs the author, grouped by project, each with its one action: open the pull request, or copy the session's name |
| All projects | `/all` | Each project's stages as a bar, its current stage, and how many sessions work, are idle or need the author |
| Board | `/p/<project>` | The plan's stages; what needs the author; the tasks of the chosen stage in four columns, each card with what its role's session does now |
| Roles | `/p/<project>/roles` | One lane per role: its state, its task with pull request and checks, the end of its last message |
| Activity | `/p/<project>/activity` | What happened, newest first |

A role or a task opens in a panel beside the list. The page asks the server every 5 seconds, and says when the server has not answered for 15. With `?sample` in the address it shows invented data and asks no server.

**The language.** A button in the sidebar, or at the top on a phone, switches between English and Chinese, and the search list has the same entry. The page begins in the browser's language, and the choice is kept on each device by itself.

| In the page's language | As it was written |
|---|---|
| Every word of the page: screens, buttons, states, times, the names of roles, kinds of work and states of a task, what a session asks for, what happened | Titles of projects, stages, tasks and pull requests, the occasion of a records pull request, a session's name and its messages, branch names |

All words are in `status/ui/src/words.ts`, once per language. A word that one language lacks does not build, and a test holds the Chinese names to the team's roles, kinds of work and task states. The server's few plain refusals and the terminal's text stay in English.

## 9. Privacy and safety

| Point | |
|---|---|
| What is stored | Times, session ids, states, a tool's name at a permission request, a notification's one line, and each session's newest last message. No prompt, and no earlier message |
| Where | In the project's git folder on the author's computer. Never committed, and sent only to a browser that the server answers |
| Who can read the page | Whoever reaches the server at its level and has the secret. On the local network the secret and the page travel unencrypted; over the private network they are encrypted |
| A role that writes false events | Possible, and harmless to the work: no role, guard or check reads the status. It could only mislead the author, as a false report could |
| Turning it off | `forget` takes the project off the page. Removing the folder `team-status` stops the recorder |

## 10. What is built, and what is not

| Step | State on 1 Dec 2026 |
|---|---|
| A try of the events in the desktop app | Done: `docs/dependencies.md`, entry 73 |
| The recorder, the builder, the server, the text form, with their tests | Built |
| The page | Built, and seen against the fixture and a throwaway project with one real session recorded. It has tests of its record and of its words in both languages, and none of its screens |
| The three levels of reach | Built. `local` and `lan` were tried on the author's computer, from its own two addresses, and the author opened the page on a phone at the level `lan` |
| The phone, from anywhere | Built up to the private network: the server judges the addresses and prints the phone's address. Not tried: Tailscale is not installed on the author's computer |
| A trial with a live session | Done in a throwaway project, with one role session of the desktop app: it asked for a permission, worked, started a worker, ended its turn while the worker ran, and asked again. The page followed each within seconds. Not yet done in a project with a whole team at work |
| English and Chinese | Built, and seen in both languages at computer and phone width, in the app's browser pane |
| The author's command, and the page in the background | Built, and tried from the command line: started from another folder with a project, and stopped; inside a project of the team by its hook, from a session with a role |
| Open change requests in the inbox | Not built: a change request has no state the tool can read yet |
