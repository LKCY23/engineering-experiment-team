// The status record as the server sends it (`/status.json`; docs/status.md, Section 6), and its turn into what the page draws.
import type { Asks, Delegation, DiscoveredRepo, Happening, HappeningCode, MachineNode, Mode, PrCheck, Problem, Project, Reach, ReservedClass, Role, SessionState, Stage, Task, Waiting, WaitingKind } from './model'

export const RECORD_VERSION = 1

interface ServerTask {
  id: string; stage: number; title: string; kind: string; owner: string; state: string; step: number
  holder: 'owner' | 'reviewer' | null; round: number | null; branch: string | null; pr: number | null; pr_url: string | null
  checks: 'passing' | 'failing' | 'running' | null; pushed_at: string | null; blocked: boolean; dropped: boolean
}
interface ServerRole {
  role: string; task: string | null; session_id: string; session: string; state: SessionState
  since: string | null; seen: string | null; waiting_for: string | null; asks: Asks | null; last: string; said_at: string | null
  workers: { id: string; branch: string | null; writes: boolean }[]
  title?: string | null; busy_externally?: boolean; queued_count?: number
}
interface ServerWaiting {
  id: string; kind: WaitingKind; title: string; where: string; at: string | null
  pr: number | null; url: string | null; task: string | null; role: string | null
  occasion: string | null; asks: Asks | null; session: string | null
  session_id?: string | null
  approval_id?: string; reserved?: ReservedClass[]; head_oid?: string | null; not_read?: boolean
  pr_checks?: PrCheck[]; delegation?: Delegation
  item_no?: string | null; blocks?: string | null; ref_pr?: number | null; ref_pr_state?: string | null
}
interface ServerHappening { at: string | null; role: string | null; task: string | null; kind: Happening['kind']; text: string; code: HappeningCode | null; detail: string | null }
export interface ServerDiscoveredRepo {
  path: string
  display_path: string
  title: string
}
export interface ServerMachineNode {
  id: string
  name: string
  role: 'hub' | 'peer'
  online: boolean
  endpoint: string
  last_seen: string | null
  rtt_ms?: number | null
  error?: string | null
  discovered_repos?: ServerDiscoveredRepo[]
}
export interface ServerProject {
  v: number; label: string; root: string; error?: string
  title?: string; folder_name?: string; display_path?: string
  machine_id?: string; machine_name?: string; machine_online?: boolean
  pinned?: boolean; pin_order?: number; order?: number; archived?: boolean
  team: string; made_at: string; turned_on: boolean; stage: number; stages: Stage[]
  mode?: {
    autopilot: boolean; since: string | null; end: string | null; stage: number | null
    allowed_reserved?: ReservedClass[]; worker_limit?: number
    last_report?: { merged?: string[]; decided?: string[]; waiting?: string[] }
  }
  waiting: ServerWaiting[]; roles: ServerRole[]; tasks: ServerTask[]; events: ServerHappening[]
  github: { ok: boolean; asked: boolean }; problems: Problem[]
}
export interface ServerStatus {
  v: number; made_at: string; projects: ServerProject[]
  machines?: ServerMachineNode[]
  csrf?: string; can_write?: boolean; reach?: Reach; device_count?: number
}

export interface Unreadable { label: string; error: string }
export interface Status { projects: Project[]; machines: MachineNode[]; unreadable: Unreadable[]; csrf?: string; canWrite?: boolean; reach?: Reach; deviceCount?: number }

/** Whole minutes from a time of the record to now; a missing time counts as now. */
export function minutes(at: string | null, now: number): number {
  const then = at ? Date.parse(at) : NaN
  return Number.isNaN(then) ? 0 : Math.max(0, Math.floor((now - then) / 60000))
}

const sentence = (text: string) => (text ? text[0].toUpperCase() + text.slice(1) : text)

function task(from: ServerTask, now: number): Task {
  return {
    id: from.id, stage: from.stage, title: from.title, kind: from.kind, owner: from.owner.toLowerCase(),
    state: sentence(from.state), step: Math.min(4, Math.max(0, from.step)) as Task['step'],
    holder: from.holder ?? undefined, round: from.round ?? undefined, pr: from.pr ?? undefined, prUrl: from.pr_url ?? undefined,
    checks: from.checks ?? undefined, branch: from.branch ?? undefined,
    pushAgo: from.pushed_at ? minutes(from.pushed_at, now) : undefined,
    blocked: from.blocked ? true : undefined,
  }
}

function normalizeAsks(asks: Asks | null): Asks | undefined {
  if (!asks) return undefined
  const what = (asks.what as string) === 'question' ? 'answer' : asks.what
  const questions = asks.questions?.map((item) => {
    const raw = item as typeof item & { multiSelect?: boolean }
    const multi = Boolean(raw.multi ?? raw.multiSelect)
    return {
      ...(raw.header ? { header: raw.header } : {}),
      question: raw.question,
      options: raw.options ?? [],
      ...(multi ? { multi: true } : {}),
    }
  })
  return { ...asks, what, ...(questions ? { questions } : {}) }
}

function role(from: ServerRole, now: number): Role {
  const paragraphs = from.last.split(/\n\s*\n/).map((paragraph) => paragraph.trim()).filter(Boolean)
  return {
    role: from.role, state: from.state, ago: minutes(from.since, now), session: from.session, task: from.task ?? undefined,
    ...(from.session_id ? { sessionId: from.session_id } : {}),
    ...(from.title ? { title: from.title } : {}),
    ...(from.busy_externally ? { busyExternally: true } : {}),
    ...(from.queued_count ? { queuedCount: from.queued_count } : {}),
    waitingFor: from.waiting_for ?? undefined, asks: normalizeAsks(from.asks), last: paragraphs,
    workers: from.workers.map((worker) => ({ id: worker.id, branch: worker.branch ?? undefined, writes: worker.writes, ended: false })),
  }
}

