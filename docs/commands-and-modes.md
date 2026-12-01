# Slash commands and the two modes: the complete design

> Version 1.0, 1 Dec 2026, by the maintainer. Accepted by the author, with the answers of Section 15.
> "Tried" means tried today in a throwaway project with Claude Code 2.1.330. "Not tried" is said where it holds.

## 1. What it must do

| # | The author's demand | Answer |
|---|---|---|
| 1 | A team command can be typed in the project where the team works | Every team command is carried out by a hook. It works in any session of the project (Section 2) |
| 2 | A switch between "I am here" and "I am away" | `/team-mode here`, `/team-mode away` (Section 4) |
| 3 | While the author is away, the team goes on | The Coordinator decides whatever can be undone, with the Reviewer as second key (Sections 4 and 5) |
| 4 | The author is not the team's permanent checker | Fewer things wait in both modes (Section 3), and one typed line settles what does (`/team-approve`) |

Three rules carry the design:

1. **A typed command acts by itself.** It needs no shell of the session, and it asks for no second yes.
2. **Undoable goes on, not undoable waits.** A step that `git` or a repeated task can take back does not wait while the author is away.
3. **Only the map reserves.** A role holds nothing back by its own reading of a class.

## 2. How a typed command works

When a person types `/team-mode away`, Claude Code fires the hook event `UserPromptExpansion` before the session sees anything. The team's new hook, `author_command.py`, runs at that event.

| Property | Result |
|---|---|
| Hooks run outside the sandbox | Tried: under the project's kind of sandbox the hook wrote into the git folder and the home folder and opened a port |
| It sees the command, its arguments, where the command is defined, and the session's permission mode | Tried |
| It fires on the path by which the desktop app feeds the engine, also with a reminder in front of the text | Tried on that path from the command line. Not tried: the app itself, the phone, and a command typed while the session is working |
| The model calls the command itself | Tried: refused, no hook fired |
| The command stands inside a longer message, or on a later line | Tried: no hook fired |
| A subagent gets the command as its whole prompt | Tried: no hook fired |
| A role's shell starts a second Claude Code with the command | Tried: the hook ran inside the sandbox and could write nothing |
| Another session sends the command as a message | Known from an earlier try: it arrives as text. Not tried again |
| A session is started with the command as its whole prompt and no background text | **Not tried.** Every start so far carried a preface, which breaks the command. A guard refuses it (Section 6) |

D-33 rested on "a hook sees no word of the author". That was true of the events known then. It is no longer true, and this is what makes the switch possible.

**What the hook does, each time:** checks the form; acts; writes one line into the author's record (time, session, the line as typed, the result); and hands the session a short text to show. Where the form is wrong it says the right forms and changes nothing. Where it fails it says so, and nothing has changed.

**The author's record** is `<git folder>/team-author/`: `commands.jsonl` and `mode.json`. It lies beside the role markers. The write guard closes it to the edit tools, and an entry of its own in the sandbox's closed paths closes it to every shell (tried with such an entry, from the main folder and from a worktree: writing and renaming were refused). Only the hooks write it. A missing or unreadable `mode.json` means **here**.

## 3. What changes in both modes

These repair faults of last night that have nothing to do with being away.

| Today | New |
|---|---|
| The whole records pull request is reserved when it touches the delegations file | The delegations file is not reserved. The guard reads the difference: a new entry with status `proposed`, and any entry that becomes `withdrawn`, pass. An entry that becomes `in force` passes only if the author's record holds the typed approval of exactly that text. Any other change of the file is refused |
| A delegation takes effect by the author's merge | By `/team-approve G-4`, typed |
| "The code that guards held-out data" is reserved (a part of R4) | It is ordinary code: Reviewer's pass, green checks, merged by itself. Its review has one fixed check more: every held-out item is still refused, and nothing new is opened. What protects the data is that they are sealed, which stays reserved (R1). R4 keeps the data and the results computed on them |
| The Coordinator may hold back a pull request because its subject sounds reserved | Forbidden. The map decides, and the guard. If the Coordinator thinks the map has a gap, it puts that on the author's list and merges |
| "The author's list" is named in the texts and has no place, so it was repeated in every message | A section of the board, `For the author` (Section 7). It is shown by `/team-mode` and by the status page, and is not repeated in messages |
| The limit of parallel writing workers needs a typed command and then a merge | The typed command is enough; the Coordinator's entry merges by itself. The worker guard still reads the entry on the default branch, so D-43's history stays |
| **A hole found today:** the write guard closes the role markers in the git folder, and the command guard refuses a command that names their folder. The sandbox does not close them: a folder there without a closing entry was written by a sandboxed shell, from the main folder and from a worktree. So a command that reaches the folder without naming it could make a role the Coordinator (not tried on a real project) | The same closing entry for the role markers and the workers' records. Without it neither the mode nor the second key could be trusted |
| `/team-protocol` and the five `/team-review-*` fill the author's menu | `user-invocable: false`: hidden from the menu, still loaded by the roles |

