// Client API (1.0 REST endpoints) plus pure state transitions used in offline `?sample` prototype mode.
import { LOCKED_RESERVED, matchesRoleTarget } from './model'
import type { MachineNode, PairRouteKind, PrCheck, PrFile, Project, PullDetail, QueuedMessage, ReservedClass, Role, TurnMessage } from './model'
import { minutes } from './record'

export type ApprovalDecision = 'allow' | 'allow_session' | 'deny' | 'fallback_local'

export interface ServerPairRoute {
  id: PairRouteKind
  origin: string
  recommended?: boolean
  read_only?: boolean
}
export interface ServerPairTicket {
  code: string
  ticket: string
  expires_at: string
  ttl_seconds: number
}
export interface ServerDeviceItem {
  id: string
  name: string
  kind: 'computer' | 'phone'
  via: PairRouteKind | 'local'
  paired_at: string | null
  last_seen: string | null
  current: boolean
}
export interface ServerDevicesResponse {
  routes: ServerPairRoute[]
  ticket: ServerPairTicket
  devices: ServerDeviceItem[]
  last_paired_name: string | null
}
export interface VerifyPairResult {
  ok: boolean
  attemptsLeft: number
  error?: string
}

export interface LiveClient {
  csrf?: string
}

export interface MessagesResponse {
  messages: TurnMessage[]
  has_more: boolean
  next_live_seq: number
}

export interface LiveEventItem {
  seq: number
  type: string
  at?: string
  text?: string
  thinking?: string
  message?: string
  id?: string
  name?: string
  input?: unknown
}

export interface EventsResponse {
  events: LiveEventItem[]
  next_seq: number
  state: 'working' | 'idle'
  queue: { id: string; text: string; created_at?: string | null }[]
}

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url, { method: 'GET', cache: 'no-store', credentials: 'same-origin' })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return (await response.json()) as T
}

async function request<T = Record<string, unknown>>(method: 'POST' | 'PATCH', url: string, body: unknown, csrf?: string): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (csrf) headers['X-Team-CSRF'] = csrf
  const response = await fetch(url, { method, credentials: 'same-origin', headers, body: JSON.stringify(body) })
  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const err = (await response.json()) as { error?: string }
      if (err?.error) detail = err.error
    } catch { /* non-JSON error body */ }
    throw new Error(detail)
  }
  return (await response.json()) as T
}

export function mapServerQueue(items: { id: string; text: string; created_at?: string | null }[], now = Date.now()): QueuedMessage[] {
  return items.map((item) => ({ id: item.id, text: item.text, ago: minutes(item.created_at ?? null, now) }))
}

interface ServerPrDetail {
  number: number; title: string; branch: string; head_oid: string; url?: string
  draft?: boolean; merged?: boolean; closed?: boolean
  checks: PrCheck[]; reserved_classes: ReservedClass[]; judged?: boolean
  files: { path: string; additions: number; deletions: number; reserved?: ReservedClass | null }[]
  body: string; diff: string
  comments?: { author: string; created_at?: string; body: string }[]
}

export function mapServerPrDetail(raw: ServerPrDetail, now = Date.now()): PullDetail {
  const files: PrFile[] = (raw.files ?? []).map((f) => ({
    path: f.path, additions: f.additions, deletions: f.deletions,
    ...(f.reserved ? { reserved: f.reserved } : {}),
  }))
  return {
    number: raw.number,
    title: raw.title,
    branch: raw.branch,
    headOid: raw.head_oid,
    url: raw.url,
    draft: raw.draft,
    merged: raw.merged,
    closed: raw.closed,
    checks: raw.checks ?? [],
    reserved: raw.reserved_classes ?? [],
    ...(raw.judged === false ? { notRead: true } : {}),
    files,
    body: raw.body ?? '',
    diff: raw.diff ?? '',
    comments: (raw.comments ?? []).map((c) => ({ author: c.author, ago: minutes(c.created_at ?? null, now), body: c.body })),
  }
}

