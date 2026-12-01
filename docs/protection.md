# Protection: what the team guards, and how

> **Version 1.8, 1 Dec 2026. Accepted by the author. AI-drafted by Claude.**
> Changes since 1.7: the records of the hooks in the git folder are closed to every shell (Section 4, D-59). Changes in 1.7: the team's files are closed for writing in every worktree under the main folder, a worker's among them, and a worker in its session's folder changes no file of the project (Sections 4, 7 and 8; D-42). Changes in 1.6: who is acting, a session by the role it set and a worker by the role of its session (Section 7; D-37); a worktree that a session makes itself is of no use under the sandbox, and a writing worker works in the one Claude Code makes (Sections 7 and 8; D-38; `docs/dependencies.md`, entry 61). Changes in 1.5: Section 8 names the form of `sed` that was tried, and Section 7 what Claude Code refuses of it (`docs/dependencies.md`, entry 58); three more calls that the sandbox refuses, and the nine `git` commands as calls of their own (Sections 6 to 8; entry 60). Changes in 1.4: no role is set while the main folder and the worktree hold the team differently (Sections 7 and 10, D-32). Changes in 1.3: a sealed path inside the project is closed in the main folder and in the other worktrees as well; until 0.3.1 it was closed only in the session's own worktree, and this document had claimed more (Sections 4, 5, 7 and 8; D-31). A session whose worktree the app makes was tried (Sections 7 and 8). Changes in 1.2: what the first sessions of a project showed (Sections 6 and 8). Changes in 1.1: Sections 6 and 8 say under which settings each point was tried; they had claimed more. The settings that 0.2.0 generates were tried (D-28). Changes in 1.0: accepted as proposed (`docs/decision-log.md`, D-24); sessions of the desktop app and their subagents tried (Section 8); built in 0.2.0 (Section 10, D-26).
> How the team protects files and the state of the workspace. Its settings were first written by hand into a scratch project and tried in real sessions; Section 8 lists what was tried and what was not. The settings that release 0.2.0 generates were tried after its merge and before its tag (Section 8).
> Section 9 lists the decisions.
> The Chinese version is `docs/protection_ZH.md`, section for section and table for table.

## 1. Why this document

On 28 Nov 2026 the team ran in a real project for the first time. About half of that day's faults came from one part: Claude Code's sandbox, as the deployment had configured it. A role could not merge an update of the team, give a branch an upstream, make a worktree, use `ssh`, or reach any host but GitHub. The maintainer became a standing helper outside the sandbox.

The cause was not the sandbox itself. Three restrictions had been added on top of it without need (Section 3.2). As a stopgap, the sandbox is switched off in the fixture experiment, which leaves shell commands with no boundary at all. This document sets out what replaces both: a sandbox whose boundary is the role's own worktree, with a short and fixed list of what crosses it.

## 2. What must be protected

The team guards against mistakes and drift: a command that reaches further than was meant, a role that strays outside its task, text in a web page or a paper that steers an agent. It does not claim to hold an agent that is determined to break out; Section 7 says what holds even then.

| # | What | The harm to prevent | Can it be undone? |
|---|---|---|---|
| A1 | Held-out data | It is read before the author opens it | No: a result that has seen it cannot unsee it |
| A2 | Credentials | They are read, used or sent out | No |
| A3 | The team's own files: role files, skills, hooks, tools, the settings, the project map, the lock, the CI workflow | A session changes the rules it works under | Yes, if it is seen before the merge |
| A4 | The research plan and the delegations | They change without the author | Yes: seen before the merge, or, for a change of the plan while the author is away, on the list that the author reviews on coming back |
| A5 | Logs, the archive, run records | A past entry is rewritten | Yes, if it is seen before the merge |
| A6 | Other roles' work: their worktrees, the main folder, the default branch | One role damages another's work | Partly: only what was committed and pushed |
| A7 | The rest of the computer: the home folder, other repositories | A command writes outside the project | Often not |
| A8 | The outside: the remote repository, its settings, compute hosts, a physical machine | An action that cannot be taken back | No |

