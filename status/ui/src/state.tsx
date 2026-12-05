import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import {
  applyApproval, applyApproveDelegation, applyCancelQueue, applyCommentPr, applyEditQueue, applyFinishStream,
  applyInterrupt, applyLoadOlder, applyMergePr, applySendMessage, applySetAllowedReserved, applySetWorkerLimit,
  applyStartSession, applySwitchMode, liveApi,
} from './api'
import type { ApprovalDecision } from './api'
import { useLive } from './live'
import type { LiveProblem } from './live'
import type { Project, Reach, ReservedClass } from './model'
import type { Unreadable } from './record'
import { cloneSampleProjects } from './sample'
import { firstLanguage, LOCALE, WORDS } from './words'
import type { Language, Words } from './words'

export type ProjectTab = 'board' | 'roles' | 'activity'
export type Route = { view: 'inbox' } | { view: 'overview' } | { view: 'project'; project: string; tab: ProjectTab }
export type Panel =
  | { kind: 'role'; project: string; id: string; tab?: 'conversation' | 'overview' }
  | { kind: 'task'; project: string; id: string }
  | { kind: 'pr'; project: string; pr: number }
  | null
/** Sample mode only (`?sample` in the address): which situation the invented data shows. */
export type Sample = 'normal' | 'review' | 'readonly' | 'quiet' | 'down' | 'none'

interface App {
  route: Route; go: (route: Route) => void
  panel: Panel; open: (panel: Panel) => void
  /** True where the page shows invented data and asks no server. */
  sampling: boolean; sample: Sample; setSample: (sample: Sample) => void
  dark: boolean; setDark: (dark: boolean) => void
  language: Language; setLanguage: (language: Language) => void; words: Words
  palette: boolean; setPalette: (open: boolean) => void
  modeDialog: string | null; setModeDialog: (project: string | null) => void
  newSessionDialog: string | null; setNewSessionDialog: (project: string | null) => void
  projects: Project[]; unreadable: Unreadable[]; waiting: number
  reach: Reach; canWrite: boolean
  notice: string | null
  /** Before the server's first answer. */
  loading: boolean
  /** The server does not answer; `answered` is when it last did, in milliseconds. */
  down: boolean; answered: number | null; problem: LiveProblem | null; now: number
  // 1.0 control-plane actions
  resolveApproval: (project: string, waitingId: string, role: string | undefined, decision: ApprovalDecision, answerText?: string) => void
  loadOlderMessages: (project: string, role: string) => void
  sendMessage: (project: string, role: string, text: string) => void
  editQueue: (project: string, role: string, queueId: string, text: string) => void
  cancelQueue: (project: string, role: string, queueId: string) => void
  interruptSession: (project: string, role: string) => void
  startSession: (project: string, role: string, taskId: string | undefined, prompt: string) => void
  mergePr: (project: string, pr: number, headOid: string, confirmReserved: boolean) => void
  commentPr: (project: string, pr: number, body: string, close: boolean) => void
  approveDelegation: (project: string, waitingId: string, gid: string) => void
  switchMode: (project: string, autopilot: boolean, endPhrase?: string) => void
  setAllowedReserved: (project: string, classes: ReservedClass[]) => void
  setWorkerLimit: (project: string, limit: number) => void
}

const Context = createContext<App | null>(null)

/** The page's words in the language it is in. */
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
  return `/p/${encodeURIComponent(route.project)}${route.tab === 'board' ? '' : `/${route.tab}`}`
}

export function routeOf(path: string): Route {
  const parts = path.split('/').filter(Boolean).map(decodeURIComponent)
  if (parts[0] === 'all') return { view: 'overview' }
  if (parts[0] === 'p' && parts[1]) return { view: 'project', project: parts[1], tab: TABS.includes(parts[2] as ProjectTab) ? (parts[2] as ProjectTab) : 'board' }
  return { view: 'inbox' }
}

/** The address without the secret: the server has put it into a cookie, and it should not stay on the screen. */
function withoutSecret(search: string): string {
  const query = new URLSearchParams(search)
  query.delete('k')
  const text = query.toString()
  return text ? `?${text}` : ''
}

