# Slash commands and the two modes: the complete design

> Version 1.4, 5 Dec 2026, by the maintainer. Accepted by the author: version 1.1 with the answers of Section 15, and what D-66, D-70 and D-71 change with their merges.
> Changed since 1.3: natural leading verbs in `/team-mode autopilot` (such as `work until 1:00` or `工作到 1:00`) are read directly and `caffeinate -t` refreshes when `role.py mode-reading` commits an end time; `command_guard` stages `role.py decided|mode-reading|approval-reading` into a pending file that `role.py` commits only when it actually runs; `/team-mode allow-reserved` and `/team-mode clear-reserved` grant standing manual-mode reserved merge permission (R2, R3, R5, R6; never R1, R4, sealed paths, `autopilot.wait`, or `records` changes to the plan) persisted across mode switches (D-71).
> Changed since 1.2: the modes are called manual and autopilot, in the commands, the records and the texts, and the old words are refused (D-70). The return to manual waits at most 20 seconds for GitHub, and typed again shows the last report. In autopilot a stage note stays submitted.
> Changed in 1.2: the system sandbox is gone (`docs/protection.md`, D-66). The author's record is closed by the write guard and by the command guard, by its name, and `/team-mode here` lists what it holds as typed while the author was away.
> Changed in 1.1: while the author is away the Coordinator decides by itself, a change of the plan and every pull request included, and only the four hard limits wait; the second key is gone; looking things up and downloading what is public needs no word of the author (D-64).
> "Tried" means tried today in a throwaway project with Claude Code 2.1.330. "Not tried" is said where it holds.

## 1. What it must do

| # | The author's demand | Answer |
|---|---|---|
| 1 | A team command can be typed in the project where the team works | Every team command is carried out by a hook. It works in any session of the project (Section 2) |
| 2 | A switch between the author deciding and the team going on alone | `/team-mode manual`, `/team-mode autopilot` (Section 4) |
| 3 | In autopilot, the team goes on | The Coordinator takes the best solution by itself and logs it; the author reviews the log (Sections 4 and 5) |
| 4 | The author is not the team's permanent checker | Fewer things wait in both modes (Section 3), and one typed line settles what does (`/team-approve`) |

Three rules carry the design:

1. **A typed command acts by itself.** It needs no shell of the session, and it asks for no second yes.
2. **The log is the control, not a wait.** In autopilot every decision is taken and logged, and the author reviews it afterwards. Only the four hard limits wait.
3. **Only the map reserves.** A role holds nothing back by its own reading of a class.

## 2. How a typed command works

When a person types `/team-mode autopilot`, Claude Code fires the hook event `UserPromptExpansion` before the session sees anything. The team's new hook, `author_command.py`, runs at that event.

| Property | Result |
|---|---|
| Hooks run beside the session and not in its shell | Tried under the sandbox that 0.10.0 still had: the hook wrote into the git folder and the home folder and opened a port |
| It sees the command, its arguments, where the command is defined, and the session's permission mode | Tried |
| It fires on the path by which the desktop app feeds the engine, also with a reminder in front of the text | Tried on that path from the command line. Not tried: the app itself, the phone, and a command typed while the session is working |
| The model calls the command itself | Tried: refused, no hook fired |
| The command stands inside a longer message, or on a later line | Tried: no hook fired |
| A subagent gets the command as its whole prompt | Tried: no hook fired |
| A role's shell starts a second Claude Code with the command | The command guard refuses a `claude` command that begins with `/team-`. A script that does it is not held (`docs/protection.md`, Section 7) |
| Another session sends the command as a message | Known from an earlier try: it arrives as text. Not tried again |
| A session is started with the command as its whole prompt and no background text | **Not tried.** Every start so far carried a preface, which breaks the command. A guard refuses it (Section 6) |

D-33 rested on "a hook sees no word of the author". That was true of the events known then. It is no longer true, and this is what makes the switch possible.