## 4. The two modes

`/team-mode` belongs to the project: one switch for all its sessions.

| | Here (the default) | Away |
|---|---|---|
| Who decides class 1 and 2 choices | The roles, as today | The same |
| Who is asked | The author, through the Coordinator, as a choice | Nobody. The question goes on the author's list, and other work goes on |
| Who holds the author's undoable decisions | The author | Coordinator **and** Reviewer together (Section 5) |
| Hard limits that cannot be undone | The author, each time | Nobody. They wait |

### 4.1 Who decides what

| # | Matter | Here | Away |
|---|---|---|---|
| A1 | Pull request that changes no reserved path, records included | Merges itself | Merges itself |
| A2 | Task list of a stage (gate 1) | Author | Coordinator, after the Reviewer has checked the list against the plan |
| A3 | Pull request on a reserved path that the map opens for away, for example the environment lock (gate 2) | Author | Coordinator, after the Reviewer's pass |
| A4 | A gap: the plan is silent or ambiguous (class 3, gate 5) | Author | The recommended option, **provisional**, after the Reviewer agrees that it is a gap |
| A5 | Held-out data may have reached the work through a text that was not sealed | Author | The work that may hold it is thrown away and redone by a session that has not seen it |
| A6 | Close of a stage, and the start of the next (gate 3) | Author | **Provisional**, when every "done when" passes and the audit has no open finding |
| A7 | A run that can be repeated, by a command the map allows, inside the plan's budget | Coordinator | Coordinator |
| W1 | A change of the plan, its claims, methods, metrics or acceptance (R2) | Author | Waits |
| W2 | Frozen settings, seeds and code (R3) | Author | Waits |
| W3 | Data files, manuscript, results on held-out data (R5 data, R6, R4) | Author | Waits |
| W4 | The team's own rules: roles, guards, settings, CI, the map (R1) | Author | Waits |
| W5 | A step for which the plan names the author | Author | Waits |
| N1 | Reading held-out data; paid compute; publishing or sending outside; the physical machine | Author, each time, in the session that takes the step | Never |
| N2 | A refusal got around on purpose | Author | That session stops and stays stopped |

"Waits" blocks that task and what depends on it, and nothing else.

### 4.2 Gap or change of the plan

One question decides between A4 and W1: **must any sentence of the published plan, or of a file it names, be changed for the choice to be true?** If yes, it is a change and waits. If the sentences can stand and only leave something open, it is a gap. When Coordinator and Reviewer do not both say "gap", it waits.

Last night's four questions as examples: which values the steps on a non-working day use, 29 Sep 2023, 1 Oct 2024: gaps. The PV factor 0.66: the value that stands is used, and the question waits without blocking.

### 4.3 What is provisional

A provisional choice is a log entry with `Away: A4` (or A6) and the option taken. Work goes on from it. When the author returns, each is confirmed or overridden. An override opens a task to redo the work, as at a stage's close today. **This is the price of the mode:** what was built on an overridden choice is done again.

Two bounds: a provisional choice is never frozen, and a provisional stage close accepts no stage note and activates no lesson. Those stay the author's.

### 4.4 Starting and ending

| Typed | Effect |
|---|---|
| `/team-mode` | Shows the mode, the sessions with their roles, and the author's list |
| `/team-mode away` | Hands over until taken back |
| `/team-mode away <your words>` | The same, with an end or a limit in your own words, in any language (Section 4.5) |
| `/team-mode here` | Takes back at once. Shows what was merged, what is provisional, what waits |

