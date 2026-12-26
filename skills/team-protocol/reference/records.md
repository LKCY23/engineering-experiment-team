# Records: the common header, and what each record contains

Every path below is a key of `paths` in the project map. Look the real path up there.

## 1. Kinds of record

| Kind | May change how | Examples |
|---|---|---|
| Governed | Only by the author's decision, with a new version | Research plan, delegations, project map |
| Log | Lines are added at the end; nothing is rewritten; a correction is a new entry | Decision log, experiment log |
| Work item | Its state moves forward; finished parts are not rewritten | Board, briefs, reports, reviews, change requests |
| Knowledge | Edited until checked; then changed only by a new revision that names the old one. One line is set by a tool and not by an edit: the status of a stage note, which `eet check --accept-note` sets to accepted | Mathematics items, method cards, literature answers, stage notes |
| Machine-written | Never edited by hand | Run records, raw outputs, frozen configurations |
| Derived | Never edited; made again by its script | Tables, figures |
| Frozen | Never changed | Everything under the archive folder |

## 2. The common header

Every file a role writes begins with this header. Logs keep their own entry form and take no header for each entry.

```
---
type: note
id: stage-1
role: analyst
date: 2026-12-10
status: submitted
inputs: [runs r-0001 to r-0040, commit 4f2c9e1]
supersedes:
ai-drafted: true
---
```

| Field | Values |
|---|---|
| `type` | `brief`, `inner`, `report`, `review`, `audit`, `note`, `math`, `check`, `card`, `answer`, `index`, `change`, `request` or `lessons` |
| `id` | The id of the task, the stage or the item the file belongs to |
| `role` | The role that wrote it |
| `status` | `draft`, `submitted`, `checked`, `accepted` or `superseded` |
| `inputs` | The files it rests on, each with its commit, and the run ids. A file kept outside the repository, such as a source that may not be copied into git, is named by its full path, beginning with `/` or `~`, with its checksum in the body; it is named, not checked |
| `supersedes` | The id of what this replaces, when it replaces something |
| `ai-drafted` | `true` |

Lists are written on one line, in square brackets, with commas.

## 3. Who writes what, and who checks it

| Record | Path key | Writer | Checked by |
|---|---|---|---|
| Decision log | `decision_log` | Coordinator only | `team check`: lines are only added |
| Experiment log | `experiment_log` | Coordinator only | The Reviewer, in the audit |
| Board | `board` | Coordinator only | `team check`, against the task folders |
| Task folder | `tasks` | Brief: Coordinator. Report: owner. Inner check: the owner, as its fresh worker reported it (optional, on legacy tasks). Review: Reviewer | `team check`: complete before "passed" |
| Change request | `changes` | Coordinator | Author |
| Request to the team | `requests` | Coordinator | Author, at the stage review |
| Lessons | `lessons` | Coordinator | Author, at the stage review |
| Mathematics item | `math` | Mathematician | Self-checked in its session, then the Reviewer; the author for what enters the paper |
| Reference index, cards, answers | `references` | Librarian, or Developer in a vertical baseline task | The Reviewer, when the method is reviewed; the asking role for an answer |
| Configuration | `configs` | Experimenter | The Reviewer, in the runs review |
| Run record | `runs` | The runner, never a role | The Reviewer, in the audit |
| Tables and figures | `results` | The Analyst's script | The Reviewer: made again in a clean checkout |
| Stage note | `results` | Analyst | Reviewer |
| Audit | `results` | Reviewer | The Coordinator reads it; the author at the close of the stage |
| Superseded files | `archive` | The role that supersedes the file, by copying it there as a new file | `team check`: nothing there changes |

## 4. The knowledge records

**Mathematics item**, a folder `<math>/M-<number>-<name>/`:

| File | Contains |
|---|---|
| `statement.md` | The claim, the notation, and where it is used. Header `type: math` |
| `proof.md` or `derivation.md` | The steps, ending in a status section: proved, checked numerically, sketched or open |
| `checks/` | Scripts, and their output on small cases |
| `reference-values.json` | Numbers for the Reviewer's tests, each with how it was computed |
| `check-<n>.md` | Optional historical check findings (`type: check`, with the common header); not written on routine rounds |

The status section states what the item claims, and is written before the hand-over. A claim of "proved" holds once the review of the item's task says "pass": the pass is recorded in that review, and nothing in the item is edited after it. Until then the claim is only the Mathematician's. A result taken from the literature is listed as such, for the Librarian to verify; it is never stated as verified from memory.

**Method card**, `<references>/cards/<key>.md`, header `type: card`:

| Part | Contains |
|---|---|
| Source | The full reference, and how much of it was read |
| What it defines | Each item with its page, section or equation |
| Settings | The settings the source reports |
| Must match | What our version must match |
| Left open | What the source leaves open |
| Differences | Where the source differs from the plan |

**Reference index**, `<references>/index.md`, header `type: index`, `id: reference-index`: one row for each source on file.

| Column | Contains |
|---|---|
| Key | The source's key, the one its card is named by |
| Source | The full reference |
| Copy | Where the copy lies in the project. A copy that may not be in git: its file name and its sha256 |
| Cards | The cards that rest on it |
| Answers | The answers that rest on it |

The index grows: a row is added for each new source, and its Cards and Answers are filled in as they come. It is edited in place and takes no new revision. A source that is cited and not on file is named below the table.

**Literature answer**, `<references>/answers/Q-<number>.md`, header `type: answer`: the question, and the answer with a source for each statement, or the words "not found" and where it was looked for.

**Stage note**, `<results>/<stage>/NOTE.md`, header `type: note`:

| Part | Contains |
|---|---|
| Question | What the stage set out to show |
| Runs | The runs used, by id, failed runs included |
| Analysis | The data analysis and the statistical analysis |
| Explanation | Why the results look as they do |
| Conclusions | What can be concluded, how strongly, and what cannot |
| Hypotheses | For each one: supported, contradicted or not decided, with the evidence |
| Anomalies | Anything unexpected, reported and not resolved |
| Evidence level | The level of every number, as the plan defines the levels |

No number is typed by hand: each comes from a table that a script made.

## 5. Tables, figures and their provenance

Tables are under `<results>/<stage>/tables/` and figures under `<results>/<stage>/figures/`. Each is made by a script under `<results>/<stage>/analysis/`, and beside each one lies a provenance file with the same name and the ending `.provenance.json`:

```
{
  "script": "results/stage-1/analysis/table_success.py",
  "commit": "4f2c9e1",
  "runs": ["r-0001", "r-0002", "r-0003"],
  "output_sha256": "8c1f0f0a5f2e6b0f3d5c4a1b9e7d2c6f8a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d",
  "script_sha256": "1b2a3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f809"
}
```

| Field | Contains |
|---|---|
| `script` | The script, as a path of the repository. Commit it before you make the output |
| `commit` | The commit at which the script made it |
| `runs` | The runs it rests on, by id |
| `output_sha256` | The checksum of the output, as `shasum -a 256 <file>` prints it. Write the file with the script that makes the output, so that nobody copies it by hand |
| `script_sha256` | The checksum of the script. It is the same at that commit and now: where the script changes, the output is made again |
| `output` | Only where the file is named without the output's ending and several outputs have that name: the one it speaks of |
| `source_pr` | Only where a squash merge left the commit out: the number of the pull request that keeps it |

A project may have its own check of these files, `ci/integrity.py`, which its workflow runs on every pull request. It asks for the two checksums in every output that a pull request adds or changes. One that was there before and is not touched stays as it is. Further keys are allowed.

`team check` confirms that every table and figure has this file, and that each run it names has its record (in `<runs>/`, in `<runs>/SHA256SUMS`, or in a task's `<runs>/<task>.sha256`).

The commit is the one of the task's branch at which the script made the table. After the squash merge it is no longer on the default branch: the task's pull request keeps it (`git fetch <remote> pull/<number>/head`), and the merge commit holds the script as the Reviewer ran it again in the results review.

## 6. The audit

`<results>/<stage>/AUDIT.md`, written by the Reviewer in its results configuration, before any number of the stage is used.

```
---
type: audit
id: stage-1
role: reviewer
date: 2026-12-12
status: submitted
verdict: pass
inputs: [results/stage-1/NOTE.md, commit 4f2c9e1]
ai-drafted: true
---

stage 1 · pass

Traced:      each number of the note to its run, its code commit, its frozen configuration and its data
Runs:        40 of 40 found, failed runs included
Made again:  every table, in a clean checkout; identical
By hand:     one cell recomputed from raw output: table_success, row 3, column 2
Findings: none
Not checked: none
```

A stage note takes the status `accepted` only when its audit has the verdict `pass`. The Coordinator sets it at the close of the stage, with `eet check --accept-note`, once the author has accepted the note.

## 7. Change request

`<changes>/C-<number>.md`, written by the Coordinator when the plan itself must change. Its form is in `reference/plan-change.md`.

## 8. Request to the team

`<requests>/TR-<number>.md`, written by the Coordinator when a role finds a fault in a team file or proposes a lesson for every project. It has two parts: the issue, exactly as it will be filed in the team repository, and the evidence, which stays in the project.

```
---
type: request
id: TR-3
kind: lesson
status: drafted
source: L-reviewer-3
team_version: 0.2.0
issue:
---

## Issue

Title:     Code review: compare one day built by hand with the loader's output
Concerns:  agents/reviewer.md; skills/team-review-code
What:      In a code review of a data loader, a day built by hand from the raw
           file showed a defect that every test had missed.
Change:    Add this comparison to the standing list of the code configuration.
Evidence:  project p1, team/requests/TR-3.md, commit 4f2c9e1

## Evidence

The review, the finding and the commits in this project that show it.
```

| Field | Values |
|---|---|
| `kind` | `lesson`, `fault` or `improvement` |
| `status` | `drafted`, `approved`, `withheld`, `filed`, `released` or `declined` |
| `issue` | The number of the issue, once it is filed |

The issue part describes the problem only in terms of the team's own parts. It never holds data, results, numbers from runs, the research question, text of the plan, copies of project files, or the project's repository name; the project's label stands in for the name.

## 9. Lessons

`<lessons>/<role>.md`, and `all.md` for every role. Written only by the Coordinator. The form of an entry:

```
### L-reviewer-3 · 2026-12-15 · stage 1 · from S1-T4
When:      reviewing a change to a data loader
Do:        build one day by hand from the raw file and compare it with the
           loader's output, before reading the code
Why:       a time-zone shift passed every test and was found only by the
           hand-built day
Evidence:  S1-T4 review-2.md F1; S1-T4 review-1.md (pass that missed it)
Verified:  Coordinator, 2026-12-15
Scope:     team
Status:    provisional
Applied:   0 · defects despite it: 0
```

When the situation of a lesson occurs, your report names the lessons you applied. An author-owned standing rule uses the same entry form with `Status: standing` and `Verified: Author, <date>` (citing its decision-log entry in `Evidence`); only the author's merge puts a `standing` entry in force or retires it.

## 10. Superseding a file

A replaced file is never overwritten. Copy the old file to `<archive>/<date>_<name>`, write the new one, and name the old one in the new header's `supersedes`.
