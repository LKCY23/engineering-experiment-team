import { Activity, ChevronsUpDown, FolderGit2, Inbox, Languages, LayoutGrid, LayoutList, Lock, Moon, Search, Smartphone, SquareKanban, Sun, WifiOff } from 'lucide-react'
import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { Command, CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from '@/components/ui/command'
import { Kbd } from '@/components/ui/kbd'
import { TooltipProvider } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'
import { ModeDialog, NewSessionDialog } from './controls'
import { PairDialog, PairingGate } from './pairing'
import { SidePanel } from './panel'
import { Mono, RoleBadge } from './parts'
import { PrSheet } from './pr-sheet'
import { AppProvider, useApp, useWords } from './state'
import type { ProjectTab, Route, Sample } from './state'
import { ActivityView, BoardView, InboxView, OverviewView, RolesView, UnknownProject } from './views'
import { LANGUAGE_NAME, LANGUAGES, LOCALE } from './words'
import type { Language } from './words'

const TABS: ProjectTab[] = ['board', 'roles', 'activity']
const SAMPLES: Sample[] = ['normal', 'review', 'readonly', 'unpaired', 'quiet', 'down', 'none']

function Count({ value }: { value: number }) {
  const words = useWords()
  if (!value) return null
  return <span className="ml-auto rounded-full bg-warning/15 px-1.5 text-[11px] leading-[18px] font-medium text-warning tabular-nums" aria-label={words.needYou(value)}>{value}</span>
}

function NavItem({ active, onClick, icon, children, count = 0 }: { active: boolean; onClick: () => void; icon: ReactNode; children: ReactNode; count?: number }) {
  return (
    <button type="button" aria-current={active ? 'page' : undefined} onClick={onClick}
      className={cn('flex h-8 w-full items-center gap-2 rounded-md px-2 text-left transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
        active ? 'bg-muted font-medium text-foreground' : 'text-muted-foreground')}>
      {icon}<span className="truncate">{children}</span><Count value={count} />
    </button>
  )
}

/** The other language, by its own name: one press switches, and the choice is kept on this device. */
function LanguageSwitch({ className }: { className?: string }) {
  const { language, setLanguage } = useApp()
  const other = LANGUAGES.find((candidate) => candidate !== language)!
  return (
    <Button variant="ghost" size="sm" className={cn('font-normal text-muted-foreground', className)} lang={LOCALE[other]} onClick={() => setLanguage(other)}>
      <Languages data-icon="inline-start" aria-hidden="true" />{LANGUAGE_NAME[other]}
    </Button>
  )
}

function clock(milliseconds: number, language: Language): string {
  return new Date(milliseconds).toLocaleTimeString(LOCALE[language], { hour: '2-digit', minute: '2-digit' })
}

function Live() {
  const { sampling, down, answered, now, words, language } = useApp()
  if (down) return <span className="flex items-center gap-1.5 text-danger" role="status"><WifiOff className="size-3.5" aria-hidden="true" />{answered ? words.noAnswerSince(clock(answered, language)) : words.noAnswer}</span>
  if (sampling) return <span className="flex items-center gap-1.5 text-muted-foreground" role="status"><span className="size-1.5 rounded-full bg-muted-foreground" aria-hidden="true" />{words.sample}</span>
  const seconds = answered ? Math.max(0, Math.round((now - answered) / 1000)) : 0
  return <span className="flex items-center gap-1.5 text-muted-foreground tabular-nums" role="status"><span className="size-1.5 rounded-full bg-positive" aria-hidden="true" />{words.live(seconds)}</span>
}

function Sidebar() {
  const { route, go, projects, waiting, dark, setDark, setPalette, sampling, sample, setSample, words } = useApp()
  return (
    <aside className="hidden w-60 shrink-0 flex-col border-r md:flex">
      <div className="flex h-12 items-center justify-between px-4">
        <span className="text-[14px] font-semibold">{words.title}</span>
        <Button variant="ghost" size="icon-sm" aria-label={words.searchAndJump} onClick={() => setPalette(true)}><Search aria-hidden="true" /></Button>
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-2" aria-label={words.main}>
        <NavItem active={route.view === 'inbox'} onClick={() => go({ view: 'inbox' })} icon={<Inbox className="size-4" aria-hidden="true" />} count={waiting}>{words.inbox}</NavItem>
        <NavItem active={route.view === 'overview'} onClick={() => go({ view: 'overview' })} icon={<LayoutGrid className="size-4" aria-hidden="true" />}>{words.allProjects}</NavItem>
        <p className="px-2 pt-5 pb-1 text-[12px] text-muted-foreground">{words.projects}</p>
        {projects.map((project) => (
          <NavItem key={project.label} active={route.view === 'project' && route.project === project.label}
            onClick={() => go({ view: 'project', project: project.label, tab: 'board' })}
            icon={<FolderGit2 className="size-4" aria-hidden="true" />} count={project.waiting.length}>{project.label}</NavItem>
        ))}
        {!projects.length && <p className="px-2 text-muted-foreground">{words.noneYet}</p>}
      </nav>
      <div className="space-y-2 border-t p-3 text-[12px]">
        {sampling && <label className="block text-muted-foreground">
          {words.sampleWhen}
          <select className="mt-1 h-7 w-full rounded-md border bg-background px-1.5 text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
            value={sample} onChange={(event) => setSample(event.target.value as Sample)}>
            {SAMPLES.map((value) => <option key={value} value={value}>{words.samples[value]}</option>)}
          </select>
        </label>}
        <div className="flex items-center justify-between">
          <Live />
          <span className="flex items-center">
            <LanguageSwitch />
            <Button variant="ghost" size="icon-sm" aria-label={dark ? words.toLight : words.toDark} onClick={() => setDark(!dark)}>
              {dark ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
            </Button>
          </span>
        </div>
      </div>
    </aside>
  )
}

function Header() {
  const { route, go, waiting, setPalette, setPairDialog, deviceCount, dark, setDark, canWrite, down, words } = useApp()
  return (
    <header className="flex h-12 shrink-0 items-center gap-3 border-b px-4 md:px-6">
      <h1 className="min-w-0 truncate text-[14px] font-semibold">
        {route.view === 'inbox' ? words.inbox : route.view === 'overview' ? words.allProjects : (
          <>
            <span className="hidden md:inline">{route.project}</span>
            <button type="button" className="-ml-2 flex h-11 items-center gap-1 rounded-md px-2 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none md:hidden" onClick={() => setPalette(true)}>
              <span className="truncate">{route.project}</span><ChevronsUpDown className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" /><span className="sr-only">{words.switchProject}</span>
            </button>
          </>
        )}
      </h1>
      {route.view === 'inbox' && waiting > 0 && <span className="text-muted-foreground tabular-nums">{words.needYou(waiting)}</span>}
      {route.view === 'project' && (
        <div className="hidden items-center gap-0.5 md:flex" role="tablist" aria-label={words.viewsOfProject}>
          {TABS.map((tab) => (
            <button key={tab} type="button" role="tab" aria-selected={route.tab === tab} onClick={() => go({ ...route, tab })}
              className={cn('h-7 rounded-md px-2.5 transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
                route.tab === tab ? 'bg-muted font-medium' : 'text-muted-foreground')}>{words[tab]}</button>
          ))}
        </div>
      )}
      <div className="ml-auto flex items-center gap-2">
        {!canWrite && !down && (
          <span className="inline-flex items-center gap-1 rounded border border-warning/40 px-2 py-0.5 text-[11px] font-medium text-warning">
            <Lock className="size-3" aria-hidden="true" />{words.readOnlyBadge}
          </span>
        )}
        {canWrite && !down && (
          <button type="button" onClick={() => setPairDialog(true)}
            className="hidden h-7 items-center gap-1.5 rounded-md border px-2 text-[12px] text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none md:flex">
            <Smartphone className="size-3.5" aria-hidden="true" />
            <span>{words.devicesButton}</span>
            <span className="rounded bg-muted px-1 text-[11px] leading-[16px] tabular-nums">{deviceCount}</span>
          </button>
        )}
        <button type="button" onClick={() => setPalette(true)}
          className="hidden h-7 items-center gap-2 rounded-md border px-2 text-muted-foreground transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none md:flex">
          <Search className="size-3.5" aria-hidden="true" />{words.jumpTo}<Kbd>⌘K</Kbd>
        </button>
        <span className="flex items-center md:hidden">
          {canWrite && !down && (
            <Button variant="ghost" size="icon-lg" className="size-11" aria-label={words.pairMenuAction} onClick={() => setPairDialog(true)}>
              <Smartphone aria-hidden="true" />
            </Button>
          )}
          <LanguageSwitch className="h-11 px-2" />
          <Button variant="ghost" size="icon-lg" className="size-11" aria-label={words.searchAndJump} onClick={() => setPalette(true)}><Search aria-hidden="true" /></Button>
          <Button variant="ghost" size="icon-lg" className="size-11" aria-label={dark ? words.toLight : words.toDark} onClick={() => setDark(!dark)}>{dark ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}</Button>
        </span>
      </div>
    </header>
  )
}

function BottomBar() {
  const { route, go, projects, waiting, words } = useApp()
  const project = route.view === 'project' ? route.project : projects[0]?.label
  const item = (active: boolean, label: string, icon: ReactNode, target: Route | null, count = 0) => (
    <button type="button" disabled={!target} aria-current={active ? 'page' : undefined} onClick={() => target && go(target)}
      className={cn('relative flex h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[11px] transition-colors focus-visible:bg-muted focus-visible:outline-none disabled:opacity-40',
        active ? 'font-medium text-foreground' : 'text-muted-foreground')}>
      <span className="relative">{icon}{count > 0 && <span className="absolute -top-1 -right-2.5 rounded-full bg-warning px-1 text-[10px] leading-[14px] font-semibold text-background tabular-nums">{count}</span>}</span>
      {label}
    </button>
  )
  return (
    <nav className="flex shrink-0 border-t bg-background md:hidden" aria-label={words.main}>
      {item(route.view === 'inbox', words.inbox, <Inbox className="size-5" aria-hidden="true" />, { view: 'inbox' }, waiting)}
      {item(route.view === 'project' && route.tab === 'board', words.board, <SquareKanban className="size-5" aria-hidden="true" />, project ? { view: 'project', project, tab: 'board' } : null)}
      {item(route.view === 'project' && route.tab === 'roles', words.roles, <LayoutList className="size-5" aria-hidden="true" />, project ? { view: 'project', project, tab: 'roles' } : null)}
      {item(route.view === 'project' && route.tab === 'activity', words.activity, <Activity className="size-5" aria-hidden="true" />, project ? { view: 'project', project, tab: 'activity' } : null)}
    </nav>
  )
}

function Palette() {
  const { palette, setPalette, setPairDialog, canWrite, down, projects, go, open, sampling, setSample, words, language, setLanguage } = useApp()
  const run = (action: () => void) => () => { setPalette(false); action() }
  return (
    <CommandDialog open={palette} onOpenChange={setPalette} title={words.jumpTo} description={words.jumpHint}>
      <Command>
      <CommandInput placeholder={words.jumpPlaceholder} />
      <CommandList>
        <CommandEmpty>{words.nothingByThatName}</CommandEmpty>
        <CommandGroup heading={words.goTo}>
          <CommandItem onSelect={run(() => go({ view: 'inbox' }))}><Inbox aria-hidden="true" />{words.inbox}</CommandItem>
          <CommandItem onSelect={run(() => go({ view: 'overview' }))}><LayoutGrid aria-hidden="true" />{words.allProjects}</CommandItem>
          {projects.map((project) => (
            <CommandItem key={project.label} onSelect={run(() => go({ view: 'project', project: project.label, tab: 'board' }))}><FolderGit2 aria-hidden="true" />{project.label}</CommandItem>
          ))}
        </CommandGroup>
        {projects.map((project) => (
          <CommandGroup key={project.label} heading={project.label}>
            {project.roles.map((role) => (
              <CommandItem key={role.role} value={`${project.label} ${role.role} ${words.role(role.role)}`} onSelect={run(() => { go({ view: 'project', project: project.label, tab: 'roles' }); open({ kind: 'role', project: project.label, id: role.role, tab: 'conversation' }) })}>
                <RoleBadge role={role.role} size="sm" /><span>{words.role(role.role)}</span>
              </CommandItem>
            ))}
            {project.tasks.map((task) => (
              <CommandItem key={task.id} value={`${project.label} ${task.id} ${task.title}`} onSelect={run(() => { go({ view: 'project', project: project.label, tab: 'board' }); open({ kind: 'task', project: project.label, id: task.id }) })}>
                <Mono className="text-muted-foreground">{task.id}</Mono>{task.title}
              </CommandItem>
            ))}
          </CommandGroup>
        ))}
        <CommandGroup heading={words.settings}>
          {canWrite && !down && (
            <CommandItem value={`pair devices qr phone 设备 扫码 手机 ${words.pairMenuAction}`} onSelect={run(() => setPairDialog(true))}>
              <Smartphone aria-hidden="true" /><span>{words.pairMenuAction}</span>
            </CommandItem>
          )}
          {LANGUAGES.filter((candidate) => candidate !== language).map((candidate) => (
            <CommandItem key={candidate} value={`language 语言 ${LANGUAGE_NAME[candidate]}`} onSelect={run(() => setLanguage(candidate))}><Languages aria-hidden="true" /><span lang={LOCALE[candidate]}>{LANGUAGE_NAME[candidate]}</span></CommandItem>
          ))}
        </CommandGroup>
        {sampling && (
          <CommandGroup heading={words.sampleWhen}>
            {SAMPLES.map((value) => <CommandItem key={value} value={`sample ${words.samples[value]}`} onSelect={run(() => setSample(value))}>{words.samples[value]}</CommandItem>)}
          </CommandGroup>
        )}
      </CommandList>
      </Command>
    </CommandDialog>
  )
}

function Shell() {
  const { route, sampling, sample, projects, down, canWrite, answered, problem, loading, notice, words, language } = useApp()
  const mainRef = useRef<HTMLElement>(null)
  useEffect(() => { mainRef.current?.scrollTo({ top: 0 }) }, [route, sample])
  if ((sampling && sample === 'unpaired') || (!sampling && problem?.code === 'refused')) {
    return (
      <>
        <PairingGate />
        <Palette />
        {notice && (
          <div role="status" className="fixed right-4 bottom-4 z-50 rounded-md border bg-popover px-3 py-2 text-[12px] font-medium text-popover-foreground shadow-md">
            {notice}
          </div>
        )}
      </>
    )
  }
  const why = !problem ? null : problem.code === 'answered' ? words.problem.answered(problem.detail) : problem.code === 'form' ? words.problem.form(problem.detail)
    : problem.code === 'refused' ? words.problem.refused : null  // silent: the banner says it already
  const project = route.view === 'project' ? projects.find((candidate) => candidate.label === route.project) : undefined
  return (
    <div className="flex h-full bg-background text-foreground">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header />
        {down && (
          <div className="flex items-start gap-2 border-b border-danger/40 bg-danger/10 px-4 py-2.5 md:px-6" role="alert">
            <WifiOff className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden="true" />
            <p><span className="font-medium">{answered ? words.downSince(clock(answered, language)) : words.down}</span> <span className="text-muted-foreground">{answered ? `${words.fromThen} ` : ''}{words.checkServer}{why ? ` (${why})` : ''}</span></p>
          </div>
        )}
        {!down && !canWrite && (
          <div className="flex items-center gap-2 border-b border-warning/30 bg-warning/8 px-4 py-2 text-[12px] text-warning md:px-6" role="status">
            <Lock className="size-3.5 shrink-0" aria-hidden="true" />
            <span>{words.readOnlyBanner}</span>
          </div>
        )}
        <main ref={mainRef} className="min-h-0 flex-1 overflow-y-auto pb-8">
          {loading ? <p className="px-4 py-10 text-muted-foreground md:px-6" role="status">{words.asking}</p>
            : route.view === 'overview' ? <OverviewView /> : route.view === 'inbox' ? <InboxView /> : !project ? <UnknownProject label={route.project} />
            : route.tab === 'activity' ? <ActivityView project={project} /> : route.tab === 'roles' ? <RolesView project={project} /> : <BoardView key={project.label} project={project} />}
        </main>
        <BottomBar />
      </div>
      <SidePanel />
      <PrSheet />
      <ModeDialog />
      <NewSessionDialog />
      <PairDialog />
      <Palette />
      {notice && (
        <div role="status" className="fixed right-4 bottom-16 z-50 rounded-md border bg-popover px-3 py-2 text-[12px] font-medium text-popover-foreground shadow-md md:bottom-4">
          {notice}
        </div>
      )}
    </div>
  )
}

export default function App() {
  return (
    <TooltipProvider>
      <AppProvider><Shell /></AppProvider>
    </TooltipProvider>
  )
}