Typed in the Coordinator's session, `away` also lets that session go on in the same turn: it reads the board, starts the role sessions that this stage and the next need, and sets its hourly check (Section 8). Typed elsewhere, the mode holds at once, and the answer says which sessions are missing.

Anything the author types while away counts as the author's word and does not end the mode.

A project can narrow the mode in its map, without a release:

```
"away": { "merge": ["env/**"], "off": ["A4", "A6"] }
```

`merge` names reserved paths that the Coordinator may merge while the author is away; a path of R1 is never open, whatever the list says. `off` switches rules off. The default is `{"merge": [], "off": []}`: all rules on, no reserved path open.

### 4.5 An end or a limit in the author's words

| Typed | Read as |
|---|---|
| `/team-mode away` | No end, until `/team-mode here` |
| `/team-mode away until 8 tomorrow morning` | Ends on 2 Dec, 08:00 |
| `/team-mode away until stage 3 is done` | Ends with the provisional close of stage 3 |
| `/team-mode away two days, but do not start the proposed method` | Ends on 3 Dec, at this hour; no task of stage 4 starts |
| `/team-mode away tonight, leave the gaps in the plan to me` | Ends at 08:00; A4 is off |

| # | Step |
|---|---|
| 1 | The hook switches to away at once and keeps the words as typed. Plain forms, such as `8h`, `until 08:00` and `stage 3`, it reads itself |
| 2 | Any other words the Coordinator reads in the same turn and records as a fixed form: an end time, a last stage, tasks that do not start, rules that are off. It may ask one question, because the author is still there |
| 3 | It shows the reading in one line: "Away until 2 Dec 08:00 or the close of stage 3, whichever comes first. Gaps in the plan wait for you." Retyping the command corrects it |

| Rule | Why |
|---|---|
| Words can only narrow the mode, never widen it. "You may also change the plan" is refused, with the reason | A misreading can at worst leave plain away. It can give no role a new right |
| Until the reading is recorded, A2 to A6 do not work | Words that nobody read must not count as no limit |
| The guards enforce the fixed form: after the end time the mode is here; `role.py set` refuses a task of a later stage or one that is barred; a rule that is off gets no second key | The end does not rest on the Coordinator's memory |
| Words that no guard can check, such as "until something looks odd", are kept as an instruction, and the line says that only the Coordinator watches it | The author knows which ends are firm |
| Free text is read in the Coordinator's session only. Elsewhere the plain forms work, and the answer says so | One reader |
| `/team-approve` takes free text too, with one line more (Section 9.1) | A misread end falls back to plain away; a misread approval would merge the wrong thing |

At an end the team finishes nothing new: running work is handed over and merged where it needs no away rule, and the rest waits.

## 5. The second key

While the author is away, every decision that was the author's needs two roles. The Coordinator proposes in writing; the Reviewer, who did not plan the work, confirms or refuses.

| Rule | Coordinator writes | Reviewer answers |
|---|---|---|
| A2 | The task list on the board | Each task cites the plan; nothing in it belongs to W1 to W5 or N1 |
| A3 | The pull request, with the classes it touches | A pass that names the reserved path and why it is safe |
| A4 | The decision request in its usual form: question, options, recommendation, evidence | "Gap" or "change", and whether the option contradicts a written sentence |
| A5 | What was seen, by whom, and which commits rest on it | Whether the list of what is thrown away is complete |
| A6 | The "done when" commands with their output | The audit, with no open finding |

For A3 the key is the review on the task's branch, as today. For the others the Reviewer gives it with one command:

```
python3 .claude/team/role.py second-key A4 D-325 yes "Section 4.2 leaves the non-working days open; option 1 contradicts no sentence"
```

The command guard records it, as it records a role: it knows which session calls, so no other role can give the key. The record lies in the git folder, closed as in Section 3. The request has its log number first. The Coordinator copies the sentence into the entry. Without the record the choice is not taken. If the two disagree, it waits.

## 6. What holds it