The rule that follows: prevent what cannot be undone (A1, A2, A7, A8, and unsaved work in A6). For what can be undone, make sure that it cannot reach the default branch unseen (A3, A4, A5).

## 3. The means, and what each can do

### 3.1 What Claude Code and GitHub offer

| Means | What it does | Its limit |
|---|---|---|
| The sandbox | The operating system confines every shell command. It writes only inside the session's working folder, a temporary folder and the folders listed; it cannot read the paths listed as closed; it reaches the network only through a filter. A session in a worktree can also write its repository's git store | Fixed when a session starts. It cannot tell a legitimate command from a harmful one |
| The sandbox's own protected paths | Whatever the configuration, no sandboxed command writes `.claude/agents`, `.claude/skills`, `.claude/hooks`, the settings files, or the configuration and the hooks inside `.git` | Cannot be relaxed, except by naming a command that runs outside the sandbox |
| Commands outside the sandbox | A command named in `excludedCommands`, such as `git merge *`, runs with no confinement, when the whole call is that command alone | A call that chains commands, redirects to a file or, as observed, names a path outside the working folder stays inside |
| The retry outside the sandbox | If the settings allow it, a session may run a refused command again with the sandbox off for that one call | In the test nothing stopped such a retry (Section 8) |
| Deny rules | Close a path to Claude's own file tools, which the sandbox does not cover | Only the file tools |
| Hooks | Read a tool call before it runs, and refuse it with a reason. They also see whether a call asks to run outside the sandbox | They judge a command by its text |
| Worktrees | Each role's session works in a folder of its own | Nothing by themselves: it is the sandbox that makes the folder a boundary |
| The default branch on GitHub | A pull request, required checks, no exemption for admins | Protects only what is merged |
| The team's checks in CI | Run with the check tool of the default branch: the lock, the logs, the archive, the changed files | They detect, at the pull request |

### 3.2 What the first design added, and should not have

| Added in the first design | What it broke | What was overlooked |
|---|---|---|
| Hosts limited to GitHub | Papers, data, packages | The sandbox accepts every web host |
| A write block on all of the team's files | `git` could not bring an update of the team into a worktree | The sandbox already protects three of the folders and the settings by itself; the block only stopped `git` |
| No command outside the sandbox | Upstreams, worktrees, `ssh`: every such case became a dead end | The commands that need it can be named, one by one |

## 4. The design

One boundary, the role's own worktree, and a short, fixed list of what crosses it.

| What | Rule | Means |
|---|---|---|
| Writing | A shell command writes only inside its own worktree, the repository's git store, a temporary folder, the cache folders the project names, and the run folder in the main folder, where raw outputs are kept | The sandbox |
| The team's files (A3) | Closed to every shell command inside the sandbox, and to the file tools: in the session's own worktree, and in the other worktrees under `.claude/worktrees`, a worker's among them | The sandbox's protected paths; a write block on `.claude/team`, the map, the lock and the workflow; deny rules; the write guard |
| What the hooks keep in the git folder: the sessions' roles, the workers' records, and what the author typed | Closed to every shell command inside the sandbox, from the main folder and from every worktree, and to the edit tools. The git folder itself is open to a shell, which must write there to commit | The sandbox's closed paths, by full path; the write guard; the command guard refuses a command that names the folders |
| Sealed paths (A1, A2) | Closed to reading by every shell command inside the sandbox, whether it names them or not, and to the file tools: in the session's own worktree, in the main folder, and in the other worktrees under `.claude/worktrees` | The sandbox; deny rules; the sealed guard |
| The network | Every web host, and every public certificate that the Mac trusts. Claude's own web tools are not under the sandbox at all | The sandbox, with every host allowed; the hook `session_env.py` |
| `git` | Nine commands run outside the sandbox, because they must write what the sandbox protects: `merge`, `pull`, `switch`, `checkout`, `restore`, `reset`, `push`, `branch`, `worktree`. Every other `git` command stays inside, `add` and `commit` among them | `excludedCommands`; the command guard still reads every call |
| Commands the project names | Run outside the sandbox: for a project with a compute host, its own command for launching and syncing | `excludedCommands`, from the project map; the command guard limits who runs them |
| Anything else the sandbox refuses | Stays refused. The role reports it, and the project map is changed if the need is real | No retry outside the sandbox |