export function AppProvider({ children }: { children: ReactNode }) {
  const sampling = useMemo(() => new URLSearchParams(window.location.search).has('sample'), [])
  const [route, setRoute] = useState<Route>(() => routeOf(window.location.pathname))
  const [panel, open] = useState<Panel>(null)
  const [sample, setSampleState] = useState<Sample>('normal')
  const [sampleProjects, setSampleProjects] = useState<Project[]>(() => cloneSampleProjects('normal'))
  const [dark, setDark] = useState(() => window.localStorage?.getItem('team-status-theme') !== 'light')
  const [language, setLanguage] = useState<Language>(() => firstLanguage(window.localStorage?.getItem('team-status-language'), window.navigator?.language))
  const [palette, setPalette] = useState(false)
  const [modeDialog, setModeDialog] = useState<string | null>(null)
  const [newSessionDialog, setNewSessionDialog] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const noticeTimer = useRef<number | null>(null)
  const live = useLive(!sampling)

  const words = WORDS[language]
  const flash = useCallback((text: string) => {
    setNotice(text)
    if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current)
    noticeTimer.current = window.setTimeout(() => setNotice(null), 2800)
  }, [])

  const projects = useMemo(() => (sampling ? sampleProjects : live.status?.projects ?? []), [sampling, sampleProjects, live.status])
  const unreadable = sampling ? [] : live.status?.unreadable ?? []
  const waiting = projects.reduce((count, project) => count + project.waiting.length, 0)
  const reach: Reach = sampling ? (sample === 'readonly' ? 'lan' : 'local') : (live.status?.reach ?? 'local')
  const canWrite = sampling ? sample !== 'readonly' && sample !== 'down' : (live.status?.canWrite ?? false)
  const csrf = live.status?.csrf

  const go = useCallback((next: Route) => {
    setRoute(next)
    open(null)
    try { window.history.pushState(null, '', pathOf(next) + withoutSecret(window.location.search)) } catch { /* a preview without an address */ }
  }, [])

  const setSample = useCallback((next: Sample) => {
    setSampleState(next)
    setSampleProjects(cloneSampleProjects(next))
    open(null)
    setModeDialog(null)
    setNewSessionDialog(null)
    if (next === 'none') go({ view: 'inbox' })
  }, [go])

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

  const resolveApproval = useCallback((project: string, waitingId: string, role: string | undefined, decision: ApprovalDecision, answerText?: string) => {
    if (!canWrite) return
    if (sampling) {
      setSampleProjects((prev) => applyApproval(prev, project, waitingId, role, decision, answerText))
      flash(answerText ? words.questionAnswered : decision === 'deny' ? words.permissionDenied : words.permissionApproved)
      return
    }
    const item = projects.find((p) => p.label === project)?.waiting.find((w) => w.id === waitingId)
    const targetId = item?.approvalId ?? waitingId
    const questionKey = item?.asks?.questions?.[0]?.question
    const answers = answerText ? (questionKey ? { [questionKey]: answerText } : { answer: answerText }) : undefined
    const toast = answerText ? words.questionAnswered : decision === 'deny' ? words.permissionDenied : words.permissionApproved
    runLive(liveApi.resolveApproval(project, targetId, { decision, answers }, csrf), toast)
  }, [canWrite, sampling, flash, words, projects, csrf, runLive])

  const loadOlderMessages = useCallback((project: string, role: string) => {
    if (sampling) setSampleProjects((prev) => applyLoadOlder(prev, project, role))
  }, [sampling])

  const sendMessage = useCallback((project: string, role: string, text: string) => {
    if (!canWrite || !text.trim()) return
    if (sampling) {
      let wasQueued = false
      setSampleProjects((prev) => {
        const res = applySendMessage(prev, project, role, text)
        wasQueued = res.queued
        return res.projects
      })
      flash(wasQueued ? words.messageQueued : words.messageSent)
      if (!wasQueued) {
        window.setTimeout(() => {
          setSampleProjects((prev) => applyFinishStream(prev, project, role, `Received: “${text.trim()}”. I have updated the active check list and will keep you posted.`))
        }, 900)
      }
      return
    }
    const sessionId = projects.find((p) => p.label === project)?.roles.find((r) => r.role === role)?.sessionId ?? role
    void liveApi.sendMessage(project, sessionId, text, `op-${Date.now()}`, csrf)
      .then((res) => { flash(res.status === 'queued' ? words.messageQueued : words.messageSent); live.refresh() })
      .catch((err: unknown) => flash(err instanceof Error ? err.message : 'Request failed'))
  }, [canWrite, sampling, flash, words, projects, csrf, live])

  const editQueue = useCallback((project: string, role: string, queueId: string, text: string) => {
    if (!canWrite || !text.trim()) return
    if (sampling) {
      setSampleProjects((prev) => applyEditQueue(prev, project, role, queueId, text))
      flash(words.queueUpdated)
      return
    }
    const sessionId = projects.find((p) => p.label === project)?.roles.find((r) => r.role === role)?.sessionId ?? role
    runLive(liveApi.editQueue(project, sessionId, queueId, text, csrf), words.queueUpdated)
  }, [canWrite, sampling, flash, words, projects, csrf, runLive])

  const cancelQueue = useCallback((project: string, role: string, queueId: string) => {
    if (!canWrite) return
    if (sampling) {
      setSampleProjects((prev) => applyCancelQueue(prev, project, role, queueId))
      flash(words.queueCancelled)
      return
    }
    const sessionId = projects.find((p) => p.label === project)?.roles.find((r) => r.role === role)?.sessionId ?? role
    runLive(liveApi.cancelQueue(project, sessionId, queueId, csrf), words.queueCancelled)
  }, [canWrite, sampling, flash, words, projects, csrf, runLive])

  const interruptSession = useCallback((project: string, role: string) => {
    if (!canWrite) return
    if (sampling) {
      setSampleProjects((prev) => applyInterrupt(prev, project, role))
      flash(words.interruptedNote)
      return
    }
    const sessionId = projects.find((p) => p.label === project)?.roles.find((r) => r.role === role)?.sessionId ?? role
    runLive(liveApi.interruptSession(project, sessionId, csrf), words.interruptedNote)
  }, [canWrite, sampling, flash, words, projects, csrf, runLive])

  const startSession = useCallback((project: string, role: string, taskId: string | undefined, prompt: string) => {
    if (!canWrite) return
    if (sampling) {
      setSampleProjects((prev) => applyStartSession(prev, project, role, taskId, prompt))
      flash(words.sessionStarted(role))
      open({ kind: 'role', project, id: role, tab: 'conversation' })
      return
    }
    runLive(liveApi.startSession(project, { role, task: taskId, prompt, operation_id: `op-${Date.now()}` }, csrf), words.sessionStarted(role))
  }, [canWrite, sampling, flash, words, csrf, runLive])

  const mergePr = useCallback((project: string, pr: number, headOid: string, confirmReserved: boolean) => {
    if (!canWrite) return
    if (sampling) {
      setSampleProjects((prev) => applyMergePr(prev, project, pr, headOid))
      flash(words.prMerged(pr))
      open(null)
      return
    }
    void liveApi.mergePr(project, pr, headOid, confirmReserved, csrf)
      .then(() => { flash(words.prMerged(pr)); open(null); live.refresh() })
      .catch((err: unknown) => flash(err instanceof Error ? err.message : 'Request failed'))
  }, [canWrite, sampling, flash, words, csrf, live])

  const commentPr = useCallback((project: string, pr: number, body: string, close: boolean) => {
    if (!canWrite) return
    if (sampling) {
      setSampleProjects((prev) => applyCommentPr(prev, project, pr, body, close))
      flash(close ? words.prClosed(pr) : words.prCommented)
      if (close) open(null)
      return
    }
    void liveApi.commentPr(project, pr, body, close, csrf)
      .then(() => { flash(close ? words.prClosed(pr) : words.prCommented); if (close) open(null); live.refresh() })
      .catch((err: unknown) => flash(err instanceof Error ? err.message : 'Request failed'))
  }, [canWrite, sampling, flash, words, csrf, live])

  const approveDelegation = useCallback((project: string, waitingId: string, gid: string) => {
    if (!canWrite) return
    if (sampling) {
      setSampleProjects((prev) => applyApproveDelegation(prev, project, waitingId, gid))
      flash(words.delegationApproved(gid))
      return
    }
    runLive(liveApi.approveDelegation(project, gid, csrf), words.delegationApproved(gid))
  }, [canWrite, sampling, flash, words, csrf, runLive])

  const switchMode = useCallback((project: string, autopilot: boolean, endPhrase?: string) => {
    if (!canWrite) return
    if (sampling) {
      setSampleProjects((prev) => applySwitchMode(prev, project, autopilot, endPhrase))
      flash(autopilot ? words.modeSwitchedAutopilot : words.modeSwitchedManual)
      return
    }
    runLive(
      liveApi.setMode(project, { mode: autopilot ? 'autopilot' : 'manual', end: endPhrase }, csrf),
      autopilot ? words.modeSwitchedAutopilot : words.modeSwitchedManual,
    )
  }, [canWrite, sampling, flash, words, csrf, runLive])

  const setAllowedReserved = useCallback((project: string, classes: ReservedClass[]) => {
    if (!canWrite) return
    if (sampling) {
      setSampleProjects((prev) => applySetAllowedReserved(prev, project, classes))
      return
    }
    const current = projects.find((p) => p.label === project)?.mode?.autopilot ?? false
    runLive(liveApi.setMode(project, { mode: current ? 'autopilot' : 'manual', allowed_reserved: classes }, csrf))
  }, [canWrite, sampling, projects, csrf, runLive])

  const setWorkerLimit = useCallback((project: string, limit: number) => {
    if (!canWrite) return
    if (sampling) {
      setSampleProjects((prev) => applySetWorkerLimit(prev, project, limit))
      return
    }
    runLive(liveApi.setWorkerLimit(project, limit, csrf))
  }, [canWrite, sampling, csrf, runLive])

  const value: App = {
    route, go, panel, open, sampling, sample, setSample,
    dark, setDark, language, words, palette, setPalette,
    modeDialog, setModeDialog, newSessionDialog, setNewSessionDialog,
    projects, unreadable, waiting, reach, canWrite, notice,
    loading: !sampling && live.status === null && !live.down,
    setLanguage: (next) => {
      setLanguage(next)
      try { window.localStorage?.setItem('team-status-language', next) } catch { /* no storage here */ }
    },
    down: sampling ? sample === 'down' : live.down, answered: sampling ? null : live.answered, problem: sampling ? null : live.problem, now: live.now,
    resolveApproval, loadOlderMessages, sendMessage, editQueue, cancelQueue, interruptSession, startSession,
    mergePr, commentPr, approveDelegation, switchMode, setAllowedReserved, setWorkerLimit,
  }
  return <Context.Provider value={value}>{children}</Context.Provider>
}