| Guard | Change |
|---|---|
| `author_command.py` (new; `UserPromptExpansion`) | Carries out the typed commands |
| Write guard, sandbox | Close the author's record to every session |
| Command guard, merge check | Reads the mode. Away: a reserved pull request merges only if every reserved path is under `away.merge`, with the exact commit named. The delegations rule of Section 3. Nothing else is loosened |
| Question guard (new; on `AskUserQuestion`, role sessions) | Away: refuses, and says to put the question on the list. Tried on the path the app uses: refused, the session went on |
| Permission guard (new; on `PermissionRequest`, role sessions) | Away: refuses the request with the same words, so that no session hangs on a question nobody answers. Not tried |
| Session guard (new; on the tools that start, message, schedule or type) | Refuses a text with a line that begins with `/team-`. For a role it also refuses the terminal tool, which runs outside the sandbox and which no guard sees today. Not tried |
| `team check` | Accepts `Away: A4` as the authority of a class 3 entry only where the log holds the author's hand-over before it and the entry names the second key; on the author's machine it also compares the key with the record. Reports every provisional entry that is unmarked at a close |

What this does not hold: one GitHub account is used by everyone, so GitHub cannot tell the author's merge from a role's. That is as today (W11). The close of a stage lists every merge that touched a reserved path.

## 7. Records

**The author's list**, a section of the board:

```
## For the author
| No. | Since | What | Blocks | Settle it with |
|---|---|---|---|---|
| L-4 | 1 Dec 05:53 | Made-up example: a new package, pull request 14, changes env/ (R5) | S2-T3 | /team-approve PR 14 |
| L-5 | 1 Dec 05:14 | Four edge cases of the specification | nothing: provisional, D-325 | confirm or override |
```

`team check` fails a records pull request in which a blocked task has no row.

**The log.** The hand-over and the return are entries with the command as typed. A provisional choice:

```
D-325 · 2026-12-01 · non-working days in the horizon · class 3 · provisional
Trigger:    ...
Decision:   option 1, by the Coordinator
Not taken:  ...
Away:       A4, since D-309 ("/team-mode away")
Second key: Reviewer, yes: "Section 4.2 leaves the non-working days open; option 1 contradicts no sentence"
Evidence:   ...
```

## 8. Keeping it moving

| Danger | Answer |
|---|---|
| The app starts no session in a turn that another session began | The sessions are started in the turn of `/team-mode away`, which is the author's. Two spares are started with them, for A5. A spare has no role until it replaces a stopped session, so no role ever has two sessions at work |
| The app stops passing on the notes of ended turns after many of them | A role sends the Coordinator a message at every hand-over, verdict and block. Last night such messages arrived |
| Every session is idle and nobody notices, or a usage limit stopped one | An hourly check of the Coordinator: read the board, wake who has work. It ends with `/team-mode here`. Not tried |
| A permission question hangs a session | The permission guard. The hook also sees the mode of the session where the command was typed, and warns if it is not the automatic one |
| The Mac falls asleep | The hook starts `caffeinate -i` and ends it on return. A closed lid still stops everything |
| Nothing can move any more | One push notification with the list. Not one per task |

## 9. The commands

| Command | Typed where | What the hook does | What the session does |
|---|---|---|---|
| `/team-coordinate` | A session of the project | Nothing | Becomes the Coordinator, as today |
| `/team-mode [away [your words] \| here]` | Any session of the project | Section 4.4 | The Coordinator's goes on; any other shows the answer |
| `/team-approve [PR 14 ... \| G-4 ... \| all \| your words]` | Any session of the project | Below | Shows the answer |
| `/team-worker-parallel [N]` | Any session of the project | Records the number | The Coordinator writes the entry |
| `/team-dashboard [local \| lan \| public \| stop]` | Any session, in or outside a project | Connects this project, starts or stops the page, gives the addresses | Shows them |
| `/team-update [show \| migrate \| release]` | Any session of the project | Section 9.4 | Shows the answer |
| `/team-deploy [release \| what to change in the map \| merge \| settings]` | Any session, in or outside a project | Below | Prepares the map where one is needed |

### 9.1 `/team-approve`