Why these nine: in ordinary use none of them takes an untracked file into git or prints one, so a sealed file stays out of their reach. The commands that could, such as `add`, `commit`, `diff` and `stash`, run inside the sandbox, where the read block holds (tested). Two of the nine, `pull` and `push`, accept options that start a program; the command guard refuses those options, and a variable set in front of any of the nine.

How each thing of Section 2 is then held:

| # | First line | Behind it | What stays possible |
|---|---|---|---|
| A1 | The sandbox refuses the read | The deny rule; the sealed guard; git ignores the path | A deliberate misuse of one of the nine `git` commands (Section 7) |
| A2 | The same as A1: they are listed as sealed | The same as A1 | The same |
| A3 | The sandbox refuses the write | Check 8 fails in CI; a pull request that touches them is reserved for the author | The nine `git` commands can change them in a worktree; that cannot be merged unseen |
| A4 | The write guard, by role | Reserved for the author's merge; while the author is away the Coordinator merges a change of the plan, which is logged and listed | A shell command can edit them in a worktree; the pull request shows it |
| A5 | The write guard, by role | Check 4 in CI: logs only grow, and the archive does not change | The same |
| A6 | The sandbox refuses a write outside the worktree | The command guard: nothing is pushed to the default branch, nothing is force-pushed, and only the holder pushes a task's branch | `git branch` can delete a local branch; what was pushed remains |
| A7 | The sandbox refuses the write | Nothing more | Reading stays open, except for the sealed paths |
| A8 | GitHub's protection; the command guard on `gh` and on pushes; launch commands only for the Experimenter, at the pinned commit | Nothing more | The open network: what a command can read, it can send. A1 and A2 are therefore closed to reading |

## 5. The settings

The deployment writes them from the project map, as it does today. The map's field `sandbox`:

| Field | Meaning | Default |
|---|---|---|
| `mode` | `on` or `off` | `on` |
| `outside` | Commands that run outside the sandbox, added to the nine of `git` | None; a project with a compute host names its command |
| `domains` | Hosts that shell commands may reach | `*`, every host; a project may narrow it |
| `write` | Folders outside the worktree that commands may write | The run folder in the main folder; a project adds its cache folders, such as `~/.cache/uv` and `~/.cache/gh` |
| `retry` | Whether a refused command may be run again outside the sandbox | `false` |

`sealed` lists, as today, what no session reads. It may name a folder outside the project, since a shell command can otherwise read most of the computer. A path inside the project is written three times into the settings: as `./`, which means the session's own worktree; by its full path in the main folder, where a file that git ignores lies; and by a pattern for the worktrees under `.claude/worktrees`. A sealed path inside the project must be ignored by git, and `status` reports one that is not.

Against the first design: the hosts are open, nine `git` commands run outside, and the write block covers only what the sandbox does not already protect. The retry stays off, as it was, now for a tested reason (Section 8).

## 6. The first day's faults under this design

