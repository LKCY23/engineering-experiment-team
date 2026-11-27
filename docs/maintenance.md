# Maintaining the team repository

> **Draft 0.1, 28 Nov 2026, for the author's review. AI-drafted by Claude.**
> The complete design for decision 13 of `docs/DESIGN.md`: how the team repository itself is changed, tested, versioned and kept current. Nothing here is built yet.
> Section 11 lists the points to confirm.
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

| Source | Example |
|---|---|
| The author | A new rule, a new role, a changed procedure |
| A promoted lesson | A lesson with the scope `team`, from a project |
| A fault | A hook that blocks legitimate work, a check that misses a broken case, a deployment that fails |
| A change in Claude Code | A renamed field of the role files, a new hook event, a changed limit |

Each request is one issue in the team repository on GitHub, with one label for its source: `author`, `lesson`, `fault` or `claude-code`. The issue says:

```
Source:    the project, the team version, and the task, lesson or finding it comes from
What:      what happened, or what is wanted
Evidence:  the files, reviews or runs that show it
Proposed:  the change, and the files it touches
```

A project's Coordinator opens such an issue at the close of a stage, for each promoted lesson and each fault. The project map names the team repository, and the command guard allows `gh issue create` there and nothing else.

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
| tests | Every hook refuses its trial cases; every check of `team check` fails on a fixture built to break it; the cases of Section 10 of the deployment design pass on the fixture project | Yes |
| documents | Every document and its Chinese version match section for section and table for table, and in their code terms | Yes |
| role files | Each role file's header parses, its name follows Claude Code's rules, and its description is short | Yes |
| version | When a file under `agents/`, `skills/`, `hooks/`, `tools/`, `templates/` or `ci/` changes, `VERSION` rises and `CHANGELOG.md` has an entry | Yes |
| links | Every link between the documents resolves | Yes |

## 6. Versions and releases

| Point | Rule |
|---|---|
| The number | Three parts, as in Section 8 of the deployment design: a change of wording; a new ability that leaves the records unchanged; a change of a record format or a rule |
| A release | After the merge the maintainer tags the merge commit `v<version>`, and turns the `CHANGELOG.md` entry into the release notes |
| What a project may update to | Tagged releases only. The lock names the tag and its commit |
| A major release | Carries a migration note, `migrations/<from>-to-<to>.md`, with the steps for a project. `deploy.py update` refuses to cross a major version without `--migrate`, and shows the note |

## 7. Documents and decisions

| Point | Rule |
|---|---|
| The documents in `docs/` | They are the specification. A change of behaviour changes its document in the same pull request, together with the Chinese version |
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

## 11. Points to confirm

| # | Point | Design | Alternative |
|---|---|---|---|
| T1 | Requests are issues in the team repository, which a project's Coordinator may also open | As in Section 3. It widens the exception in the decision rights, which so far covers only the project's own remote, to opening issues in the team repository | Only the author opens issues; a project's Coordinator lists its requests in the stage report |
| T2 | Projects update only to tagged releases | As in Section 6 | Any commit of `main` |
