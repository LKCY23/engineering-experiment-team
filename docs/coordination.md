# Coordination: one planner, and no shared pool of work

> **Version 1.0, 30 Nov 2026. An analysis, kept in the repository on the author's word. AI-drafted by Claude.**
> Why the team is coordinated by one role, why it has no shared pool of work that free roles take from, and why it has no framework for dependencies between tasks. The question was the author's; the analysis is the maintainer's (`docs/decision-log.md`, D-45).
> Section 7 states the choice and the one point that is open. Nothing here is built.
> The Chinese version is `docs/coordination_ZH.md`, section for section and table for table.

## 1. The question

The author asked two things on 30 Nov 2026. First, whether the team needs a framework for dependencies between tasks: a field that names what a task waits for, and a list of the tasks that can start. Second, whether the team would be better as a dynamic and decentralized workflow, in which whoever is free takes the next piece of work from a common pool, as in the scheduling problems of computer science.

The two are one question. A dependency graph with a list of ready tasks is the bookkeeping that a common pool needs. So the question is whether work is handed out by a coordinator, or taken by the workers.

## 2. The terms

| Term | What it is | Where it comes from |
|---|---|---|
| Work queue, also task queue, worker pool or bag of tasks | One shared queue. Any free worker takes the next task | Thread pools, message queues, the job queues of clusters |
| Work stealing | Each worker has a queue of its own. An idle worker takes a task from a busy one | The runtimes of parallel programs: Cilk in the 1990s, later Java's fork-join pool and Go's scheduler |
| Dependency scheduling | A task is ready when everything it depends on is finished. Ready tasks go into the queue | Build tools such as `make`, workflow engines, cluster frameworks |
| Pull system, or kanban | The station downstream takes work when it has room for it | Manufacturing, and from there software process |
| CPU scheduling | Which program gets the processor next | Operating systems. A neighbouring field, and not this one |
| Dominant resource fairness | How the machines of a cluster are divided fairly among users who need different resources | Cluster management. Not a way to hand out tasks |

## 3. What a shared pool of work solves

| Problem | How the pool solves it |
|---|---|
| The work is uneven and cannot be foreseen | Tasks assigned in advance leave some workers idle and others overloaded. Where each free worker takes the next task, the load evens out by itself |
| The assigner is in the way | With thousands of tasks a second, one assigner is the bottleneck and the single point of failure. A pool needs none, and work stealing removes even the crowding at one shared queue |
| Workers come and go | The task of a worker that failed goes back into the pool, and a new worker just starts taking |
| A worker is handed more than it can do | Nobody takes more than it has room for |

## 4. What it assumes

| # | Assumption |
|---|---|
| 1 | Any worker can do any task |
| 2 | There are many tasks, beside the cost of coordinating them |
| 3 | A task can be done again, or by another worker, without harm |
| 4 | Whether a task is done rightly does not depend on who did it or on what that worker knew |

## 5. What published work found

Read on 30 Nov 2026 through summaries from a web search, and not in full. No study was found that compares the two designs head to head on research work.

| Source | Set-up | Result |
|---|---|---|
| Kim, Liu and others, "Towards a Science of Scaling Agent Systems", Dec 2025 | 180 configurations: a single agent against independent, centralized, decentralized and hybrid teams | Independent agents multiplied errors 17.2 times, and centrally coordinated ones 4.4 times: the orchestrator catches an error before it spreads. Central coordination helped most on tasks that split into parallel parts. Decentralized teams were ahead only on web navigation |
| Cursor, "Scaling long-running autonomous coding", Jan 2026 | Hundreds of agents building a web browser | A flat design, in which the agents coordinated themselves with locks, failed. Planners, workers and a judge worked |
| Anthropic, "Building a C compiler with a team of parallel Claudes", Feb 2026 | 16 agents and no orchestrator. Each claims a task by writing a lock file | It worked, because a very large test suite told every agent at once whether its piece was right |
| "Language Model Teams as Distributed Systems", Mar 2026 | Teams of language models read as distributed systems | Teams help on work that splits cleanly and hurt on work that is tightly coupled. Teams that coordinate themselves meet the same conflicts and the same overhead |

The one case where a pool without a coordinator worked had an oracle: tests that judged every piece by machine. Where the pieces had to agree with each other and nothing judged them, a planner was needed.

## 6. The team against the four assumptions

| # | Assumption | The team |
|---|---|---|
| 1 | Any worker can do any task | It fails. A task has one role that may take it, by its kind, and the owner of a task is never its Reviewer. Who takes a task is fixed before it starts, so there is no load to balance |
| 2 | There are many tasks | It fails. A stage has three to ten tasks and the team has seven sessions. The author's rule is that work runs in parallel only where it is necessary (`docs/decision-log.md`, D-43). Time goes into review, runs and the author's gates, and not into handing work out |
| 3 | A task can be done again by another | It fails in part. A run on held-out data, a launch and a merge are done once, on the author's word |
| 4 | Rightness does not depend on who did it | It fails. Research has no oracle: a wrong result is silent, and the judgment is the Reviewer's and the author's. What a role knew is in its brief, which the Coordinator writes |

Two more things weigh the same way. Handing a task out is the small part of what the Coordinator does: it also writes the brief, keeps the records and logs the decisions, and a pool would replace only the handing out. And in a pool the workers make new tasks as they go, while in the team the plan is the author's and the author approves each stage's task list at gate 1. A pool would also make the work harder to supervise.

The team already has the form that the published work favours: one planner, and roles that then work at the same time, each on its own task.

## 7. The choice, and what is open

| Point | Choice |
|---|---|
| A shared pool of work, or any design in which roles take tasks themselves | Not taken |
| A framework for dependencies: a graph, a list of ready tasks, a claim on a task | Not taken |
| An outside tool that brings these, such as Beads, Backlog.md, Vibe Kanban or Task Master | Not taken. Each would be a second record beside the board, with hooks or agents of its own |
| A column on the board that names what a task waits for | Open. Its only use would be that the author sees the order at gate 1, and that a status page can show what waits on what. The author has not decided |

Order between tasks stays where it is: in the Coordinator's stage plan, in the rule that a shared change merges first, and in the inputs that a brief names.

## 8. When to look again

| Sign | Why it would change the answer |
|---|---|
| A project becomes one large coding job with a strong test suite | Then there is an oracle, and many like tasks: assumptions 1, 2 and 4 would hold |
| A role needs several sessions at once | Then a task has more than one worker that may take it, and there is a load to balance |
| A stage has far more tasks than ten | Then the order no longer fits in one reader's head, and a list of ready tasks earns its cost |

One place fits a queue today and is outside the team's rules: the Experimenter's runs on a cluster. They are many like jobs on machines that are alike, and the cluster's own job queue is the tool for them.

## 9. Sources

| Source | Address |
|---|---|
| Towards a Science of Scaling Agent Systems | https://arxiv.org/abs/2512.08296 |
| Scaling long-running autonomous coding | https://cursor.com/blog/scaling-agents |
| Building a C compiler with a team of parallel Claudes | https://www.anthropic.com/engineering/building-c-compiler |
| Language Model Teams as Distributed Systems | https://arxiv.org/abs/2603.12229 |