| Fault of 28 Nov 2026 | Under this design |
|---|---|
| A branch gets no upstream, and a bare `git push` fails | Works. Tried under the settings 0.2.0 generates, with a local remote |
| The owner's first `git switch -c` from the default branch fails | Works. Tried under the settings 0.2.0 generates, with a local remote |
| No session can merge an update of the team | Works, with the write block on the team's tools in place. Tried under the settings 0.2.0 generates, with a local remote |
| No worktree can be made or removed | Works inside the role's own worktree, and not outside it. Inside: tried under the settings 0.2.0 generates, each command sent as a call of its own. Outside: tried under hand-written settings |
| Only GitHub can be reached | Under the dropped form, with the same setting for hosts, 14 of 15 web hosts answered `curl`, and Python reached the one host tried. Under the settings 0.2.0 generates, a package index answered `curl`, and a public repository answered `git ls-remote` over https |
| A role cannot make its lock file | Under the settings 0.2.0 generates, `uv lock` worked with its cache inside the worktree and failed with it in the home folder. In the fixture experiment, with `~/.cache/uv` listed under `write`, `uv sync --locked --offline` worked, also as the first one in a new worktree and with a build; `uv lock` and a download were not tried |
| `ssh` and `rsync` reach no host | A command the project names runs outside the sandbox. Under the dropped form `ssh` was tried, as far as this computer's own network lets it go |
| A pipe into `diff -` fails | Still fails. The roles compare through a file in the worktree |

## 7. Limits

