import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import {
  applyAddSampleProject, applyApproval, applyApproveDelegation, applyCancelQueue, applyCommentPr,
  applyEditQueue, applyFinishStream, applyForgetSampleProject, applyInterrupt, applyLoadOlder,
  applyMergePr, applyReorderProjects, applySendMessage, applySetAllowedReserved, applySetWorkerLimit,
  applyStartSession, applySubmitDecision, applySwitchMode, applyUpdateProjectMeta, liveApi,
} from './api'
import type { ApprovalDecision, ServerDevicesResponse, ServerPairTicket } from './api'
import { useLive } from './live'
import type { LiveProblem } from './live'
import { matchesRoleTarget, projectTitle, roleKey } from './model'
import type { MachineNode, PairedDevice, PairRoute, PairTicket, Project, Reach, ReservedClass } from './model'
import { minutes } from './record'
import type { Unreadable } from './record'
import { cloneSampleDevices, cloneSampleMachines, cloneSampleProjects, SAMPLE_PAIR_ROUTES } from './sample'
import { firstLanguage, LOCALE, WORDS } from './words'
import type { Language, Words } from './words'

export type ProjectTab = 'board' | 'roles' | 'activity'
export type DevicesTab = 'nodes' | 'clients'
export type OverviewFilter = 'all' | 'waiting' | 'working'
export type NewSessionRequest = { project: string; role?: string; taskId?: string }
export type NewSessionInput = string | NewSessionRequest | null
export type Route =
  | { view: 'inbox' }
  | { view: 'overview' }
  | { view: 'devices'; tab: DevicesTab }
  | { view: 'project'; project: string; tab: ProjectTab }
export type Panel =
  | { kind: 'role'; project: string; id: string; tab?: 'conversation' | 'overview' }
  | { kind: 'task'; project: string; id: string }
  | { kind: 'pr'; project: string; pr: number }
  | { kind: 'decision'; project: string; id: string }
  | null
/** Sample mode only (`?sample` in the address): which situation the invented data shows. */
export type Sample = 'normal' | 'review' | 'readonly' | 'unpaired' | 'quiet' | 'down' | 'none'

const VALID_SAMPLES: Sample[] = ['normal', 'review', 'readonly', 'unpaired', 'quiet', 'down', 'none']
function initialSample(): Sample {
  const raw = new URLSearchParams(window.location.search).get('sample')
  return VALID_SAMPLES.includes(raw as Sample) ? (raw as Sample) : 'normal'
}

function makeSampleTicket(code?: string): PairTicket {
  const digits = code ?? String(Math.floor(100000 + Math.random() * 900000))
  return { code: digits, ticket: `pair-${digits}`, expiresAt: Date.now() + 90_000 }
}

interface App {
  route: Route; go: (route: Route) => void
  panel: Panel; open: (panel: Panel) => void
  /** True where the page shows invented data and asks no server. */
  sampling: boolean; sample: Sample; setSample: (sample: Sample) => void
  dark: boolean; setDark: (dark: boolean) => void
  language: Language; setLanguage: (language: Language) => void; words: Words
  palette: boolean; setPalette: (open: boolean) => void
  modeDialog: string | null; setModeDialog: (project: string | null) => void
  newSessionDialog: NewSessionRequest | null; setNewSessionDialog: (next: NewSessionInput) => void
  pairDialog: boolean; setPairDialog: (open: boolean) => void
  // 0.20 multi-machine workspace & modals
  machines: MachineNode[]
  scope: 'all' | string; setScope: (scope: 'all' | string) => void
  overviewFilter: OverviewFilter; setOverviewFilter: (filter: OverviewFilter) => void
  addProjectMachine: string | null; setAddProjectMachine: (machineId: string | null) => void
  forgetTarget: Project | null; setForgetTarget: (project: Project | null) => void
  renameProjectTarget: Project | null; setRenameProjectTarget: (project: Project | null) => void
  nextTunnelPort: number; hubHost: string
  // pairing
  pairRoutes: PairRoute[]; devices: PairedDevice[]; deviceCount: number; pairTicket: PairTicket; lastPairedName: string | null
  initialPairError: string | null
  refreshPairTicket: () => void; expirePairTicket: () => void
  revokeDevice: (id: string) => void; simulatePairScan: () => void
  submitPairCode: (code: string) => Promise<{ ok: boolean; attemptsLeft: number }>
  // projects & status
  projects: Project[]; unreadable: Unreadable[]; waiting: number; scopedWaiting: number
  reach: Reach; canWrite: boolean
  canWriteProject: (projectLabel: string) => boolean
  notice: string | null
  loading: boolean
  down: boolean; answered: number | null; problem: LiveProblem | null; now: number
  // 1.0 control-plane actions
  resolveApproval: (project: string, waitingId: string, role: string | undefined, decision: ApprovalDecision, answerInput?: string | Record<string, string>) => void
  loadOlderMessages: (project: string, role: string) => void
  sendMessage: (project: string, role: string, text: string) => void
  editQueue: (project: string, role: string, queueId: string, text: string) => void
  cancelQueue: (project: string, role: string, queueId: string) => void
  interruptSession: (project: string, role: string) => void
  startSession: (project: string, role: string, taskId: string | undefined, prompt: string) => void
  mergePr: (project: string, pr: number, headOid: string, confirmReserved: boolean) => void
  commentPr: (project: string, pr: number, body: string, close: boolean) => void
  approveDelegation: (project: string, waitingId: string, gid: string) => void
  submittedDecisions: Record<string, string>
  submitDecision: (project: string, waitingId: string, decisionText: string) => void
  switchMode: (project: string, autopilot: boolean, endPhrase?: string) => void
  setAllowedReserved: (project: string, classes: ReservedClass[]) => void
  setWorkerLimit: (project: string, limit: number) => void
  // 0.20 workspace & multi-machine actions
  togglePinProject: (project: string) => void
  renameProject: (project: string, title: string) => void
  toggleArchiveProject: (project: string) => void
  reorderProjects: (group: string, orderedLabels: string[]) => void
  addProjectOnMachine: (machineId: string, path: string, title?: string) => Promise<boolean>
  confirmForgetProject: (project: Project) => void
  testMachine: (machineId: string) => Promise<{ ok: boolean; rttMs: number | null; error: string | null }>
  renameMachine: (machineId: string, name: string) => void
  removeMachine: (machineId: string) => void
  connectMachine: (payload: { name: string; url: string; token: string; tunnelPort?: number }) => Promise<{ ok: boolean; error?: string }>
  toggleSampleMachineOffline: (machineId: string) => void
}

