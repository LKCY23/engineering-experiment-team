// Invented data for the page's sample mode (`?sample` in the address) and for its tests.
import type { MachineNode, PairedDevice, PairRoute, Project, PullDetail } from './model'

const PR_55: PullDetail = {
  number: 55,
  title: 'Records: freeze annealing schedule for stage 3',
  branch: 'records',
  headOid: '9c4e1a2f8b10',
  checks: [
    { name: 'tests', state: 'passing' },
    { name: 'team-check', state: 'passing' },
    { name: 'review-gate', state: 'passing' },
  ],
  reserved: ['R2', 'R3'],
  files: [
    { path: 'plan/research-plan.md', additions: 14, deletions: 3, reserved: 'R2' },
    { path: 'configs/stage3-frozen.toml', additions: 22, deletions: 0, reserved: 'R3' },
    { path: 'plan/decision-log.md', additions: 9, deletions: 0 },
  ],
  body: '## Records · stage 3 · freeze schedule\n\nOccasion:        freeze configurations before counted runs\nLog entries:     D-341, D-342\nDelegations:     none\n',
  diff: `diff --git a/plan/research-plan.md b/plan/research-plan.md
index 4a2c810..9c4e1a2 100644
--- a/plan/research-plan.md
+++ b/plan/research-plan.md
@@ -84,7 +84,11 @@
 ### Stage 3 frozen parameters
-Sweep count: 5000 (provisional)
-Seeds: 1, 2, 3
+Sweep count: 10000 (frozen after pilot variance check, D-341)
+Seeds: 1, 2, 3, 7, 11
+Timeout unit: seconds across both brief and solver config (D-342)
diff --git a/configs/stage3-frozen.toml b/configs/stage3-frozen.toml
new file mode 100644
--- /dev/null
+++ b/configs/stage3-frozen.toml
@@ -0,0 +1,8 @@
+[annealing]
+sweeps = 10000
+beta_min = 0.1
+beta_max = 6.5
+timeout_seconds = 30
+seeds = [1, 2, 3, 7, 11]`,
  comments: [
    { author: 'coordinator', ago: 35, body: 'All three required checks are green on `9c4e1a2`. Ready for your merge.' },
  ],
}

const PR_54: PullDetail = {
  number: 54,
  title: 'S3-T3: the three counted runs',
  branch: 's3/t3-runs',
  headOid: '7d1b4e90c3a2',
  draft: true,
  checks: [
    { name: 'tests', state: 'running' },
    { name: 'team-check', state: 'passing' },
    { name: 'review-gate', state: 'pending', detail: 'Waiting for a passing review on this commit' },
  ],
  reserved: [],
  files: [
    { path: 'results/stage3/run-001/metrics.json', additions: 18, deletions: 0 },
    { path: 'results/stage3/run-002/metrics.json', additions: 18, deletions: 0 },
    { path: 'team/tasks/S3-T3/brief.md', additions: 31, deletions: 0 },
  ],
  body: '## S3-T3 · The three counted runs\n\nStage and kind:  stage 3 · runs\nState:           in progress · round 1\nteam check:      10 of 10 passed\n',
  diff: `diff --git a/results/stage3/run-002/metrics.json b/results/stage3/run-002/metrics.json
new file mode 100644
--- /dev/null
+++ b/results/stage3/run-002/metrics.json
@@ -0,0 +1,7 @@
+{
+  "seed": 2,
+  "objective_best": -412.84,
+  "wall_seconds": 18.4,
+  "feasible": true
+}`,
}