| Form | Effect |
|---|---|
| Nothing | Shows the author's list |
| `PR 14`, or several: `PR 14 PR 15` | The hook reads it from GitHub and shows title, files and classes. It then merges it itself: squash, auto-merge, exactly this commit. A push after it voids the approval. The merge is the author's, so no guard is opened for a role |
| `G-1`, or several | Records the approval of exactly this text |
| Your words, for example `the new package and all the delegations` | The session shows what it read, item by item: "PR 14 at commit 3fa2c1 (env/), G-1, G-2, G-3". The hook keeps that reading. `/team-approve yes` approves exactly it, and anything else typed drops it |
| `yes` | Approves the reading that was shown last, and only within the hour and in the same session |
| `all` | Every pull request on the list that has the Reviewer's pass and green checks. Never one that changes the team's rules (R1): that is approved by its number |

Words select from the author's list and nothing else. They never reach a pull request that changes the team's rules (R1), and never the four N1 matters. A condition is no approval: with `PR 14, but only if it has a test` nothing is merged, and the task goes back to its owner with the condition.

Every item carries its kind: `PR 14` a pull request, `G-1` a delegation. `pr14` and `#14` are read as `PR 14`. A bare `14` is refused, and the answer says what it could mean.

A draft or a closed pull request is refused. Where the review is missing, the answer says so and merges nothing unless the number was typed alone.

### 9.2 `/team-dashboard`

The hook takes the team's installed copy (Section 9.4), connects the project in which the command was typed, and starts the page as today: one process in the background, found again by a later call. No exception of the sandbox is made, which D-58 refused. Outside a project the session does it, as today.

### 9.3 `/team-deploy` inside the project

The command brings a hook of its own with it, in its header: Claude Code registers it when the author types the command, in any session, and it runs outside the sandbox (tried). So it also works in a project that holds an older release, and the update to 0.10.0 is typed in the project (D-62). The session asks for one of six fixed steps with a call such as `echo team-deploy look`; the hook does it and answers.

| Case | How |
|---|---|
| First installation | `look`, `prepare`, the map with the author, `prepare`, `open` |
| Update to a new release | `look`, `prepare`, `open`. The author types `/team-deploy merge`; the main folder follows by itself; `finish` takes the worktree away |
| Change of the map | The session writes the proposed map to `.scratch/team-map.json` and shows the changed lines; then as an update |
| GitHub settings | `/team-deploy settings` shows the differences and sets exactly them |

The hook reads the author's last typed line from the session's transcript, which no sandboxed shell writes, before it merges or sets anything.

### 9.4 `/team-update`

The project updates itself, as a package does. The hook brings the newest published release into an installed copy on this computer, checks that its tag lies on the default branch of the team repository and that nobody changed the copy, and starts the new release's own `selfupdate.py`: worktree, update, checks, pull request, merge of exactly that commit once GitHub's checks are green, main folder. The typed command is the author's yes. `show` only tells what is new; `migrate` takes a release that changes a record format.

| Told, without being asked | When |
|---|---|
| A newer release exists | In one line at the start of a session of the author's or of the Coordinator's. GitHub is asked at most every twelve hours, beside the session |
| This session began under an older release | At each turn of a role's session, until it is started fresh |
| A command of the team stands inside a message, so it did not run | At that turn |

The folder in which the team is developed is used by nothing of this. The status page with its built page, and the author's personal commands, come from the installed copy.

## 10. An evening, a night, a morning

| Time | What happens |
|---|---|
| 23:10 | The author types `/team-mode away` in the Coordinator's session, at the Mac or from the phone. Four role sessions and two spares start |
| 23:20 | The task list has its second key. Briefs go out |
| 01:05 | The specification meets four open edges. Reviewer: three gaps, one value that stands. Work goes on, provisional |
| 01:40 | A role finds that a note it read holds a whole-period statistic. Its commits are thrown away, a spare redoes the task |
| 02:30 | The test-day guard passes and merges. The loaders start |
| 05:50 | Only the split script's run is left: the plan names the author. One notification. The other tasks go on |
| 08:30 | `/team-mode here`: 6 merged, 4 provisional, 2 waiting. The author confirms 3, overrides 1, types `/team-approve PR 14` |

## 11. Last night under this design