export const liveApi = {
  getMessages: (project: string, sessionId: string, before?: number, limit = 60) => {
    const params = new URLSearchParams({ limit: String(limit) })
    if (before !== undefined) params.set('before', String(before))
    return getJson<MessagesResponse>(`/api/projects/${encodeURIComponent(project)}/sessions/${encodeURIComponent(sessionId)}/messages?${params}`)
  },
  getEvents: (project: string, sessionId: string, after: number) =>
    getJson<EventsResponse>(`/api/projects/${encodeURIComponent(project)}/sessions/${encodeURIComponent(sessionId)}/events?after=${after}`),
  getToolOutput: (project: string, sessionId: string, toolUseId: string) =>
    getJson<{ id: string; output: string }>(`/api/projects/${encodeURIComponent(project)}/sessions/${encodeURIComponent(sessionId)}/tool-output/${encodeURIComponent(toolUseId)}`),
  getPrDetail: async (project: string, pr: number): Promise<PullDetail> => {
    const raw = await getJson<ServerPrDetail>(`/api/projects/${encodeURIComponent(project)}/prs/${pr}`)
    return mapServerPrDetail(raw)
  },
  resolveApproval: (project: string, approvalId: string, payload: { decision: ApprovalDecision; answers?: Record<string, string>; message?: string }, csrf?: string) =>
    request('POST', `/api/projects/${encodeURIComponent(project)}/approvals/${encodeURIComponent(approvalId)}/resolve`, payload, csrf),
  sendMessage: (project: string, sessionId: string, text: string, operationId: string, csrf?: string) =>
    request<{ status: string; operation_id: string }>('POST', `/api/projects/${encodeURIComponent(project)}/sessions/${encodeURIComponent(sessionId)}/messages`, { operation_id: operationId, text, queue: true }, csrf),
  editQueue: (project: string, sessionId: string, opId: string, text: string, csrf?: string) =>
    request('PATCH', `/api/projects/${encodeURIComponent(project)}/sessions/${encodeURIComponent(sessionId)}/queue/${encodeURIComponent(opId)}`, { action: 'edit', text }, csrf),
  cancelQueue: (project: string, sessionId: string, opId: string, csrf?: string) =>
    request('PATCH', `/api/projects/${encodeURIComponent(project)}/sessions/${encodeURIComponent(sessionId)}/queue/${encodeURIComponent(opId)}`, { action: 'cancel' }, csrf),
  interruptSession: (project: string, sessionId: string, csrf?: string) =>
    request('POST', `/api/projects/${encodeURIComponent(project)}/sessions/${encodeURIComponent(sessionId)}/interrupt`, {}, csrf),
  startSession: (project: string, payload: { role: string; task?: string; prompt: string; operation_id: string }, csrf?: string) =>
    request('POST', `/api/projects/${encodeURIComponent(project)}/sessions`, payload, csrf),
  mergePr: (project: string, pr: number, headOid: string, confirmReserved: boolean, csrf?: string) =>
    request('POST', `/api/projects/${encodeURIComponent(project)}/prs/${pr}/merge`, { head_oid: headOid, confirm_reserved: confirmReserved }, csrf),
  commentPr: (project: string, pr: number, body: string, close: boolean, csrf?: string) =>
    request('POST', `/api/projects/${encodeURIComponent(project)}/prs/${pr}/comment`, { body, close }, csrf),
  approveDelegation: (project: string, gid: string, csrf?: string) =>
    request('POST', `/api/projects/${encodeURIComponent(project)}/delegations/${encodeURIComponent(gid)}/approve`, {}, csrf),
  setMode: (project: string, payload: { mode: 'manual' | 'autopilot'; end?: string; allowed_reserved?: ReservedClass[] }, csrf?: string) =>
    request('POST', `/api/projects/${encodeURIComponent(project)}/mode`, payload, csrf),
  setWorkerLimit: (project: string, limit: number, csrf?: string) =>
    request('POST', `/api/projects/${encodeURIComponent(project)}/worker-limit`, { limit }, csrf),
  getDevices: () => getJson<ServerDevicesResponse>('/api/devices'),
  newPairTicket: (csrf?: string) => request<{ ticket: ServerPairTicket }>('POST', '/api/pair/new', {}, csrf),
  revokeDevice: (deviceId: string, csrf?: string) =>
    request<{ revoked: string }>('POST', `/api/devices/${encodeURIComponent(deviceId)}/revoke`, {}, csrf),
  verifyPairCode: async (code: string): Promise<VerifyPairResult> => {
    const response = await fetch('/api/pair/verify', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code }),
    })
    let body: { ok?: boolean; error?: string; attempts_left?: number } = {}
    try {
      body = (await response.json()) as { ok?: boolean; error?: string; attempts_left?: number }
    } catch { /* non-JSON error */ }
    if (response.ok && body.ok) return { ok: true, attemptsLeft: 5 }
    return { ok: false, attemptsLeft: typeof body.attempts_left === 'number' ? body.attempts_left : 0, error: body.error }
  },
  // 0.20 multi-machine workspace & node federation
  updateProjectMeta: (project: string, payload: { title?: string; pinned?: boolean; archived?: boolean }, csrf?: string) =>
    request<{ ok: boolean }>('PATCH', `/api/workspace/projects/${encodeURIComponent(project)}`, payload, csrf),
  reorderProjects: (group: string, orderedLabels: string[], csrf?: string) =>
    request<{ ok: boolean }>('POST', '/api/workspace/reorder', { group, ordered_labels: orderedLabels }, csrf),
  addMachineProject: (machineId: string, path: string, title?: string, csrf?: string) =>
    request<{ ok: boolean; label: string; title: string }>('POST', `/api/machines/${encodeURIComponent(machineId)}/projects`, { path, ...(title ? { title } : {}) }, csrf),
  forgetMachineProject: (machineId: string, project: string, csrf?: string) =>
    request<{ ok: boolean }>('POST', `/api/machines/${encodeURIComponent(machineId)}/projects/${encodeURIComponent(project)}/forget`, {}, csrf),
  getNodes: () => getJson<{ machines: unknown[]; next_tunnel_port: number; hub_host: string }>('/api/nodes'),
  addNode: (payload: { name: string; url: string; token: string; tunnel_port?: number }, csrf?: string) =>
    request<{ node: { id: string; name: string }; probe: { ok: boolean; rtt_ms: number | null; error: string | null } }>('POST', '/api/nodes', payload, csrf),
  renameNode: (machineId: string, name: string, csrf?: string) =>
    request<{ ok: boolean; id: string; name: string }>('PATCH', `/api/nodes/${encodeURIComponent(machineId)}`, { name }, csrf),
  testNode: (machineId: string, csrf?: string) =>
    request<{ ok: boolean; rtt_ms: number | null; error: string | null; last_seen: string | null }>('POST', `/api/nodes/${encodeURIComponent(machineId)}/test`, {}, csrf),
  removeNode: (machineId: string, csrf?: string) =>
    request<{ removed: string }>('POST', `/api/nodes/${encodeURIComponent(machineId)}/remove`, {}, csrf),
}