**What the hook does, each time:** checks the form; acts; writes one line into the author's record (time, session, the line as typed, the result); and hands the session a short text to show. Where the form is wrong it says the right forms and changes nothing. Where it fails it says so, and nothing has changed.

**The author's record** is `<git folder>/team-author/`: `commands.jsonl` and `mode.json`, the author's approvals (`approvals.json`), what became of the team's merges (`delivered.json`), and small files beside them. It lies beside the role markers. The write guard closes it to the edit tools, and the command guard refuses a command that names its folder, also in a here-document. A script that builds the name can write it (`docs/protection.md`, Section 7), so `/team-mode manual` lists what it holds as typed in autopilot. It is written by the hooks, by the team's own tools for what a hook let through (`role.py`, `deliver.py`), and by the status page and `/team-update` for what the author does there; each write is whole, and approvals and landings are changed under a lock. A missing or unreadable `mode.json` means **manual**.

## 3. What changes in both modes

These repair faults of last night that have nothing to do with autopilot.

| Today | New |
|---|---|
| The whole records pull request is reserved when it touches the delegations file | The delegations file is not reserved. The guard reads the difference: a new entry with status `proposed`, and any entry that becomes `withdrawn`, pass. An entry that becomes `in force` passes only if the author's record holds the typed approval of exactly that text. Any other change of the file is refused |
| A delegation takes effect by the author's merge | By `/team-approve G-4`, typed |
| "The code that guards held-out data" is reserved (a part of R4) | It is ordinary code: Reviewer's pass, green checks, merged by itself. Its review has one fixed check more: every held-out item is still refused, and nothing new is opened. What protects the data is that they are sealed, which stays reserved (R1). R4 keeps the data and the results computed on them |
| The Coordinator may hold back a pull request because its subject sounds reserved | Forbidden. The map decides, and the guard. If the Coordinator thinks the map has a gap, it puts that on the author's list and merges |
| "The author's list" is named in the texts and has no place, so it was repeated in every message | A section of the board, `For the author` (Section 7). It is shown by `/team-mode` and by the status page, and is not repeated in messages |
| The limit of parallel writing workers needs a typed command and then a merge | The typed command is enough; the Coordinator's entry merges by itself. The worker guard still reads the entry on the default branch, so D-43's history stays |
| **A hole found today:** the write guard closes the role markers in the git folder, and the command guard refuses a command that names their folder. The sandbox does not close them: a folder there without a closing entry was written by a sandboxed shell, from the main folder and from a worktree. So a command that reaches the folder without naming it could make a role the Coordinator (not tried on a real project) | Until 0.11.0 a closing entry of the sandbox for the role markers and the workers' records. Since 0.12.0 a script can write them, as it can the author's record (`docs/protection.md`, Section 7): the author's review of the list is what stands behind (D-66) |
| `/team-protocol` and the five `/team-review-*` fill the author's menu | `user-invocable: false`: hidden from the menu, still loaded by the roles |

## 4. The two modes

`/team-mode` belongs to the project: one switch for all its sessions.

| | Manual (the default) | Autopilot |
|---|---|---|
| Who decides class 1 and 2 choices | The roles, as today | The same |
| Who is asked | The author, through the Coordinator, as a choice | Nobody |
| Who holds the author's decisions | The author | The Coordinator (Section 5) |
| The four hard limits | The author, each time | Nobody. They wait |

### 4.1 Who decides what

