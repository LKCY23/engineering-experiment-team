# A project's own checks

A project that loads the team as a plugin holds none of the team's workflows. What GitHub checks there belongs to the project: its tests, and a check of what a pull request does to its results. This document says what the templates in `templates/project-ci/` hold. `deploy.py setup` (`docs/plugin.md`, Section 3) writes each of the three files where it is missing. Nothing writes over one, and no update of the team touches them.

It is in English only.

## 1. The files

| File | What it is |
|---|---|
| `.github/workflows/project-ci.yml` | The jobs `project-tests` and `project-integrity` |
| `ci/integrity.py` | The check. It needs git and Python 3.9 or later, and reads neither `.claude/` nor `team/` |
| `ci/integrity.json` | Its only configuration |

## 2. The workflow

| Matter | Rule |
|---|---|
| When | Both jobs run on every pull request, without a filter of paths, so that GitHub can require them by their names. `project-tests` runs on the default branch as well: tests that passed on a pull request say nothing of what another one changed meanwhile |
| `edited` | Is not among the types: a new title would cancel a run of the tests, or start another one |
| The runner | `project-tests` runs on the runner that the repository variable `PROJECT_CI_RUNNER` names, and on `ubuntu-latest` without it. `project-integrity` runs on the one that `PROJECT_CI_LIGHT_RUNNER` names, else on that of `PROJECT_CI_RUNNER`, else on `ubuntu-latest`. A runner of the project's own needs git and Python 3.9 or later. In a private repository whose account has no minutes of GitHub's left, neither job starts without one |
| The tests | Their commands stand in the workflow. Until the project writes them there, the job fails |
| A draft | Is tested like any other. A project that sets `DEFER_TESTS_ON_DRAFTS` to `"true"` leaves the tests out for a draft, and the job fails until the pull request is ready for review. It never passes without having tested |

On runners of GitHub's in a private repository, `project-integrity` costs a minute on every pull request, also where it has nothing to do.

## 3. The configuration

```json
{
  "schema": 1,
  "rules": {
    "provenance": {
      "outputs": ["results/**/tables/**", "results/**/figures/**"],
      "run_records": ["runs"]
    },
    "checksums": { "manifests": ["**/SHA256SUMS", "**/*.sha256"] },
    "archive": { "paths": ["archive/**"] }
  }
}
```

`*` is any text in one name, `?` one character of it, and `**` any number of folders. A pattern with none of them is that file, or everything in that folder.

| Situation | Result |
|---|---|
| No configuration, a rule that is not there, or no file that a rule asks of | Passes, and says "not configured" or "0 files" |
| JSON that cannot be read, an unknown key, a key twice, a wrong type, or a pattern that means nothing | Fails, so that a typing error turns no rule off |
| A pull request takes a rule or a pattern out | Passes, with a warning on the pull request |
| A part of the history is missing, or the commit to compare with | Fails: nothing was judged |

## 4. The rules

Only files that a pull request adds or changes are judged. A file that is only renamed passes as it is, unless it comes among the outputs or the lists from elsewhere. An output is judged as well where what vouches for it is no longer what it was:

| What happens to an output that was there | Result |
|---|---|
| It has no provenance file, and is untouched or renamed | Passes: it was so before |
| It is renamed together with its provenance file | Passes, unless `output` in that file still names the old one |
| It is renamed, and its provenance file stays behind | Judged |
| A provenance file comes to it, changes or goes, by a rename as well | Judged |
| Another output comes beside it, so that `<stem>.provenance.json` fits both | Judged |
| It becomes a symbolic link, also one that holds the same bytes | Judged. A changed permission is no change |

| Rule | What is checked |
|---|---|
| Provenance | The output has a provenance file with `script`, `commit`, `runs`, `output_sha256` and `script_sha256` |
| | The commit exists, and lies before the head of the pull request |
| | The script has the checksum `script_sha256` at that commit and at the head |
| | The output has the checksum `output_sha256` |
| | Each run has a record in a folder of `run_records`: a file or folder of its name, or a line in `SHA256SUMS` or in a `*.sha256` file there |
| Checksums | Each new line of a list is a SHA-256 checksum and a name, as `sha256sum` and `shasum -a 256` write them, and is not all zeros |
| | A file that is in git is hashed again. Any other is reported as "declared, not verified" |
| Archive | A file is not changed, moved or deleted. Files may be added |

| Detail | Rule |
|---|---|
| The name of a provenance file | `<file>.provenance.json` wins over `<stem>.provenance.json`. Where a stem fits several outputs, `output` in the file names the one it means |
| Further keys | Are allowed |
| A commit that a squash merge left out | `source_pr` holds the number of its pull request. The commit is then looked for in `refs/pull/<number>/head` |
| Files in Git LFS | Are judged by the checksum in their pointer |
| A name in a list | Is looked for from the list's own folder. One with a folder in it, such as `runs/r-1/a.bin`, is then looked for from the top of the repository. A bare name is a file beside the list, and never another one of that name at the top. This is the rule for the files in git. For `--data-root` see below |

### What a list of checksums is for, and what the archive is for

A list such as `SHA256SUMS` says what files were at the time that somebody wrote it down. It is there for files that are not in git: what git holds has its history already. So a line is checked when it is written, and not again when a file that it names changes later in git, nor when the list is only moved. A configuration that is changed for a later run makes the old line no less true, and correcting that line would rewrite the evidence. A list also protects nothing against a change on purpose: whoever changes the file can change its line in the same pull request.

A file in git that must stay what it is belongs under `archive.paths`. There a change fails, with its line in a list rewritten or not, and new files may be added: `runs/**/metrics.json` keeps what runs have measured. With a whole folder such as `runs/**`, a list in it to which each run adds a line could not grow any more.

Data that is not in git is checked where it lies: `python3 ci/integrity.py --base origin/main --data-root <folder>` hashes every file that a new line names, and one that is missing there is an error. Each name is looked for in that folder where the list would lie, and then at its top, a bare name as well: the folder may be laid out as the repository is, or be the very one that the list speaks of. The Reviewer runs it for a `runs` task and puts the result into the review.

`python3 ci/integrity.py --all` judges every file of a project at once, as if all of it were new. It shows what a configuration would ask of the files that are there, and changes nothing.