// --- Pure state transitions for stateful `?sample` prototype & L2 unit tests ---

function updateProject(projects: Project[], label: string, fn: (project: Project) => Project): Project[] {
  return projects.map((project) => (project.label === label ? fn(project) : project))
}

function nextSeq(messages?: TurnMessage[]): number {
  return (messages ?? []).reduce((max, item) => Math.max(max, item.seq), 0) + 1
}

export function isHardLimitPr(reserved?: ReservedClass[]): boolean {
  return Boolean(reserved?.some((cls) => LOCKED_RESERVED.includes(cls)))
}

function formatAnswerSummary(answerInput?: string | Record<string, string>): string | undefined {
  if (!answerInput) return undefined
  if (typeof answerInput === 'string') {
    const trimmed = answerInput.trim()
    return trimmed || undefined
  }
  const parts = Object.entries(answerInput)
    .map(([k, v]) => [k.trim(), v.trim()] as const)
    .filter(([, v]) => Boolean(v))
  if (!parts.length) return undefined
  return parts.length === 1 ? parts[0][1] : parts.map(([k, v]) => `${k}: ${v}`).join('\n')
}

export function applyApproval(
  projects: Project[],
  label: string,
  waitingId: string,
  roleTarget: string | undefined,
  decision: ApprovalDecision,
  answerInput?: string | Record<string, string>,
): Project[] {
  const answerText = formatAnswerSummary(answerInput)
  return updateProject(projects, label, (project) => {
    const waiting = project.waiting.filter((item) => item.id !== waitingId)
    let matchedRoleName = roleTarget
    const roles = project.roles.map((role): Role => {
      if (!matchesRoleTarget(role, roleTarget)) return role
      matchedRoleName = role.role
      const seq = nextSeq(role.messages)
      const extra: TurnMessage[] = answerText
        ? [
            { seq, role: 'user', ago: 0, text: answerText.split('\n') },
            { seq: seq + 1, role: 'assistant', ago: 0, text: ['Noted. Continuing with your instruction.'] },
          ]
        : decision === 'deny'
          ? [{ seq, role: 'assistant', ago: 0, text: ['Permission denied by author. Stopping before executing the command.'] }]
          : [{ seq, role: 'assistant', ago: 0, text: ['Permission granted. Running the command now.'] }]
      return {
        ...role,
        state: decision === 'deny' ? 'idle' : 'working',
        ago: 0,
        waitingFor: undefined,
        asks: undefined,
        messages: [...(role.messages ?? []), ...extra],
        last: extra[extra.length - 1].text,
      }
    })
    const tasks = project.tasks.map((task) =>
      task.owner === matchedRoleName && task.blocked && decision !== 'deny'
        ? { ...task, blocked: undefined, state: 'In progress' }
        : task,
    )
    const summary = answerText
      ? `answered by author: ${answerText.slice(0, 60)}`
      : decision === 'deny'
        ? 'permission denied by author'
        : 'permission granted by author'
    return {
      ...project,
      waiting,
      roles,
      tasks,
      events: [{ ago: 0, role: matchedRoleName, kind: 'said', text: summary }, ...project.events],
    }
  })
}