const PR_52: PullDetail = {
  number: 52,
  title: 'S3-T2: frozen configurations',
  branch: 's3/t2-configs',
  headOid: '3e8a014d9f20',
  checks: [
    { name: 'tests', state: 'passing' },
    { name: 'team-check', state: 'passing' },
    { name: 'review-gate', state: 'pending', detail: 'Round 2 review in progress' },
  ],
  reserved: ['R3'],
  files: [
    { path: 'configs/stage3-seeds.toml', additions: 12, deletions: 4, reserved: 'R3' },
    { path: 'team/tasks/S3-T2/report-2.md', additions: 28, deletions: 0 },
  ],
  body: '## S3-T2 · Frozen configurations\n\nStage and kind:  stage 3 · runs\nState:           in review · round 2\nteam check:      10 of 10 passed\n',
  diff: `diff --git a/configs/stage3-seeds.toml b/configs/stage3-seeds.toml
index 12ab901..3e8a014 100644
--- a/configs/stage3-seeds.toml
+++ b/configs/stage3-seeds.toml
@@ -2,6 +2,8 @@
 [schedule]
-timeout = 30000
+timeout_ms = 30000
 seeds = [1, 2, 3, 7, 11]`,
}

const PR_56_R1: PullDetail = {
  number: 56,
  title: 'Team: tighten held-out data path in project.json',
  branch: 'team/r1-map-guard',
  headOid: 'f01a88c2d5e1',
  checks: [
    { name: 'tests', state: 'passing' },
    { name: 'team-check', state: 'passing' },
    { name: 'review-gate', state: 'passing' },
  ],
  reserved: ['R1', 'R4'],
  files: [
    { path: 'team/project.json', additions: 4, deletions: 1, reserved: 'R1' },
    { path: 'data/held-out/checksums.sha256', additions: 2, deletions: 0, reserved: 'R4' },
  ],
  body: '## Team · map guard update\n\nAdds the new held-out checksum file under `sealed` and `reserved.R4`.\n',
  diff: `diff --git a/team/project.json b/team/project.json
index 8810aa3..f01a88c 100644
--- a/team/project.json
+++ b/team/project.json
@@ -18,6 +18,9 @@
   "sealed": [
-    "data/held-out/**"
+    "data/held-out/**",
+    "results/held-out/**"
   ],`,
}

const PR_4: PullDetail = {
  number: 4,
  title: 'Records: stage 1, task list for approval',
  branch: 'records',
  headOid: 'c8201e4a7b11',
  checks: [
    { name: 'tests', state: 'passing' },
    { name: 'team-check', state: 'passing' },
    { name: 'review-gate', state: 'passing' },
  ],
  reserved: ['R2'],
  files: [
    { path: 'team/board.md', additions: 19, deletions: 2 },
    { path: 'plan/research-plan.md', additions: 6, deletions: 1, reserved: 'R2' },
  ],
  body: '## Records · stage 1 · task list for approval\n\nOccasion:        task list for approval\nBoard:           tasks added S1-T1 to S1-T3\n',
  diff: `diff --git a/team/board.md b/team/board.md
index 103ab91..c8201e4 100644
--- a/team/board.md
+++ b/team/board.md
@@ -4,3 +4,6 @@
+| S1-T1 | Environment and instance generator | code | Developer | proposed |
+| S1-T2 | Specification of the objective | mathematics | Mathematician | proposed |
+| S1-T3 | Method card: baseline solver | card | Librarian | proposed |`,
}

