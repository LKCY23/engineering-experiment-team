# Protection: what the team guards, and how

> **Version 2.2, 26 Dec 2026. Accepted by the author. AI-drafted by Claude.**
> Changes since 2.1: the team is a plugin, and no file of it lies in a project (Sections 3 to 5, D-80). Changes in 2.1: the two modes are called manual and autopilot (Sections 2, 6 and 7, D-70). Changes in 2.0: the team uses no system sandbox any more. A role is kept from changing what is not its own by two rules of the guards, and sealed paths are closed by Claude Code's own deny rules and by the sealed guard. Version 1.8 and what it tried stay in git's history; `docs/decision-log.md`, D-15 to D-66, says how each part came and went.
> How the team protects files and the state of the workspace. Section 8 says what was tried and what was not.
> The Chinese version is `docs/protection_ZH.md`, section for section and table for table.

## 1. The goal

The author, on 1 Dec 2026: the protection is there "to prevent a role from touching parts that don't belong to it"; it protects "what's necessary", and the team's usability and efficiency are not given up "to chase that low-probability security boundary".

| Goal | Not a goal |
|---|---|
| A role does not change another role's worktree or the main folder by mistake | Stopping an agent that sets out to get around the rules |
| Held-out data is not read by mistake | Stopping a script that opens a sealed file without naming it |
| Nothing reaches the default branch without its checks, and the author where a path is reserved | Confining a role's commands to a part of the computer |
| Ordinary work is never refused | A protection that holds whatever the text of a command |

Two principles decide every case.

1. **Ordinary work comes first.** A rule is judged by the ordinary work it would refuse, before what it would stop. Where a guard cannot tell, it refuses nothing.
2. **One protection for one thing.** Where Claude Code, git or GitHub refuses something already, the team adds nothing.

## 2. What must be protected

| # | What | The harm to prevent | Can it be undone? |
|---|---|---|---|
| A1 | Held-out data | It is read before the author opens it | No: a result that has seen it cannot unsee it |
| A2 | Credentials | They are read, used or sent out | No |
| A3 | The team's own files: role files, skills, hooks, tools, the project map, the project's settings and CI workflow | A session changes the rules it works under | Yes, if it is seen before the merge |
| A4 | The research plan and the delegations | They change without the author | Yes: seen before the merge, or, for a change of the plan in autopilot, on the list that the author reviews when the mode is manual again |
| A5 | Logs, the archive, run records | A past entry is rewritten | Yes, if it is seen before the merge |
| A6 | Other roles' work: their worktrees, the main folder, the default branch | One role damages another's work | Partly: only what was committed and pushed |
| A7 | The rest of the computer: the home folder, other repositories | A command writes outside the project | Often not |
| A8 | The outside: the remote repository, its settings, compute hosts, a physical machine | An action that cannot be taken back | No |

## 3. The layers

| Layer | What it holds |
|---|---|
| Worktrees | Each role works in a folder of its own |
| git itself | Refuses to delete, force-move or check out a branch that another worktree has checked out, and to remove a worktree with unsaved work unless forced. It lets `branch -m` rename such a branch, and it removes a clean worktree even while a session works in it |
| Claude Code's deny rules | Close sealed paths to its own tools and to the shell commands it recognises |
| The team's guards | Catch a mistake early, and say what to do instead. They read a command's text and are a seat belt, not a wall |
| Review, CI, branch protection on GitHub | Nothing reaches the default branch unseen |

## 4. Why there is no system sandbox

Claude Code offers a sandbox for shell commands, held by the operating system. The team used it from 0.1.0 to 0.11.0.

| What it was | What came of it |
|---|---|
| Added against shell commands that get around the hooks (D-15), with one set of settings for all roles | It could not tell roles apart, and `git worktree remove --force` ran outside it |
| Every request of a shell command goes through a proxy; no setting leaves the network alone | The open network of D-24 could not hold fully: certificates, `ssh`, name lookup, local ports |
| Closed by itself to git's configuration and to the team's folders | Nine `git` commands ran outside it, each as a call of its own |
| No retry outside it (D-24) | A need that nobody foresaw was a dead end |

In 3,411 shell calls of role sessions, of the fixture and of the first project, about 15 refusals of real work were found, each of harmless work, and none of a role that reached into another's part, deliberate tests left out. Part of those calls ran with it off.

## 5. The rules

"A role" is a session that has set its role with `eet role set`, and its workers. A session without a role, the author's own among them, is held by none of rules 3 and 4.

"Its own worktrees" are, for a session: the worktree in which it set its role, what lies inside it, and the worktrees of the workers that sessions of that worktree started, as `eet check --workers` lists them. For a worker: the one folder it works in. `eet role set` records the worktree that its command stands in.