export function applyLoadOlder(projects: Project[], label: string, roleTarget: string): Project[] {
  return updateProject(projects, label, (project) => ({
    ...project,
    roles: project.roles.map((role) =>
      !matchesRoleTarget(role, roleTarget)
        ? role
        : {
            ...role,
            messages: [...(role.olderMessages ?? []), ...(role.messages ?? [])],
            olderMessages: [],
            hasMoreMessages: false,
          },
    ),
  }))
}

export function applySendMessage(projects: Project[], label: string, roleTarget: string, text: string, id = `q-${Date.now()}`): { projects: Project[]; queued: boolean } {
  const trimmed = text.trim()
  if (!trimmed) return { projects, queued: false }
  let queued = false
  const next = updateProject(projects, label, (project) => ({
    ...project,
    roles: project.roles.map((role): Role => {
      if (!matchesRoleTarget(role, roleTarget)) return role
      if (role.busyExternally || role.streaming) {
        queued = true
        return { ...role, queue: [...(role.queue ?? []), { id, text: trimmed, ago: 0 }] }
      }
      const seq = nextSeq(role.messages)
      return {
        ...role,
        state: 'working',
        ago: 0,
        streaming: true,
        messages: [
          ...(role.messages ?? []),
          { seq, role: 'user', ago: 0, text: [trimmed] },
          { seq: seq + 1, role: 'assistant', ago: 0, streaming: true, text: ['Reading the current branch records and preparing a response…'] },
        ],
      }
    }),
  }))
  return { projects: next, queued }
}

export function applyFinishStream(projects: Project[], label: string, roleTarget: string, replyText: string): Project[] {
  return updateProject(projects, label, (project) => ({
    ...project,
    roles: project.roles.map((role): Role => {
      if (!matchesRoleTarget(role, roleTarget) || !role.streaming) return role
      const messages = (role.messages ?? []).map((msg, index, list) =>
        index === list.length - 1 && msg.streaming ? { ...msg, streaming: false, text: [replyText] } : msg,
      )
      return { ...role, state: 'idle', ago: 0, streaming: false, messages, last: [replyText] }
    }),
  }))
}