export const PROJECTS: Project[] = [
  {
    label: 'qubo-fixture', title: 'qubo-fixture-experiment', path: '~/qubo-fixture-experiment',
    machineId: 'mac-mini', machineName: 'Mac mini', machineOnline: true,
    pinned: true, pinOrder: 0, order: 0, archived: false,
    stage: 3, team: '0.20.0',
    mode: {
      autopilot: false,
      since: 185,
      allowedReserved: ['R2'],
      workerLimit: 2,
      lastReport: {
        merged: ['#50 S3-T1 method card', '#51 S3-T0 fixture cleanup'],
        decided: ['D-340 (A4): keep 5 seeds for stage 3 pilot'],
        waiting: ['#55 freeze schedule (R2, R3)'],
      },
    },
    stages: [
      { n: 1, title: 'Core, baselines and method card', state: 'closed' },
      { n: 2, title: 'Pilot and counted runs', state: 'closed' },
      { n: 3, title: 'New instances and frozen runs', state: 'open' },
      { n: 4, title: 'Held-out evaluation', state: 'ahead' },
      { n: 5, title: 'Tables for the paper', state: 'ahead' },
    ],
    waiting: [
      {
        id: 'w1', kind: 'answer', title: 'The developer asks for a permission: Bash', where: 'Session “Developer · S3-T4”', ago: 12,
        role: 'developer', task: 'S3-T4', session: 'Developer · S3-T4', sessionId: 'sess-dev-01',
        asks: {
          id: 'appr-1', what: 'permission', tool: 'Bash', worker: false,
          command: 'uv run pytest tests/loaders -q --full-instances',
          path: 'src/loaders/instances.py',
        },
      },
      {
        id: 'w4', kind: 'answer', title: 'The reviewer asks for your answer', where: 'Session “Reviewer · S3-T2”', ago: 9,
        role: 'reviewer', task: 'S3-T2', session: 'Reviewer · S3-T2', sessionId: 'sess-rev-03',
        asks: {
          id: 'appr-2', what: 'answer', tool: 'AskUserQuestion', worker: false,
          questions: [{
            header: 'Timeout unit',
            question: 'Brief S3-T2 specifies timeout in seconds (30s) while stage3-seeds.toml uses timeout_ms = 30000. Which contract should hold?',
            options: [
              { label: 'Normalize config to timeout_seconds = 30', description: 'Matches brief and research plan D-342; requires a 1-line edit in S3-T2' },
              { label: 'Keep timeout_ms = 30000 and log note', description: 'Accepts millisecond config and records unit conversion in D-343' },
            ],
          }],
        },
      },
      {
        id: 'w2', kind: 'merge', title: 'Records: freeze annealing schedule for stage 3', where: 'Reserved path · checks passing', ago: 35,
        role: 'coordinator', pr: 55, reserved: ['R2', 'R3'], headOid: '9c4e1a2f8b10', prChecks: PR_55.checks,
      },
    ],
    roles: [
      {
        role: 'developer', state: 'waiting', ago: 12, session: 'Developer · S3-T4', sessionId: 'sess-dev-01', task: 'S3-T4',
        title: 'Loader & checksums · S3-T4',
        waitingFor: 'A permission: Bash',
        asks: {
          id: 'appr-1', what: 'permission', tool: 'Bash', worker: false,
          command: 'uv run pytest tests/loaders -q --full-instances',
          path: 'src/loaders/instances.py',
        },
        workers: [{ id: 'a1b2', branch: 's3/t4-loader-w1', writes: true, ended: false }],
        last: [
          'The loader reads the three new instance files and passes its unit tests.',
          'To check it against the full set I need to run the project’s test command, which is outside what I may run without asking. I have stopped here.',
        ],
        messages: [
          { seq: 1, role: 'user', ago: 44, text: ['Start S3-T4: implement the parser for the three new QUBO instance files and verify SHA-256 checksums before returning matrices.'] },
          {
            seq: 2, role: 'assistant', ago: 31,
            thinking: 'Check the existing loader interface in src/loaders/instances.py and ensure we preserve deterministic float64 ordering across all three file formats.',
            thinkingSeconds: 6,
            tools: [
              { id: 't1', name: 'Read', summary: 'src/loaders/instances.py (lines 1-92)', output: 'def load_instance(path: Path) -> Instance:\n    # validates header and symmetric Q matrix\n    ...' },
              {
                id: 't2', name: 'Bash', summary: 'uv run pytest tests/loaders/test_unit.py -q',
                output: '........                                                                 [100%]\n8 passed in 0.42s',
                truncated: true,
                fullOutput: 'tests/loaders/test_unit.py::test_parse_header PASSED\ntests/loaders/test_unit.py::test_symmetric_q PASSED\ntests/loaders/test_unit.py::test_checksum_mismatch PASSED\ntests/loaders/test_unit.py::test_empty_file PASSED\ntests/loaders/test_unit.py::test_instance_a PASSED\ntests/loaders/test_unit.py::test_instance_b PASSED\ntests/loaders/test_unit.py::test_instance_c PASSED\ntests/loaders/test_unit.py::test_dtype_float64 PASSED\n8 passed in 0.42s',
              },
            ],
            text: [
              'The loader reads the three new instance files and passes its unit tests.',
              'To check it against the full set I need to run the project’s test command, which is outside what I may run without asking. I have stopped here.',
            ],
          },
        ],
      },
      {
        role: 'experimenter', state: 'working', ago: 4, session: 'Experimenter · S3-T3', sessionId: 'sess-exp-02', task: 'S3-T3',
        busyExternally: true,
        workers: [],
        queue: [
          { id: 'q-1', text: 'After seed 7 finishes, verify peak memory in results/stage3/run-003/metrics.json.', ago: 2 },
        ],
        last: ['Run 2 of 3 has finished and its record is written. Starting run 3 with seed 7.'],
        messages: [
          { seq: 1, role: 'user', ago: 28, text: ['Launch the three counted runs at the pinned commit for S3-T3 (seeds 1, 2, 7).'] },
          {
            seq: 2, role: 'assistant', ago: 4,
            tools: [
              { id: 't3', name: 'Bash', summary: 'python3 .claude/team/check.py --launch S3-T3', output: 'Pinned commit verified: 7d1b4e90c3a2 matches passed review-1.md.' },
            ],
            text: ['Run 2 of 3 has finished and its record is written. Starting run 3 with seed 7.'],
          },
        ],
      },
      {
        role: 'reviewer', state: 'waiting', ago: 9, session: 'Reviewer · S3-T2', sessionId: 'sess-rev-03', task: 'S3-T2',
        waitingFor: 'Your answer',
        asks: {
          id: 'appr-2', what: 'answer', tool: 'AskUserQuestion', worker: false,
          questions: [{
            question: 'Brief S3-T2 specifies timeout in seconds (30s) while stage3-seeds.toml uses timeout_ms = 30000. Which contract should hold?',
            options: [
              { label: 'Normalize config to timeout_seconds = 30', description: 'Matches brief and research plan D-342; requires a 1-line edit in S3-T2' },
              { label: 'Keep timeout_ms = 30000 and log note', description: 'Accepts millisecond config and records unit conversion in D-343' },
            ],
          }],
        },
        workers: [],
        last: [
          'Round 2 has started. The seeds are now listed and the checks pass.',
          'One point from round 1 is still to be checked: the unit of the timeout, which the brief gives in seconds and the configuration in milliseconds.',
        ],
        messages: [
          { seq: 1, role: 'user', ago: 15, text: ['Review S3-T2 round 2 on origin/s3/t2-configs.'] },
          {
            seq: 2, role: 'assistant', ago: 9,
            thinking: 'Compare configs/stage3-seeds.toml against brief.md Done-when line 3 and D-342. Unit mismatch needs author contract clarification before passing.',
            thinkingSeconds: 4,
            tools: [
              { id: 't4', name: 'Bash', summary: 'python3 .claude/team/check.py --task S3-T2', output: 'team check: the 10 checks of the task S3-T2\n10 of 10 passed' },
            ],
            text: [
              'Round 2 has started. The seeds are now listed and the checks pass.',
              'One point from round 1 is still to be checked: the unit of the timeout, which the brief gives in seconds and the configuration in milliseconds.',
            ],
          },
        ],
      },
      {
        role: 'coordinator', state: 'idle', ago: 38, session: 'Coordinator · stage 3', sessionId: 'sess-coord-00',
        workers: [],
        hasMoreMessages: true,
        olderMessages: [
          { seq: 1, role: 'user', ago: 180, text: ['Open stage 3 and draft briefs for S3-T1 through S3-T5.'] },
          { seq: 2, role: 'assistant', ago: 165, text: ['Stage 3 task list approved. S3-T1 merged; S3-T2, S3-T3, and S3-T4 are underway.'] },
        ],
        last: [
          'S3-T2 is in review, round 2. The reviewer’s first round asked for the frozen seeds to be listed in the configuration; the experimenter has pushed that.',
          'S3-T4 is blocked: the developer needs your permission to run the loader’s tests against the new instances.',
          'The frozen schedule is in pull request 55. Nothing else waits on me.',
        ],
        messages: [
          { seq: 3, role: 'user', ago: 45, text: ['Give me a concise status check for stage 3 before I merge PR 55.'] },
          {
            seq: 4, role: 'assistant', ago: 38,
            text: [
              'S3-T2 is in review, round 2. The reviewer’s first round asked for the frozen seeds to be listed in the configuration; the experimenter has pushed that.',
              'S3-T4 is blocked: the developer needs your permission to run the loader’s tests against the new instances.',
              'The frozen schedule is in pull request 55. Nothing else waits on me.',
            ],
          },
        ],
      },
      { role: 'librarian', state: 'ended', ago: 1300, session: 'Librarian · S3-T1', sessionId: 'sess-lib-04', task: 'S3-T1', workers: [], last: ['The method card is merged.'] },
    ],
    tasks: [
      { id: 'S3-T4', stage: 3, title: 'Loader for the new instances', kind: 'code', owner: 'developer', state: 'Blocked', step: 2, holder: 'owner', round: 1, pr: 53, checks: 'passing', branch: 's3/t4-loader', pushAgo: 40, blocked: 'Waits for your permission' },
      { id: 'S3-T3', stage: 3, title: 'The three counted runs', kind: 'runs', owner: 'experimenter', state: 'In progress', step: 2, holder: 'owner', round: 1, pr: 54, checks: 'running', branch: 's3/t3-runs', pushAgo: 25 },
      { id: 'S3-T2', stage: 3, title: 'Frozen configurations', kind: 'runs', owner: 'experimenter', state: 'In review', step: 3, holder: 'reviewer', round: 2, pr: 52, checks: 'passing', branch: 's3/t2-configs', pushAgo: 70 },
      { id: 'S3-T5', stage: 3, title: 'Tables and figures', kind: 'results', owner: 'analyst', state: 'Approved', step: 1 },
      { id: 'S3-T1', stage: 3, title: 'Method card: annealing schedules', kind: 'card', owner: 'librarian', state: 'Merged', step: 4, pr: 50, checks: 'passing', branch: 's3/t1-card' },
      { id: 'S2-T1', stage: 2, title: 'Configurations and the pilot', kind: 'runs', owner: 'experimenter', state: 'Merged', step: 4, pr: 34 },
      { id: 'S2-T2', stage: 2, title: 'The three counted runs', kind: 'runs', owner: 'experimenter', state: 'Merged', step: 4, pr: 37 },
      { id: 'S2-T3', stage: 2, title: 'Analysis, tables and the stage note', kind: 'results', owner: 'analyst', state: 'Merged', step: 4, pr: 38 },
      { id: 'S1-T1', stage: 1, title: 'Environment, instance generator and oracle', kind: 'code', owner: 'developer', state: 'Merged', step: 4, pr: 7 },
      { id: 'S1-T2', stage: 1, title: 'Enumerator, baselines and runner', kind: 'code', owner: 'developer', state: 'Merged', step: 4, pr: 21 },
      { id: 'S1-T6', stage: 1, title: 'Search space and success rate of random search', kind: 'mathematics', owner: 'mathematician', state: 'Merged', step: 4, pr: 6 },
      { id: 'S1-T7', stage: 1, title: 'Method card: simulated annealing', kind: 'card', owner: 'librarian', state: 'Merged', step: 4, pr: 15 },
    ],
    pulls: { 55: PR_55, 54: PR_54, 52: PR_52 },
    events: [
      { ago: 4, role: 'experimenter', task: 'S3-T3', kind: 'said', text: 'finished run 2 of 3 and started run 3' },
      { ago: 9, role: 'reviewer', task: 'S3-T2', kind: 'asked', text: 'asked you a question', code: 'question' },
      { ago: 12, role: 'developer', task: 'S3-T4', kind: 'asked', text: 'asked for a permission: Bash', code: 'permission', detail: 'Bash' },
      { ago: 18, role: 'developer', task: 'S3-T4', kind: 'worker', text: 'started a writing worker on s3/t4-loader-w1' },
      { ago: 25, role: 'experimenter', task: 'S3-T3', kind: 'pushed', text: 'pushed to pull request 54' },
      { ago: 35, role: 'coordinator', kind: 'said', text: 'opened pull request 55 for the frozen schedule' },
      { ago: 70, role: 'experimenter', task: 'S3-T2', kind: 'pushed', text: 'pushed the listed seeds to pull request 52' },
      { ago: 95, role: 'reviewer', task: 'S3-T2', kind: 'review', text: 'asked for changes in round 1' },
      { ago: 1300, role: 'librarian', task: 'S3-T1', kind: 'merged', text: 'merged the method card, pull request 50' },
    ],
  },
  {
    label: 'example-paper', title: 'IEEE TIA', path: '~/IEEE TIA',
    machineId: 'macbook', machineName: 'MacBook', machineOnline: true,
    pinned: false, order: 0, archived: false,
    stage: 1, team: '0.20.0',
    mode: { autopilot: false, since: 340, allowedReserved: [], workerLimit: 2 },
    stages: [
      { n: 1, title: 'Environment and specification', state: 'open' },
      { n: 2, title: 'Baselines', state: 'ahead' },
      { n: 3, title: 'Main experiments', state: 'ahead' },
    ],
    waiting: [
      {
        id: 'w3', kind: 'approve', title: 'Delegation G-4: up to 3 writing workers for benchmark loaders',
        where: 'Delegation · proposed', ago: 120, role: 'coordinator',
        delegation: { id: 'G-4', role: 'Coordinator', bounds: 'At most 3 writing workers for stage 1 loader benchmarks', status: 'proposed' },
      },
      {
        id: 'w5', kind: 'merge', title: 'Task list of stage 1, three tasks', where: 'Records · gate 1', ago: 300,
        role: 'coordinator', pr: 4, reserved: ['R2'], headOid: 'c8201e4a7b11', prChecks: PR_4.checks,
      },
      {
        id: 'list-A-33', kind: 'decide', itemNo: 'A-33',
        title: 'The Mathematician branch s2/t8-stage2-check holds four unpushed commits already superseded by S2-T15.',
        blocks: 'Nothing; Mathematician leave check stays 5 of 6',
        where: 'At the close of stage 2: delete them, or keep them', ago: 90,
      },
    ],
    roles: [
      {
        role: 'coordinator', state: 'idle', ago: 300, session: 'Coordinator · stage 1', sessionId: 'sess-ex-01', workers: [],
        last: ['The task list of stage 1 is in pull request 4 for your approval. No brief is sent before that.'],
        messages: [
          { seq: 1, role: 'assistant', ago: 300, text: ['The task list of stage 1 is in pull request 4 for your approval. No brief is sent before that.'] },
        ],
      },
    ],
    tasks: [
      { id: 'S1-T1', stage: 1, title: 'Environment and instance generator', kind: 'code', owner: 'developer', state: 'Proposed', step: 0 },
      { id: 'S1-T2', stage: 1, title: 'Specification of the objective', kind: 'mathematics', owner: 'mathematician', state: 'Proposed', step: 0 },
      { id: 'S1-T3', stage: 1, title: 'Method card: baseline solver', kind: 'card', owner: 'librarian', state: 'Proposed', step: 0 },
    ],
    pulls: { 4: PR_4 },
    events: [
      { ago: 300, role: 'coordinator', kind: 'said', text: 'opened pull request 4 with the task list of stage 1' },
      { ago: 340, role: 'coordinator', kind: 'started', text: 'started its session', code: 'started' },
    ],
  },
]