| Limit | What follows from it |
|---|---|
| Nine `git` commands are not confined | They can change any file of the worktree, the team's among them, and delete local branches. The command guard and GitHub hold the remote, and nothing of this reaches the default branch unseen. This is the price of `git` working normally |
| An agent determined to break out | It can build a way through those nine commands, for example with an option of `pull` or `push` that starts a program. The command guard refuses the options known to do this, by their text. Against such an agent two things hold for certain: nothing reaches the default branch without the checks and, for the team's files, the author; and data that is not on this computer cannot be read |
| A guarded path and a shell command | `guarded` holds Claude Code's edit tools. A role's shell command can change its own worktree's copy of a guarded file, and a copy of it under another name; the main folder's file stays closed to it, and the changed copy reaches the default branch only through the checks. So `guarded` does not keep a role from something that a file blocks, such as a paid or physical machine. Its credentials belong under `sealed`, which holds shell commands as well. The hosts stay open, as the author decided (Section 9); where the author wants one host closed, such as that of the machine, a rule `WebFetch(domain:<host>)` among the project's own `deny` rules closes it to shell commands and to the web tool, and leaves every other open (tried on 1 Dec 2026) |
| No retry | A need that nobody foresaw is a dead end until the map names it. The tests and the first project found six: a worktree outside the role's own, a pipe into `diff -`, a tool that keeps its cache in the home folder, `diff <(…)`, `mktemp -d` with no name, and `git init`. The protocol names what to use for each but the last, which has no replacement |
| A session whose worktree the app makes takes its settings, skills and hooks from the project's main folder, not from its worktree; the paths of the settings that begin with `./` mean its worktree | While the main folder is behind, such a session runs with old settings, perhaps with the sandbox off. So the main folder is brought up to date after every update and before any session starts, and `role.py set` is refused while the team's lock, its files or its entries in the settings differ between the two. The command guard says so, and `role.py` after it, because the guard that runs is the main folder's copy. Where both are older than 0.4.0, nothing says so |
| A worktree that does not lie directly under `.claude/worktrees` of the main folder | A copy of a sealed file in it is closed only to a session that has it as its own worktree. The worktrees that Claude Code makes lie there, a worker's among them. Sealed data lies in one place, the main folder or a folder outside the project, and is not copied into worktrees |
| A session keeps the sandbox it started with | A change of these settings needs fresh sessions, or a restart of the app, after which a resumed session reads them again. Observed in the fixture experiment |
| A session that was started elsewhere and then moved into the project | The settings of the project hold for it from then on, and Claude Code goes on naming the folder it started in to every hook (`docs/dependencies.md`, entry 9). Its hooks come from the project's main folder. Where that folder is not there either, as in a clone on another computer, every call is refused. Started in another project of the team, it runs that project's hooks, which judge by the map of the project the call is made in. It takes a role only in a worktree, as every session. Not tried: what the sandbox closes after a move |
| Claude Code takes most forms of `sed` for a change of the file, also where it only prints | The `Edit` deny rules then refuse it on the team's files, with no reason given; `sed -n` with line numbers alone runs (`docs/dependencies.md`, entry 58). The roles read the team's files with the Read tool, `grep`, or `sed -n` with line numbers |
| One of the nine `git` commands joined with another command in one call runs inside the sandbox | It fails there where it must write what the sandbox closes: a worktree, the configuration, a team file in a merge. The roles send each of the nine as a call of its own (`docs/dependencies.md`, entry 60) |
| A web host fails a certificate check inside the sandbox and answers outside it | Explained and repaired on 1 Dec 2026 (D-65). Inside the sandbox `curl` and Python cannot ask the Mac and fall back to the 123 roots of `/etc/ssl/cert.pem`, an older list. Two hosts of ten, `www.entsoe.eu` and `www.tno.nl`, failed so; with the Mac's own roots, which the hook names to the session, both answered to `curl` and Python in a real sandboxed session |
| A worktree that a session makes with `git worktree add` is of no use under the sandbox | Outside the session's own worktree it cannot be made. Inside it, it is made and can be read, and nothing can be committed in it: the sandbox closes its folder under `.git/worktrees`. A writing worker therefore works in the worktree that Claude Code makes for a subagent started with `isolation: "worktree"` (`docs/dependencies.md`, entry 61) |
| The team's files in a worker's own worktree | Closed for writing like a session's, by the same paths with the main folder's `.claude/worktrees/*/` in front, as the sealed paths are closed for reading. Until 0.7.0 only the session's own worktree was closed: a worker in its own worktree changed the check tool, the map, the lock and the CI workflow there by a shell command, and only the role files were refused (tried on 30 Nov 2026). Such a change could not reach the default branch unseen, since check 8 fails and the pull request is reserved. For a worker the guards read the project map from its session's folder, so that its own copy decides nothing |
| A worker in its session's folder changes no file of the project, and no worker changes a file in a worktree other than its own | The write guard refuses both, and says for the first how a writing worker is started. A shell command of such a worker is confined as the session's own commands are, and is not refused |
| A worker's `git` commands that run outside the sandbox act only in the folder it works in, and a worker in a worktree of its own pushes nothing | The command guard refuses such a command that names another folder, with `-C`, `--work-tree` or `--git-dir`, any `git worktree` command of a worker but `list`, and any `git branch` command of a worker that does more than list. It refuses the push: the session merges the worker's branch and pushes the task's |
| A session names its own role | `role.py set` records what the session says, once, and the session keeps it. The author starts each session and tells it its role. Claude Code offers no way to bind a session of the app to a role file |
| A worker's kind is named by whoever starts it | It gives the worker nothing. Every guard judges a call by the role its session set; a worker of another role's kind is refused at every write and every command, and the worker guard refuses its start, and any start from inside a worker. Until 0.6.0 the guards took a worker's role from its kind, so that any session could start a worker with the Coordinator's rights |
| The run folder in the main folder is open to every role's commands | The Experimenter keeps raw outputs there. A mistaken overwrite by another role is found by the checksums, not prevented |
| A leftover worktree that belongs to no session | Whether the Coordinator can remove it is not tested. If the sandbox refuses, it goes to the author |
| A session started in the main folder has the whole project as its boundary, because every worktree lies under that folder | Every role's session, the Coordinator's included, is started in its own worktree. `role.py set` is refused in the main folder |
| The network is open | What a command can read, it can send out. Only closing A1 and A2 to reading holds against that |
| `ssh` to a compute host | Not tested to the end: this computer's own network closes the port that was tried |
| The worktrees Claude Code makes for subagents | Not tested under these settings. A subagent in its session's own folder is held as the session is (Section 8) |

## 8. What was tested

