# Bringing a decision to the author, and changing the plan

Only the Coordinator asks the author. Another role that meets a class 3 choice or a hard limit stops that task and reports it to the Coordinator. While the author is away, the Coordinator decides a class 3 choice itself, a change of the plan included, and logs it for the author's review; a hard limit waits.

## 1. A decision request

One request for each decision, put as a choice between options and never as an open question.

```
Question:   one sentence, ending in a question mark
Why now:    what is blocked, and what goes on meanwhile
Options:    two to four. For each: what it changes in the claims, the experiments, the numbers and the schedule
Recommend:  one option, and the reason
Evidence:   the files, runs or findings the options rest on
```

The answer is logged in the author's own words. If the plan must change, the change request follows.

## 2. A delegation in force

Before asking, the Coordinator checks the delegations file. If a delegation in force covers the choice and its bounds hold, the choice is taken, logged with the delegation's number, and the work goes on; the author is told when the entry says. Outside the bounds the choice is the author's again. A delegation is never stretched to a neighbouring case.

## 3. A change request

`<changes>/C-<number>.md`, written by the Coordinator when the plan itself must change.

```
---
type: change
id: C-2
role: coordinator
date: 2026-12-08
status: submitted
inputs: [plan version 1.0, D-312, S2-T4 review-3.md]
ai-drafted: true
---

Problem:        what does not work with the plan as it is
Evidence:       the files, runs and findings that show it
Cause:          what was found, and by which role
Options:        each with its effect on the claims, the experiments and the schedule
Recommendation: one option, and the reason
Not affected:   the parts of the plan and of the finished work that stay as they are
```

## 4. The steps of a change

| Step | Rule |
|---|---|
| Decide | The author decides, and the decision goes into the decision log in the author's words. While the author is away the Coordinator decides, and the entry carries the field `Away` |
| Apply | The Coordinator applies it, on the branch `records`: the plan changes first, with a new version and a row in its change history, and its translation with it. Other documents follow in the same step. The old version is copied to the archive folder, as a new file. The plan and the archive are written by no other role |
| Resume | Briefs written against the old version are checked, and reissued as `brief-<n>.md` if the change touches them |

The plan is reserved: a pull request that changes it is merged by the author, or by the Coordinator while the author is away.

## 5. When work is blocked

The cause is recorded before anything is repaired.

| # | Step |
|---|---|
| 1 | The owner reports the problem and stops that task |
| 2 | The Coordinator records it in the experiment log and names the possible causes |
| 3 | The Coordinator asks the role that can tell the causes apart for evidence |
| 4 | The Coordinator writes the options, each with its effect on the claims, the experiments and the schedule |
| 5 | The decision is taken by its class |

| Possible cause | Evidence from |
|---|---|
| A defect in the implementation | Reviewer: reproduce it, and narrow it down |
| An error in the model or the derivation | Mathematician: the exact answer on a small case |
| A method that differs from its source | Librarian: what the source defines |
| A setting, a seed or a resource | Experimenter: one controlled repeat |
| The data | Developer: the loader against the raw file |
| The question itself | Coordinator: a change request to the author |
