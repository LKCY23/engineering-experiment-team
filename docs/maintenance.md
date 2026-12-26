# Maintaining the team repository

> **Version 1.3, 26 Dec 2026. Accepted by the author. AI-drafted by Claude.**
> Changes since 1.2: the team is a plugin, and no file of it lies in a project (Sections 5 and 6, D-80). Changes in 1.2: a Chinese version is written only on the author's order; the ten that exist stay in step (Sections 5 and 7, D-46). Changes in 1.1: the Coordinator reads the team's releases and issues (Section 3, D-35). Changes in 1.0, since draft 0.2: T1 is decided as designed in Section 3, and T2 as recorded. No decision is open. Draft 0.2 had designed requests from projects in full.
> The complete design for decision 13 of `docs/DESIGN.md`: how the team repository itself is changed, tested, versioned and kept current.
> Section 11 lists the decisions.
> The Chinese version is `docs/maintenance_ZH.md`, section for section and table for table.

## 1. The rule

Every change to the team repository changes the team's rules for every project that updates to it. So every change has a reason on record, passes CI, and is merged by the author.

## 2. Who maintains it

| Party | Does |
|---|---|
| The maintainer | A Claude Code session that the author starts in the team repository. It turns requests into changes, opens their pull requests and makes the releases. It is not one of the seven roles |
| The author | Decides which requests are taken up, and merges every pull request |
| A project's roles | Never change the team repository. They send requests (Section 3) |

## 3. Where changes come from

### 3.1 Sources

| Source | Example | How it reaches the team repository |
|---|---|---|
| The author | A new rule, a new role, a changed procedure | The author asks the maintainer, who opens the issue |
| A change in Claude Code | A renamed field of the role files, a new hook event, a changed limit | The maintainer opens the issue (Section 8) |
| A project | A lesson with the scope `team`; a fault in a team file; a role's proposal for a better procedure | A request, as in Sections 3.2 to 3.8 |

Every change starts as one issue in the team repository, labelled by its kind: `author`, `claude-code`, `lesson`, `fault` or `improvement`.

### 3.2 A request from a project, in short

A request is written in the project and filed as an issue in the team repository once `eet check --issue-body` screens it (or after the author approves it when `request_filing` is `manual`). The issue holds only the generic part; the evidence stays in the project.

| # | Step | Who | When |
|---|---|---|---|
| 1 | Propose | A role, to the Coordinator | When it finds a fault in a team file, or when it proposes a lesson with the scope `team` |
| 2 | Draft | Coordinator | Writes the request file in the project (Section 3.3) |
| 3 | Approve | Author | Only when `request_filing` is `manual`: at the stage review, or at once for a blocking fault |
| 4 | File | Coordinator | Opens the issue from the screened request (or approved request under `manual`), and records its number |
| 5 | Settle | Maintainer and author | Take it up as a change, or close it with a reason (Section 3.6) |
| 6 | Close in the project | Coordinator | At the next update of the team, from the release notes |

### 3.3 The request file

In the project, `team/requests/TR-<number>.md`, written only by the Coordinator, as one of its records. It has two parts: the issue, exactly as it will be filed, and the evidence, which stays in the project.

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

| Status | Meaning | Set by |
|---|---|---|
| `drafted` | Written, ready to screen and file under `auto` (or waiting for the stage review under `manual`) | Coordinator |
| `approved` | The author approved filing it. The log entry quotes the author's words | Coordinator, after the review |
| `withheld` | The author decided not to file it | Coordinator, after the review |
| `filed` | The issue exists; its number is in the header | Coordinator |
| `released` | A release of the team contains the change; the version is noted | Coordinator, at the update |
| `declined` | The team repository closed the issue without a change; the reason is noted | Coordinator, at the update |

Request ids are never reused. Only `status` and `issue` in the header change; once a request is approved, its two parts are not rewritten.

### 3.4 What an issue may contain

The issue goes to a different repository, which holds no research. Its text describes the problem only in terms of the team's own parts.

| May contain | Must not contain |
|---|---|
| The team's files, sections, roles, protocol steps, hooks and checks | Data, results, numbers from runs |
| The team version | The research question, the methods under study, or any text of the plan or the paper |
| A generic description of what happened and what should change | Copies of project files, logs or outputs |
| A reference to the evidence: the project's label, the request file and a commit | The project's repository name. The project map gives a short label instead |

At the stage review the author reads the issue part against this table before approving it; the list shows the issue part in full.

### 3.5 Filing

The Coordinator files exactly the issue part of a drafted request under `auto` (the default), or of an approved request when `request_filing` is `manual`:

```
eet check --request TR-3 --issue-body > .scratch/issue-body.md && test -s .scratch/issue-body.md && gh issue create --repo <team_repository> --title "<title>" --label lesson --body-file .scratch/issue-body.md
```

It then confirms the created issue's body is non-empty with `gh issue view`, writes the issue's number into the request file, sets its status to `filed`, and logs it.

| Held by | Rule |
|---|---|
| The command guard | Allows `gh issue create` on the team repository only for the Coordinator, only with `--request` naming a `drafted` or `approved` request (only `approved` when `request_filing` is `manual`), and only once per request. Lets the Coordinator read there, with `gh release view`, `gh release list` and `gh issue view`. Refuses every other command on the team repository: comments, edits, closing, pushes and pull requests |
| `eet check --issue-body` | Prints only the issue part. As a simple screen, it refuses an issue part that names a path outside the team's files, or holds anything that looks like data: tables of numbers, run ids, file contents |
| `team check` | Every request is in a valid status; every `filed` request has an issue number (and an approval in the log when `request_filing` is `manual`); no two requests share an issue |