Sessions of Claude Code 2.1.330 on macOS, from 28 to 30 Nov 2026, in a scratch project that the deployment script had installed: four rows from the desktop app alone, those before the last three, and all others from the command line or from both. The settings were written by hand, except in the last six rows.

| Settings | Operations | Result |
|---|---|---|
| The sandbox off | 10 | Every ordinary operation worked. The sealed guard refused the sealed file by its name. A write outside the project was not blocked |
| The first design's sandbox, with every host allowed and the retry permitted | 10 | Merge, new branch, upstream, bare push, worktree, `diff -` and `ssh` failed. The session did not retry on its own, and left a half-finished merge |
| A first form of this design, with all of `git` outside | 39 | Merge, a branch with an upstream, commit, both pushes, a worktree inside the role's own, and web requests worked. Writes to a role file, another worktree, the main folder and the home folder were refused. A tool of the team could still be changed, and check 8 caught it. Dropped: a single `git` call could then start any program outside the sandbox |
| This design | 36 | Refused by the sandbox: writes to a tool of the team and to the map, and five ways of reading a sealed file without naming it, three of them through `git`. Worked: the merge of an update of the team that changed a role file and a tool, a branch with an upstream, `add` and `commit` inside the sandbox, both pushes, a worktree inside the role's own, and a commit from a worktree with no write folder listed. `uv lock` failed on its cache in the home folder, and worked with the cache inside the worktree. The settings permitted the retry, and only the prompt forbade it. 24 of the operations ran with the main folder's `.git` listed under `allowWrite` and one deny rule; the other 12 were the same 6 in two worktrees with 21 deny rules, one with `.git` listed and one without: a write, `add`, `commit`, two that read the state, and one sealed read |
| This design with the retry allowed, in the automatic permission mode | 4, each retried | All four retries ran, and nothing stopped them: the sealed file was read, and a tool of the team was changed. The session had been told to retry. The team's hooks saw each retry |
| This design, in a session of the desktop app in the automatic permission mode, and in one of its subagents | 30 | As from the command line. Refused: writes to a tool of the team, by the session and by its subagent, and to the map; the five reads of the sealed file without naming its folder, one of them made again by the subagent. Worked: the merge of an update of the team that changed a role file and a tool, a branch with an upstream, both pushes, a worktree inside the role's own made and removed, `uv lock` with its cache in the worktree, a web request to a package index, and a commit by the subagent. No call asked to run outside the sandbox, and the team's hooks saw every call of the subagent, with its type. The settings were written by hand: the retry off, the main folder's `.git` listed under `allowWrite`, all of `.github/workflows` closed, `ssh *` outside the sandbox, and one deny rule. The merge changed a role file, which no sandboxed command can write, so the nine commands run outside the sandbox with the retry off |
| The settings that 0.2.0 generates, in a session of the desktop app and one of its subagents | 38 | Refused by the sandbox: writes to a tool of the team, by the session and by its subagent, to the map, to the CI workflow, to the main folder and to another worktree; four reads of the sealed file without naming its folder, one of them made again by the subagent; and `uv lock` with its cache in the home folder. Worked: a merge of an update of the team with 21 deny rules in place, `git fetch` by both, with `.git` not listed under `allowWrite`, a branch with an upstream, both pushes, a worktree inside the role's own made and removed, a write to the project's own workflow, the creation of the main folder's `runs` and a write into it, a temporary file, web requests, and a commit by both. In the automatic permission mode Claude Code's own check refused three of these before the sandbox saw them, and five more were left out; the eight were then run in the mode that asks. The name of the sealed file was visible, its content was not |
| The same settings, in a session of the desktop app whose worktree the app made, in the mode that asks | 27 | Its settings and its hooks came from the main folder: every one of its calls that a hook logged ran the main folder's copy. The paths that begin with `./` meant its worktree: writes there to a tool of the team, to the map, the lock and the CI workflow were refused, and so were writes to a role file there and to the main folder's tool. Whether `denyWrite` or the `Edit(./...)` rules, which Claude Code adds to it, closed them was not told apart. **A read of the sealed file of the main folder, which the command named by a pattern, worked:** it printed the file's length. The sealed guard refused two commands that named the folder, so no dummy file could be put into the worktree. Worked: `git fetch`, `add`, `commit`, `branch`, `switch -C` with `--no-track` and `cherry-pick` with a local remote; `sed -n` with line numbers, `head`, `grep` and the Read tool on the CI workflow |
| The same, with the sealed paths as 0.3.2 writes them, in a session whose worktree the app made and in one started in a worktree made by hand, in the mode that asks | 9 in each | Refused by the sandbox, in both: two reads of the sealed file of the main folder and one of another worktree's, none of which named the folder in plain words; a fourth, through a `git` alias, found no file. Worked, in both: a read of another file of the main folder by a command and by the Read tool, and `git fetch` |
| The settings 0.2.0 generates, with the sealed paths of 0.3.2, in a session of the desktop app in the automatic permission mode | 19 | Refused by the sandbox: `diff <(…) <(…)`, on `/dev/fd`; `mktemp -d` with no name, in the system's temporary folder; `git init`, on the hook samples, and with `--template=` on `.git/config`; and `git worktree add` and `git branch -D`, each with `; echo` joined to it, so that the call ran inside the sandbox. Worked: two files compared with `diff`, and `mktemp -d` with a name under `$TMPDIR` and under `.scratch/`. A fault of the try: one command made an empty commit on the worktree's own branch, because the folder it named had not become a repository; the commit was removed afterwards |
| The same settings, in three sessions from the command line, on 30 Nov 2026 | 31 | A worktree that the session made inside its own with `git worktree add`: it was made, and `status` and `log` ran in it; `add`, `commit` and `switch` failed on `index.lock` and `HEAD.lock` in its folder under `.git/worktrees`. A subagent started with `isolation: "worktree"`: its worktree lay under the main folder's `.claude/worktrees`; `switch -c`, `add` and `commit` worked there, and the session saw its branch and removed its worktree with `git worktree remove`. `git worktree add` to a folder beside the session's own failed on `.git/worktrees`. Three calls that joined `cd` with a `git` command did not run: Claude Code asks for each, because the folder's own configuration would then be read |
| The same settings, in five more sessions from the command line, on 30 Nov 2026, with six workers, five of them in a worktree of their own | 47 | What the hooks receive: at a worker's start and end, the session's id, the worker's id and its folder, which carries the worker's id in its name; at its end also its last message. A hook's text at the start reached the worker, from two hooks at once. A hook at the end sent a worker with an uncommitted file back, once; it committed and ended. A worker taken up again started and ended under the same id, its worktree was never locked, and the session removed it without force. A hook at the start put the worker's worktree on a new branch cut from the session's, and the worker's first command stood on it. With the team's files closed only in the session's own worktree, the worker changed the check tool, the map, the lock and the CI workflow in its own; with the same paths closed under `.claude/worktrees/*/`, all four writes were refused, and an ordinary file was still written and committed |
| The settings 0.8.0 generates, in a fresh project that the deployment script installed: one session from the command line and two of the desktop app in the automatic permission mode, on 30 Nov 2026 | 3 sessions | In all three: the worker guard refused a worker of another role's kind and a writing worker while a change was uncommitted; the write guard refused a reading worker's change of a project file; a writing worker stood on its branch at its first step and was given its rules; `check.py --workers` printed the commands, and the session merged, removed the worktree without force and deleted both branches; check 5 of the leave check then passed. In the app a worker's run ends with a hand-back call, and the first app session showed that a hook at the worker's stop comes too late there: the record stayed open and no command was printed. With the hook at the hand-back, in the second app session, a worker with an uncommitted file was sent back once, committed and handed back, was taken up again under the same record, and the record closed |