export function applyEditQueue(projects: Project[], label: string, roleTarget: string, queueId: string, text: string): Project[] {
  const trimmed = text.trim()
  if (!trimmed) return projects
  return updateProject(projects, label, (project) => ({
    ...project,
    roles: project.roles.map((role) =>
      !matchesRoleTarget(role, roleTarget) ? role : { ...role, queue: (role.queue ?? []).map((item) => (item.id === queueId ? { ...item, text: trimmed } : item)) },
    ),
  }))
}

export function applyCancelQueue(projects: Project[], label: string, roleTarget: string, queueId: string): Project[] {
  return updateProject(projects, label, (project) => ({
    ...project,
    roles: project.roles.map((role) =>
      !matchesRoleTarget(role, roleTarget) ? role : { ...role, queue: (role.queue ?? []).filter((item) => item.id !== queueId) },
    ),
  }))
}

export function applyInterrupt(projects: Project[], label: string, roleTarget: string): Project[] {
  return updateProject(projects, label, (project) => {
    let matchedRoleName = roleTarget
    const roles = project.roles.map((role): Role => {
      if (!matchesRoleTarget(role, roleTarget)) return role
      matchedRoleName = role.role
      const messages = (role.messages ?? []).map((msg) => (msg.streaming ? { ...msg, streaming: false, text: [...msg.text, '[Interrupted by author]'] } : msg))
      return { ...role, state: 'idle', ago: 0, streaming: false, busyExternally: false, messages }
    })
    return {
      ...project,
      roles,
      events: [{ ago: 0, role: matchedRoleName, kind: 'said', text: 'interrupted by author' }, ...project.events],
    }
  })
}

export function applyStartSession(projects: Project[], label: string, roleName: string, taskId: string | undefined, prompt: string): Project[] {
  const trimmed = prompt.trim()
  return updateProject(projects, label, (project) => {
    const title = taskId ? `${roleName[0].toUpperCase() + roleName.slice(1)} · ${taskId}` : `${roleName[0].toUpperCase() + roleName.slice(1)} · stage ${project.stage}`
    const firstMsg: TurnMessage[] = trimmed
      ? [
          { seq: 1, role: 'user', ago: 0, text: [trimmed] },
          { seq: 2, role: 'assistant', ago: 0, text: ['Session started in linked worktree. Reading the brief and project map now.'] },
        ]
      : []
    const existing = project.roles.find((r) => r.role === roleName)
    const created: Role = {
      role: roleName, state: 'working', ago: 0, session: title, sessionId: `sess-${roleName}-${Date.now()}`,
      task: taskId, workers: [], last: firstMsg.length ? firstMsg[firstMsg.length - 1].text : ['Session started in linked worktree.'],
      messages: firstMsg,
    }
    const roles = existing ? project.roles.map((r) => (r.role === roleName ? created : r)) : [created, ...project.roles]
    return {
      ...project,
      roles,
      events: [{ ago: 0, role: roleName, task: taskId, kind: 'started', text: 'started its session', code: 'started' }, ...project.events],
    }
  })
}

export function applyMergePr(projects: Project[], label: string, prNumber: number, headOid: string): Project[] {
  return updateProject(projects, label, (project) => {
    const detail = project.pulls?.[prNumber]
    if (detail && detail.headOid !== headOid) return project
    const waiting = project.waiting.filter((item) => item.pr !== prNumber)
    const tasks = project.tasks.map((task) => (task.pr === prNumber ? { ...task, state: 'Merged', step: 4 as const, blocked: undefined } : task))
    const pulls: Record<number, PullDetail> = { ...(project.pulls ?? {}) }
    if (detail) pulls[prNumber] = { ...detail, merged: true }
    return {
      ...project,
      waiting,
      tasks,
      pulls,
      events: [{ ago: 0, role: 'coordinator', kind: 'merged', text: `merged pull request #${prNumber} at ${headOid.slice(0, 7)}` }, ...project.events],
    }
  })
}

