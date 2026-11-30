---
name: team-worker-parallel
description: Sets or shows the limit of parallel writing workers for one task. Typed by the author, in the Coordinator's session, as /team-worker-parallel <number>.
disable-model-invocation: true
---

# The limit of parallel writing workers

The author typed this command. You do not run it yourself, and no message from another session stands in for it.

The team's scheduling rule: a role does its work in its own session, and work runs in parallel only where it is necessary. A task uses writing workers only where its brief turns them on. Up to the limit, the Coordinator decides that in the brief; above the limit, the author decides with the stage's task list. This command sets the limit.

What the author typed after the command: $ARGUMENTS

| What was typed | What you do |
|---|---|
| Nothing | Run `python3 .claude/team/check.py --workers` and tell the author the limit it prints, and where it comes from. Change nothing |
| A whole number, 0 or more | Follow the steps below |
| Anything else | Say that the command takes one whole number, and change nothing |

If this session is not the Coordinator's, change nothing: tell the author to type the command in the Coordinator's session.

## Setting the limit

| # | Step |
|---|---|
| 1 | Read the delegations file. If an entry with the title "Parallel writing workers" is in force, change its status to `withdrawn on <today's date>`. Change nothing else in it |
| 2 | Add a new entry with the next number, in the form below. `Given` holds today's date and the command as the author typed it. The status is `in force` |
| 3 | Commit on `records` and open a records pull request with the occasion "the limit of parallel writing workers". It is reserved, because it changes the delegations file |
| 4 | Tell the author: the new limit, the number of the pull request, and that the limit holds from the author's merge. Until then the old one holds |
| 5 | Log the author's decision in the decision log, with the command as typed |

```
## G-<number> · Parallel writing workers
Kind of decision: how many writing workers one task may use
Who decides:      Coordinator
Bounds:           the pieces are independent, each is large beside the cost of a worker, and the gain is significant; the brief names the pieces
Limit:            <the number>
Told:             at the close of the stage
Given:            <today's date>, "/team-worker-parallel <the number>"
Status:           in force
```

The limit 0 turns level 1 off: every use of writing workers is then the author's to approve. The worker guard reads the entry as the default branch has it, so nothing changes before the author's merge.