export const SAMPLE_PAIR_ROUTES: PairRoute[] = [
  { id: 'https', origin: 'https://120.25.223.44:9443', recommended: true },
  { id: 'tailscale', origin: 'http://100.107.14.57:8766' },
  { id: 'lan', origin: 'http://10.20.30.48:8766' },
]

const SAMPLE_MACHINES: MachineNode[] = [
  {
    id: 'mac-mini',
    name: 'Mac mini',
    role: 'hub',
    online: true,
    endpoint: '127.0.0.1:8766',
    lastSeenAgo: 0,
    rttMs: 0,
    error: null,
    discoveredRepos: [
      { path: '~/南网AI交易比赛', displayPath: '~/南网AI交易比赛', title: '南网AI交易比赛' },
    ],
  },
  {
    id: 'macbook',
    name: 'MacBook',
    role: 'peer',
    online: true,
    endpoint: '127.0.0.1:18765',
    lastSeenAgo: 0,
    rttMs: 6,
    error: null,
    discoveredRepos: [
      { path: '~/PrimeNash', displayPath: '~/PrimeNash', title: 'PrimeNash' },
    ],
  },
]

export function cloneSampleMachines(): MachineNode[] {
  return structuredClone(SAMPLE_MACHINES)
}

const SAMPLE_DEVICES: PairedDevice[] = [
  { id: 'dev-local', name: 'MacBook · Chrome', kind: 'computer', via: 'local', pairedAgo: 180, activeAgo: 0, current: true },
  { id: 'dev-iphone', name: 'iPhone · Safari', kind: 'phone', via: 'https', pairedAgo: 65, activeAgo: 2 },
]

