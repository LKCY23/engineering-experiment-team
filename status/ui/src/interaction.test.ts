import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  applyAddSampleProject, applyApproval, applyForgetSampleProject, applyReorderProjects, applySendMessage,
  applySetAllowedReserved, applySubmitDecision, applyUpdateProjectMeta, isHardLimitPr, liveApi,
  mapServerPrDetail, mapServerQueue, moveLabelInOrder,
} from './api'
import { matchesRoleTarget, projectTitle, roleKey } from './model'
import { fromRecord } from './record'
import type { ServerStatus } from './record'
import { encodeQrMatrix } from './qr'
import { cloneSampleDevices, cloneSampleMachines, cloneSampleProjects, SAMPLE_PAIR_ROUTES } from './sample'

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

describe('0.20 multi-machine workspace mapping, API and pure state transitions', () => {
  it('maps machines, display titles, paths, pin/archive metadata and offline status in fromRecord', () => {
    const raw: ServerStatus = {
      v: 1,
      made_at: '2026-12-06T10:00:00Z',
      csrf: 'c2',
      can_write: true,
      reach: 'public',
      machines: [
        { id: 'mac-mini', name: 'Mac mini', role: 'hub', online: true, endpoint: '127.0.0.1:8766', last_seen: '2026-12-06T10:00:00Z', rtt_ms: 0, error: null, discovered_repos: [] },
        { id: 'macbook', name: 'MacBook', role: 'peer', online: false, endpoint: '127.0.0.1:18765', last_seen: '2026-12-06T09:50:00Z', rtt_ms: null, error: 'Connection refused', discovered_repos: [] },
      ],
      projects: [{
        v: 1, label: 'macbook~tia', title: 'IEEE TIA', display_path: '~/IEEE TIA', root: '/Users/liyao/IEEE TIA',
        machine_id: 'macbook', machine_name: 'MacBook', machine_online: false, pinned: true, pin_order: 0, order: 1, archived: false,
        team: '0.20.0', made_at: '2026-12-06T09:50:00Z', turned_on: true, stage: 1, stages: [], waiting: [], roles: [], tasks: [], events: [],
        github: { ok: true, asked: true }, problems: [],
      }],
    }
    const parsed = fromRecord(raw, Date.parse('2026-12-06T10:00:00Z'))
    expect(parsed.machines).toHaveLength(2)
    expect(parsed.machines[1].online).toBe(false)
    expect(parsed.machines[1].lastSeenAgo).toBe(10)
    expect(projectTitle(parsed.projects[0])).toBe('IEEE TIA')
    expect(parsed.projects[0].machineOnline).toBe(false)
    expect(parsed.projects[0].pinned).toBe(true)
  })

  it('calls workspace and node federation REST endpoints with X-Team-CSRF', async () => {
    const spy = mockFetchJson({ ok: true, node: { id: 'macbook', name: 'MacBook' }, probe: { ok: true, rtt_ms: 5, error: null } })
    await liveApi.updateProjectMeta('macbook~tia', { title: 'Paper', pinned: true }, 'csrf-20')
    await liveApi.reorderProjects('pinned', ['macbook~tia', 'qubo-fixture'], 'csrf-20')
    await liveApi.addMachineProject('macbook', '~/PrimeNash', 'PrimeNash', 'csrf-20')
    await liveApi.forgetMachineProject('macbook', 'macbook~tia', 'csrf-20')
    await liveApi.addNode({ name: 'MacBook', url: 'http://127.0.0.1:18765', token: 'tok' }, 'csrf-20')
    await liveApi.renameNode('macbook', 'MacBook Pro', 'csrf-20')
    await liveApi.testNode('macbook', 'csrf-20')
    await liveApi.removeNode('macbook', 'csrf-20')

    expect(spy).toHaveBeenCalledTimes(8)
    for (const [, init] of spy.mock.calls as unknown as [string, RequestInit][]) {
      expect(init.credentials).toBe('same-origin')
      expect((init.headers as Record<string, string>)['X-Team-CSRF']).toBe('csrf-20')
    }
  })

  it('supports pure sample transitions for pin, rename, archive, reorder, add and forget', () => {
    const machines = cloneSampleMachines()
    const base = cloneSampleProjects('normal')
    const pinned = applyUpdateProjectMeta(base, 'example-paper', { pinned: true, title: 'IEEE TIA Final' })
    expect(pinned[1].pinned).toBe(true)
    expect(projectTitle(pinned[1])).toBe('IEEE TIA Final')

    const reordered = applyReorderProjects(pinned, 'pinned', ['example-paper', 'qubo-fixture'])
    expect(reordered[1].pinOrder).toBe(0)
    expect(reordered[0].pinOrder).toBe(1)

    const archived = applyUpdateProjectMeta(reordered, 'example-paper', { archived: true })
    expect(archived[1].archived).toBe(true)
    expect(archived[1].pinned).toBe(false)

    const added = applyAddSampleProject(archived, machines[1], '~/PrimeNash')
    expect(added).toHaveLength(3)
    expect(projectTitle(added[2])).toBe('PrimeNash')

    const forgotten = applyForgetSampleProject(added, added[2].label)
    expect(forgotten).toHaveLength(2)
  })

  it('maps board decision metadata (item_no, blocks, ref_pr) and applies decision submission', () => {
    const parsed = fromRecord({
      v: 1, made_at: '2026-12-06T10:00:00Z', csrf: 'c3', can_write: true, reach: 'local',
      projects: [{
        v: 1, label: 'tia', title: 'IEEE TIA', root: '/tmp/IEEE TIA', team: '0.20.1',
        made_at: '2026-12-06T10:00:00Z', turned_on: true, stage: 2, stages: [],
        waiting: [{
          id: 'list-A-32', kind: 'decide', title: 'Records PR 70', where: 'Keep v2.3 or override',
          at: '2026-12-06T08:00:00Z', pr: null, url: 'https://example.invalid/70', task: null, role: null,
          occasion: null, asks: null, session: null,
          item_no: 'A-32', blocks: 'Stage 3 plan', ref_pr: 70, ref_pr_state: 'merged',
        }],
        roles: [], tasks: [], events: [], github: { ok: true, asked: true }, problems: [],
      }],
    }, Date.parse('2026-12-06T10:00:00Z'))
    const item = parsed.projects[0].waiting[0]
    expect(item.itemNo).toBe('A-32')
    expect(item.blocks).toBe('Stage 3 plan')
    expect(item.refPr).toBe(70)
    expect(item.refPrState).toBe('merged')

    const settled = applySubmitDecision(parsed.projects, 'tia', 'list-A-32', 'Keep v2.3 and archive A-32')
    expect(settled[0].waiting).toHaveLength(0)
    expect(settled[0].roles.find((r) => r.role === 'coordinator')?.messages?.[0].text[0]).toContain('[A-32]')
  })
})

