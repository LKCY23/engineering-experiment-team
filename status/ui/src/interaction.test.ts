import { afterEach, describe, expect, it, vi } from 'vitest'
import { applySetAllowedReserved, isHardLimitPr, liveApi, mapServerPrDetail, mapServerQueue } from './api'
import { fromRecord } from './record'
import type { ServerStatus } from './record'
import { encodeQrMatrix } from './qr'
import { cloneSampleDevices, cloneSampleProjects, SAMPLE_PAIR_ROUTES } from './sample'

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
        }, {
          id: 'pr-48', kind: 'merge', title: 'Update team', where: 'Reserved path',
          at: '2026-12-05T07:58:00Z', pr: 48, url: 'https://example.invalid/pr/48', task: null, role: null,
          occasion: null, session: null, asks: null,
          head_oid: 'cafebabe1234', reserved: ['R1'],
          pr_checks: [
            { name: 'tests', state: 'passing' },
            { name: 'team-check', state: 'passing' },
            { name: 'review-gate', state: 'passing' },
          ],
        }, {
          id: 'list-1', kind: 'approve', title: 'Approve delegation G-4', where: 'Coordinator',
          at: '2026-12-05T07:57:00Z', pr: null, url: null, task: 'S1-T1', role: null,
          occasion: null, session: null, asks: null,
          delegation: { id: 'G-4', role: 'Coordinator', bounds: 'max 5 seeds', status: 'proposed' },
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
    expect(parsed.projects[0].waiting[1].headOid).toBe('cafebabe1234')
    expect(parsed.projects[0].waiting[1].reserved).toEqual(['R1'])
    expect(parsed.projects[0].waiting[1].prChecks?.map((c) => c.name)).toEqual(['tests', 'team-check', 'review-gate'])
    expect(parsed.projects[0].waiting[2].delegation).toEqual({
      id: 'G-4', role: 'Coordinator', bounds: 'max 5 seeds', status: 'proposed',
    })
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

describe('0.18 QR code encoder and pairing sample state', () => {
  it('encodes short and long pairing URLs into valid square QR matrices with finder patterns', () => {
    const shortM = encodeQrMatrix('https://120.25.223.44:9443/pair?c=pair-482910')
    expect(shortM.length).toBe(29) // Version 3 (45 bytes <= 53)
    expect(shortM.every((row) => row.length === shortM.length)).toBe(true)
    // Top-left 7x7 finder outer border and 3x3 center core
    expect(shortM[0].slice(0, 7)).toEqual([true, true, true, true, true, true, true])
    expect(shortM[3].slice(2, 5)).toEqual([true, true, true])
    // Fixed dark module at (size - 8, 8)
    expect(shortM[shortM.length - 8][8]).toBe(true)

    const longM = encodeQrMatrix('http://lkcymac-mini.tail8512cc.ts.net:8766/pair?c=abcdefghijklmnopqrstuvwxyz123456')
    expect(longM.length).toBe(37) // Version 5
  })

  it('provides sample pairing routes, devices, and unpaired preset projects', () => {
    expect(SAMPLE_PAIR_ROUTES[0].recommended).toBe(true)
    expect(cloneSampleDevices().some((d) => d.current)).toBe(true)
    expect(cloneSampleProjects('unpaired').length).toBeGreaterThan(0)
  })

  it('maps device_count in fromRecord and calls pairing REST endpoints with CSRF', async () => {
    const parsed = fromRecord({
      v: 1, made_at: '2026-12-05T08:00:00Z', csrf: 'c1', can_write: true, reach: 'public', device_count: 3, projects: [],
    }, Date.parse('2026-12-05T08:00:00Z'))
    expect(parsed.deviceCount).toBe(3)

    const spy = mockFetchJson({
      routes: [{ id: 'https', origin: 'https://120.25.223.44:9443', recommended: true }],
      ticket: { code: '123456', ticket: 'tok-1', expires_at: '2026-12-05T08:01:30Z', ttl_seconds: 90 },
      devices: [{ id: 'master', name: 'Mac', kind: 'computer', via: 'local', paired_at: null, last_seen: '2026-12-05T08:00:00Z', current: true }],
      last_paired_name: null,
    })
    const devicesRes = await liveApi.getDevices()
    expect(devicesRes.ticket.code).toBe('123456')
    expect(spy).toHaveBeenCalledWith('/api/devices', expect.objectContaining({ method: 'GET', credentials: 'same-origin' }))

    const newSpy = mockFetchJson({ ticket: { code: '654321', ticket: 'tok-2', expires_at: '2026-12-05T08:02:00Z', ttl_seconds: 90 } })
    await liveApi.newPairTicket('c1')
    await liveApi.revokeDevice('dev_1', 'c1')
    expect(newSpy).toHaveBeenCalledTimes(2)
    for (const [, init] of newSpy.mock.calls as unknown as [string, RequestInit][]) {
      expect((init.headers as Record<string, string>)['X-Team-CSRF']).toBe('c1')
    }

    mockFetchJson({ error: 'invalid_pair_code', attempts_left: 4 }, 403)
    const bad = await liveApi.verifyPairCode('000000')
    expect(bad).toEqual({ ok: false, attemptsLeft: 4, error: 'invalid_pair_code' })

    mockFetchJson({ ok: true }, 200)
    const good = await liveApi.verifyPairCode('654321')
    expect(good).toEqual({ ok: true, attemptsLeft: 5 })
  })
})
