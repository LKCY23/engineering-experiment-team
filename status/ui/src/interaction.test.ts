import { afterEach, describe, expect, it, vi } from 'vitest'
import { applySetAllowedReserved, isHardLimitPr, liveApi, mapServerPrDetail, mapServerQueue } from './api'
import { fromRecord } from './record'
import type { ServerStatus } from './record'
import { cloneSampleProjects } from './sample'

afterEach(() => {
  vi.restoreAllMocks()
})

function mockFetchJson(payload: unknown, status = 200) {
  const spy = vi.fn(async () => new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  }))
  vi.stubGlobal('fetch', spy)
  return spy
}

describe('liveApi CSRF, credentials and payload contract', () => {
  it('injects X-Team-CSRF and same-origin credentials on every POST and PATCH', async () => {
    const spy = mockFetchJson({ ok: true })
    await liveApi.resolveApproval('qubo-fixture', 'appr-1', { decision: 'allow_session' }, 'csrf-abc')
    await liveApi.sendMessage('qubo-fixture', 's-1', 'Run tests', 'op-1', 'csrf-abc')
    await liveApi.editQueue('qubo-fixture', 's-1', 'op-2', 'Updated text', 'csrf-abc')
    await liveApi.cancelQueue('qubo-fixture', 's-1', 'op-2', 'csrf-abc')
    await liveApi.interruptSession('qubo-fixture', 's-1', 'csrf-abc')
    await liveApi.startSession('qubo-fixture', { role: 'developer', task: 'S1-T2', prompt: 'Go', operation_id: 'op-3' }, 'csrf-abc')
    await liveApi.mergePr('qubo-fixture', 55, 'deadbeef', true, 'csrf-abc')
    await liveApi.commentPr('qubo-fixture', 55, 'Ship it', false, 'csrf-abc')
    await liveApi.approveDelegation('qubo-fixture', 'G-4', 'csrf-abc')
    await liveApi.setMode('qubo-fixture', { mode: 'autopilot', end: '2h', allowed_reserved: ['R2'] }, 'csrf-abc')
    await liveApi.setWorkerLimit('qubo-fixture', 3, 'csrf-abc')

    expect(spy).toHaveBeenCalledTimes(11)
    for (const [url, init] of spy.mock.calls as unknown as [string, RequestInit][]) {
      expect(url.startsWith('/api/projects/qubo-fixture/')).toBe(true)
      expect(init.credentials).toBe('same-origin')
      expect((init.headers as Record<string, string>)['X-Team-CSRF']).toBe('csrf-abc')
    }
  })

  it('fetches paginated messages, live events, tool output and maps PR detail', async () => {
    const spy = mockFetchJson({
      number: 55, title: 'PR 55', branch: 's1/t2-work', head_oid: 'abcdef1234', url: 'https://example.invalid/55',
      checks: [{ name: 'tests', state: 'passing' }, { name: 'team-check', state: 'passing' }, { name: 'review-gate', state: 'passing' }],
      reserved_classes: ['R2', 'R3'],
      files: [{ path: 'plan/research-plan.md', additions: 4, deletions: 1, reserved: 'R2' }],
      body: 'Body', diff: 'diff --git a/x b/x\n+1', comments: [{ author: 'reviewer', created_at: '2026-12-05T00:00:00Z', body: 'LGTM' }],
    })
    const detail = await liveApi.getPrDetail('qubo-fixture', 55)
    expect(detail.headOid).toBe('abcdef1234')
    expect(detail.reserved).toEqual(['R2', 'R3'])
    expect(detail.files[0].reserved).toBe('R2')
    expect(spy).toHaveBeenCalledWith('/api/projects/qubo-fixture/prs/55', expect.objectContaining({ method: 'GET', credentials: 'same-origin' }))

    const msgSpy = mockFetchJson({ messages: [], has_more: true, next_live_seq: 7 })
    const msgs = await liveApi.getMessages('qubo-fixture', 'sess-1', 12, 30)
    expect(msgs.next_live_seq).toBe(7)
    expect(msgSpy).toHaveBeenCalledWith('/api/projects/qubo-fixture/sessions/sess-1/messages?limit=30&before=12', expect.any(Object))

    const outSpy = mockFetchJson({ id: 'tu-1', output: 'full text' })
    const out = await liveApi.getToolOutput('qubo-fixture', 'sess-1', 'tu-1')
    expect(out.output).toBe('full text')
    expect(outSpy).toHaveBeenCalledWith('/api/projects/qubo-fixture/sessions/sess-1/tool-output/tu-1', expect.any(Object))
  })

  it('surfaces backend error JSON messages cleanly', async () => {
    mockFetchJson({ error: 'read_only_lan' }, 403)
    await expect(liveApi.setWorkerLimit('qubo-fixture', 2, 'csrf')).rejects.toThrow('read_only_lan')
  })
})

