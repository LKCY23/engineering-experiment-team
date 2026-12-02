// What the page draws: the status record as the views use it (docs/status.md, Section 6). Times are minutes ago.

export type SessionState = 'working' | 'waiting' | 'idle' | 'ended' | 'stale' | 'failed'
export type WaitingKind = 'merge' | 'approve' | 'answer' | 'decide'

export interface Worker { id: string; branch?: string; writes: boolean; ended: boolean }
/** What a session waits for, in parts. */
export interface Asks { what: 'permission' | 'answer'; tool: string | null; worker: boolean }
export interface Role {
  role: string; state: SessionState; ago: number; session: string; task?: string
  waitingFor?: string; asks?: Asks; last: string[]; workers: Worker[]
}
export interface Stage { n: number; title: string; state: 'closed' | 'open' | 'ahead' }
export interface Task {
  id: string; stage: number; title: string; kind: string; owner: string; state: string
  /** 0 proposed, 1 approved, 2 in work, 3 in review, 4 merged */
  step: 0 | 1 | 2 | 3 | 4
  holder?: 'owner' | 'reviewer'; round?: number; pr?: number; prUrl?: string; checks?: 'passing' | 'failing' | 'running'
  branch?: string; pushAgo?: number
  /** Why it is blocked, or true where the board only says that it is. */
  blocked?: string | true
}
export interface Waiting {
  id: string; kind: WaitingKind; title: string; where: string; ago: number
  role?: string; task?: string; pr?: number; url?: string
  /** The session that asks, and for what; the occasion of a pull request, null where it names none. */
  session?: string; asks?: Asks; occasion?: string | null
}
export type HappeningCode = 'started' | 'resumed' | 'permission' | 'question' | 'said' | 'error' | 'worker' | 'ended'
export interface Happening { ago: number; role?: string; task?: string; kind: 'asked' | 'said' | 'pushed' | 'review' | 'merged' | 'worker' | 'started'; text: string; code?: HappeningCode; detail?: string }
export interface Problem { code: string; text: string }
/** Whether the team is in autopilot; since when, in minutes; until when, and to the close of which stage. */
export interface Mode { autopilot: boolean; since: number; end?: string; stage?: number }
export interface Project {
  label: string; stage: number; team: string; stages: Stage[]
  /** What could not be read; and whether the tool is turned on for the project. */
  problems?: Problem[]; turnedOn?: boolean; mode?: Mode
  waiting: Waiting[]; roles: Role[]; tasks: Task[]; events: Happening[]
}

/** Steps from proposed to merged, and columns of the board; their words are in words.ts. */
export const STEPS = 5
export const COLUMNS = 4
/** The column of the board a task stands in. */
export function column(task: Pick<Task, 'step'>): number { return task.step <= 1 ? 0 : task.step - 1 }