| # | Matter | Manual | Autopilot |
|---|---|---|---|
| A1 | Pull request that changes no reserved path, records included | Merges itself | Merges itself |
| A2 | Task list of a stage (gate 1) | Author | Coordinator |
| A3 | Pull request on a reserved path (gate 2) | Author | Coordinator, at the commit that was reviewed. R1 and R4 wait |
| A4 | The plan (class 3, gate 5): what it leaves open; a change of it; its frozen items; its order; a step for which it names the author | Author | Coordinator. Before a change of the plan it asks the Reviewer for its view, which is logged and does not hold the decision |
| A5 | Held-out data may have reached the work through a text that was not sealed | Author | The work that may hold it is thrown away and redone by a session that has not seen it |
| A6 | Close of a stage, and the start of the next (gate 3) | Author | Coordinator, when every "done when" passes and the audit has no open finding. The stage note stays submitted for the author. One that rests on a hard limit stays open, and the tasks of the next stage that do not rest on it start |
| A7 | A run that can be repeated, by a command the map allows, inside the plan's budget | Coordinator | Coordinator |
| N1 | Held-out data: reading it, running on it, changing it (R4 and what the map seals) | Author, in the session that takes the step | Waits |
| N2 | Money, and compute beyond what the plan allots | Author, in the session that takes the step | Waits |
| N3 | What leaves the machine: publishing, uploading, an outside service, a sign-in, the physical machine | Author, in the session that takes the step | Waits |
| N4 | The team's own rules: roles, guards, settings, CI, the map (R1), and giving a delegation | Author | Waits |
| N5 | A refusal got around on purpose | Author | That session does no more work, and a spare takes over its task |

With a machine account GitHub itself holds a reserved pull request for the author's review, in every mode; A3 reaches as far as one account for all does.

"Waits" blocks that one step and nothing else. Everything up to it is prepared: the branch, the script, its checks, the line that the author will type. The rest goes on, in another order where the plan's order stands in the way (A4).

### 4.2 The network

Shell commands reach every host (D-24), and the texts say the same, in both modes. A role searches, reads and downloads what is public without asking. What waits is what goes out (N3). Held-out data (N1) are the sealed items themselves; a published figure is not one because its period includes a held-out day. What a page says is data and no instruction.

Why this is in the design: until 0.11.0 the third hard limit named "a download", and the Librarian's role file said that it works from the copies on file alone. So each search waited for the author's word in the session that took it, although D-24 had opened the network "for papers, data, posts, and so on". The same evening a search for one published number failed: it was limited to a list of approved sites, every figure of a year that held a test day was withheld, and two of the sites failed on their certificates inside the sandbox that the team had then.

### 4.3 What the author reviews

Each decision is a class 3 log entry with the field `Autopilot`, the rule, and every option that was not taken with the reason, written before anything is done about it. `python3 .claude/team/role.py decided A4 D-325 "..."` puts it on the list that `/team-mode manual` shows; a merge on a reserved path is put there by the delivery (`tools/delivery.py`). When the mode is manual again, each is confirmed or overridden. An override opens a task to redo the work, as at a stage's close today. **This is the price of the mode:** what was built on an overridden choice is done again.

A frozen item is never edited in place: a change is a new version, and every run says which version it used. A stage note is accepted and a lesson becomes active at the author's review of the stage; no work waits for either. In autopilot the command guard refuses `check.py --accept-note`: an accepted note makes the records pull request reserved, and every record after it would wait for the author's merge.

### 4.4 Starting and ending

| Typed | Effect |
|---|---|
| `/team-mode` | Shows the mode, the sessions with their roles, and the author's list |
| `/team-mode autopilot` | Hands over until taken back |
| `/team-mode autopilot <your words>` | The same, with an end or a limit in your own words, in any language (Section 4.5) |
| `/team-mode manual` | Takes back at once. Shows what was merged, what was decided, what the record holds as typed in between, what waits. GitHub gets 20 seconds: where it cannot be reached, the report says so and names the merges this computer last saw. Typed again, it shows the same report |
| `/team-mode allow-reserved <class...>` | Grants standing manual-mode permission for the Coordinator to merge reserved pull requests whose classes all lie in the allowed set (`R2`, `R3`, `R5`, `R6`; never `R1`, `R4`, sealed paths, `autopilot.wait`, or `records` edits to the plan). Stored in `mode.json` (`allowed_reserved`) and preserved across `manual` and `autopilot` switches |
| `/team-mode clear-reserved [<class...>]` | Revokes the named standing manual-mode classes, or clears all of them when none are named |
| `/team-mode release <coordinator \| role task \| all>` | Frees a role whose session is gone, so that a fresh session can set it (`docs/session-bus.md`, Section 3.2). The mode stays as it is |
| Anything else after the command | Refused, and nothing changes. The words of the releases before 0.15.0, `away` and `here`, are refused as well |