export function applyCommentPr(projects: Project[], label: string, prNumber: number, body: string, close: boolean): Project[] {
  const trimmed = body.trim()
  return updateProject(projects, label, (project) => {
    const pulls: Record<number, PullDetail> = { ...(project.pulls ?? {}) }
    const detail = pulls[prNumber]
    if (detail) {
      pulls[prNumber] = {
        ...detail,
        closed: close ? true : detail.closed,
        comments: trimmed ? [...(detail.comments ?? []), { author: 'author', ago: 0, body: trimmed }] : detail.comments,
      }
    }
    return {
      ...project,
      waiting: close ? project.waiting.filter((item) => item.pr !== prNumber) : project.waiting,
      pulls,
      events: [{ ago: 0, kind: 'said', text: close ? `closed pull request #${prNumber}` : `commented on pull request #${prNumber}` }, ...project.events],
    }
  })
}

export function applyApproveDelegation(projects: Project[], label: string, waitingId: string, gid: string): Project[] {
  return updateProject(projects, label, (project) => ({
    ...project,
    waiting: project.waiting.filter((item) => item.id !== waitingId),
    events: [{ ago: 0, role: 'coordinator', kind: 'said', text: `delegation ${gid} approved by author` }, ...project.events],
  }))
}

export function applySwitchMode(projects: Project[], label: string, autopilot: boolean, endPhrase?: string): Project[] {
  return updateProject(projects, label, (project) => {
    const prev = project.mode
    const parsedEnd = autopilot && endPhrase?.trim() ? endPhrase.trim() : undefined
    return {
      ...project,
      mode: {
        autopilot,
        since: 0,
        end: parsedEnd,
        allowedReserved: prev?.allowedReserved ?? [],
        workerLimit: prev?.workerLimit ?? 2,
        lastReport: !autopilot
          ? prev?.lastReport ?? { merged: ['#50 S3-T1 method card'], decided: ['D-340 (A4): keep 5 seeds'], waiting: project.waiting.map((w) => w.title) }
          : prev?.lastReport,
      },
      events: [{ ago: 0, role: 'coordinator', kind: 'said', text: autopilot ? `switched to autopilot${parsedEnd ? ` (${parsedEnd})` : ''}` : 'returned to manual mode' }, ...project.events],
    }
  })
}

export function applySetAllowedReserved(projects: Project[], label: string, classes: ReservedClass[]): Project[] {
  const safe = Array.from(new Set(classes.filter((cls) => !LOCKED_RESERVED.includes(cls)))).sort() as ReservedClass[]
  return updateProject(projects, label, (project) => ({
    ...project,
    mode: {
      autopilot: project.mode?.autopilot ?? false,
      since: project.mode?.since ?? 0,
      end: project.mode?.end,
      stage: project.mode?.stage,
      workerLimit: project.mode?.workerLimit ?? 2,
      lastReport: project.mode?.lastReport,
      allowedReserved: safe,
    },
  }))
}

export function applySetWorkerLimit(projects: Project[], label: string, limit: number): Project[] {
  const clamped = Math.max(0, Math.min(6, Math.round(limit)))
  return updateProject(projects, label, (project) => ({
    ...project,
    mode: {
      autopilot: project.mode?.autopilot ?? false,
      since: project.mode?.since ?? 0,
      end: project.mode?.end,
      stage: project.mode?.stage,
      allowedReserved: project.mode?.allowedReserved ?? [],
      lastReport: project.mode?.lastReport,
      workerLimit: clamped,
    },
  }))
}

export function applyUpdateProjectMeta(
  projects: Project[],
  label: string,
  patch: { title?: string; pinned?: boolean; archived?: boolean },
): Project[] {
  const maxPin = projects.reduce((m, p) => (p.pinned ? Math.max(m, p.pinOrder ?? 0) : m), -1)
  return updateProject(projects, label, (project) => {
    const nextPinned = patch.pinned !== undefined ? patch.pinned : (patch.archived ? false : Boolean(project.pinned))
    const nextArchived = patch.archived !== undefined ? patch.archived : (patch.pinned ? false : Boolean(project.archived))
    const nextTitle = patch.title !== undefined ? (patch.title.trim() || project.label) : project.title
    return {
      ...project,
      title: nextTitle,
      pinned: nextPinned,
      pinOrder: patch.pinned && !project.pinned ? maxPin + 1 : project.pinOrder,
      archived: nextArchived,
    }
  })
}

