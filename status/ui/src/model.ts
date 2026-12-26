// What the page draws: the status record and 1.0 control-plane structures (docs/status.md, Sections 5 & 6). Times are minutes ago.

export type SessionState = 'working' | 'waiting' | 'idle' | 'ended' | 'stale' | 'failed'
export type WaitingKind = 'merge' | 'approve' | 'answer' | 'decide'
export type Reach = 'local' | 'lan' | 'public'
export type CheckState = 'passing' | 'failing' | 'running' | 'pending'
export type ReservedClass = 'R1' | 'R2' | 'R3' | 'R4' | 'R5' | 'R6'

export const RESERVED_CLASSES: ReservedClass[] = ['R1', 'R2', 'R3', 'R4', 'R5', 'R6']
export const LOCKED_RESERVED: ReservedClass[] = ['R1', 'R4']
export const ALLOWABLE_RESERVED: ReservedClass[] = ['R2', 'R3', 'R5', 'R6']
export const STARTABLE_ROLES = ['developer', 'experimenter', 'reviewer', 'mathematician', 'librarian', 'analyst', 'coordinator'] as const

export interface Worker { id: string; branch?: string; writes: boolean; ended: boolean }

export interface QuestionOption { label: string; description?: string }
export interface QuestionPrompt { header?: string; question: string; options: QuestionOption[]; multi?: boolean }

/** What a session waits for, in parts. */
export interface Asks {
  what: 'permission' | 'answer'
  tool: string | null
  worker: boolean
  id?: string
  command?: string
  path?: string
  questions?: QuestionPrompt[]
}

export interface QueuedMessage { id: string; text: string; ago: number }

export interface ToolCallBlock {
  id: string
  name: string
  summary: string
  output: string
  truncated?: boolean
  fullOutput?: string
  error?: boolean
}

export interface TurnMessage {
  seq: number
  role: 'user' | 'assistant'
  ago: number
  text: string[]
  thinking?: string
  thinkingSeconds?: number
  tools?: ToolCallBlock[]
  streaming?: boolean
}

export interface PrCheck {
  name: string  // as `delivery.checks` of the project map names it
  state: CheckState
  detail?: string
}

export interface PrFile {
  path: string
  additions: number
  deletions: number
  reserved?: ReservedClass
}

export interface PrComment {
  author: string
  ago: number
  body: string
}

export interface PullDetail {
  number: number
  title: string
  branch: string
  headOid: string
  url?: string
  draft?: boolean
  merged?: boolean
  closed?: boolean
  checks: PrCheck[]
  reserved: ReservedClass[]
  /** Its commit could not be fetched: the list of its files may leave out a reserved one. */
  notRead?: boolean
  files: PrFile[]
  body: string
  diff: string
  comments?: PrComment[]
}

export interface Delegation {
  id: string
  role: string
  bounds: string
  status: 'proposed' | 'in force'
}

export interface Role {
  role: string; state: SessionState; ago: number; session: string; task?: string
  sessionId?: string
  /** Custom title from Claude Desktop, when present. */
  title?: string
  waitingFor?: string; asks?: Asks; last: string[]; workers: Worker[]
  /** External Claude Desktop/CLI process is mid-turn: dashboard messages queue until idle. */
  busyExternally?: boolean
  streaming?: boolean
  queuedCount?: number
  queue?: QueuedMessage[]
  messages?: TurnMessage[]
  hasMoreMessages?: boolean
  olderMessages?: TurnMessage[]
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
  session?: string; sessionId?: string; asks?: Asks; occasion?: string | null
  approvalId?: string
  reserved?: ReservedClass[]
  notRead?: boolean
  headOid?: string
  prChecks?: PrCheck[]
  delegation?: Delegation
  /** Board author-list metadata (`No.`, `Blocks`, and referenced PR number/state when already merged or non-waiting). */
  itemNo?: string
  blocks?: string
  refPr?: number
  refPrState?: string
}

export type HappeningCode = 'started' | 'resumed' | 'permission' | 'question' | 'said' | 'error' | 'worker' | 'ended'
export interface Happening { ago: number; role?: string; task?: string; kind: 'asked' | 'said' | 'pushed' | 'review' | 'merged' | 'worker' | 'started'; text: string; code?: HappeningCode; detail?: string }
export interface Problem { code: string; text: string }

export interface AutopilotReport {
  merged: string[]
  decided: string[]
  waiting: string[]
}

/** Whether the team is in autopilot; since when, in minutes; until when, to which stage, and standing manual reserved classes. */
export interface Mode {
  autopilot: boolean
  since: number
  end?: string
  stage?: number
  allowedReserved?: ReservedClass[]
  workerLimit?: number
  lastReport?: AutopilotReport
}

export interface DiscoveredRepo {
  path: string
  displayPath: string
  title: string
}

export interface MachineNode {
  id: string
  name: string
  role: 'hub' | 'peer'
  online: boolean
  endpoint: string
  lastSeenAgo: number
  rttMs?: number | null
  error?: string | null
  discoveredRepos?: DiscoveredRepo[]
}

export interface Project {
  label: string; stage: number; team: string; stages: Stage[]
  /** Dashboard-only display title (defaults to folder basename), path and multi-machine workspace metadata. */
  title?: string
  path?: string
  machineId?: string
  machineName?: string
  machineOnline?: boolean
  pinned?: boolean
  pinOrder?: number
  order?: number
  archived?: boolean
  /** What could not be read; and whether the tool is turned on for the project. */
  problems?: Problem[]; turnedOn?: boolean; mode?: Mode
  waiting: Waiting[]; roles: Role[]; tasks: Task[]; events: Happening[]
  pulls?: Record<number, PullDetail>
}

export function projectTitle(project: Pick<Project, 'label' | 'title'>): string {
  return project.title || project.label
}

/** Stable identifier for a role session entry (`sessionId` when present, else `role`). */
export function roleKey(role: Pick<Role, 'role' | 'sessionId'>): string {
  return role.sessionId || role.role
}

/** Match a role entry by either its unique `sessionId` or legacy `role` name. */
export function matchesRoleTarget(role: Pick<Role, 'role' | 'sessionId'>, target: string | undefined): boolean {
  return Boolean(target) && (role.sessionId === target || role.role === target)
}

/** Steps from proposed to merged, and columns of the board; their words are in words.ts. */
export const STEPS = 5
export const COLUMNS = 4
/** The column of the board a task stands in. */
export function column(task: Pick<Task, 'step'>): number { return task.step <= 1 ? 0 : task.step - 1 }

// 0.18 mobile device pairing & management
export type PairRouteKind = 'https' | 'tailscale' | 'lan'
export interface PairRoute {
  id: PairRouteKind
  origin: string
  recommended?: boolean
  readOnly?: boolean
}
export interface PairedDevice {
  id: string
  name: string
  kind: 'computer' | 'phone'
  via: PairRouteKind | 'local'
  pairedAgo: number
  activeAgo: number
  current?: boolean
}
export interface PairTicket {
  code: string
  ticket: string
  expiresAt: number
}