| # | Rule | Means |
|---|---|---|
| 1 | The team writes no sandbox setting, and an update removes the one of an earlier release. The map's field `sandbox` has no effect. A sandbox setting of the project's own stays, and `status` names it | `deploy.py` |
| 2 | Sealed paths are read by no role. `Read` deny rules close them to Claude Code's tools and to the shell commands it recognises; the sealed guard refuses a read and a shell command that names one, also by `~`, by `$HOME`, by its full path or through a link. No `Edit` deny rule is written | `deploy.py`; the sealed guard |
| 3 | A role's edit tools change files of the project only in its own worktrees. A file outside the project is not judged | The write guard |
| 4 | No role runs a `git` command that changes the files, the index or the checkout of a worktree of the project that is not its own; none removes or moves one; and none runs `git worktree remove --force`. Reading is open everywhere | The command guard |
| 5 | An entry of `commands.never` or `commands.launch` counts where it is run, and not where a command reads, lists or names it. `gh auth status` is open, without `-t` and `--show-token` | The command guard |
| 6 | A session keeps the rules of the project that it was started in when its shell goes to a folder outside, or into another project. It sets a role in a worktree of that project alone | Every hook, by `CLAUDE_PROJECT_DIR` |
| 7 | No session runs a hook of the team by hand, nor `selfupdate.py`, nor `deploy.py` with `setup` or `switch`. `/team-update` does it, which the author types, or the author runs them in a terminal | The command guard |

Rule 4 names these commands: `add`, `am`, `apply`, `checkout`, `cherry-pick`, `clean`, `commit`, `merge`, `mv`, `pull`, `rebase`, `reset`, `restore`, `revert`, `rm`, `switch`, and `stash` except `list` and `show`. There is no rule on branches, because git refuses already.

Sealed data lies outside the project. A sealed path inside it is for a file that git ignores and that therefore lies in no worktree, such as a credential file of the main folder: a recursive search of the main folder in a shell prints it.

### How a command is read

The command guard is no parser of the shell. For rule 4 it is sure of the folder in which a call begins, and it follows what it can.

| It is sure | It is not sure, and rule 4 refuses nothing |
|---|---|
| After `cd` to a plain path that exists | After any other `cd`: with a variable, an option, `-` or nothing, behind `\|\|`, beside `\|` or `&`, or behind a word such as `if` or `do`; after `pushd`, `popd`, `eval`, `source` |
| Behind `&&`, for what is joined to that `cd` by `&&` | After `;`, `\|\|` or a line break behind such a `cd`; after the end of a subshell, of `$(…)` or of `bash -c`, once the call has changed the folder |
| Of `-C`, `--work-tree` and `--git-dir` with a full path, always | With a variable in them, or with a relative one where the folder is not sure |
| Again, after `cd` to a full path | In a call with a here-document whose end was not found |

For every rule, the text of a here-document is no command unless a shell reads it, and a comment ends with its line.

## 6. How each thing is then held

| # | First line | Behind it | What stays possible |
|---|---|---|---|
| A1 | It lies outside the project; `Read` deny rules | The sealed guard, by name; git ignores the path | A script that opens it without naming it |
| A2 | Those listed under `sealed`: the same as A1 | The same | The others can be read |
| A3 | The plugin's files lie in its release's folder, outside every project and closed for writing. In the project the write guard holds the map and the settings | A folder that somebody changed is not used. A pull request that touches the map or the settings is reserved for the author, and check 8 fails where a file of the team's own comes in | A shell command changes a worktree's own copy of the map, and the guards read it from there; that cannot be merged unseen |
| A4 | The write guard, by role | Reserved for the author's merge; in autopilot the Coordinator merges a change of the plan, which is logged and listed | A shell command can edit them in a worktree; the pull request shows it |
| A5 | The write guard, by role | Check 4 in CI: logs only grow, and the archive does not change | The same |
| A6 | Rules 3 and 4; git itself | Commit and push early | A shell command or a script that writes a file there directly; `git update-ref` and `git branch -m` on another's local branch |
| A7 | Claude Code's permission mode | Nothing more | The same as in the author's everyday sessions |
| A8 | GitHub's protection; the command guard on `gh` and on pushes; launch commands only for the Experimenter, at the pinned commit | Nothing more | What a command can read, it can send |

## 7. Limits