### 3.6 Settling an issue in the team repository

| Outcome | Who | How |
|---|---|---|
| Taken up | Maintainer, with the author | A branch and a pull request as in Section 4. The pull request closes the issue when the author merges it |
| Declined | Author | The maintainer closes the issue with the reason |
| Duplicate | Maintainer | Closed, with a link to the issue it repeats |

At each release the maintainer reviews every open issue: taken up, kept, or closed with a reason (Section 9).

### 3.7 How the project learns the outcome

In the project only the Coordinator reads the team repository, and only its releases and issues. The outcome arrives with the next update of the team: the release notes list the issues that each release closed, with their outcome. At that update the Coordinator sets the status of each request to `released` or `declined`. A request that is still `filed` after an update is still open in the team repository.

### 3.8 Machine-account mode

In `machine` mode the machine account needs access to the team repository to open issues, so the author adds it there as a collaborator too. Its write access there is then held back by the command guard alone.

## 4. Branches and pull requests

| Point | Rule |
|---|---|
| `main` | Protected: a pull request is required, the required checks must pass, there is no exemption for admins, and squash is the only merge method |
| One change | One issue, one branch `c/<issue>-<short-name>`, one pull request |
| Merge | By the author, every time |
| After the merge | The branch is deleted, the pull request closes the issue, and worktrees are closed as in Section 12 of the task workflow |

The body of a pull request:

```
Closes:     #<issue>
Kind:       patch | minor | major
Changed:    the files, by folder
Tests:      the cases added or changed
Documents:  the sections changed, in both languages
Migration:  the note, for a major change
```

## 5. CI

| Check | What it verifies | Required |
|---|---|---|
| repo-checks | Runs `tests/repo`: bilingual document parity, document links, role-file headers, `VERSION` and `CHANGELOG.md` release rules, credential scan, and the repository's CI workflow | Yes |
| tests | Runs the rest of `tests/`: every hook refuses its trial cases; every check of `team check` fails on a fixture built to break it; the cases of Section 9 of the deployment design pass on a project made for the test | Yes |
| status-page | Tests and builds `status/ui` when `status/ui/` or `.github/workflows/ci.yml` changes (and on every push to `main`) | Yes |

Every job defaults to `ubuntu-latest` and may be routed to another runner (such as a `self-hosted` machine) by setting the repository variable `TEAM_CI_RUNNER`.

## 6. Versions and releases

| Point | Rule |
|---|---|
| The number | Three parts, as in Section 8 of the deployment design: a change of wording; a new ability that leaves the records unchanged; a change of a record format or a rule |
| A release | After the merge the maintainer tags the merge commit `v<version>`, and publishes the release with the `CHANGELOG.md` entry as its notes and the built status page as the file `status-page.tar.gz`, which `tools/release_page.sh` makes. A project takes published releases only (`/team-update`). The notes list every issue closed since the last release, with its outcome: released or declined |
| What a project may update to | Tagged releases only. `installed.py` takes the files of the tag, never those of a working folder, and `.installed.json` names the tag, its commit and the checksum of each file |
| A release that changes a record format | Raises `record_format`, and its release notes give the steps for a project. No role is set in a project whose records have a form that the release does not read (`docs/plugin.md`, Section 2) |

## 7. Documents and decisions

| Point | Rule |
|---|---|
| The documents in `docs/` | They are the specification. A change of behaviour changes its document in the same pull request, together with the Chinese version where the document has one. A new document is written in English only; a Chinese version is written when the author orders one |
| Decisions after the design is accepted | Recorded in `docs/decision-log.md`, append-only, in the form of Section 8 of the decision rights. Section 12 of the design stays as the record of the first round of decisions |
| What the team depends on in Claude Code | Listed in `docs/dependencies.md`: each field, tool, hook event and behaviour the team relies on, with the page it comes from and the date it was last confirmed |

## 8. Keeping up with Claude Code

| When | The maintainer |
|---|---|
| Before each minor or major release | Reads the Claude Code pages that `docs/dependencies.md` lists, and confirms each entry or opens an issue labelled `claude-code` |
| After Claude Code itself is updated on the author's computer | Runs the tests again, and re-tests those assumptions of Section 13 of the design that the update could touch |

## 9. Housekeeping

| Rule | Detail |
|---|---|
| No direct pushes | Nothing is pushed to `main`, and nothing is force-pushed |
| No credentials | No token, key or password in the repository. CI scans every pull request for them |
| Open issues | Reviewed at each release: taken up, kept, or closed with a reason |
| Worktrees and branches | Closed as in Section 12 of the task workflow |

## 10. Getting there from now

| # | Who | Does |
|---|---|---|
| 1 | Maintainer | Pushes the branch `design/team-design`, and opens its pull request |
| 2 | Author | Merges it |
| 3 | Author | Protects `main`, and sets the repository settings of Section 4 |
| 4 | Maintainer | Adds `VERSION`, `CHANGELOG.md`, `docs/decision-log.md` and `docs/dependencies.md`, and the CI of Section 5 as each part is built |

From step 3 on, every change follows this document.

## 11. Decisions

| # | Point | Decision | Alternative |
|---|---|---|---|
| T1 | How requests from a project reach the team repository | **Decided, 28 Nov 2026:** as in Section 3: written in the project, approved by the author at the stage review, filed as an issue with generic content only | — |
| T2 | What a project may update to | **Decided, 28 Nov 2026:** tagged releases only, read from git | — |