const Context = createContext<App | null>(null)

export function useWords(): Words {
  return useApp().words
}

export function useApp(): App {
  const app = useContext(Context)
  if (!app) throw new Error('useApp is used outside its provider')
  return app
}

const TABS: ProjectTab[] = ['board', 'roles', 'activity']

export function pathOf(route: Route): string {
  if (route.view === 'inbox') return '/'
  if (route.view === 'overview') return '/all'
  if (route.view === 'devices') return route.tab === 'clients' ? '/devices/clients' : '/devices'
  return `/p/${encodeURIComponent(route.project)}${route.tab === 'board' ? '' : `/${route.tab}`}`
}

export function routeOf(path: string): Route {
  const parts = path.split('/').filter(Boolean).map(decodeURIComponent)
  if (parts[0] === 'all') return { view: 'overview' }
  if (parts[0] === 'devices') return { view: 'devices', tab: parts[1] === 'clients' ? 'clients' : 'nodes' }
  if (parts[0] === 'p' && parts[1]) return { view: 'project', project: parts[1], tab: TABS.includes(parts[2] as ProjectTab) ? (parts[2] as ProjectTab) : 'board' }
  return { view: 'inbox' }
}

function withoutSecret(search: string): string {
  const query = new URLSearchParams(search)
  query.delete('k')
  query.delete('paired')
  query.delete('pair_error')
  const text = query.toString()
  return text ? `?${text}` : ''
}

function mapTicket(raw: ServerPairTicket, now = Date.now()): PairTicket {
  const parsed = Date.parse(raw.expires_at)
  const expiresAt = Number.isNaN(parsed) ? now + raw.ttl_seconds * 1000 : parsed
  return { code: raw.code, ticket: raw.ticket, expiresAt }
}

function mapDevicesResponse(res: ServerDevicesResponse, now = Date.now()): { routes: PairRoute[]; devices: PairedDevice[]; ticket: PairTicket; lastPaired: string | null } {
  return {
    routes: res.routes.map((r) => ({ id: r.id, origin: r.origin, recommended: r.recommended, readOnly: r.read_only })),
    devices: res.devices.map((d) => ({
      id: d.id, name: d.name, kind: d.kind, via: d.via,
      pairedAgo: minutes(d.paired_at, now), activeAgo: minutes(d.last_seen, now), current: d.current,
    })),
    ticket: mapTicket(res.ticket, now),
    lastPaired: res.last_paired_name,
  }
}