| Stop | Then |
|---|---|
| `/team-dashboard` refused twice | Page and addresses, in that session |
| Pull request 7, three messages and a merge by hand | Merges itself. `/team-approve G-1 G-2 G-3` once |
| Pull request 11 waited 7.5 hours | Merges itself at 05:53 |
| Tasks S1-T3 and S1-T4 stopped | A5: redone by a spare |
| Four specification questions | A4: three provisional, one standing value |
| Task list started on "I trust your choice", and asked again afterwards | A2 |
| Records held behind the delegations file | Merge themselves |
| Raw files still in `data/`, split script run by the author | **Still the author's.** The plan says so, and they are data |
| server1-host: no launch command in the map | **Still the author's**, once: the map is R1 |

## 12. Decisions this changes

| Decision | Change |
|---|---|
| Decision rights, Section 4, limit 4 | The delegations file leaves it; an entry takes effect by the typed command. Roles, guards, settings and map stay |
| Decision rights, Section 4, limit 1 | Code that guards held-out data leaves it. Reading them, and results on them, stay |
| Decision rights, Section 4, limit 3 | Packages in a path that the map opens for away are covered by A3 |
| Design, gates 1, 2, 3 and 5 | Held by two roles while the author is away. Gate 4 is unchanged |
| Reserved classes (28 Nov 2026, W10) | R1 without the delegations file; R4 without guard code |
| D-33 | Its ground "a hook sees no word of the author" no longer holds. Its rule stays for N1: the word is given in the session that takes the step |
| D-34 | A breach of the kind A5 is settled by two roles while the author is away. N2 is unchanged |
| D-43 | "A command that changes the limit with no pull request" stays refused; only the second yes goes |
| D-54, and the repository settings (task workflow, 13.6) | The map and the merge stay the author's. The settings may be set by the hook, on the author's typed command and only as shown |
| D-57, D-58 | "Not inside the project" goes. In D-58, typing the dashboard command in a project now counts as naming it |

Unchanged: open network (D-24), no parallelism unless necessary (D-43), one planner (D-45), no exception of the sandbox for the page (D-58), the maintainer's review before merge (D-36).

## 13. What was tried

| # | Point | Result, 1 Dec 2026 |
|---|---|---|
| 1 | The hook on a command typed in the desktop app | Fired on all three, in the automatic mode. Not tried for certain: the phone, and a command in the middle of a turn |
| 2 | A message, and a started session, whose whole text is the command | The message fired nothing. The app's tool asked for a background text, which comes first, so such a session could not be started; the session guard refuses it as well |
| 3 | Refusing a question and a permission request | Both refused, and the session went on. A hook sees the app's own tools |
| 4 | A one-time prompt; starting or clearing a session in a turn the author did not begin | The prompt fired. Starting one at another session's request was refused by the session itself; clearing was not tried. So two spares are all the fresh sessions a night has |
| 5 | The commands, the closed records and the second key in a project that the deployment script installed | As designed, from the command line: main folder, worktree, a Developer's and a Reviewer's session |

Not tried: a night with real roles, the hourly prompt of the Coordinator, Linux.

## 14. Build order

| Step | Content |
|---|---|
| 1 | Section 3: the repairs that need no mode |
| 2 | The tries of Section 13; then the hook, the record, `/team-mode`, `/team-approve`, the guards, the second key, the checks |
| 3 | `/team-dashboard` and `/team-worker-parallel` in any session; mode and list on the status page |
| 4 | `/team-deploy` inside the project |

Steps 1 to 3 are one release, 0.10.0, and are built (D-59 to D-61). Step 4 is built as well (D-62) and is no part of a release: the author's own command lies in the team repository. Each step is shown before it is merged.

Each guard gets a test that it refuses and a test that it lets pass; the mode is tested with a missing, a broken and a forged record; the previous-release test covers the new files. A dry night in the fixture project, with made-up gaps and a made-up breach, comes before IEEE TIA.

For IEEE TIA after the release: the update; `"away": {"merge": ["env/**"], "off": []}` in its map; fresh sessions.

## 15. What the author decided, 1 Dec 2026

| # | Question | Answer |
|---|---|---|
| 1 | A gap in the plan while away (A4) | "Go on (Recommended)" |
| 2 | The next stage after a clean stage while away (A6) | "Start it (Recommended)" |
| 3 | New Python packages in IEEE TIA while away (`env/**`) | "Yes, after review (Recommended)" |
| 4 | Build | "Yes, build it (Recommended)" |