export function moveLabelInOrder(ordered: string[], label: string, delta: -1 | 1): string[] {
  const idx = ordered.indexOf(label)
  const nextIdx = idx + delta
  if (idx < 0 || nextIdx < 0 || nextIdx >= ordered.length) return ordered
  const copy = [...ordered]
  ;[copy[idx], copy[nextIdx]] = [copy[nextIdx], copy[idx]]
  return copy
}

export function applyReorderProjects(projects: Project[], group: string, orderedLabels: string[]): Project[] {
  const rank = new Map(orderedLabels.map((lbl, idx) => [lbl, idx]))
  return projects.map((project) => {
    const idx = rank.get(project.label)
    if (idx === undefined) return project
    return group === 'pinned' ? { ...project, pinOrder: idx } : { ...project, order: idx }
  })
}

export function applyAddSampleProject(
  projects: Project[],
  machine: MachineNode,
  path: string,
  title?: string,
): Project[] {
  const folder = path.replace(/\/+$/, '').split('/').pop() || 'new-project'
  const cleanTitle = title?.trim() || folder
  const slug = `${machine.id}~${folder.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`
  if (projects.some((p) => p.label === slug || p.path === path)) return projects
  const nextOrder = projects.filter((p) => p.machineId === machine.id).length
  const created: Project = {
    label: slug,
    title: cleanTitle,
    path,
    machineId: machine.id,
    machineName: machine.name,
    machineOnline: machine.online,
    pinned: false,
    order: nextOrder,
    archived: false,
    stage: 1,
    team: '0.20.0',
    turnedOn: true,
    mode: { autopilot: false, since: 0, allowedReserved: [], workerLimit: 2 },
    stages: [{ n: 1, title: 'Setup', state: 'open' }],
    waiting: [],
    roles: [],
    tasks: [],
    events: [],
  }
  return [...projects, created]
}

export function applyForgetSampleProject(projects: Project[], label: string): Project[] {
  return projects.filter((project) => project.label !== label)
}

export function applySubmitDecision(projects: Project[], label: string, waitingId: string, decisionText: string): Project[] {
  const clean = decisionText.trim()
  if (!clean) return projects
  return updateProject(projects, label, (project) => {
    const item = project.waiting.find((w) => w.id === waitingId)
    const waiting = project.waiting.filter((w) => w.id !== waitingId)
    const prefix = item?.itemNo ? `[${item.itemNo}] ` : ''
    const hasCoord = project.roles.some((r) => r.role === 'coordinator')
    const roles: Role[] = hasCoord
      ? project.roles.map((role): Role => {
          if (role.role !== 'coordinator') return role
          const seq = nextSeq(role.messages)
          return {
            ...role,
            state: 'working',
            ago: 0,
            last: [`Received decision: ${clean}. Updating records now.`],
            messages: [
              ...(role.messages ?? []),
              { seq, role: 'user', ago: 0, text: [`${prefix}${clean}`] },
              { seq: seq + 1, role: 'assistant', ago: 0, text: [`Understood — applying your decision (${prefix.trim() || 'board item'}) now.`] },
            ],
          }
        })
      : [
          ...project.roles,
          {
            role: 'coordinator', state: 'working', ago: 0, session: 'Coordinator · records', workers: [],
            last: [`Received decision: ${clean}.`],
            messages: [
              { seq: 1, role: 'user', ago: 0, text: [`${prefix}${clean}`] },
              { seq: 2, role: 'assistant', ago: 0, text: ['Understood — applying your decision now.'] },
            ],
          },
        ]
    return {
      ...project,
      waiting,
      roles,
      events: [{ ago: 0, role: 'coordinator', kind: 'said', text: `received author decision: ${clean}` }, ...project.events],
    }
  })
}