export function AppProvider({ children }: { children: ReactNode }) {
  const sampling = useMemo(() => new URLSearchParams(window.location.search).has('sample'), [])
  const [route, setRoute] = useState<Route>(() => routeOf(window.location.pathname))
  const [panel, open] = useState<Panel>(null)
  const [sample, setSampleState] = useState<Sample>(() => initialSample())
  const [sampleProjects, setSampleProjects] = useState<Project[]>(() => cloneSampleProjects(initialSample()))
  const [sampleMachines, setSampleMachines] = useState<MachineNode[]>(() => cloneSampleMachines())
  const [scope, setScope] = useState<'all' | string>('all')
  const [overviewFilter, setOverviewFilter] = useState<OverviewFilter>('all')
  const [addProjectMachine, setAddProjectMachine] = useState<string | null>(null)
  const [forgetTarget, setForgetTarget] = useState<Project | null>(null)
  const [renameProjectTarget, setRenameProjectTarget] = useState<Project | null>(null)
  const [nextTunnelPort, setNextTunnelPort] = useState(18765)
  const [hubHost, setHubHost] = useState('mac-mini')
  const [dark, setDark] = useState(() => window.localStorage?.getItem('team-status-theme') !== 'light')
  const [language, setLanguage] = useState<Language>(() => firstLanguage(window.localStorage?.getItem('team-status-language'), window.navigator?.language))
  const [palette, setPalette] = useState(false)
  const [modeDialog, setModeDialog] = useState<string | null>(null)
  const [newSessionDialog, setNewSessionDialogState] = useState<NewSessionRequest | null>(null)
  const setNewSessionDialog = useCallback((next: NewSessionInput) => {
    if (next === null) setNewSessionDialogState(null)
    else if (typeof next === 'string') setNewSessionDialogState({ project: next })
    else setNewSessionDialogState(next)
  }, [])
  const [pairDialog, setPairDialog] = useState(() => new URLSearchParams(window.location.search).get('pair') === '1')
  const [devices, setDevices] = useState<PairedDevice[]>(() => cloneSampleDevices())
  const [pairRoutes, setPairRoutes] = useState<PairRoute[]>(() => SAMPLE_PAIR_ROUTES)
  const [devicesLoaded, setDevicesLoaded] = useState(false)
  const [pairTicket, setPairTicket] = useState<PairTicket>(() => makeSampleTicket('482910'))
  const [pairAttemptsLeft, setPairAttemptsLeft] = useState(5)
  const [lastPairedName, setLastPairedName] = useState<string | null>(null)
  const initialQuery = useMemo(() => new URLSearchParams(window.location.search), [])
  const [initialPairError] = useState<string | null>(() => (initialQuery.get('pair_error') === 'expired' ? 'expired' : null))
  const pairedBannerTimer = useRef<number | null>(null)
  const nextDeviceSeq = useRef(2)
  const [notice, setNotice] = useState<string | null>(() => (initialQuery.get('paired') === '1' ? WORDS[firstLanguage(window.localStorage?.getItem('team-status-language'), window.navigator?.language)].devicePairedToast : null))
  const [submittedDecisions, setSubmittedDecisions] = useState<Record<string, string>>(() => {
    try {
      const raw = window.sessionStorage?.getItem('team-status-submitted-decisions')
      const parsed = raw ? JSON.parse(raw) : null
      return parsed && typeof parsed === 'object' ? parsed as Record<string, string> : {}
    } catch { return {} }
  })
  const noticeTimer = useRef<number | null>(null)
  const live = useLive(!sampling)

  const words = WORDS[language]
  const flash = useCallback((text: string) => {
    setNotice(text)
    if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current)
    noticeTimer.current = window.setTimeout(() => setNotice(null), 2800)
  }, [])

  const projects = useMemo(() => (sampling ? sampleProjects : live.status?.projects ?? []), [sampling, sampleProjects, live.status])
  const machines = useMemo(() => (sampling ? sampleMachines : live.status?.machines ?? []), [sampling, sampleMachines, live.status])
  const unreadable = sampling ? [] : live.status?.unreadable ?? []
  const waiting = useMemo(
    () => projects.filter((p) => !p.archived).reduce((count, project) => count + project.waiting.length, 0),
    [projects],
  )
  const scopedWaiting = useMemo(
    () => projects.filter((p) => !p.archived && (scope === 'all' || p.machineId === scope)).reduce((count, project) => count + project.waiting.length, 0),
    [projects, scope],
  )
  const reach: Reach = sampling ? (sample === 'readonly' ? 'lan' : 'local') : (live.status?.reach ?? 'local')
  const canWrite = sampling ? sample !== 'readonly' && sample !== 'down' : (live.status?.canWrite ?? false)
  const csrf = live.status?.csrf

  const canWriteProject = useCallback((projectLabel: string) => {
    if (!canWrite) return false
    const found = projects.find((p) => p.label === projectLabel)
    return found ? found.machineOnline !== false : true
  }, [canWrite, projects])

  const go = useCallback((next: Route) => {
    setRoute(next)
    open(null)
    try { window.history.pushState(null, '', pathOf(next) + withoutSecret(window.location.search)) } catch { /* preview without history */ }
  }, [])

  const setSample = useCallback((next: Sample) => {
    setSampleState(next)
    setSampleProjects(cloneSampleProjects(next))
    setSampleMachines(cloneSampleMachines())
    setScope('all')
    open(null)
    setModeDialog(null)
    setNewSessionDialog(null)
    if (next === 'none') go({ view: 'inbox' })
  }, [go, setNewSessionDialog])

  useEffect(() => {
    if (sampling || live.status === null) return
    const activeKeys = new Set(projects.flatMap((p) => p.waiting.map((w) => `${p.label}:${w.id}`)))
    setSubmittedDecisions((prev) => {
      const keys = Object.keys(prev)
      if (keys.every((k) => activeKeys.has(k))) return prev
      const next: Record<string, string> = {}
      for (const k of keys) if (activeKeys.has(k)) next[k] = prev[k]
      try { window.sessionStorage?.setItem('team-status-submitted-decisions', JSON.stringify(next)) } catch { /* ignore */ }
      return next
    })
  }, [sampling, live.status, projects])

  useEffect(() => {
    if (scope !== 'all' && machines.length > 0 && !machines.some((m) => m.id === scope)) {
      setScope('all')
    }
  }, [scope, machines])

  useEffect(() => {
    try { window.history.replaceState(null, '', window.location.pathname + withoutSecret(window.location.search)) } catch { /* as above */ }
    const back = () => { setRoute(routeOf(window.location.pathname)); open(null) }
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [])
  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
    try { window.localStorage?.setItem('team-status-theme', dark ? 'dark' : 'light') } catch { /* no storage here */ }
  }, [dark])
  useEffect(() => { document.documentElement.lang = LOCALE[language] }, [language])
  useEffect(() => { document.title = `${waiting ? `(${waiting}) ` : ''}${words.title}` }, [waiting, words])
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); setPalette((now) => !now) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const runLive = useCallback((work: Promise<unknown>, okText?: string) => {
    void work.then(() => {
      if (okText) flash(okText)
      live.refresh()
    }).catch((err: unknown) => {
      flash(err instanceof Error ? err.message : 'Request failed')
    })
  }, [flash, live])

  const resolveApproval = useCallback((project: string, waitingId: string, roleTarget: string | undefined, decision: ApprovalDecision, answerInput?: string | Record<string, string>) => {
    if (!canWriteProject(project)) return
    const summaryText = typeof answerInput === 'string'
      ? answerInput.trim()
      : answerInput
        ? Object.entries(answerInput).map(([k, v]) => [k.trim(), v.trim()] as const).filter(([, v]) => Boolean(v)).map(([k, v], _, all) => (all.length === 1 ? v : `${k}: ${v}`)).join('\n')
        : ''
    if (sampling) {
      setSampleProjects((prev) => applyApproval(prev, project, waitingId, roleTarget, decision, answerInput))
      flash(summaryText ? words.questionAnswered : decision === 'deny' ? words.permissionDenied : words.permissionApproved)
      return
    }
    const targetProject = projects.find((p) => p.label === project)
    const item = targetProject?.waiting.find((w) => w.id === waitingId)
    const matchedRole = targetProject?.roles.find((r) => matchesRoleTarget(r, item?.sessionId ?? roleTarget))
      ?? (item?.role ? targetProject?.roles.find((r) => r.role === item.role) : undefined)
    const targetSessionId = item?.sessionId ?? matchedRole?.sessionId
    const toast = summaryText ? words.questionAnswered : decision === 'deny' ? words.permissionDenied : words.permissionApproved

    // When a `waiting` session no longer has an active broker `approvalId` (e.g. 9-minute hook bridge elapsed),
    // send answer replies directly via `sendMessage` instead of hitting 404 `approval_not_found`.
    if (!item?.approvalId) {
      if (item?.asks?.what === 'answer' && summaryText && targetSessionId) {
        void liveApi.sendMessage(project, targetSessionId, summaryText, `op-${Date.now()}`, csrf)
          .then((res) => { flash(res.status === 'queued' ? words.messageQueued : words.questionAnswered); live.refresh() })
          .catch((err: unknown) => flash(err instanceof Error ? err.message : 'Request failed'))
        return
      }
      if (matchedRole) {
        open({ kind: 'role', project, id: roleKey(matchedRole), tab: 'conversation' })
      }
      return
    }

    const questionKey = item.asks?.questions?.[0]?.question
    const answers = typeof answerInput === 'object' && answerInput !== null
      ? answerInput
      : summaryText
        ? (questionKey ? { [questionKey]: summaryText } : { answer: summaryText })
        : undefined
    void liveApi.resolveApproval(project, item.approvalId, { decision, answers }, csrf)
      .then(() => { flash(toast); live.refresh() })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : 'Request failed'
        if (msg === 'approval_not_found' && item.asks?.what === 'answer' && summaryText && targetSessionId) {
          void liveApi.sendMessage(project, targetSessionId, summaryText, `op-${Date.now()}`, csrf)
            .then((res) => { flash(res.status === 'queued' ? words.messageQueued : words.questionAnswered); live.refresh() })
            .catch((sendErr: unknown) => flash(sendErr instanceof Error ? sendErr.message : 'Request failed'))
          return
        }
        flash(msg)
      })
  }, [canWriteProject, sampling, flash, words, projects, csrf, live])

  const loadOlderMessages = useCallback((project: string, roleTarget: string) => {
    if (sampling) setSampleProjects((prev) => applyLoadOlder(prev, project, roleTarget))
  }, [sampling])

  const sendMessage = useCallback((project: string, roleTarget: string, text: string) => {
    if (!canWriteProject(project) || !text.trim()) return
    if (sampling) {
      let wasQueued = false
      setSampleProjects((prev) => {
        const res = applySendMessage(prev, project, roleTarget, text)
        wasQueued = res.queued
        return res.projects
      })
      flash(wasQueued ? words.messageQueued : words.messageSent)
      if (!wasQueued) {
        window.setTimeout(() => {
          setSampleProjects((prev) => applyFinishStream(prev, project, roleTarget, `Received: “${text.trim()}”. I have updated the active check list and will keep you posted.`))
        }, 900)
      }
      return
    }
    const matched = projects.find((p) => p.label === project)?.roles.find((r) => matchesRoleTarget(r, roleTarget))
    const sessionId = matched?.sessionId ?? roleTarget
    void liveApi.sendMessage(project, sessionId, text, `op-${Date.now()}`, csrf)
      .then((res) => { flash(res.status === 'queued' ? words.messageQueued : words.messageSent); live.refresh() })
      .catch((err: unknown) => flash(err instanceof Error ? err.message : 'Request failed'))
  }, [canWriteProject, sampling, flash, words, projects, csrf, live])

  const editQueue = useCallback((project: string, roleTarget: string, queueId: string, text: string) => {
    if (!canWriteProject(project) || !text.trim()) return
    if (sampling) {
      setSampleProjects((prev) => applyEditQueue(prev, project, roleTarget, queueId, text))
      flash(words.queueUpdated)
      return
    }
    const matched = projects.find((p) => p.label === project)?.roles.find((r) => matchesRoleTarget(r, roleTarget))
    const sessionId = matched?.sessionId ?? roleTarget
    runLive(liveApi.editQueue(project, sessionId, queueId, text, csrf), words.queueUpdated)
  }, [canWriteProject, sampling, flash, words, projects, csrf, runLive])

  const cancelQueue = useCallback((project: string, roleTarget: string, queueId: string) => {
    if (!canWriteProject(project)) return
    if (sampling) {
      setSampleProjects((prev) => applyCancelQueue(prev, project, roleTarget, queueId))
      flash(words.queueCancelled)
      return
    }
    const matched = projects.find((p) => p.label === project)?.roles.find((r) => matchesRoleTarget(r, roleTarget))
    const sessionId = matched?.sessionId ?? roleTarget
    runLive(liveApi.cancelQueue(project, sessionId, queueId, csrf), words.queueCancelled)
  }, [canWriteProject, sampling, flash, words, projects, csrf, runLive])

  const interruptSession = useCallback((project: string, roleTarget: string) => {
    if (!canWriteProject(project)) return
    if (sampling) {
      setSampleProjects((prev) => applyInterrupt(prev, project, roleTarget))
      flash(words.interruptedNote)
      return
    }
    const matched = projects.find((p) => p.label === project)?.roles.find((r) => matchesRoleTarget(r, roleTarget))
    const sessionId = matched?.sessionId ?? roleTarget
    runLive(liveApi.interruptSession(project, sessionId, csrf), words.interruptedNote)
  }, [canWriteProject, sampling, flash, words, projects, csrf, runLive])

  const startSession = useCallback((project: string, role: string, taskId: string | undefined, prompt: string) => {
    if (!canWriteProject(project)) return
    if (sampling) {
      setSampleProjects((prev) => applyStartSession(prev, project, role, taskId, prompt))
      flash(words.sessionStarted(role))
      open({ kind: 'role', project, id: role, tab: 'conversation' })
      return
    }
    runLive(liveApi.startSession(project, { role, task: taskId, prompt, operation_id: `op-${Date.now()}` }, csrf), words.sessionStarted(role))
  }, [canWriteProject, sampling, flash, words, csrf, runLive])

  const mergePr = useCallback((project: string, pr: number, headOid: string, confirmReserved: boolean) => {
    if (!canWriteProject(project)) return
    if (sampling) {
      setSampleProjects((prev) => applyMergePr(prev, project, pr, headOid))
      flash(words.prMerged(pr))
      open(null)
      return
    }
    void liveApi.mergePr(project, pr, headOid, confirmReserved, csrf)
      .then(() => { flash(words.prMerged(pr)); open(null); live.refresh() })
      .catch((err: unknown) => flash(err instanceof Error ? err.message : 'Request failed'))
  }, [canWriteProject, sampling, flash, words, csrf, live])

  const commentPr = useCallback((project: string, pr: number, body: string, close: boolean) => {
    if (!canWriteProject(project)) return
    if (sampling) {
      setSampleProjects((prev) => applyCommentPr(prev, project, pr, body, close))
      flash(close ? words.prClosed(pr) : words.prCommented)
      if (close) open(null)
      return
    }
    void liveApi.commentPr(project, pr, body, close, csrf)
      .then(() => { flash(close ? words.prClosed(pr) : words.prCommented); if (close) open(null); live.refresh() })
      .catch((err: unknown) => flash(err instanceof Error ? err.message : 'Request failed'))
  }, [canWriteProject, sampling, flash, words, csrf, live])

  const approveDelegation = useCallback((project: string, waitingId: string, gid: string) => {
    if (!canWriteProject(project)) return
    if (sampling) {
      setSampleProjects((prev) => applyApproveDelegation(prev, project, waitingId, gid))
      flash(words.delegationApproved(gid))
      return
    }
    runLive(liveApi.approveDelegation(project, gid, csrf), words.delegationApproved(gid))
  }, [canWriteProject, sampling, flash, words, csrf, runLive])

  const submitDecision = useCallback((project: string, waitingId: string, decisionText: string) => {
    const clean = decisionText.trim()
    if (!canWriteProject(project) || !clean) return
    if (sampling) {
      setSampleProjects((prev) => applySubmitDecision(prev, project, waitingId, clean))
      flash(words.decisionSentToast)
      open(null)
      return
    }
    const targetProject = projects.find((p) => p.label === project)
    const item = targetProject?.waiting.find((w) => w.id === waitingId)
    const tag = item?.itemNo ? `${item.itemNo}` : waitingId
    const prompt = `[Author decision on ${tag}]\nItem: ${item?.title ?? ''}\nDecision: ${clean}`
    const coord = targetProject?.roles.find((r) => r.role === 'coordinator' && r.sessionId)
    const markSubmitted = () => {
      const key = `${project}:${waitingId}`
      setSubmittedDecisions((prev) => {
        const next = { ...prev, [key]: clean }
        try { window.sessionStorage?.setItem('team-status-submitted-decisions', JSON.stringify(next)) } catch { /* ignore */ }
        return next
      })
      flash(words.decisionSentToast)
      open(null)
      live.refresh()
    }
    if (coord?.sessionId) {
      void liveApi.sendMessage(project, coord.sessionId, prompt, `op-${Date.now()}`, csrf)
        .then(markSubmitted)
        .catch((err: unknown) => flash(err instanceof Error ? err.message : 'Request failed'))
    } else {
      void liveApi.startSession(project, { role: 'coordinator', prompt, operation_id: `op-${Date.now()}` }, csrf)
        .then(markSubmitted)
        .catch((err: unknown) => flash(err instanceof Error ? err.message : 'Request failed'))
    }
  }, [canWriteProject, sampling, projects, flash, words, csrf, live])

  const switchMode = useCallback((project: string, autopilot: boolean, endPhrase?: string) => {
    if (!canWriteProject(project)) return
    if (sampling) {
      setSampleProjects((prev) => applySwitchMode(prev, project, autopilot, endPhrase))
      flash(autopilot ? words.modeSwitchedAutopilot : words.modeSwitchedManual)
      return
    }
    runLive(
      liveApi.setMode(project, { mode: autopilot ? 'autopilot' : 'manual', end: endPhrase }, csrf),
      autopilot ? words.modeSwitchedAutopilot : words.modeSwitchedManual,
    )
  }, [canWriteProject, sampling, flash, words, csrf, runLive])

  const setAllowedReserved = useCallback((project: string, classes: ReservedClass[]) => {
    if (!canWriteProject(project)) return
    if (sampling) {
      setSampleProjects((prev) => applySetAllowedReserved(prev, project, classes))
      return
    }
    const current = projects.find((p) => p.label === project)?.mode?.autopilot ?? false
    runLive(liveApi.setMode(project, { mode: current ? 'autopilot' : 'manual', allowed_reserved: classes }, csrf))
  }, [canWriteProject, sampling, projects, csrf, runLive])

  const setWorkerLimit = useCallback((project: string, limit: number) => {
    if (!canWriteProject(project)) return
    if (sampling) {
      setSampleProjects((prev) => applySetWorkerLimit(prev, project, limit))
      return
    }
    runLive(liveApi.setWorkerLimit(project, limit, csrf))
  }, [canWriteProject, sampling, csrf, runLive])

  // --- 0.20 Workspace & Multi-Machine actions ---
  const togglePinProject = useCallback((projectLabel: string) => {
    if (!canWrite) return
    const target = projects.find((p) => p.label === projectLabel)
    if (!target) return
    const nextPinned = !target.pinned
    if (sampling) {
      setSampleProjects((prev) => applyUpdateProjectMeta(prev, projectLabel, { pinned: nextPinned }))
      flash(nextPinned ? words.projectPinnedToast : words.projectUnpinnedToast)
      return
    }
    runLive(liveApi.updateProjectMeta(projectLabel, { pinned: nextPinned }, csrf), nextPinned ? words.projectPinnedToast : words.projectUnpinnedToast)
  }, [canWrite, projects, sampling, flash, words, csrf, runLive])

  const renameProject = useCallback((projectLabel: string, title: string) => {
    if (!canWrite) return
    const clean = title.trim()
    if (sampling) {
      setSampleProjects((prev) => applyUpdateProjectMeta(prev, projectLabel, { title: clean }))
      flash(words.projectRenamedToast(clean || projectLabel))
      return
    }
    runLive(liveApi.updateProjectMeta(projectLabel, { title: clean }, csrf), words.projectRenamedToast(clean || projectLabel))
  }, [canWrite, sampling, flash, words, csrf, runLive])

  const toggleArchiveProject = useCallback((projectLabel: string) => {
    if (!canWrite) return
    const target = projects.find((p) => p.label === projectLabel)
    if (!target) return
    const nextArchived = !target.archived
    if (sampling) {
      setSampleProjects((prev) => applyUpdateProjectMeta(prev, projectLabel, { archived: nextArchived }))
      flash(nextArchived ? words.projectArchivedToast : words.projectUnarchivedToast)
      return
    }
    runLive(liveApi.updateProjectMeta(projectLabel, { archived: nextArchived }, csrf), nextArchived ? words.projectArchivedToast : words.projectUnarchivedToast)
  }, [canWrite, projects, sampling, flash, words, csrf, runLive])

  const reorderProjects = useCallback((group: string, orderedLabels: string[]) => {
    if (!canWrite || orderedLabels.length === 0) return
    if (sampling) {
      setSampleProjects((prev) => applyReorderProjects(prev, group, orderedLabels))
      return
    }
    runLive(liveApi.reorderProjects(group, orderedLabels, csrf))
  }, [canWrite, sampling, csrf, runLive])

  const addProjectOnMachine = useCallback(async (machineId: string, path: string, title?: string): Promise<boolean> => {
    if (!canWrite || !path.trim()) return false
    if (sampling) {
      const machine = sampleMachines.find((m) => m.id === machineId)
      if (!machine || !machine.online) return false
      const folder = path.replace(/\/+$/, '').split('/').pop() || path
      setSampleProjects((prev) => applyAddSampleProject(prev, machine, path.trim(), title))
      setSampleMachines((prev) => prev.map((m) => m.id === machineId
        ? { ...m, discoveredRepos: (m.discoveredRepos ?? []).filter((r) => r.path !== path.trim() && r.displayPath !== path.trim()) }
        : m))
      flash(words.projectAddedToast(title?.trim() || folder))
      return true
    }
    try {
      const res = await liveApi.addMachineProject(machineId, path.trim(), title?.trim() || undefined, csrf)
      flash(words.projectAddedToast(res.title || res.label))
      live.refresh()
      return true
    } catch (err: unknown) {
      flash(err instanceof Error ? err.message : 'Request failed')
      return false
    }
  }, [canWrite, sampling, sampleMachines, flash, words, csrf, live])

  const confirmForgetProject = useCallback((project: Project) => {
    if (!canWrite) return
    const mid = project.machineId || machines[0]?.id || 'local'
    const name = projectTitle(project)
    if (sampling) {
      setSampleProjects((prev) => applyForgetSampleProject(prev, project.label))
      if (project.path) {
        setSampleMachines((prev) => prev.map((m) => m.id === mid
          ? { ...m, discoveredRepos: [{ path: project.path!, displayPath: project.path!, title: name }, ...(m.discoveredRepos ?? [])] }
          : m))
      }
      flash(words.projectRemovedToast(name))
      if (route.view === 'project' && route.project === project.label) go({ view: 'overview' })
      return
    }
    void liveApi.forgetMachineProject(mid, project.label, csrf)
      .then(() => {
        flash(words.projectRemovedToast(name))
        if (route.view === 'project' && route.project === project.label) go({ view: 'overview' })
        live.refresh()
      })
      .catch((err: unknown) => flash(err instanceof Error ? err.message : 'Request failed'))
  }, [canWrite, machines, sampling, flash, words, route, go, csrf, live])

  const testMachine = useCallback(async (machineId: string): Promise<{ ok: boolean; rttMs: number | null; error: string | null }> => {
    if (sampling) {
      const found = sampleMachines.find((m) => m.id === machineId)
      if (!found) return { ok: false, rttMs: null, error: 'not found' }
      if (!found.online) {
        flash(words.nodeTestFail(found.error || 'connection refused'))
        return { ok: false, rttMs: null, error: found.error || 'connection refused' }
      }
      const rtt = found.role === 'hub' ? 0 : 4 + Math.floor(Math.random() * 9)
      setSampleMachines((prev) => prev.map((m) => (m.id === machineId ? { ...m, rttMs: rtt, lastSeenAgo: 0 } : m)))
      flash(words.nodeTestOk(rtt))
      return { ok: true, rttMs: rtt, error: null }
    }
    try {
      const res = await liveApi.testNode(machineId, csrf)
      live.refresh()
      if (res.ok) flash(words.nodeTestOk(res.rtt_ms ?? 0))
      else flash(words.nodeTestFail(res.error || 'unreachable'))
      return { ok: res.ok, rttMs: res.rtt_ms, error: res.error }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Request failed'
      flash(words.nodeTestFail(msg))
      return { ok: false, rttMs: null, error: msg }
    }
  }, [sampling, sampleMachines, flash, words, csrf, live])

  const renameMachine = useCallback((machineId: string, name: string) => {
    const clean = name.trim()
    if (!canWrite || !clean) return
    if (sampling) {
      setSampleMachines((prev) => prev.map((m) => (m.id === machineId ? { ...m, name: clean } : m)))
      setSampleProjects((prev) => prev.map((p) => (p.machineId === machineId ? { ...p, machineName: clean } : p)))
      flash(words.nodeRenamedToast(clean))
      return
    }
    runLive(liveApi.renameNode(machineId, clean, csrf), words.nodeRenamedToast(clean))
  }, [canWrite, sampling, flash, words, csrf, runLive])

  const removeMachine = useCallback((machineId: string) => {
    if (!canWrite) return
    const target = machines.find((m) => m.id === machineId)
    if (!target || target.role === 'hub') return
    if (sampling) {
      setSampleMachines((prev) => prev.filter((m) => m.id !== machineId))
      setSampleProjects((prev) => prev.filter((p) => p.machineId !== machineId))
      flash(words.nodeRemovedToast(target.name))
      return
    }
    runLive(liveApi.removeNode(machineId, csrf), words.nodeRemovedToast(target.name))
  }, [canWrite, machines, sampling, flash, words, csrf, runLive])

  const connectMachine = useCallback(async (payload: { name: string; url: string; token: string; tunnelPort?: number }): Promise<{ ok: boolean; error?: string }> => {
    if (!canWrite) return { ok: false, error: 'read_only' }
    if (sampling) {
      const id = payload.name.toLowerCase().replace(/[^a-z0-9]+/g, '-') || `peer-${Date.now()}`
      const node: MachineNode = {
        id, name: payload.name.trim(), role: 'peer', online: true,
        endpoint: payload.url.replace(/^https?:\/\//, ''), lastSeenAgo: 0, rttMs: 5, error: null, discoveredRepos: [],
      }
      setSampleMachines((prev) => [...prev, node])
      flash(words.nodeAddedToast(node.name))
      return { ok: true }
    }
    try {
      const res = await liveApi.addNode({ name: payload.name.trim(), url: payload.url.trim(), token: payload.token.trim(), tunnel_port: payload.tunnelPort }, csrf)
      live.refresh()
      flash(words.nodeAddedToast(res.node.name))
      return { ok: true }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Request failed'
      flash(msg)
      return { ok: false, error: msg }
    }
  }, [canWrite, sampling, flash, words, csrf, live])

  const toggleSampleMachineOffline = useCallback((machineId: string) => {
    if (!sampling) return
    setSampleMachines((prev) => prev.map((m) => {
      if (m.id !== machineId || m.role === 'hub') return m
      const nextOnline = !m.online
      return {
        ...m,
        online: nextOnline,
        rttMs: nextOnline ? 6 : null,
        lastSeenAgo: nextOnline ? 0 : 12,
        error: nextOnline ? null : `${m.endpoint}: Connection refused`,
      }
    }))
    setSampleProjects((prev) => prev.map((p) => (p.machineId === machineId ? { ...p, machineOnline: !(p.machineOnline ?? true) } : p)))
  }, [sampling])

  // Fetch /api/devices + /api/nodes when on /devices view or pair dialog is open
  const viewingDevices = pairDialog || route.view === 'devices'
  useEffect(() => {
    if (sampling || !viewingDevices || !canWrite) return
    let stopped = false
    const pull = async () => {
      try {
        const res = await liveApi.getDevices()
        if (stopped) return
        const mapped = mapDevicesResponse(res, Date.now())
        setPairRoutes(mapped.routes)
        setDevices(mapped.devices)
        setPairTicket(mapped.ticket)
        setLastPairedName(mapped.lastPaired)
        setDevicesLoaded(true)
      } catch { /* keep previous snapshot while server retries */ }
      try {
        const nodesInfo = await liveApi.getNodes()
        if (stopped) return
        if (typeof nodesInfo.next_tunnel_port === 'number') setNextTunnelPort(nodesInfo.next_tunnel_port)
        if (typeof nodesInfo.hub_host === 'string' && nodesInfo.hub_host) setHubHost(nodesInfo.hub_host)
      } catch { /* optional */ }
    }
    void pull()
    const timer = window.setInterval(() => void pull(), 2500)
    return () => { stopped = true; window.clearInterval(timer) }
  }, [sampling, viewingDevices, canWrite])

  const refreshPairTicket = useCallback(() => {
    if (sampling) {
      setPairTicket(makeSampleTicket())
      setPairAttemptsLeft(5)
      return
    }
    void liveApi.newPairTicket(csrf)
      .then((res) => setPairTicket(mapTicket(res.ticket, Date.now())))
      .catch((err: unknown) => flash(err instanceof Error ? err.message : 'Request failed'))
  }, [sampling, csrf, flash])

  const expirePairTicket = useCallback(() => {
    setPairTicket((prev) => ({ ...prev, expiresAt: Date.now() - 1000 }))
  }, [])

  const revokeDevice = useCallback((id: string) => {
    const found = devices.find((d) => d.id === id)
    if (sampling) {
      setDevices((prev) => prev.filter((d) => d.id !== id))
      if (found) flash(words.deviceRevokedToast(found.name))
      return
    }
    void liveApi.revokeDevice(id, csrf)
      .then(() => {
        setDevices((prev) => prev.filter((d) => d.id !== id))
        if (found) flash(words.deviceRevokedToast(found.name))
        live.refresh()
      })
      .catch((err: unknown) => flash(err instanceof Error ? err.message : 'Request failed'))
  }, [devices, sampling, csrf, flash, words, live])

  const recordPairedPhone = useCallback((name: string) => {
    setDevices((prev) => [...prev, { id: `dev-${Date.now()}`, name, kind: 'phone', via: 'https', pairedAgo: 0, activeAgo: 0 }])
    setLastPairedName(name)
    setPairTicket(makeSampleTicket())
    setPairAttemptsLeft(5)
    if (pairedBannerTimer.current !== null) window.clearTimeout(pairedBannerTimer.current)
    pairedBannerTimer.current = window.setTimeout(() => setLastPairedName(null), 4500)
  }, [])

  const simulatePairScan = useCallback(() => {
    const seq = nextDeviceSeq.current++
    const name = seq === 2 ? 'iPhone 16 Pro · Safari' : `iPhone #${seq} · Safari`
    recordPairedPhone(name)
  }, [recordPairedPhone])

  const submitPairCode = useCallback(async (code: string): Promise<{ ok: boolean; attemptsLeft: number }> => {
    if (sampling) {
      const active = pairTicket.expiresAt > Date.now()
      if (active && code === pairTicket.code) {
        const name = 'iPhone · Safari'
        recordPairedPhone(name)
        setSample('normal')
        flash(words.devicePairedBanner(name))
        return { ok: true, attemptsLeft: 5 }
      }
      const left = Math.max(0, pairAttemptsLeft - 1)
      setPairAttemptsLeft(left)
      if (left === 0) setPairTicket((prev) => ({ ...prev, expiresAt: Date.now() - 1000 }))
      return { ok: false, attemptsLeft: left }
    }
    const res = await liveApi.verifyPairCode(code)
    if (res.ok) {
      flash(words.devicePairedToast)
      live.refresh()
      return { ok: true, attemptsLeft: 5 }
    }
    return { ok: false, attemptsLeft: res.attemptsLeft }
  }, [sampling, pairTicket, pairAttemptsLeft, recordPairedPhone, setSample, flash, words, live])

  const deviceCount = sampling ? devices.length : (devicesLoaded ? devices.length : (live.status?.deviceCount ?? 1))

  const value: App = {
    route, go, panel, open, sampling, sample, setSample,
    dark, setDark, language, words, palette, setPalette,
    modeDialog, setModeDialog, newSessionDialog, setNewSessionDialog,
    pairDialog, setPairDialog,
    machines, scope, setScope, overviewFilter, setOverviewFilter,
    addProjectMachine, setAddProjectMachine, forgetTarget, setForgetTarget,
    renameProjectTarget, setRenameProjectTarget, nextTunnelPort, hubHost,
    pairRoutes, devices, deviceCount, pairTicket, lastPairedName,
    initialPairError: initialPairError ? words.gateExpiredQr : null,
    refreshPairTicket, expirePairTicket, revokeDevice, simulatePairScan, submitPairCode,
    projects, unreadable, waiting, scopedWaiting, reach, canWrite, canWriteProject, notice,
    loading: !sampling && live.status === null && !live.down,
    setLanguage: (next) => {
      setLanguage(next)
      try { window.localStorage?.setItem('team-status-language', next) } catch { /* no storage here */ }
    },
    down: sampling ? sample === 'down' : live.down, answered: sampling ? null : live.answered, problem: sampling ? null : live.problem, now: live.now,
    resolveApproval, loadOlderMessages, sendMessage, editQueue, cancelQueue, interruptSession, startSession,
    mergePr, commentPr, approveDelegation, submittedDecisions, submitDecision, switchMode, setAllowedReserved, setWorkerLimit,
    togglePinProject, renameProject, toggleArchiveProject, reorderProjects, addProjectOnMachine,
    confirmForgetProject, testMachine, renameMachine, removeMachine, connectMachine, toggleSampleMachineOffline,
  }
  return <Context.Provider value={value}>{children}</Context.Provider>
}
