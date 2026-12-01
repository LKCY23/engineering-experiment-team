# The close of a stage

Run by the Coordinator, with every role doing its part. A stage is not closed while any line of this list is open.

## 1. The list

| # | What | Who | How it is shown |
|---|---|---|---|
| 1 | Every task of the stage is closed or dropped | Coordinator | The board; `python3 .claude/team/check.py` |
| 2 | Both logs are complete: every run has its row, every problem its decision | Coordinator | The experiment log's sections of the stage |
| 3 | The stage note has its audit, and the audit's verdict is "pass" | Analyst, Reviewer | The note and the audit under the results folder |
| 4 | Every class 2 entry, every delegated choice and every decision taken while the author was away is listed for the author | Coordinator | The list of Section 2 |
| 5 | The merges that touched a reserved path are listed | Coordinator | `python3 .claude/team/check.py --reserved-merges <stage>` |
| 6 | Each role has made its leave check and sent its proposals for lessons | Every role | `python3 .claude/team/check.py --leave` |
| 7 | The lessons are reviewed: new ones verified and entered, unused ones flagged, requests to the team drafted | Coordinator | The lessons files and the requests folder |
| 8 | The learning report is made | Coordinator | `python3 .claude/team/check.py --learning-report` |
| 9 | Raises of the model policy are proposed, where the same rule raised the same kind of work more than once | Coordinator | A change to the policy file, for the author |
| 10 | Superseded files are in the archive folder | Every role | `team check`: nothing under the archive changed |
| 11 | Every worktree is closed or still needed. The role markers stay: they lie in git's own folder and name only their sessions | Coordinator | `git worktree list` |
| 12 | The records pull request for the close of the stage is open | Coordinator | Its body names the log entries, lessons and requests |

## 2. What the author reviews

| Item | The author |
|---|---|
| Each class 2 entry, each delegated choice and each decision taken while the author was away | Marks it confirmed or overridden. The Coordinator records the marks in a new log entry, and opens a task for each override |
| The stage note and its audit | Accepts the note, or asks for more |
| Each provisional lesson, with its evidence | Approves it, which makes it active, or rejects it |
| Each lesson not applied in two stages | Keeps it or retires it |
| Each drafted request to the team | Approves its filing, or withholds it |
| The reserved merges of the stage | Sees the list |
| The learning report, beside those of earlier stages | Reads the trend |
| The proposed raises of the model policy | Decides |

## 3. After the review

| # | Step |
|---|---|
| 1 | The Coordinator writes the log entry with the author's marks and decisions, in the author's words. `python3 .claude/team/check.py --closing` then confirms that no class 2 entry and no delegated choice is left unmarked |
| 2 | The statuses change: lessons to active or rejected, requests to approved or withheld. Where the author accepted the stage note, the Coordinator sets it to accepted with `python3 .claude/team/check.py --accept-note <stage folder>`, on `records`: the tool changes that one line, and only once the audit has passed. Nobody edits the line by hand |
| 3 | Approved requests are filed in the team repository, one issue each |
| 4 | The records pull request merges: by itself, or by the author where it is reserved, as it is when it carries an accepted note. The stage is closed on the board |