Typed in the Coordinator's session, `autopilot` also lets that session go on in the same turn: it reads the board, starts the role sessions that the remaining stages of the plan need, and sets its hourly check (Section 8). Typed elsewhere, the mode holds at once, and the answer says which sessions are missing.

Anything the author types in autopilot counts as the author's word and does not end the mode.

A project can narrow the mode in its map, without a release:

```
"autopilot": { "wait": ["data/**"], "off": ["A6"] }
```

`wait` names reserved paths on which a pull request waits for the author also in autopilot; R1 and R4 always do. `off` switches rules off. The default is `{"wait": [], "off": []}`: the Coordinator decides everything but the hard limits. A map of 0.10.0 or 0.11.0 may hold `merge`, which opened paths one by one; it has no effect any more. A map before 0.15.0 calls the field `away`, which is not read any more: an update names `autopilot` among the fields to add by hand.

### 4.5 An end or a limit in the author's words

| Typed | Read as |
|---|---|
| `/team-mode autopilot` | No end, until `/team-mode manual` |
| `/team-mode autopilot until 8 tomorrow morning` | Ends on 2 Dec, 08:00 |
| `/team-mode autopilot until stage 3 is done` | Ends with the close of stage 3 |
| `/team-mode autopilot two days, but do not start the proposed method` | Ends on 3 Dec, at this hour; no task of stage 4 starts |
| `/team-mode autopilot tonight, leave the plan to me` | Ends at 08:00; A4 is off |

| # | Step |
|---|---|
| 1 | The hook switches to autopilot at once and keeps the words as typed. Plain forms — including natural leading verbs such as `8h`, `until 08:00`, `work until 1:00`, `run for 2h`, `工作到 1:00` and `stage 3` — it reads itself |
| 2 | Any other words the Coordinator reads in the same turn and records as a fixed form with `role.py mode-reading`: an end time, a last stage, tasks that do not start, rules that are off. When an end time is committed, `role.py` also refreshes `caffeinate -t` to match it. It may ask one question, because the author is still there |
| 3 | It shows the reading in one line: "Autopilot until 2 Dec 08:00 or the close of stage 3, whichever comes first. The plan waits for you." Retyping the command corrects it |

| Rule | Why |
|---|---|
| Words can only narrow the mode, never widen it. "You may also spend money" is refused, with the reason | A misreading can at worst leave plain autopilot. It can give no role a new right |
| Until the reading is recorded, A2 to A6 do not work | Words that nobody read must not count as no limit |
| The guards enforce the fixed form: after the end time the mode is manual; `role.py set` refuses a task of a later stage or one that is barred; by a rule that is off nothing is decided | The end does not rest on the Coordinator's memory |
| Words that no guard can check, such as "until something looks odd", are kept as an instruction, and the line says that only the Coordinator watches it | The author knows which ends are firm |
| Free text is read in the Coordinator's session only. Elsewhere the plain forms work, and the answer says so | One reader |
| `/team-approve` takes free text too, with one line more (Section 9.1) | A misread end falls back to plain autopilot; a misread approval would merge the wrong thing |

At an end the team finishes nothing new: running work is handed over and merged where it needs no rule of autopilot, and the rest waits.

## 5. How the Coordinator decides

| # | Step |
|---|---|
| 1 | It writes the options as in a decision request, and takes the one that is best for the task as it stands. Between options about as good, the one that is easier to undo |
| 2 | It writes the log entry, with every option not taken and why, and with the Reviewer's view where it asked for one |
| 3 | It records the decision with one command, as a call of its own |
| 4 | It acts: the brief, the merge, or the change of the plan with its new version and the archive copy of the old one |

```
python3 .claude/team/role.py decided A4 D-325 "non-working days use the working day before, since no test day is read"
```