describe('0.21.1 mobile functional parity, multi-session addressing and multi-question answers', () => {
  it('maps session_id, question header and multiSelect from server records and applies multi-question answers', () => {
    const raw: ServerStatus = {
      v: 1, made_at: '2026-12-08T08:00:00Z', csrf: 'c4', can_write: true, reach: 'public',
      projects: [{
        v: 1, label: 'tia', title: 'IEEE TIA', root: '/tmp/IEEE TIA', team: '0.21.0',
        made_at: '2026-12-08T08:00:00Z', turned_on: true, stage: 3, stages: [],
        waiting: [{
          id: 'appr-multi', approval_id: 'appr-multi', kind: 'answer', title: 'Asks 2 questions', where: 'Session',
          at: '2026-12-08T07:59:00Z', pr: null, url: null, task: 'S3-T2', role: 'reviewer',
          occasion: null, session: 'Reviewer · S3-T2', session_id: 'sess-rev-a',
          asks: {
            what: 'answer', tool: 'AskUserQuestion', worker: false,
            questions: [
              { header: 'D-665', question: 'Keep D-665?', options: [{ label: 'Confirmed' }], multiSelect: false } as unknown as { question: string; options: { label: string }[] },
              { header: 'Checks', question: 'Extra checks?', options: [{ label: 'Rerun' }, { label: 'Checksums' }], multiSelect: true } as unknown as { question: string; options: { label: string }[] },
            ],
          },
        }],
        roles: [{
          role: 'reviewer', task: 'S3-T2', session_id: 'sess-rev-a', session: 'Reviewer · S3-T2',
          state: 'waiting', since: '2026-12-08T07:59:00Z', seen: '2026-12-08T07:59:00Z',
          waiting_for: 'Your answer', asks: null, last: 'Waiting.', said_at: '2026-12-08T07:59:00Z', workers: [],
        }],
        tasks: [], events: [], github: { ok: true, asked: true }, problems: [],
      }],
    }
    const parsed = fromRecord(raw, Date.parse('2026-12-08T08:00:00Z'))
    const w = parsed.projects[0].waiting[0]
    expect(w.sessionId).toBe('sess-rev-a')
    expect(w.asks?.questions?.[0].header).toBe('D-665')
    expect(w.asks?.questions?.[0].multi).toBeUndefined()
    expect(w.asks?.questions?.[1].header).toBe('Checks')
    expect(w.asks?.questions?.[1].multi).toBe(true)

    const answered = applyApproval(parsed.projects, 'tia', 'appr-multi', 'sess-rev-a', 'allow', {
      'Keep D-665?': 'Confirmed',
      'Extra checks?': 'Rerun, Checksums',
    })
    expect(answered[0].waiting).toHaveLength(0)
    const rev = answered[0].roles[0]
    expect(rev.messages?.[0].text).toEqual(['Keep D-665?: Confirmed', 'Extra checks?: Rerun, Checksums'])
  })

  it('addresses parallel sessions of the same role independently via sessionId without cross-talk', () => {
    const review = cloneSampleProjects('review')
    const devs = review[0].roles.filter((r) => r.role === 'developer')
    expect(devs).toHaveLength(2)
    expect(roleKey(devs[0])).toBe('sess-dev-01')
    expect(roleKey(devs[1])).toBe('sess-dev-02')
    expect(matchesRoleTarget(devs[1], 'sess-dev-02')).toBe(true)
    expect(matchesRoleTarget(devs[0], 'sess-dev-02')).toBe(false)

    const sent = applySendMessage(review, 'qubo-fixture', 'sess-dev-02', 'Verify CSV headers too.')
    expect(sent.queued).toBe(false)
    const updatedDevs = sent.projects[0].roles.filter((r) => r.role === 'developer')
    expect(updatedDevs[0].messages?.some((m) => m.text.join(' ').includes('CSV headers'))).toBe(false)
    expect(updatedDevs[1].messages?.some((m) => m.text.join(' ').includes('CSV headers'))).toBe(true)
  })

  it('moves project labels cleanly for mobile touch reordering', () => {
    expect(moveLabelInOrder(['a', 'b', 'c'], 'b', -1)).toEqual(['b', 'a', 'c'])
    expect(moveLabelInOrder(['a', 'b', 'c'], 'b', 1)).toEqual(['a', 'c', 'b'])
    expect(moveLabelInOrder(['a', 'b', 'c'], 'a', -1)).toEqual(['a', 'b', 'c'])
    expect(moveLabelInOrder(['a', 'b', 'c'], 'c', 1)).toEqual(['a', 'b', 'c'])
  })
})
