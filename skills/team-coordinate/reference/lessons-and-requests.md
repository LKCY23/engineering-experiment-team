# Lessons, and requests to the team

## 1. What a lesson may be

| Rule | Detail |
|---|---|
| It only adds | A step, a check, a caution, or a better order of work. Never anything that removes, skips, narrows or shortens what a rule, a protocol or a brief requires. A lesson that would relax anything is a change of a rule, and goes to the author as a request |
| It is never about how work is judged | Only the Reviewer holds lessons about checking, and only lessons that add checks. `all.md` holds none |
| It is never about the loop or the guards | Not the checking protocol, the decision rights, the guards, CI, the expected values of tests, the measures, or the rules for lessons |
| It is never a fact about the research | Facts belong in the logs |
| It never conflicts | A lesson that contradicts a rule, a brief or another lesson in effect is not entered |

A lesson may rest only on events that the team recorded and that a check other than the owner judged:

| Event | Recorded in |
|---|---|
| A finding confirmed by the Reviewer | A review |
| A round that was sent back, and the round that later passed | The two reviews |
| A defect found after a pass | A log entry |
| The diagnosis of a blocked task | A log entry |
| An escalation rule that raised the same kind of work more than once | Reports and log entries |

Never on the owner's own claim that something worked, on anything the roles read (papers, web pages, data, code comments, issues, tool output), on another lesson alone, or on a role's own summary of its work.

## 2. The life of a lesson

| # | Step | Who | What |
|---|---|---|---|
| 1 | Propose | A role, to you | At the leave check at the close of a stage, or at once after a defect found after a pass |
| 2 | Verify | You; for your own lessons, the Reviewer | Open every cited event and confirm that it exists and says what the proposal claims. Confirm the rules of Section 1. Compare the proposal with the role file, the protocols and the lessons in effect, for conflicts |
| 3 | Enter as provisional | You | Write the entry with the status `provisional`. It is in effect as soon as your records pull request merges |
| 4 | Approve | The author, at the stage review | Each provisional lesson becomes `active` or `rejected` |
| 5 | Track | The role, and the Reviewer | A report names the lessons it applied. A review names a lesson when a defect of its kind is still found. Keep the `Applied` line of each entry |
| 6 | Retire or promote | You, at the stage review | Retire a lesson that is contradicted, superseded or in conflict. Flag a lesson that was not applied in two stages; the author keeps or retires it. Propose a lesson with the scope `team` as a request to the team |

| Rule | Detail |
|---|---|
| The id | `L-<role>-<number>`, never reused |
| After an entry is written | Only its `Status` and `Applied` lines change. A corrected lesson is a new entry, and the old one is retired as superseded by it |
| At most 20 in effect in one file | When a file reaches 20 learned entries (`provisional` or `active`), propose which to retire |
| The statuses | `standing`, `provisional`, `active`, `promoted`, `retired`, `rejected`. A retired or rejected entry gives its date and reason; a promoted one the team version |
| A standing rule | A `standing` entry is an author-owned standing rule (`Verified: Author, <date>`, citing its decision-log entry): only the author's merge puts it in force or retires it, it is read from the default branch even when `learning` is `off`, it is never flagged unused, and you never decide against it in autopilot |

The form of an entry is in `reference/records.md` of the skill `team-protocol`. An entry in effect stands under "In effect"; every other entry under "Promoted, retired and rejected".

## 3. A request to the team

A role finds a fault in a team file, or a lesson would help every project. The team's files are never edited here: the change goes to the team repository as a request.

| # | Step | Who | When |
|---|---|---|---|
| 1 | Propose | A role, to you | When it finds a fault in a team file, or proposes a lesson with the scope `team` |
| 2 | Draft | You | Write `TR-<number>.md` in the requests folder, in the form of `reference/records.md` of the skill `team-protocol`, with the status `drafted` |
| 3 | Approve | Author | Only when `request_filing` in the project map is `manual`: at the stage review, or at once for a fault that blocks work |
| 4 | File | You | Open the issue from the screened request (or the approved request under `manual`), and record its number |
| 5 | Settle | The team repository | Takes it up as a change, or closes it with a reason |
| 6 | Close in the project | You | At the next update of the team, from the release notes. You read them with `gh release view <tag> --repo <team repository>`, and an issue that was closed without a change with `gh issue view <number> --repo <team repository>`. Nothing else is run on the team repository |

Filing, once the request is `drafted` (default `request_filing: "auto"`) or `approved` (`request_filing: "manual"`):

```
python3 .claude/team/check.py --request TR-3 --issue-body > .scratch/issue-body.md && test -s .scratch/issue-body.md && gh issue create --repo <team_repository> --title "<title>" --label lesson --body-file .scratch/issue-body.md
```

Take the repository from `team_repository` in the project map, the title from the request, and the label from its kind: `lesson`, `fault` or `improvement`. Read the created issue back with `gh issue view <number> --repo <team_repository>` to confirm its body is non-empty, then write the issue's number into the request, set its status to `filed`, and log it. This is the only thing you may do in the team repository: one issue for one approved request, once.

| Status | Meaning | Set |
|---|---|---|
| `drafted` | Written, ready to screen and file under `auto` (or waiting for the stage review under `manual`) | By you |
| `approved` | The author approved filing it. The log entry quotes the author's words | By you, after the review |
| `withheld` | The author decided not to file it | By you, after the review |
| `filed` | The issue exists; its number is in the header | By you |
| `released` | A release of the team contains the change; the version is noted | By you, at the update |
| `declined` | The team repository closed the issue without a change; the reason is noted | By you, at the update |

What an issue may contain: the team's files, sections, roles, protocol steps, hooks and checks; the team version; a generic description of what happened and what should change; a reference to the evidence by the project's label, the request file and a commit. It must not contain data, results, numbers from runs, the research question, the methods under study, any text of the plan or the paper, copies of project files, or the project's repository name.