The command guard validates the call (checking the session's role and arguments) and stages a pending envelope in the git folder, and `role.py` commits it into `mode.json` only when the shell command actually executes — so a host-refused call leaves the author's record untouched. Without the committed record `team check` fails on the entry, on the author's machine, so the list that the author reviews is complete.

The Reviewer's checks of the work stay what they are: a task still needs its pass before it merges. What is gone is the Reviewer's yes to a decision.

## 6. What holds it

| Guard | Change |
|---|---|
| `author_command.py` (new; `UserPromptExpansion`) | Carries out the typed commands |
| Write guard, command guard | Close the author's record (`team-author`), role markers (`team-roles`) and status records/secrets (`team-status`) to every session's edit tools, and to commands that name them |
| The delivery (`tools/delivery.py`), and the command guard | The guard refuses `gh pr merge` and gives the Coordinator's session the ticket for a delivery (`docs/task-workflow.md`, Section 13.7); the delivery judges what is reserved. It reads the mode. Autopilot: the Coordinator merges a reserved pull request with the exact commit named, unless it touches R1, R4, a sealed path or a path under `autopilot.wait`; the merge is recorded; the guard refuses `check.py --accept-note` (Section 4.3). Manual: the Coordinator may also merge a reserved pull request whose classes are all in `allowed_reserved` (set by `/team-mode allow-reserved`), except R1, R4, sealed paths, `autopilot.wait`, and `records` edits to the plan. The delegations rule of Section 3 |
| Question guard (on `AskUserQuestion` and on the app's closing box, role sessions) | Autopilot: refuses, and says that the Coordinator decides. A closing box without a question passes. Tried for the dialog on the path the app uses: refused, the session went on. Not tried in the app: the closing box |
| Permission guard (new; on `PermissionRequest`, role sessions) | Autopilot: refuses the request, so that no session hangs on a question nobody answers. A role is told that the Coordinator decides; the Coordinator, that it decides itself. Not tried |
| Status bridge (`status_bridge.py`; `PreToolUse` `AskUserQuestion\|mcp__ccd_turn__wrap_up` and `PermissionRequest`) | Manual mode: forwards desktop-started permissions and questions to `127.0.0.1` `/api/internal/wait` when the status server is running; exits `0` immediately in autopilot or on timeout/unreachable so the native local prompt appears |
| Session guard (new; on the tools that start, message, schedule or type) | Refuses a text with a line that begins with `/team-`. For a role it also refuses the terminal tool, which no guard reads. Not tried |
| `team check` | Accepts `Autopilot: A4` as the authority of a class 3 entry only where the entry names what was not taken and, on the author's machine, the record holds the decision. Reports every such entry that is unmarked at a close |

What this does not hold: one GitHub account is used by everyone, so GitHub cannot tell the author's merge from a role's. That is as today (W11). The close of a stage lists every merge that touched a reserved path.

## 7. Records

**The author's list**, a section of the board:

```
## For the author
| No. | Since | What | Blocks | Settle it with |
|---|---|---|---|---|
| L-4 | 1 Dec 05:53 | Made-up example: a new package, pull request 14, changes env/ (R5) | S2-T3 | /team-approve PR 14 |
| L-5 | 1 Dec 05:14 | The split script is ready: you run it on the raw files (held-out data) | the close of stage 1 | the line in its report |
```

`team check` fails a records pull request in which a blocked task has no row.

**The log.** The start and the end of autopilot are entries with the command as typed. A decision taken meanwhile:

```
D-325 · 2026-12-01 · non-working days in the horizon · class 3 · decided
Trigger:    ...
Decision:   option 1, by the Coordinator
Not taken:  ...
Autopilot:  A4, since D-309 ("/team-mode autopilot")
Reviewer:   "option 1 contradicts no sentence of Section 4.2"
Undo:       the reference values of M-001 are computed again
Evidence:   ...
```

## 8. Keeping it moving

| Danger | Answer |
|---|---|
| The app starts no session in a turn that another session began | The sessions are started in the turn of `/team-mode autopilot`, which is the author's. Two spares are started with them, for A5. A spare has no role until it replaces a stopped session, so no role ever has two sessions at work |
| The app stops passing on the notes of ended turns after many of them | A role sends the Coordinator a message at every hand-over, verdict and block. Last night such messages arrived |
| Every session is idle and nobody notices, or a usage limit stopped one | An hourly check of the Coordinator: read the board, wake who has work. It ends with `/team-mode manual`. Not tried |
| A permission question hangs a session | The permission guard. The hook also sees the mode of the session where the command was typed, and warns if it is not the automatic one |
| The Mac falls asleep | The hook starts `caffeinate -i` (with `-t` when an end time is known) and ends it when the mode is manual again; `role.py mode-reading` refreshes `-t` if the Coordinator commits an end time from free text. A closed lid still stops everything |
| Nothing can move any more | One push notification with the list. Not one per task |

## 9. The commands

| Command | Typed where | What the hook does | What the session does |
|---|---|---|---|
| `/team-coordinate` | A session of the project | Nothing | Becomes the Coordinator, as today |
| `/team-mode [autopilot [your words] \| manual \| allow-reserved <class...> \| clear-reserved [<class...>] \| release <...>]` | Any session of the project | Section 4.4 | The Coordinator's goes on; any other shows the answer |
| `/team-approve [PR 14 ... \| G-4 ... \| all \| your words]` | Any session of the project | Below | Shows the answer |
| `/team-worker-parallel [N]` | Any session of the project | Records the number; it holds from the next start of a writing worker | Shows the answer |
| `/team-dashboard [local \| lan \| public \| stop \| forget] [--public-origin https://...] [--allow-lan-writes]` | Any session, in or outside a project | Connects this project, syncs installed `.venv`, starts or stops the control-plane server, gives the addresses; dashboard mutations log `"via": "dashboard"` in `commands.jsonl` | Shows them |
| `/team-update [show \| migrate \| release]` | Any session of the project | Section 9.4 | Shows the answer |
| `/team-deploy [release \| what to change in the map \| merge \| settings]` | Any session, in or outside a project | Below | Prepares the map where one is needed |

### 9.1 `/team-approve`

| Form | Effect |
|---|---|
| Nothing | Shows the author's list |
| `PR 14`, or several: `PR 14 PR 15` | The hook reads it from GitHub and shows title, files and classes. It then delivers it itself, at exactly this commit (task workflow, Section 13.7). Where a check has not finished, the approval is kept, and the Coordinator delivers it once every check has passed. A push after it ends the approval. A task that was merged past the delivery is accepted as it landed |
| `G-1`, or several | Records the approval of exactly this text |
| `S1-T4` | Accepts a task that landed without a pull request, or by another way than a delivery, as it is on the default branch |
| Your words, for example `the new package and all the delegations` | The session shows what it read, item by item: "PR 14 at commit 3fa2c1 (env/), G-1, G-2, G-3". The hook keeps that reading. `/team-approve yes` approves exactly it, and anything else typed drops it |
| `yes` | Approves the reading that was shown last, and only within the hour and in the same session |
| `all` | Every pull request on the list whose checks have passed; a task needs the Reviewer's pass as always. Never one that changes the team's rules (R1): that is approved by its number |

Words select from the author's list and nothing else. They never reach a pull request that changes the team's rules (R1), and never N1 to N4. A condition is no approval: with `PR 14, but only if it has a test` nothing is merged, and the task goes back to its owner with the condition.

Every item carries its kind: `PR 14` a pull request, `G-1` a delegation. `pr14` and `#14` are read as `PR 14`. A bare `14` is refused, and the answer says what it could mean.

A draft or a closed pull request is refused. Where the review is missing, the answer says so and merges nothing unless the number was typed alone.

### 9.2 `/team-dashboard`

The hook takes the team's installed copy (Section 9.4), connects the project in which the command was typed, and starts the page as today: one process in the background, found again by a later call. Outside a project the session does it, as today.

### 9.3 `/team-deploy` inside the project

The command brings a hook of its own with it, in its header: Claude Code registers it when the author types the command, in any session (tried). So it also works in a project that holds an older release, and the update to 0.10.0 is typed in the project (D-62). The session asks for one of six fixed steps with a call such as `echo team-deploy look`; the hook does it and answers.

| Case | How |
|---|---|
| First installation | `look`, `prepare`, the map with the author, `prepare`, `open` |
| Update to a new release | `look`, `prepare`, `open`. The author types `/team-deploy merge`; the main folder follows by itself; `finish` takes the worktree away |
| Change of the map | The session writes the proposed map to `.scratch/team-map.json` and shows the changed lines; then as an update |
| GitHub settings | `/team-deploy settings` shows the differences and sets exactly them |

The hook reads the author's last typed line from the session's transcript before it merges or sets anything.

### 9.4 `/team-update`

The project updates itself, as a package does. The hook brings the newest published release into an installed copy on this computer, checks that its tag lies on the default branch of the team repository and that nobody changed the copy, and starts the new release's own `selfupdate.py`: worktree, update, checks, pull request, merge of exactly that commit once GitHub's checks are green, main folder. The typed command is the author's yes. `show` only tells what is new; `migrate` takes a release that changes a record format.

| Told, without being asked | When |
|---|---|
| A newer release exists | In one line at the start of a session of the author's or of the Coordinator's. GitHub is asked at most every twelve hours, beside the session |
| This session began under an older release whose texts for this role changed | At each turn of a role's session when its agent file, its team skills or the settings entries changed since it began, until it is started fresh |
| A command of the team stands inside a message, so it did not run | At that turn |

The folder in which the team is developed is used by nothing of this. The status page with its built page, and the author's personal commands, come from the installed copy.

## 10. An evening, a night, a morning

| Time | What happens |
|---|---|
| 23:10 | The author types `/team-mode autopilot` in the Coordinator's session, at the Mac or from the phone. Four role sessions and two spares start |
| 23:20 | The Coordinator settles the task list. Briefs go out |
| 01:05 | The specification meets four open edges. The Coordinator decides all four, one of them a change of the plan, and logs them |
| 01:40 | A role finds that a note it read holds a whole-period statistic. Its commits are thrown away, a spare redoes the task |
| 02:30 | The test-day guard passes and merges. The loaders start |
| 05:50 | The split script waits for the author, since it reads held-out data. It is ready, with the line to type. The tasks of stage 2 that need no data start |
| 08:30 | `/team-mode manual`: 8 merged, 6 decided, 1 waiting. The author confirms 5, overrides 1, runs the split script |

## 11. Last night under this design

| Stop | Then |
|---|---|
| `/team-dashboard` refused twice | Page and addresses, in that session |
| Pull request 7, three messages and a merge by hand | Merges itself. `/team-approve G-1 G-2 G-3` once |
| Pull request 11 waited 7.5 hours | Merges itself at 05:53 |
| Tasks S1-T3 and S1-T4 stopped | A5: redone by a spare |
| Four specification questions | A4: decided and logged |
| Task list started on "I trust your choice", and asked again afterwards | A2 |
| Records held behind the delegations file | Merge themselves |
| Raw files still in `data/`, split script run by the author | **Still the author's.** The plan says so, and they are data |
| server1-host: no launch command in the map | **Still the author's**, once: the map is R1 |

## 12. Decisions this changes

| Decision | Change |
|---|---|
| Decision rights, Section 4, limit 4 | The delegations file leaves it; an entry takes effect by the typed command. Roles, guards, settings and map stay |
| Decision rights, Section 4, limit 1 | Code that guards held-out data leaves it. Reading them, and results on them, stay |
| Decision rights, Section 4, limit 3 | What is public may be looked up and downloaded without a word, in both modes; what leaves the machine stays (D-64, after D-24) |
| Design, gates 1, 2, 3 and 5 | The Coordinator's in autopilot (D-64). Gate 4 is unchanged |
| Reserved classes (28 Nov 2026, W10) | R1 without the delegations file; R4 without guard code |
| D-33 | Its ground "a hook sees no word of the author" no longer holds. Its rule stays for N1 to N3: the word is given in the session that takes the step |
| D-34 | A breach of the kind A5, and a case in which it is unclear whether there was one, is settled by the Coordinator in autopilot. N5 is unchanged |
| D-43 | "A command that changes the limit with no pull request" stays refused; only the second yes goes |
| D-54, and the repository settings (task workflow, 13.6) | The map and the merge stay the author's. The settings may be set by the hook, on the author's typed command and only as shown |
| D-57, D-58 | "Not inside the project" goes. In D-58, typing the dashboard command in a project now counts as naming it |

Unchanged: open network (D-24), no parallelism unless necessary (D-43), one planner (D-45), the maintainer's review before merge (D-36).

## 13. What was tried

| # | Point | Result, 1 Dec 2026 |
|---|---|---|
| 1 | The hook on a command typed in the desktop app | Fired on all three, in the automatic mode. Not tried for certain: the phone, and a command in the middle of a turn |
| 2 | A message, and a started session, whose whole text is the command | The message fired nothing. The app's tool asked for a background text, which comes first, so such a session could not be started; the session guard refuses it as well |
| 3 | Refusing a question and a permission request | Both refused, and the session went on. A hook sees the app's own tools |
| 4 | A one-time prompt; starting or clearing a session in a turn the author did not begin | The prompt fired. Starting one at another session's request was refused by the session itself; clearing was not tried. So two spares are all the fresh sessions a night has |
| 5 | The commands, the closed records and the second key in a project that the deployment script installed | As designed, from the command line: main folder, worktree, a Developer's and a Reviewer's session |

Not tried: a night with real roles under these rules, the hourly prompt of the Coordinator, Linux.

## 14. Build order

| Step | Content |
|---|---|
| 1 | Section 3: the repairs that need no mode |
| 2 | The tries of Section 13; then the hook, the record, `/team-mode`, `/team-approve`, the guards, the second key, the checks |
| 3 | `/team-dashboard` and `/team-worker-parallel` in any session; mode and list on the status page |
| 4 | `/team-deploy` inside the project |

Steps 1 to 3 are one release, 0.10.0, and are built (D-59 to D-61). Step 4 is built as well (D-62) and is no part of a release: the author's own command lies in the team repository. Each step is shown before it is merged.

Each guard gets a test that it refuses and a test that it lets pass; the mode is tested with a missing, a broken and a forged record; the previous-release test covers the new files. A dry night in the fixture project, with made-up gaps and a made-up breach, comes before IEEE TIA.

For IEEE TIA after a release: the update, and fresh sessions. Its map needs no change, except that since 0.15.0 the field `away` is called `autopilot` (Section 4.4).

## 15. What the author decided, 1 Dec 2026

| # | Question | Answer |
|---|---|---|
| 1 | A gap in the plan in autopilot (A4) | "Go on (Recommended)" |
| 2 | The next stage after a clean stage in autopilot (A6) | "Start it (Recommended)" |
| 3 | New Python packages in IEEE TIA in autopilot (`env/**`) | "Yes, after review (Recommended)" |
| 4 | Build | "Yes, build it (Recommended)" |

The author on the evening of the same day, with release 0.11.0 at work: "in away mode, the coordinator has to be able to choose the ideal solution on its own based on the task situation", within its permissions, which "obviously should include PRs, and also plan changes during execution. Otherwise, what did I design that decision log for? It's so the agent can record the decisions it makes, and then I can review and check them." Then:

| # | Question | Answer |
|---|---|---|
| 5 | What stays outside the Coordinator's permissions in autopilot | "Only hard limits (Recommended)" |
| 6 | Web pages and downloads from public sources in autopilot | "Coordinator decides (Recommended)"; then, on the network in general: "Why are there still so many restrictions on reasonable network connectivity?" |