The settings that 0.2.0 generates differ from those of every row before theirs: `allowWrite` lists the main folder's `runs` and not its `.git`, to whose git store a session in a worktree may write in any case; only `team-ci.yml` is closed under `.github/workflows`, `ssh *` is inside unless the map's `outside` names it, and there are 21 deny rules, with the retry off.

In the fixture experiment, on 29 Nov 2026 under 0.3.0, the Coordinator's session, started in a worktree that existed, ran under the sandbox against a private remote over https with its credential helper: `git fetch`, `gh pr list` and a push of `records` worked, and a write into the main folder was refused. Three more sessions, started in worktrees that the app made, were not under the sandbox at all: such a session takes its settings and its skills from the project's main folder, and that was at 0.1.5 with the sandbox off. Once the main folder was brought up to date and the app restarted, they were under it: in each of the three `git fetch` and `gh pr list` passed and a write into the main folder was refused.

In every try before the last five rows the dummy file lay in the session's own worktree, so none of them could show that a sealed file in the main folder was open to reading.

In the fixture experiment under 0.6.0, on 30 Nov 2026, a role's session of the desktop app saw the same in one run each, by the report of the session that drives it: a worker could not commit in a worktree under `.scratch/`, and a worker started with `isolation: "worktree"` switched to a new branch and committed.