function waiting(from: ServerWaiting, now: number): Waiting {
  return {
    id: from.id, kind: from.kind, title: from.title, where: from.where, ago: minutes(from.at, now),
    role: from.role ?? undefined, task: from.task ?? undefined, pr: from.pr ?? undefined, url: from.url ?? undefined,
    session: from.session ?? undefined, ...(from.session_id ? { sessionId: from.session_id } : {}),
    asks: normalizeAsks(from.asks), occasion: from.occasion,
    ...(from.approval_id ? { approvalId: from.approval_id } : {}),
    ...(from.reserved ? { reserved: from.reserved } : {}),
    ...(from.not_read ? { notRead: true } : {}),
    ...(from.head_oid ? { headOid: from.head_oid } : {}),
    ...(from.pr_checks ? { prChecks: from.pr_checks } : {}),
    ...(from.delegation ? { delegation: from.delegation } : {}),
    ...(from.item_no ? { itemNo: from.item_no } : {}),
    ...(from.blocks ? { blocks: from.blocks } : {}),
    ...(from.ref_pr ? { refPr: from.ref_pr } : {}),
    ...(from.ref_pr_state ? { refPrState: from.ref_pr_state } : {}),
  }
}

function modeOf(from: NonNullable<ServerProject['mode']>, now: number): Mode {
  return {
    autopilot: from.autopilot,
    since: minutes(from.since, now),
    end: from.end ?? undefined,
    stage: from.stage ?? undefined,
    ...(from.allowed_reserved !== undefined ? { allowedReserved: from.allowed_reserved } : {}),
    ...(from.worker_limit !== undefined ? { workerLimit: from.worker_limit } : {}),
    ...(from.last_report ? { lastReport: { merged: from.last_report.merged ?? [], decided: from.last_report.decided ?? [], waiting: from.last_report.waiting ?? [] } } : {}),
  }
}

/** A record in a form the page does not know. */
export class UnknownForm extends Error {
  version: string
  constructor(version: string) {
    super(`The status record is in a form this page does not know: ${version}`)
    this.version = version
  }
}

function mapDiscovered(items?: ServerDiscoveredRepo[]): DiscoveredRepo[] {
  return (items ?? []).map((item) => ({ path: item.path, displayPath: item.display_path, title: item.title }))
}

function mapMachine(from: ServerMachineNode, now: number): MachineNode {
  return {
    id: from.id,
    name: from.name,
    role: from.role === 'peer' ? 'peer' : 'hub',
    online: Boolean(from.online),
    endpoint: from.endpoint,
    lastSeenAgo: minutes(from.last_seen, now),
    rttMs: from.rtt_ms ?? null,
    error: from.error ?? null,
    discoveredRepos: mapDiscovered(from.discovered_repos),
  }
}

/** The server's record as the page draws it. A record in a form the page does not know is refused, not guessed at. */
export function fromRecord(status: ServerStatus, now: number): Status {
  if (status?.v !== RECORD_VERSION || !Array.isArray(status.projects)) {
    throw new UnknownForm(String(status?.v))
  }
  const machines: MachineNode[] = Array.isArray(status.machines) && status.machines.length > 0
    ? status.machines.map((m) => mapMachine(m, now))
    : [{ id: 'local', name: 'This computer', role: 'hub', online: true, endpoint: '127.0.0.1', lastSeenAgo: 0, rttMs: 0, error: null, discoveredRepos: [] }]
  const defaultMachine = machines[0]
  const projects: Project[] = []
  const unreadable: Unreadable[] = []
  for (const from of status.projects) {
    if (from.error) { unreadable.push({ label: from.title || from.label, error: from.error }); continue }
    projects.push({
      label: from.label, stage: from.stage, team: from.team, stages: from.stages,
      title: from.title || from.folder_name || from.label,
      path: from.display_path || from.root,
      machineId: from.machine_id || defaultMachine.id,
      machineName: from.machine_name || defaultMachine.name,
      machineOnline: from.machine_online ?? true,
      pinned: Boolean(from.pinned),
      pinOrder: typeof from.pin_order === 'number' ? from.pin_order : 0,
      order: typeof from.order === 'number' ? from.order : 0,
      archived: Boolean(from.archived),
      problems: from.problems, turnedOn: from.turned_on,
      mode: from.mode ? modeOf(from.mode, now) : undefined,
      waiting: from.waiting.map((item) => waiting(item, now)),
      roles: from.roles.map((item) => role(item, now)),
      tasks: from.tasks.map((item) => task(item, now)),
      events: from.events.map((item) => ({ ago: minutes(item.at, now), role: item.role ?? undefined, task: item.task ?? undefined, kind: item.kind, text: item.text, code: item.code ?? undefined, detail: item.detail ?? undefined })),
    })
  }
  return {
    projects,
    machines,
    unreadable,
    ...(status.csrf !== undefined ? { csrf: status.csrf } : {}),
    ...(status.can_write !== undefined ? { canWrite: status.can_write } : {}),
    ...(status.reach !== undefined ? { reach: status.reach } : {}),
    ...(status.device_count !== undefined ? { deviceCount: status.device_count } : {}),
  }
}
