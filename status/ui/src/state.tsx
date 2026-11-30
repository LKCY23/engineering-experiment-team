import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { useLive } from './live'
import type { LiveProblem } from './live'
import type { Project } from './model'
import type { Unreadable } from './record'
import { PROJECTS } from './sample'
import { firstLanguage, LOCALE, WORDS } from './words'
import type { Language, Words } from './words'

export type ProjectTab = 'board' | 'roles' | 'activity'
export type Route = { view: 'inbox' } | { view: 'overview' } | { view: 'project'; project: string; tab: ProjectTab }
export type Panel = { kind: 'role'; project: string; id: string } | { kind: 'task'; project: string; id: string } | null
/** Sample mode only (`?sample` in the address): which situation the invented data shows. */
export type Sample = 'normal' | 'quiet' | 'down' | 'none'

interface App {
  route: Route; go: (route: Route) => void
  panel: Panel; open: (panel: Panel) => void
  /** True where the page shows invented data and asks no server. */
  sampling: boolean; sample: Sample; setSample: (sample: Sample) => void
  dark: boolean; setDark: (dark: boolean) => void
  language: Language; setLanguage: (language: Language) => void; words: Words
  palette: boolean; setPalette: (open: boolean) => void
  projects: Project[]; unreadable: Unreadable[]; waiting: number
  /** Before the server's first answer. */
  loading: boolean
  /** The server does not answer; `answered` is when it last did, in milliseconds. */
  down: boolean; answered: number | null; problem: LiveProblem | null; now: number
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

function sampled(sample: Sample): Project[] {
  if (sample === 'none') return []
  if (sample !== 'quiet') return PROJECTS
  return PROJECTS.map((project) => ({
    ...project,
    waiting: [],
    roles: project.roles.map((role) => (role.state === 'waiting' ? { ...role, state: 'working', ago: 2, waitingFor: undefined, asks: undefined } : role)),
    tasks: project.tasks.map((task) => (task.blocked ? { ...task, blocked: undefined, state: 'In progress' } : task)),
  }))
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
  const [sample, setSample] = useState<Sample>('normal')
  const [dark, setDark] = useState(() => window.localStorage?.getItem('team-status-theme') !== 'light')
  const [language, setLanguage] = useState<Language>(() => firstLanguage(window.localStorage?.getItem('team-status-language'), window.navigator?.language))
  const [palette, setPalette] = useState(false)
  const live = useLive(!sampling)

  const projects = useMemo(() => (sampling ? sampled(sample) : live.status?.projects ?? []), [sampling, sample, live.status])
  const unreadable = sampling ? [] : live.status?.unreadable ?? []
  const waiting = projects.reduce((count, project) => count + project.waiting.length, 0)

  const go = useCallback((next: Route) => {
    setRoute(next)
    open(null)
    try { window.history.pushState(null, '', pathOf(next) + withoutSecret(window.location.search)) } catch { /* a preview without an address */ }
  }, [])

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
  const words = WORDS[language]
  useEffect(() => { document.documentElement.lang = LOCALE[language] }, [language])
  useEffect(() => { document.title = `${waiting ? `(${waiting}) ` : ''}${words.title}` }, [waiting, words])
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); setPalette((now) => !now) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const value: App = {
    route, go, panel, open, sampling, sample,
    setSample: (next) => { setSample(next); open(null); if (next === 'none') go({ view: 'inbox' }) },
    dark, setDark, language, words, palette, setPalette, projects, unreadable, waiting,
    loading: !sampling && live.status === null && !live.down,
    // Kept only where the author chose it, so that a browser whose own language changes is still followed otherwise.
    setLanguage: (next) => {
      setLanguage(next)
      try { window.localStorage?.setItem('team-status-language', next) } catch { /* no storage here */ }
    },
    down: sampling ? sample === 'down' : live.down, answered: sampling ? null : live.answered, problem: sampling ? null : live.problem, now: live.now,
  }
  return <Context.Provider value={value}>{children}</Context.Provider>
}