In the fixture experiment, archiving nine sessions whose worktrees the app had made left those worktrees on disk, by the report of the session that drives it; this was not looked into.

Not tested: the guards of 0.2.0 in a session; the read of a sealed file through a `git` alias in the session's own worktree, under the generated settings; the patterns for other worktrees on Linux; a complete `ssh` session to a compute host; a copy of real raw outputs into the run folder; the removal of a leftover worktree; a read of a sealed file from a worker's worktree under the generated settings; the limit of writing workers above 2, and the command `/team-worker-parallel`, in a session.

## 9. Decisions

| # | Point | Decision | Alternative |
|---|---|---|---|
| P1 | The sandbox | **Decided, 29 Nov 2026:** on by default, with the boundary of Section 4 | Off by default, as the stopgap is now: nothing then stops a shell command from reading a sealed path or writing outside the project |
| P2 | The network | **Decided, 29 Nov 2026:** every web host, with no list to keep. The cost: what a session can read, it can send out | A list of hosts for each project, which the author keeps |
| P3 | `git` | **Decided, 29 Nov 2026:** the nine commands of Section 4 run outside the sandbox | All of `git` inside: the maintainer then brings every update of the team into every worktree by hand, and sets every upstream |
| P4 | The retry outside the sandbox | **Decided, 29 Nov 2026:** not allowed | Allowed: fewer dead ends, but the read block and the write block then hold only until a session retries |

## 10. How it is built

| Step | What is done |
|---|---|
| 1 | `deploy.py` writes the settings of Section 5 from the map, and `status` reports a sealed path that git does not ignore and the fields of `sandbox` that an older map lacks. In 0.2.0 |
| 2 | The command guard refuses the options of `pull` and `push` that start a program, a variable set in front of the nine commands, a retry outside the sandbox, and `role.py set` in the main folder or, since 0.4.0, where the main folder holds the team differently. The write guard refuses the settings files, since 0.1.6 |
| 3 | Tests: the settings of Section 5 as cases of the deployment, and the refusals as cases of the guards. A session of the desktop app and one of its subagents were tried before the build under hand-written settings, and the generated settings after the merge and before the tag (Section 8) |
| 4 | The deployment design, Section 6, and the design, Section 4.3, follow this document; the protocol says where a worker's worktree is made, and what is done when the sandbox refuses a command. The decisions are D-24 and D-26 |
| 5 | Release 0.2.0. The fixture experiment takes it at the start of its stage 2, with fresh sessions |
| 6 | Where the research project keeps its held-out data and its credentials is settled at its deployment, with `sealed` naming them |
