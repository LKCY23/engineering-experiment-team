// Invented data for the page's sample mode (`?sample` in the address) and for its tests.
import type { Project } from './model'

export const PROJECTS: Project[] = [
  {
    label: 'qubo-fixture', stage: 3, team: '0.9.0',
    stages: [
      { n: 1, title: 'Core, baselines and method card', state: 'closed' },
      { n: 2, title: 'Pilot and counted runs', state: 'closed' },
      { n: 3, title: 'New instances and frozen runs', state: 'open' },
      { n: 4, title: 'Held-out evaluation', state: 'ahead' },
      { n: 5, title: 'Tables for the paper', state: 'ahead' },
    ],
    waiting: [
      { id: 'w1', kind: 'answer', title: 'The developer asks for a permission: Bash', where: 'Session “Developer · S3-T4”', ago: 12, role: 'developer', task: 'S3-T4',
        session: 'Developer · S3-T4', asks: { what: 'permission', tool: 'Bash', worker: false } },
      { id: 'w2', kind: 'merge', title: 'Delegation G-4: three writing workers for one task', where: 'Reserved path · checks passing', ago: 125, role: 'coordinator', pr: 55 },
    ],
    roles: [
      { role: 'developer', state: 'waiting', ago: 12, session: 'Developer · S3-T4', task: 'S3-T4', waitingFor: 'A permission: Bash', asks: { what: 'permission', tool: 'Bash', worker: false },
        workers: [{ id: 'a1b2', branch: 's3/t4-loader-w1', writes: true, ended: false }],
        last: ['The loader reads the three new instance files and passes its unit tests.',
          'To check it against the full set I need to run the project’s test command, which is outside what I may run without asking. I have stopped here.'] },
      { role: 'experimenter', state: 'working', ago: 4, session: 'Experimenter · S3-T3', task: 'S3-T3', workers: [],
        last: ['Run 2 of 3 has finished and its record is written. Starting run 3 with seed 7.'] },
      { role: 'reviewer', state: 'working', ago: 9, session: 'Reviewer · S3-T2', task: 'S3-T2', workers: [],
        last: ['Round 2 has started. The seeds are now listed and the checks pass.',
          'One point from round 1 is still to be checked: the unit of the timeout, which the brief gives in seconds and the configuration in milliseconds.'] },
      { role: 'coordinator', state: 'idle', ago: 38, session: 'Coordinator · stage 3', workers: [],
        last: ['S3-T2 is in review, round 2. The reviewer’s first round asked for the frozen seeds to be listed in the configuration; the experimenter has pushed that.',
          'S3-T4 is blocked: the developer needs your permission to run the loader’s tests against the new instances.',
          'The delegation you asked for is in pull request 55. Nothing else waits on me.'] },
      { role: 'librarian', state: 'ended', ago: 1300, session: 'Librarian · S3-T1', task: 'S3-T1', workers: [], last: ['The method card is merged.'] },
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
    events: [
      { ago: 4, role: 'experimenter', task: 'S3-T3', kind: 'said', text: 'finished run 2 of 3 and started run 3' },
      { ago: 9, role: 'reviewer', task: 'S3-T2', kind: 'review', text: 'started round 2 of the review' },
      { ago: 12, role: 'developer', task: 'S3-T4', kind: 'asked', text: 'asked for a permission: Bash', code: 'permission', detail: 'Bash' },
      { ago: 18, role: 'developer', task: 'S3-T4', kind: 'worker', text: 'started a writing worker on s3/t4-loader-w1' },
      { ago: 25, role: 'experimenter', task: 'S3-T3', kind: 'pushed', text: 'pushed to pull request 54' },
      { ago: 38, role: 'coordinator', kind: 'said', text: 'opened pull request 55 for the delegation' },
      { ago: 70, role: 'experimenter', task: 'S3-T2', kind: 'pushed', text: 'pushed the listed seeds to pull request 52' },
      { ago: 95, role: 'reviewer', task: 'S3-T2', kind: 'review', text: 'asked for changes in round 1' },
      { ago: 1300, role: 'librarian', task: 'S3-T1', kind: 'merged', text: 'merged the method card, pull request 50' },
    ],
  },
  {
    label: 'example-paper', stage: 1, team: '0.9.0',
    stages: [
      { n: 1, title: 'Environment and specification', state: 'open' },
      { n: 2, title: 'Baselines', state: 'ahead' },
      { n: 3, title: 'Main experiments', state: 'ahead' },
    ],
    waiting: [
      { id: 'w3', kind: 'approve', title: 'Task list of stage 1, six tasks', where: 'Records · gate 1', ago: 300, role: 'coordinator', pr: 4 },
    ],
    roles: [
      { role: 'coordinator', state: 'idle', ago: 300, session: 'Coordinator · stage 1', workers: [],
        last: ['The task list of stage 1 is in pull request 4 for your approval. No brief is sent before that.'] },
    ],
    tasks: [
      { id: 'S1-T1', stage: 1, title: 'Environment and instance generator', kind: 'code', owner: 'developer', state: 'Proposed', step: 0 },
      { id: 'S1-T2', stage: 1, title: 'Specification of the objective', kind: 'mathematics', owner: 'mathematician', state: 'Proposed', step: 0 },
      { id: 'S1-T3', stage: 1, title: 'Method card: baseline solver', kind: 'card', owner: 'librarian', state: 'Proposed', step: 0 },
    ],
    events: [
      { ago: 300, role: 'coordinator', kind: 'said', text: 'opened pull request 4 with the task list of stage 1' },
      { ago: 340, role: 'coordinator', kind: 'started', text: 'started its session', code: 'started' },
    ],
  },
]