describe('1.0 record mapping and hard-limit guards', () => {
  it('maps 1.0 server fields including csrf, can_write, reach, approval_id, queued_count and last_report', () => {
    const raw: ServerStatus = {
      v: 1, made_at: '2026-12-05T08:00:00Z', csrf: 'tok-csrf', can_write: false, reach: 'lan',
      projects: [{
        v: 1, label: 'p1', root: '/tmp/p1', team: '0.17.0', made_at: '2026-12-05T08:00:00Z',
        turned_on: true, stage: 1, stages: [{ n: 1, title: 'Core', state: 'open' }],
        mode: {
          autopilot: false, since: '2026-12-05T07:00:00Z', end: null, stage: null,
          allowed_reserved: ['R2', 'R3'], worker_limit: 4,
          last_report: { merged: ['#10'], decided: ['D-1'], waiting: [] },
        },
        waiting: [{
          id: 'appr-1', approval_id: 'appr-1', kind: 'answer', title: 'Asks', where: 'Session',
          at: '2026-12-05T07:59:00Z', pr: null, url: null, task: 'S1-T2', role: 'developer',
          occasion: null, session: 'Developer · S1-T2',
          asks: { what: 'question' as unknown as 'answer', tool: 'AskUserQuestion', worker: false },
        }],
        roles: [{
          role: 'developer', task: 'S1-T2', session_id: 's-1', session: 'Developer · S1-T2',
          state: 'waiting', since: '2026-12-05T07:59:00Z', seen: '2026-12-05T07:59:00Z',
          waiting_for: 'Question', asks: null, last: 'Hi', said_at: '2026-12-05T07:58:00Z',
          workers: [], title: 'Custom Title', busy_externally: true, queued_count: 2,
        }],
        tasks: [], events: [], github: { ok: true, asked: true }, problems: [],
      }],
    }
    const parsed = fromRecord(raw, Date.parse('2026-12-05T08:00:00Z'))
    expect(parsed.csrf).toBe('tok-csrf')
    expect(parsed.canWrite).toBe(false)
    expect(parsed.reach).toBe('lan')
    expect(parsed.projects[0].waiting[0].approvalId).toBe('appr-1')
    expect(parsed.projects[0].waiting[0].asks?.what).toBe('answer')
    expect(parsed.projects[0].roles[0].queuedCount).toBe(2)
    expect(parsed.projects[0].roles[0].title).toBe('Custom Title')
    expect(parsed.projects[0].mode?.allowedReserved).toEqual(['R2', 'R3'])
    expect(parsed.projects[0].mode?.workerLimit).toBe(4)
    expect(parsed.projects[0].mode?.lastReport?.decided).toEqual(['D-1'])
  })

  it('locks R1 and R4 out of allow-reserved and flags hard-limit PRs', () => {
    expect(isHardLimitPr(['R1'])).toBe(true)
    expect(isHardLimitPr(['R4'])).toBe(true)
    expect(isHardLimitPr(['R2', 'R3', 'R5', 'R6'])).toBe(false)
    const sample = cloneSampleProjects('normal')
    const updated = applySetAllowedReserved(sample, 'qubo-fixture', ['R1', 'R2', 'R4', 'R6'])
    expect(updated[0].mode?.allowedReserved).toEqual(['R2', 'R6'])
    expect(mapServerQueue([{ id: 'op-1', text: 'Next', created_at: null }])[0].text).toBe('Next')
    expect(mapServerPrDetail({
      number: 1, title: 't', branch: 'b', head_oid: 'abc', checks: [], reserved_classes: [], files: [], body: '', diff: '',
    }).headOid).toBe('abc')
  })
})
