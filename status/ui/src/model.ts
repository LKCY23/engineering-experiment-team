// What the page draws: the status record as the views use it (docs/status.md, Section 6). Times are minutes ago.

export type SessionState = 'working' | 'waiting' | 'idle' | 'ended' | 'stale' | 'failed'
export type WaitingKind = 'merge' | 'approve' | 'answer' | 'decide'

export interface Worker { id: string; branch: string; ended: boolean }
export interface Role {
  role: string; state: SessionState; ago: number; session: string; task?: string
  waitingFor?: string; last: string[]; workers: Worker[]
}
export interface Stage { n: number; title: string; state: 'closed' | 'open' | 'ahead' }
export interface Task {
  id: string; stage: number; title: string; kind: string; owner: string; state: string
  /** 0 proposed, 1 approved, 2 in work, 3 in review, 4 merged */
  step: 0 | 1 | 2 | 3 | 4
  holder?: 'owner' | 'reviewer'; round?: number; pr?: number; prUrl?: string; checks?: 'passing' | 'failing' | 'running'
  branch?: string; pushAgo?: number; blocked?: string
}
export interface Waiting {
  id: string; kind: WaitingKind; title: string; where: string; ago: number
  role?: string; task?: string; pr?: number; url?: string
}
export interface Happening { ago: number; role?: string; task?: string; kind: 'asked' | 'said' | 'pushed' | 'review' | 'merged' | 'worker' | 'started'; text: string }
export interface Project {
  label: string; stage: number; team: string; stages: Stage[]
  /** What could not be read, in the server's words; and whether the tool is turned on for the project. */
  problems?: string[]; turnedOn?: boolean
  waiting: Waiting[]; roles: Role[]; tasks: Task[]; events: Happening[]
}

export const STEPS = ['Proposed', 'Approved', 'In work', 'In review', 'Merged'] as const
export const STATE_WORD: Record<SessionState, string> = {
  working: 'Working', waiting: 'Needs you', idle: 'Idle', ended: 'Ended', stale: 'No sign', failed: 'Failed',
}

export function ago(minutes: number): string {
  if (minutes < 1) return 'now'
  if (minutes < 60) return `${minutes}m`
  if (minutes < 1440) return `${Math.floor(minutes / 60)}h`
  return `${Math.floor(minutes / 1440)}d`
}

export const COLUMNS = ['Not started', 'In work', 'In review', 'Done'] as const
/** The column of the board a task stands in. */
export function column(task: Pick<Task, 'step'>): number { return task.step <= 1 ? 0 : task.step - 1 }
