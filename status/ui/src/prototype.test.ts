import { describe, expect, it } from 'vitest'
import {
  applyApproval, applyApproveDelegation, applyCancelQueue, applyCommentPr, applyEditQueue, applyInterrupt,
  applyLoadOlder, applyMergePr, applySendMessage, applySetAllowedReserved, applySetWorkerLimit,
  applyStartSession, applySwitchMode, isHardLimitPr,
} from './api'
import { cloneSampleProjects } from './sample'

describe('1.0 interactive control-plane transitions', () => {
  it('approving a permission unblocks the task and resumes the role session', () => {
    const start = cloneSampleProjects('normal')
    const next = applyApproval(start, 'qubo-fixture', 'w1', 'developer', 'allow')
    const project = next[0]
    expect(project.waiting.some((w) => w.id === 'w1')).toBe(false)
    const dev = project.roles.find((r) => r.role === 'developer')!
    expect(dev.state).toBe('working')
    expect(dev.asks).toBeUndefined()
    expect(project.tasks.find((t) => t.id === 'S3-T4')?.blocked).toBeUndefined()
  })

  it('answering AskUserQuestion appends the author turn and clears the waiting item', () => {
    const start = cloneSampleProjects('normal')
    const next = applyApproval(start, 'qubo-fixture', 'w4', 'reviewer', 'allow', 'Normalize config to timeout_seconds = 30')
    const rev = next[0].roles.find((r) => r.role === 'reviewer')!
    expect(next[0].waiting.some((w) => w.id === 'w4')).toBe(false)
    expect(rev.messages?.some((m) => m.role === 'user' && m.text[0].includes('timeout_seconds = 30'))).toBe(true)
  })

  it('queues messages for externally busy sessions and supports editing and cancelling', () => {
    const start = cloneSampleProjects('normal')
    const sent = applySendMessage(start, 'qubo-fixture', 'experimenter', 'Also save wall-clock breakdown.', 'q-new')
    expect(sent.queued).toBe(true)
    expect(sent.projects[0].roles.find((r) => r.role === 'experimenter')?.queue).toHaveLength(2)

    const edited = applyEditQueue(sent.projects, 'qubo-fixture', 'experimenter', 'q-new', 'Save wall-clock and peak RAM.')
    expect(edited[0].roles.find((r) => r.role === 'experimenter')?.queue?.[1].text).toBe('Save wall-clock and peak RAM.')

    const cancelled = applyCancelQueue(edited, 'qubo-fixture', 'experimenter', 'q-new')
    expect(cancelled[0].roles.find((r) => r.role === 'experimenter')?.queue).toHaveLength(1)
  })

  it('sends directly to idle sessions, supports loading older messages, and interrupts cleanly', () => {
    const start = cloneSampleProjects('normal')
    const loaded = applyLoadOlder(start, 'qubo-fixture', 'coordinator')
    expect(loaded[0].roles.find((r) => r.role === 'coordinator')?.hasMoreMessages).toBe(false)
    expect(loaded[0].roles.find((r) => r.role === 'coordinator')?.messages?.length).toBe(4)

    const sent = applySendMessage(loaded, 'qubo-fixture', 'coordinator', 'Prepare stage 4 checklist.')
    expect(sent.queued).toBe(false)
    expect(sent.projects[0].roles.find((r) => r.role === 'coordinator')?.streaming).toBe(true)

    const stopped = applyInterrupt(sent.projects, 'qubo-fixture', 'coordinator')
    expect(stopped[0].roles.find((r) => r.role === 'coordinator')?.streaming).toBe(false)
    expect(stopped[0].roles.find((r) => r.role === 'coordinator')?.state).toBe('idle')
  })

  it('enforces headOid pinning on merge, identifies R1/R4 hard limits, and supports PR comments and delegation approval', () => {
    const review = cloneSampleProjects('review')
    expect(isHardLimitPr(['R1', 'R4'])).toBe(true)
    expect(isHardLimitPr(['R2', 'R3'])).toBe(false)

    // Mismatched headOid does nothing
    const stale = applyMergePr(review, 'qubo-fixture', 55, 'wrong-sha')
    expect(stale[0].pulls?.[55].merged).toBeUndefined()

    const merged = applyMergePr(review, 'qubo-fixture', 55, '9c4e1a2f8b10')
    expect(merged[0].pulls?.[55].merged).toBe(true)
    expect(merged[0].waiting.some((w) => w.pr === 55)).toBe(false)

    const commented = applyCommentPr(merged, 'qubo-fixture', 54, 'Looks solid so far.', false)
    expect(commented[0].pulls?.[54].comments?.at(-1)?.body).toBe('Looks solid so far.')

    const delegated = applyApproveDelegation(commented, 'example-paper', 'w3', 'G-4')
    expect(delegated[1].waiting.some((w) => w.id === 'w3')).toBe(false)
  })

  it('switches mode, enforces R1/R4 exclusion on allow-reserved, clamps worker limit, and starts sessions', () => {
    const start = cloneSampleProjects('normal')
    const auto = applySwitchMode(start, 'qubo-fixture', true, 'work until 1:00')
    expect(auto[0].mode?.autopilot).toBe(true)
    expect(auto[0].mode?.end).toBe('work until 1:00')

    const reserved = applySetAllowedReserved(auto, 'qubo-fixture', ['R1', 'R2', 'R4', 'R5'])
    expect(reserved[0].mode?.allowedReserved).toEqual(['R2', 'R5'])

    const limited = applySetWorkerLimit(reserved, 'qubo-fixture', 99)
    expect(limited[0].mode?.workerLimit).toBe(6)

    const started = applyStartSession(limited, 'qubo-fixture', 'analyst', 'S3-T5', 'Draft stage 3 tables.')
    const analyst = started[0].roles.find((r) => r.role === 'analyst')
    expect(analyst?.task).toBe('S3-T5')
    expect(analyst?.state).toBe('working')
  })
})
