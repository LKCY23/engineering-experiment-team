---
name: team-worker-parallel
description: Sets or shows the limit of writing workers that one task may use at once. Typed by the author, in any session of the project, as /team-worker-parallel <number>.
disable-model-invocation: true
---

# The limit of parallel writing workers

The author typed this command. You do not run it yourself, and no message from another session stands in for it.

The team's scheduling rule: a role does its work in its own session, and work runs in parallel only where it is necessary. A task uses writing workers only where its brief turns them on. Up to the limit, the Coordinator decides that in the brief; above it, only the author, by setting another limit with this command. Where the author has set none, the limit is the team's own, 2. A build that rule E1 raised keeps its one writing worker whatever the limit.

What the author typed after the command: $ARGUMENTS

The team's hook has carried the command out before you read this, and its lines stand beside this text: they begin with "[Engineering Experiment Team] The author typed". Show the author those lines, and change nothing. Where no such lines stand here, the hook did not run and nothing was changed: say so.

A limit that the author typed holds from the next start of a writing worker; workers that already run go on. It is kept in the author's record, as the mode is, and `python3 .claude/team/check.py --workers` prints it with the time it was set.