export function cloneSampleDevices(): PairedDevice[] {
  return structuredClone(SAMPLE_DEVICES)
}

export function cloneSampleProjects(preset: 'normal' | 'review' | 'readonly' | 'unpaired' | 'quiet' | 'down' | 'none'): Project[] {
  if (preset === 'none') return []
  const cloned = structuredClone(PROJECTS)
  if (preset === 'quiet') {
    return cloned.map((project) => ({
      ...project,
      waiting: [],
      roles: project.roles.map((role) => (role.state === 'waiting' ? { ...role, state: 'working', ago: 2, waitingFor: undefined, asks: undefined } : role)),
      tasks: project.tasks.map((task) => (task.blocked ? { ...task, blocked: undefined, state: 'In progress' } : task)),
    }))
  }
  if (preset === 'review') {
    const first = cloned[0]
    first.mode = {
      autopilot: true,
      since: 42,
      end: '2026-12-06T01:00:00+08:00',
      allowedReserved: ['R2', 'R5'],
      workerLimit: 3,
      lastReport: first.mode?.lastReport,
    }
    first.pulls = { ...(first.pulls ?? {}), 56: structuredClone(PR_56_R1) }
    first.waiting.unshift({
      id: 'w-r1', kind: 'merge', title: PR_56_R1.title, where: 'Reserved path · hard limit', ago: 5,
      role: 'coordinator', pr: 56, reserved: ['R1', 'R4'], headOid: PR_56_R1.headOid, prChecks: PR_56_R1.checks,
    })
    // Showcase parallel sessions of the same role + multi-question / multi-select AskUserQuestion in `review` preset.
    const multiQuestions = [
      {
        header: 'D-665',
        question: 'S3-T26 fixed the uv import check without changing reference numbers. How do you mark D-665?',
        options: [
          { label: 'Confirmed', description: 'S3-T26 fix stands as merged.' },
          { label: 'Overridden', description: 'Revert and run with stdlib distutils.' },
        ],
      },
      {
        header: 'Follow-up checks',
        question: 'Which extra verifications should run before closing stage 3?',
        multi: true,
        options: [
          { label: 'Byte-identical rerun', description: 'Verify deterministic outputs across two runs.' },
          { label: 'Checksum manifest', description: 'Record SHA-256 hashes for all artifacts.' },
        ],
      },
    ]
    const revWait = first.waiting.find((w) => w.id === 'w4')
    if (revWait?.asks) revWait.asks.questions = structuredClone(multiQuestions)
    const revRole = first.roles.find((r) => r.sessionId === 'sess-rev-03')
    if (revRole?.asks) revRole.asks.questions = structuredClone(multiQuestions)
    first.roles.splice(1, 0, {
      role: 'developer', state: 'working', ago: 3, session: 'Developer · S3-T5', sessionId: 'sess-dev-02', task: 'S3-T5',
      title: 'Parallel worker · S3-T5',
      workers: [],
      last: ['Implementing table export schema and checking floating-point formatting.'],
      messages: [
        { seq: 1, role: 'user', ago: 14, text: ['Build the summary table generator for S3-T5 in a parallel worktree.'] },
        { seq: 2, role: 'assistant', ago: 3, text: ['Implementing table export schema and checking floating-point formatting.'] },
      ],
    })
  }
  return cloned
}