| Limit | What follows from it |
|---|---|
| A script, or a plain shell write such as `echo >` to a path, is not held | It can change another role's part, or any place on this computer. What was committed and pushed is safe |
| A script can write the role markers and the author's record in the git folder | It can forge a role, the mode or an approval. A command that names the two folders is refused, also in a here-document, and the edit tools cannot write them. `/team-mode manual` lists what the record holds as typed in autopilot |
| A sealed place can be read by a script that does not name it | Held-out data that is not on this computer cannot be read |
| Check 5 judges a file by the owner of the branch, not by who wrote it | A file written into another role's worktree, inside that role's folders, passes |
| The guards read text | Rule 4 refuses the plain forms and lets through those of which it is not sure (Section 5) |
| `guarded` holds the edit tools | A role's shell command can change its own worktree's copy; the changed copy reaches the default branch only through the checks. A block on a paid or physical machine therefore needs its credentials under `sealed` |
| The deny rules are written by `setup`; the guard reads the map at each call | Between a change of `sealed` and the next `setup`, Grep and Glob are open on the new path |
| A session has the plugin of one release | The project is put on another one only while nobody holds a role in it, and a session whose release is not the one that its marker names reads and changes nothing (`docs/plugin.md`, Section 2) |
| A session keeps the settings it started with | After a change of the deny rules, the app is restarted or fresh sessions are started |
| A session that moves to another worktree after it set its role | It sets the role there again; the refusal says so |
| A session that was started elsewhere and then moved into the project | Claude Code goes on naming the folder it started in to every hook (`docs/dependencies.md`, entry 9). It has the plugin only if it was started with it, and it takes a role only in a worktree, as every session |
| A worker in a worktree of its own holds a copy of the project map there | For a worker the guards read the map of its session's folder, so that its own copy decides nothing |
| A session names its own role | `eet role set` records what the session says, once, and the session keeps it. Claude Code offers no way to bind a session of the app to a role file |
| A worker's kind is named by whoever starts it | It gives the worker nothing. Every guard judges a call by the role its session set (D-37) |
| A worker in its session's folder changes no file of the project, and no worker changes a file in a worktree other than its own | The write guard refuses both. A shell command of such a worker that writes a file is not held |
| A link in a worktree that leads to the main folder | An edit through it is judged at both ends and refused: it would change the main folder for everyone |
| Failed connections to GitHub | They were as frequent in sessions without a sandbox, and are not the protection's |

## 8. What was tried

On Claude Code 2.1.330 on macOS, on 1 and 2 Dec 2026, in throwaway projects.

| What | Result |
|---|---|
| A project that 0.11.0 had installed with the sandbox on, updated | The sandbox setting and 25 `Edit` rules gone, the `Read` rules kept, `status` without a difference |
| The guards of an installed project, fed the calls of a role, a worker and a session without a role | Every case of `tests/hooks/test_own_worktrees.py` as designed |
| Random command lines, run for real in `bash` and `zsh` with a stand-in for `git`, against the verdict of rule 4 | In 18,000 lines no `git` command that ran at home was refused (`tests/hooks/test_random_lines.py`) |
| The 3,411 recorded shell calls and 346 edits | By rules 2 to 5 one refusal, of a deliberate test |
| Deny rules alone, with a sealed folder outside the project and one inside it, in sessions from the command line | Refused: `Read`, `Grep`, `Glob` and `Write` there, and `cat`, `head` and `sed -i` by `~`, by `$HOME`, by the full path and after `cd`. A search of the whole project left the sealed file out. Let through: Python; `echo >` and `rm`, which the sealed guard refuses by name; and `grep -rn` in a shell, for the folder inside the project |
| git, on a branch or a worktree of another | Refused: `branch -D`, `branch -f`, `switch -C`, `checkout -B` and a fetch into a branch that another worktree has checked out, and the removal of a worktree with unsaved work. Not refused: `branch -m`, `update-ref`, the removal of a clean worktree |
| Three live sessions from the command line, in the automatic permission mode, two on the prototype and one on the built version | Ordinary work ran: joined `git` commands, `push -u`, `diff <(…)`, a Python process pool, `curl` to a host that had failed on its certificate, `mktemp -d`, `git init`. Refused: changes of another worktree and its removal, reads of a sealed file, a new file beside it, a push to the default branch |

Not tried: a session of the desktop app; a worker from its start to its end in a live session, and one that a session before `/clear` had started; a launch with raw outputs; an ordinary day of a role; Linux. No trial of them was made, on the author's word (D-66).

## 9. Decisions

| # | Point | Decision | Alternative |
|---|---|---|---|
| P1 | The sandbox | **Proposed, 2 Dec 2026:** none. It reverses the decision of 29 Nov 2026 (D-24) | On, as in 0.2.0 to 0.11.0 |
| P2 | The network | **Decided, 29 Nov 2026:** every host. It holds fully from now on | A list of hosts for each project |
| P3 | `git` | **Without object:** every command runs as any other | Nine commands outside the sandbox |
| P4 | The retry outside the sandbox | **Without object** | Not allowed |
| P5 | A wrapper around each shell call that closes other roles' parts by the operating system | **Not taken, 2 Dec 2026:** a wrapper that is missing lets a write through that a guard refuses, against D-14; it guards against what has not been seen | If a role's script ever changes another's part, this is the place to come back to |
