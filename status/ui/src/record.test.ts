import { describe, expect, it } from 'vitest'
import { fromRecord, minutes, RECORD_VERSION } from './record'
import type { ServerProject, ServerStatus } from './record'
import { pathOf, routeOf } from './state'

const NOW = Date.parse('2026-12-01T10:00:00Z')

const project: ServerProject = {
  v: 1, label: 'p1', root: '/p1', team: '0.9.0', made_at: '2026-12-01T10:00:00Z', turned_on: true, stage: 1,
  stages: [{ n: 1, title: 'the code', state: 'open' }],
  waiting: [{ id: 'pr-12', kind: 'merge', title: 'Frozen configurations', where: 'Reserved path', at: '2026-12-01T08:00:00Z', pr: 12, url: 'https://example.invalid/12', task: 'S1-T2', role: null, occasion: null, asks: null, session: null }],
  roles: [{ role: 'developer', task: 'S1-T2', session_id: 's1', session: 'Developer · S1-T2', state: 'waiting', since: '2026-12-01T09:48:00Z', seen: '2026-12-01T09:48:00Z',
    waiting_for: 'A permission: Bash', asks: { what: 'permission', tool: 'Bash', worker: false }, last: 'First paragraph.\n\nSecond paragraph.', said_at: '2026-12-01T09:40:00Z', workers: [{ id: 'w1', branch: null, writes: false }] }],
  tasks: [{ id: 'S1-T2', stage: 1, title: 'the loader', kind: 'code', owner: 'Developer', state: 'in progress', step: 2, holder: 'owner', round: 1,
    branch: 's1/t2-work', pr: 12, pr_url: 'https://example.invalid/12', checks: 'running', pushed_at: '2026-12-01T09:30:00Z', blocked: false, dropped: false }],
  events: [{ at: '2026-12-01T09:48:00Z', role: 'developer', task: 'S1-T2', kind: 'asked', text: 'asked for a permission: Bash', code: 'permission', detail: 'Bash' }],
  github: { ok: true, asked: true }, problems: [],
}

describe('the status record', () => {
  it('becomes what the page draws, with times as minutes ago', () => {
    const { projects, unreadable } = fromRecord({ v: RECORD_VERSION, made_at: project.made_at, projects: [project] }, NOW)
    expect(unreadable).toEqual([])
    const [shown] = projects
    expect(shown.waiting[0]).toMatchObject({ kind: 'merge', ago: 120, pr: 12, url: 'https://example.invalid/12' })
    expect(shown.roles[0]).toMatchObject({ role: 'developer', state: 'waiting', ago: 12, waitingFor: 'A permission: Bash' })
    expect(shown.roles[0].last).toEqual(['First paragraph.', 'Second paragraph.'])
    expect(shown.tasks[0]).toMatchObject({ owner: 'developer', state: 'In progress', step: 2, pushAgo: 30, checks: 'running', blocked: undefined })
    expect(shown.events[0]).toMatchObject({ role: 'developer', kind: 'asked', ago: 12 })
  })

  it('says whether the team is in autopilot, and knows nothing of it from an older server', () => {
    const autopilot = { ...project, mode: { autopilot: true, since: '2026-12-01T09:00:00Z', end: '2026-12-02T00:00:00Z', stage: null } }
    const { projects } = fromRecord({ v: 1, made_at: project.made_at, projects: [autopilot, project] }, NOW)
    expect(projects[0].mode).toEqual({ autopilot: true, since: 60, end: '2026-12-02T00:00:00Z', stage: undefined })
    expect(projects[1].mode).toBeUndefined()
  })

  it('names a project that could not be read, and shows the others', () => {
    const broken = { v: 1, label: 'gone', root: '/gone', error: 'TeamError: no project map' } as ServerProject
    const { projects, unreadable } = fromRecord({ v: 1, made_at: project.made_at, projects: [broken, project] }, NOW)
    expect(projects.map((one) => one.label)).toEqual(['p1'])
    expect(unreadable).toEqual([{ label: 'gone', error: 'TeamError: no project map' }])
  })

  it('is refused in a form the page does not know', () => {
    expect(() => fromRecord({ v: 2, made_at: '', projects: [] } as ServerStatus, NOW)).toThrow(/does not know/)
  })

  it('counts whole minutes, and a missing time as now', () => {
    expect(minutes('2026-12-01T09:59:30Z', NOW)).toBe(0)
    expect(minutes('2026-12-01T07:00:00Z', NOW)).toBe(180)
    expect(minutes(null, NOW)).toBe(0)
    expect(minutes('2026-12-01T11:00:00Z', NOW)).toBe(0)
  })
})

describe('the address of a screen', () => {
  it('goes to a screen and back', () => {
    for (const path of ['/', '/all', '/p/qubo-fixture', '/p/qubo-fixture/roles', '/p/qubo-fixture/activity']) {
      expect(pathOf(routeOf(path))).toBe(path)
    }
    expect(routeOf('/p/a%20b/unknown')).toEqual({ view: 'project', project: 'a b', tab: 'board' })
    expect(routeOf('/nothing')).toEqual({ view: 'inbox' })
  })
})
