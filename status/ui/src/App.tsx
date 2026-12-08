import {
  Archive, ArchiveRestore, Check, ChevronDown, ChevronRight, ChevronsUpDown, FolderGit2, GripVertical, Inbox,
  Languages, Laptop, LayoutGrid, Lock, MessageSquare, Moon, Plus, Search, Server, SlidersHorizontal, Smartphone,
  SquareKanban, Sun, WifiOff,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { DragEvent, ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { Command, CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from '@/components/ui/command'
import { Kbd } from '@/components/ui/kbd'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { TooltipProvider } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'
import { ModeDialog, NewSessionDialog } from './controls'
import { DecisionDialog } from './decision-dialog'
import { DevicesView } from './devices-view'
import { projectTitle, roleKey } from './model'
import type { Project } from './model'
import { PairDialog, PairingGate } from './pairing'
import { SidePanel } from './panel'
import { Mono, RoleBadge } from './parts'
import { PrSheet } from './pr-sheet'
import { AppProvider, useApp, useWords } from './state'
import type { DevicesTab, ProjectTab, Route, Sample } from './state'
import { ActivityView, BoardView, InboxView, OverviewView, RolesView, UnknownProject } from './views'
import { LANGUAGE_NAME, LANGUAGES, LOCALE } from './words'
import type { Language } from './words'
import { AddProjectDialog, ForgetProjectDialog, ProjectActionMenu, RenameProjectDialog } from './workspace-modals'

const TABS: ProjectTab[] = ['board', 'roles', 'activity']
const DEVICE_TABS: DevicesTab[] = ['nodes', 'clients']
const SAMPLES: Sample[] = ['normal', 'review', 'readonly', 'unpaired', 'quiet', 'down', 'none']

function Count({ value }: { value: number }) {
  const words = useWords()
  if (!value) return null
  return <span className="ml-auto rounded-full bg-warning/15 px-1.5 text-[11px] leading-[18px] font-medium text-warning tabular-nums" aria-label={words.needYou(value)}>{value}</span>
}

function NavItem({ active, onClick, icon, children, count = 0 }: { active: boolean; onClick: () => void; icon: ReactNode; children: ReactNode; count?: number }) {
  return (
    <button type="button" aria-current={active ? 'page' : undefined} onClick={onClick}
      className={cn('flex h-8 w-full items-center gap-2 rounded-md px-2 text-left transition-colors hover:bg-muted/80 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
        active ? 'bg-muted font-medium text-foreground' : 'text-muted-foreground')}>
      {icon}<span className="truncate">{children}</span><Count value={count} />
    </button>
  )
}

function LanguageSwitch({ className, compact = false }: { className?: string; compact?: boolean }) {
  const { language, setLanguage } = useApp()
  const other = LANGUAGES.find((candidate) => candidate !== language)!
  if (compact) {
    return (
      <Button variant="ghost" size="icon-sm" className={cn('size-9 text-muted-foreground', className)} aria-label={LANGUAGE_NAME[other]} lang={LOCALE[other]} onClick={() => setLanguage(other)}>
        <Languages className="size-4" aria-hidden="true" />
      </Button>
    )
  }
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
  const { sampling, loading, down, answered, now, words, language } = useApp()
  if (down) return <span className="flex items-center gap-1.5 text-danger" role="status"><WifiOff className="size-3.5" aria-hidden="true" />{answered ? words.noAnswerSince(clock(answered, language)) : words.noAnswer}</span>
  if (sampling) return <span className="flex items-center gap-1.5 text-muted-foreground" role="status"><span className="size-1.5 rounded-full bg-muted-foreground" aria-hidden="true" />{words.sample}</span>
  if (loading) return <span className="flex items-center gap-1.5 text-muted-foreground" role="status"><span className="size-1.5 rounded-full bg-muted-foreground" aria-hidden="true" />{words.asking}</span>
  const seconds = answered ? Math.max(0, Math.round((now - answered) / 1000)) : 0
  return <span className="flex items-center gap-1.5 text-muted-foreground tabular-nums" role="status"><span className="size-1.5 rounded-full bg-positive" aria-hidden="true" />{words.live(seconds)}</span>
}

function LiveDot({ className }: { className?: string }) {
  const { sampling, loading, down, answered, now, words } = useApp()
  const seconds = answered ? Math.max(0, Math.round((now - answered) / 1000)) : 0
  const label = down ? words.noAnswer : sampling ? words.sample : loading ? words.asking : words.live(seconds)
  const color = down ? 'bg-danger' : (sampling || loading) ? 'bg-muted-foreground' : 'bg-positive'
  return <span title={label} aria-label={label} className={cn('size-2 shrink-0 rounded-full', color, className)} />
}

function BrandMark() {
  return (
    <span className="flex size-6 shrink-0 items-center justify-center rounded-md bg-primary/15 text-primary ring-1 ring-primary/30" aria-hidden="true">
      <svg viewBox="0 0 16 16" className="size-3.5" fill="none">
        <rect x="2" y="2.5" width="5" height="5" rx="1.2" fill="currentColor" />
        <rect x="9" y="2.5" width="5" height="5" rx="1.2" fill="currentColor" opacity="0.45" />
        <rect x="2" y="9" width="12" height="4.5" rx="1.2" fill="currentColor" opacity="0.75" />
      </svg>
    </span>
  )
}

interface DragState {
  group: string
  label: string
  overLabel: string | null
  position: 'before' | 'after'
}

function SidebarProjectRow({
  project,
  groupKey,
  orderedLabels,
  drag,
  setDrag,
}: {
  project: Project
  groupKey: string
  orderedLabels: string[]
  drag: DragState | null
  setDrag: (next: DragState | null) => void
}) {
  const { route, go, canWrite, renameProject, reorderProjects } = useApp()
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const active = route.view === 'project' && route.project === project.label
  const working = project.roles.some((r) => r.state === 'working')
  const title = projectTitle(project)
  const tooltip = [project.machineName, project.path].filter(Boolean).join(' · ')

  const isDraggingOtherGroup = drag !== null && drag.group !== groupKey
  const dropClass = drag && drag.group === groupKey && drag.overLabel === project.label && drag.label !== project.label
    ? (drag.position === 'before' ? 'drop-before' : 'drop-after')
    : ''

  const startInline = () => {
    setDraft(title)
    setEditing(true)
  }

  const commitRename = () => {
    setEditing(false)
    if (draft.trim() !== title) renameProject(project.label, draft)
  }

  const onDragStart = (e: DragEvent<HTMLDivElement>) => {
    if (!canWrite || editing) return
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', project.label)
    setDrag({ group: groupKey, label: project.label, overLabel: null, position: 'before' })
  }

  const onDragOver = (e: DragEvent<HTMLDivElement>) => {
    if (!drag || drag.group !== groupKey || drag.label === project.label) return
    e.preventDefault()
    const rect = e.currentTarget.getBoundingClientRect()
    const pos = e.clientY - rect.top < rect.height / 2 ? 'before' : 'after'
    if (drag.overLabel !== project.label || drag.position !== pos) {
      setDrag({ ...drag, overLabel: project.label, position: pos })
    }
  }

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    if (!drag || drag.group !== groupKey || drag.label === project.label) { setDrag(null); return }
    const filtered = orderedLabels.filter((lbl) => lbl !== drag.label)
    const targetIdx = filtered.indexOf(project.label)
    if (targetIdx < 0) { setDrag(null); return }
    const insertAt = drag.position === 'before' ? targetIdx : targetIdx + 1
    filtered.splice(insertAt, 0, drag.label)
    reorderProjects(groupKey, filtered)
    setDrag(null)
  }

  return (
    <div
      draggable={canWrite && !editing}
      onDragStart={onDragStart}
      onDragOver={onDragOver}
      onDrop={onDrop}
      onDragEnd={() => setDrag(null)}
      title={tooltip || undefined}
      className={cn(
        'group flex h-8 items-center gap-1 rounded-md px-1.5 transition-colors hover:bg-muted/80',
        active ? 'bg-muted font-medium text-foreground' : 'text-muted-foreground',
        isDraggingOtherGroup && 'opacity-45',
        drag?.label === project.label && 'opacity-50',
        dropClass,
      )}
    >
      {canWrite && (
        <GripVertical className="size-3 shrink-0 cursor-grab text-muted-foreground/40 opacity-0 transition-opacity group-hover:opacity-100" aria-hidden="true" />
      )}
      {editing ? (
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={commitRename}
          onKeyDown={(e) => {
            if (e.key === 'Enter') commitRename()
            if (e.key === 'Escape') setEditing(false)
          }}
          autoFocus
          className="h-6 min-w-0 flex-1 rounded border border-primary bg-background px-1.5 text-[12px] text-foreground focus:outline-none"
        />
      ) : (
        <button
          type="button"
          aria-current={active ? 'page' : undefined}
          onClick={() => go({ view: 'project', project: project.label, tab: 'board' })}
          className="flex min-w-0 flex-1 items-center gap-2 text-left focus-visible:outline-none"
        >
          <span className="relative flex shrink-0 items-center justify-center">
            <FolderGit2 className={cn('size-3.5', working && 'text-primary')} aria-hidden="true" />
            {working && <span className="pulse-dot absolute -top-0.5 -right-0.5 size-1.5 rounded-full bg-primary" aria-hidden="true" />}
          </span>
          <span className="truncate text-[13px]">{title}</span>
          {project.machineOnline === false && <WifiOff className="size-3 shrink-0 text-warning" aria-hidden="true" />}
        </button>
      )}
      {!editing && project.waiting.length > 0 && <Count value={project.waiting.length} />}
      {!editing && (
        <ProjectActionMenu
          project={project}
          onStartInlineRename={startInline}
          className="opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100"
        />
      )}
    </div>
  )
}

function Sidebar() {
  const {
    route, go, projects, machines, scope, setScope, scopedWaiting, dark, setDark, setPalette,
    setAddProjectMachine, toggleArchiveProject, canWrite, loading, sampling, sample, setSample, words,
  } = useApp()
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})
  const [archivedOpen, setArchivedOpen] = useState(false)
  const [drag, setDrag] = useState<DragState | null>(null)

  const scopedProjects = projects.filter((p) => scope === 'all' || p.machineId === scope)
  const activeScoped = scopedProjects.filter((p) => !p.archived)
  const pinned = activeScoped.filter((p) => p.pinned).sort((a, b) => (a.pinOrder ?? 0) - (b.pinOrder ?? 0))
  const archived = scopedProjects.filter((p) => p.archived)
  const visibleMachines = scope === 'all' ? machines : machines.filter((m) => m.id === scope)
  const onlineMachinesCount = machines.filter((m) => m.online).length

  return (
    <aside className="hidden w-[252px] shrink-0 flex-col bg-background md:flex">
      {/* Brand + recessed ⌘K search bar */}
      <div className="space-y-2.5 px-3 pt-3 pb-2">
        <div className="flex items-center justify-between px-1">
          <div className="flex items-center gap-2">
            <BrandMark />
            <span className="text-[14px] font-semibold tracking-tight">{words.title}</span>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setPalette(true)}
          className="flex h-8 w-full items-center gap-2 rounded-lg border bg-card/70 px-2.5 text-[12px] text-muted-foreground transition-colors hover:bg-card hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <Search className="size-3.5 shrink-0" aria-hidden="true" />
          <span className="truncate">{words.jumpTo}…</span>
          <Kbd className="ml-auto">⌘K</Kbd>
        </button>

        {/* Dynamic machine scope segmented switcher */}
        {machines.length > 1 && (
          <div className="seg-track flex items-center gap-0.5 overflow-x-auto [scrollbar-width:none]" role="tablist" aria-label={words.switchScope}>
            <button
              type="button"
              role="tab"
              aria-selected={scope === 'all'}
              onClick={() => setScope('all')}
              className={cn(
                'flex h-6 shrink-0 flex-1 items-center justify-center rounded-md px-2 text-[11px] transition-colors focus-visible:outline-none',
                scope === 'all' ? 'seg-item-active font-medium' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {words.allMachines}
            </button>
            {machines.map((m) => (
              <button
                key={m.id}
                type="button"
                role="tab"
                aria-selected={scope === m.id}
                onClick={() => setScope(m.id)}
                className={cn(
                  'flex h-6 shrink-0 items-center justify-center gap-1 rounded-md px-2 text-[11px] transition-colors focus-visible:outline-none',
                  scope === m.id ? 'seg-item-active font-medium' : 'text-muted-foreground hover:text-foreground',
                )}
              >
                <span className={cn('size-1.5 rounded-full', m.online ? 'bg-positive' : 'bg-warning')} aria-hidden="true" />
                <span className="max-w-[72px] truncate">{m.name}</span>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Main navigation + Pinned + Machine groups + Archived */}
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-2.5 pb-3" aria-label={words.main}>
        <NavItem active={route.view === 'inbox'} onClick={() => go({ view: 'inbox' })} icon={<Inbox className="size-4" aria-hidden="true" />} count={scopedWaiting}>
          {words.inbox}
        </NavItem>
        <NavItem active={route.view === 'overview'} onClick={() => go({ view: 'overview' })} icon={<LayoutGrid className="size-4" aria-hidden="true" />}>
          {words.allProjects}
        </NavItem>

        {/* Pinned group (no MB badge; hover tooltip carries machine name) */}
        {pinned.length > 0 && (
          <div className="pt-4">
            <p className="flex items-center justify-between px-2 pb-1 text-[11px] font-medium tracking-wide text-muted-foreground">
              <span>{words.pinnedSection}</span>
              <span className="tabular-nums">{pinned.length}</span>
            </p>
            <div className="space-y-0.5">
              {pinned.map((project) => (
                <SidebarProjectRow
                  key={project.label}
                  project={project}
                  groupKey="pinned"
                  orderedLabels={pinned.map((p) => p.label)}
                  drag={drag}
                  setDrag={setDrag}
                />
              ))}
            </div>
          </div>
        )}

        {/* Collapsible per-machine project groups */}
        <div className="space-y-3 pt-4">
          {visibleMachines.map((machine) => {
            const unpinned = activeScoped
              .filter((p) => !p.pinned && (p.machineId || machines[0]?.id) === machine.id)
              .sort((a, b) => (a.order ?? 0) - (b.order ?? 0))
            const isCollapsed = Boolean(collapsed[machine.id])
            const groupKey = `machine:${machine.id}`
            return (
              <div key={machine.id}>
                <div className="group flex items-center gap-1 px-1.5 pb-1">
                  <button
                    type="button"
                    onClick={() => setCollapsed((prev) => ({ ...prev, [machine.id]: !prev[machine.id] }))}
                    className="flex min-w-0 flex-1 items-center gap-1.5 text-left text-[11px] font-medium text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none"
                  >
                    {isCollapsed ? <ChevronRight className="size-3 shrink-0" aria-hidden="true" /> : <ChevronDown className="size-3 shrink-0" aria-hidden="true" />}
                    {machine.role === 'hub' ? <Server className="size-3 shrink-0" aria-hidden="true" /> : <Laptop className="size-3 shrink-0" aria-hidden="true" />}
                    <span className="truncate">{machine.name}</span>
                    <span className={cn('size-1.5 shrink-0 rounded-full', machine.online ? 'bg-positive' : 'bg-warning')} aria-hidden="true" />
                  </button>
                  <span className="text-[11px] text-muted-foreground/70 tabular-nums">{unpinned.length}</span>
                  {canWrite && machine.online && (
                    <button
                      type="button"
                      aria-label={`${words.addProject} · ${machine.name}`}
                      onClick={() => setAddProjectMachine(machine.id)}
                      className="flex size-5 items-center justify-center rounded text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                    >
                      <Plus className="size-3" aria-hidden="true" />
                    </button>
                  )}
                </div>
                {!isCollapsed && (
                  <div className="space-y-0.5">
                    {unpinned.map((project) => (
                      <SidebarProjectRow
                        key={project.label}
                        project={project}
                        groupKey={groupKey}
                        orderedLabels={unpinned.map((p) => p.label)}
                        drag={drag}
                        setDrag={setDrag}
                      />
                    ))}
                    {unpinned.length === 0 && pinned.every((p) => p.machineId !== machine.id) && (
                      <p className="px-6 py-1 text-[11px] text-muted-foreground/70">{words.noneYet}</p>
                    )}
                  </div>
                )}
              </div>
            )
          })}
          {!loading && !projects.length && <p className="px-2 text-[12px] text-muted-foreground">{words.noneYet}</p>}
        </div>

        {/* Collapsible Archived drawer */}
        {archived.length > 0 && (
          <div className="border-t pt-3">
            <button
              type="button"
              onClick={() => setArchivedOpen((v) => !v)}
              className="flex w-full items-center gap-1.5 rounded-md px-2 py-1 text-[11px] font-medium text-muted-foreground transition-colors hover:bg-muted/60 hover:text-foreground"
            >
              {archivedOpen ? <ChevronDown className="size-3" aria-hidden="true" /> : <ChevronRight className="size-3" aria-hidden="true" />}
              <Archive className="size-3" aria-hidden="true" />
              <span>{words.archivedSection}</span>
              <span className="ml-auto tabular-nums">{archived.length}</span>
            </button>
            {archivedOpen && (
              <div className="mt-1 space-y-0.5">
                {archived.map((project) => (
                  <div key={project.label} className="group flex h-7 items-center gap-1.5 rounded-md px-2 text-muted-foreground/75 hover:bg-muted/60 hover:text-foreground">
                    <button
                      type="button"
                      onClick={() => go({ view: 'project', project: project.label, tab: 'board' })}
                      className="flex min-w-0 flex-1 items-center gap-2 text-left text-[12px]"
                    >
                      <FolderGit2 className="size-3.5 shrink-0" aria-hidden="true" />
                      <span className="truncate">{projectTitle(project)}</span>
                    </button>
                    {canWrite && (
                      <button
                        type="button"
                        aria-label={words.unarchiveProject}
                        onClick={() => toggleArchiveProject(project.label)}
                        className="flex size-5 items-center justify-center rounded opacity-0 transition-opacity hover:bg-muted group-hover:opacity-100"
                      >
                        <ArchiveRestore className="size-3" aria-hidden="true" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </nav>

      {/* Footer: clickable Nodes & Devices status card + sample selector + theme/language */}
      <div className="space-y-2 border-t p-2.5 text-[12px]">
        {sampling && (
          <label className="block px-0.5 text-[11px] text-muted-foreground">
            {words.sampleWhen}
            <select
              className="mt-1 h-7 w-full rounded-md border bg-card px-1.5 text-[12px] text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              value={sample}
              onChange={(event) => setSample(event.target.value as Sample)}
            >
              {SAMPLES.map((value) => <option key={value} value={value}>{words.samples[value]}</option>)}
            </select>
          </label>
        )}

        <button
          type="button"
          onClick={() => go({ view: 'devices', tab: 'nodes' })}
          className={cn(
            'flex w-full items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-left transition-colors hover:bg-card focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
            route.view === 'devices' ? 'border-primary/40 bg-card text-foreground' : 'bg-card/50 text-muted-foreground',
          )}
        >
          <span className="flex items-center gap-1.5 text-[11px] font-medium tabular-nums">
            <span className={cn('size-1.5 rounded-full', loading ? 'bg-muted-foreground' : onlineMachinesCount === machines.length ? 'bg-positive' : 'bg-warning')} aria-hidden="true" />
            <span>{loading ? words.asking : words.nodesOnlineSummary(onlineMachinesCount, Math.max(1, machines.length))}</span>
          </span>
          <span className="text-[11px] text-muted-foreground">{words.nodesAndDevices}</span>
        </button>

        <div className="flex items-center justify-between px-0.5">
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

function Header({ onOpenProjectSheet }: { onOpenProjectSheet: () => void }) {
  const { route, go, projects, machines, scope, scopedWaiting, setPalette, deviceCount, dark, setDark, canWrite, loading, down, words } = useApp()
  const activeProject = route.view === 'project' ? projects.find((p) => p.label === route.project) : undefined
  const activeTitle = activeProject ? projectTitle(activeProject) : (route.view === 'project' ? route.project : '')
  const activeMachineName = scope !== 'all' ? machines.find((m) => m.id === scope)?.name : null

  return (
    <header className="flex h-12 shrink-0 items-center gap-3 border-b px-4 md:px-6">
      <div className="flex min-w-0 items-center gap-2">
        <h1 className="min-w-0 truncate text-[14px] font-semibold">
          {route.view === 'inbox' ? (
            <span className="inline-flex items-center gap-2">
              <LiveDot className="md:hidden" />
              <span>{words.inbox}</span>
              {activeMachineName && <span className="font-normal text-muted-foreground">· {activeMachineName}</span>}
            </span>
          ) : route.view === 'overview' ? (
            <span className="inline-flex items-center gap-2">
              <LiveDot className="md:hidden" />
              <span>{words.allProjects}</span>
              {activeMachineName && <span className="font-normal text-muted-foreground">· {activeMachineName}</span>}
            </span>
          ) : route.view === 'devices' ? (
            <span className="inline-flex items-center gap-2">
              <LiveDot className="md:hidden" />
              <SlidersHorizontal className="size-4 text-muted-foreground" aria-hidden="true" />
              <span>{words.nodesAndDevices}</span>
            </span>
          ) : (
            <>
              <span className="hidden items-center gap-2 md:inline-flex">
                <span className="truncate">{activeTitle}</span>
                {activeProject?.machineName && (
                  <span className={cn(
                    'inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] font-normal',
                    activeProject.machineOnline === false ? 'border-warning/35 bg-warning/10 text-warning' : 'bg-secondary text-muted-foreground',
                  )}>
                    <span>{activeProject.machineName}</span>
                    {activeProject.machineOnline === false && <span>· {words.nodeReadOnlySnapshot}</span>}
                  </span>
                )}
              </span>
              <button type="button" className="-ml-2 flex h-10 max-w-full items-center gap-1.5 rounded-md px-2 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none md:hidden" onClick={onOpenProjectSheet}>
                <LiveDot />
                <span className="truncate">{activeTitle}</span>
                {activeProject?.machineName && (
                  <span className={cn(
                    'shrink-0 rounded border px-1.5 py-0.5 text-[10px] leading-[14px] font-normal',
                    activeProject.machineOnline === false ? 'border-warning/35 bg-warning/10 text-warning' : 'bg-secondary text-muted-foreground',
                  )}>
                    {activeProject.machineName}
                  </span>
                )}
                <ChevronsUpDown className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
                <span className="sr-only">{words.switchProject}</span>
              </button>
            </>
          )}
        </h1>

        {route.view === 'inbox' && scopedWaiting > 0 && <span className="shrink-0 text-[12px] font-normal text-muted-foreground tabular-nums">{words.needYou(scopedWaiting)}</span>}
      </div>

      {/* Recessed segmented tabs for Project or Devices view */}
      {route.view === 'project' && (
        <div className="seg-track hidden items-center gap-0.5 md:flex" role="tablist" aria-label={words.viewsOfProject}>
          {TABS.map((tab) => (
            <button key={tab} type="button" role="tab" aria-selected={route.tab === tab} onClick={() => go({ ...route, tab })}
              className={cn('h-6 rounded-md px-2.5 text-[12px] transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
                route.tab === tab ? 'seg-item-active font-medium' : 'text-muted-foreground hover:text-foreground')}>
              {words[tab]}
            </button>
          ))}
        </div>
      )}

      {route.view === 'devices' && (
        <div className="seg-track hidden items-center gap-0.5 md:flex" role="tablist" aria-label={words.nodesAndDevices}>
          {DEVICE_TABS.map((tab) => (
            <button key={tab} type="button" role="tab" aria-selected={route.tab === tab} onClick={() => go({ view: 'devices', tab })}
              className={cn('inline-flex h-6 items-center gap-1.5 rounded-md px-2.5 text-[12px] whitespace-nowrap transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
                route.tab === tab ? 'seg-item-active font-medium' : 'text-muted-foreground hover:text-foreground')}>
              <span>{tab === 'nodes' ? words.machinesTab : words.clientsTab}</span>
              <span className="rounded bg-muted px-1 text-[10px] leading-[15px] text-muted-foreground tabular-nums">
                {tab === 'nodes' ? machines.length : deviceCount}
              </span>
            </button>
          ))}
        </div>
      )}

      <div className="ml-auto flex shrink-0 items-center gap-1 md:gap-2">
        {activeProject && <ProjectActionMenu project={activeProject} />}
        {!loading && !canWrite && !down && (
          <span className="inline-flex items-center gap-1 rounded border border-warning/40 px-2 py-0.5 text-[11px] font-medium text-warning">
            <Lock className="size-3" aria-hidden="true" />{words.readOnlyBadge}
          </span>
        )}
        {route.view !== 'devices' && !down && (
          <button type="button" onClick={() => go({ view: 'devices', tab: 'nodes' })}
            className="hidden h-7 items-center gap-1.5 rounded-md border bg-secondary/40 px-2 text-[12px] text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none md:flex">
            <SlidersHorizontal className="size-3.5" aria-hidden="true" />
            <span>{words.nodesAndDevices}</span>
            {!loading && <span className="rounded bg-muted px-1 text-[11px] leading-[16px] tabular-nums">{machines.length}</span>}
          </button>
        )}
        <button type="button" onClick={() => setPalette(true)}
          className="hidden h-7 items-center gap-2 rounded-md border bg-secondary/40 px-2 text-[12px] text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none md:flex">
          <Search className="size-3.5" aria-hidden="true" />{words.jumpTo}<Kbd>⌘K</Kbd>
        </button>
        <span className="flex items-center gap-0.5 md:hidden">
          <LanguageSwitch compact />
          <Button variant="ghost" size="icon-sm" className="size-9" aria-label={words.searchAndJump} onClick={() => setPalette(true)}><Search className="size-4" aria-hidden="true" /></Button>
          <Button variant="ghost" size="icon-sm" className="size-9" aria-label={dark ? words.toLight : words.toDark} onClick={() => setDark(!dark)}>{dark ? <Sun className="size-4" aria-hidden="true" /> : <Moon className="size-4" aria-hidden="true" />}</Button>
        </span>
      </div>
    </header>
  )
}

function BottomBar() {
  const { route, go, projects, scopedWaiting, words } = useApp()
  const activeProject = route.view === 'project' ? route.project : projects.find((p) => !p.archived)?.label ?? projects[0]?.label
  const activeProjectObj = activeProject ? projects.find((p) => p.label === activeProject) : undefined
  const rolesWaiting = activeProjectObj ? activeProjectObj.roles.filter((r) => r.state === 'waiting').length : 0
  const rolesWorking = activeProjectObj ? activeProjectObj.roles.some((r) => r.state === 'working') : false
  const item = (active: boolean, label: string, icon: ReactNode, target: Route | null, count = 0, pulseDot = false) => (
    <button type="button" disabled={!target} aria-current={active ? 'page' : undefined} onClick={() => target && go(target)}
      className={cn('relative flex h-14 min-w-0 flex-1 flex-col items-center justify-center gap-0.5 px-1 text-[11px] transition-colors focus-visible:bg-muted focus-visible:outline-none disabled:opacity-40',
        active ? 'font-medium text-foreground' : 'text-muted-foreground')}>
      <span className="relative">
        {icon}
        {count > 0 && <span className="absolute -top-1 -right-2.5 rounded-full bg-warning px-1 text-[10px] leading-[14px] font-semibold text-background tabular-nums">{count}</span>}
        {count === 0 && pulseDot && <span className="pulse-dot absolute -top-0.5 -right-1 size-1.5 rounded-full bg-primary" aria-hidden="true" />}
      </span>
      <span className="max-w-full truncate">{label}</span>
    </button>
  )
  return (
    <nav className="flex shrink-0 border-t bg-card pb-[env(safe-area-inset-bottom)] md:hidden" aria-label={words.main}>
      {item(route.view === 'inbox', words.inbox, <Inbox className="size-5" aria-hidden="true" />, { view: 'inbox' }, scopedWaiting)}
      {item(route.view === 'overview', words.allProjects, <LayoutGrid className="size-5" aria-hidden="true" />, { view: 'overview' })}
      {item(route.view === 'project' && route.tab !== 'roles', words.board, <SquareKanban className="size-5" aria-hidden="true" />, activeProject ? { view: 'project', project: activeProject, tab: 'board' } : null)}
      {item(route.view === 'project' && route.tab === 'roles', words.chatsButton, <MessageSquare className="size-5" aria-hidden="true" />, activeProject ? { view: 'project', project: activeProject, tab: 'roles' } : null, rolesWaiting, rolesWorking)}
      {item(route.view === 'devices', words.devicesButton, <Smartphone className="size-5" aria-hidden="true" />, { view: 'devices', tab: 'nodes' })}
    </nav>
  )
}

function Palette() {
  const { palette, setPalette, projects, machines, setScope, go, open, sampling, setSample, words, language, setLanguage } = useApp()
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
            <CommandItem value={`nodes devices machines pair qr 节点 设备 机器 扫码 ${words.nodesAndDevices}`} onSelect={run(() => go({ view: 'devices', tab: 'nodes' }))}>
              <SlidersHorizontal aria-hidden="true" />{words.nodesAndDevices}
            </CommandItem>
            {projects.map((project) => (
              <CommandItem
                key={project.label}
                value={`${projectTitle(project)} ${project.label} ${project.machineName ?? ''} ${project.path ?? ''}`}
                onSelect={run(() => go({ view: 'project', project: project.label, tab: 'board' }))}
              >
                <FolderGit2 aria-hidden="true" />
                <span>{projectTitle(project)}</span>
                {project.machineName && <span className="ml-auto text-[11px] text-muted-foreground">{project.machineName}</span>}
              </CommandItem>
            ))}
          </CommandGroup>
          {machines.length > 1 && (
            <CommandGroup heading={words.switchScope}>
              <CommandItem onSelect={run(() => setScope('all'))}><LayoutGrid aria-hidden="true" />{words.allMachines}</CommandItem>
              {machines.map((m) => (
                <CommandItem key={m.id} value={`machine scope ${m.name} ${m.endpoint}`} onSelect={run(() => setScope(m.id))}>
                  {m.role === 'hub' ? <Server aria-hidden="true" /> : <Laptop aria-hidden="true" />}
                  <span>{m.name}</span>
                </CommandItem>
              ))}
            </CommandGroup>
          )}
          {projects.filter((p) => !p.archived).map((project) => (
            <CommandGroup key={project.label} heading={projectTitle(project)}>
              {project.roles.map((role, index) => (
                <CommandItem key={`${role.role}:${role.sessionId ?? index}`} value={`${projectTitle(project)} ${project.label} ${role.role} ${words.role(role.role)} ${role.title ?? ''} ${role.task ?? ''}`} onSelect={run(() => { go({ view: 'project', project: project.label, tab: 'roles' }); open({ kind: 'role', project: project.label, id: roleKey(role), tab: 'conversation' }) })}>
                  <RoleBadge role={role.role} size="sm" />
                  <span className="truncate">{role.title ?? words.role(role.role)}</span>
                  {role.task && <Mono className="ml-auto text-muted-foreground">{role.task}</Mono>}
                </CommandItem>
              ))}
              {project.tasks.map((task) => (
                <CommandItem key={task.id} value={`${projectTitle(project)} ${project.label} ${task.id} ${task.title}`} onSelect={run(() => { go({ view: 'project', project: project.label, tab: 'board' }); open({ kind: 'task', project: project.label, id: task.id }) })}>
                  <Mono className="text-muted-foreground">{task.id}</Mono>{task.title}
                </CommandItem>
              ))}
            </CommandGroup>
          ))}
          <CommandGroup heading={words.settings}>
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

function MobileProjectSheet({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const {
    route, go, projects, machines, scope, setScope, canWrite, loading, sampling, sample, setSample,
    setAddProjectMachine, toggleArchiveProject, words,
  } = useApp()
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})
  const [archivedOpen, setArchivedOpen] = useState(false)
  const activeLabel = route.view === 'project' ? route.project : null
  const activeTab: ProjectTab = route.view === 'project' ? route.tab : 'board'
  const scopedProjects = projects.filter((p) => scope === 'all' || p.machineId === scope)
  const activeProjects = scopedProjects.filter((p) => !p.archived)
  const pinned = activeProjects.filter((p) => p.pinned).sort((a, b) => (a.pinOrder ?? 0) - (b.pinOrder ?? 0))
  const archived = scopedProjects.filter((p) => p.archived)
  const visibleMachines = scope === 'all' ? machines : machines.filter((m) => m.id === scope)
  const onlineMachinesCount = machines.filter((m) => m.online).length

  const pick = (label: string) => {
    go({ view: 'project', project: label, tab: activeTab })
    onOpenChange(false)
  }

  const renderRow = (project: Project, groupKey: string, orderedLabels: string[]) => {
    const active = activeLabel === project.label
    const working = project.roles.some((r) => r.state === 'working')
    return (
      <div
        key={project.label}
        className={cn(
          'flex min-h-11 items-center gap-1 rounded-lg pr-1 transition-colors',
          active ? 'bg-muted font-medium text-foreground' : 'text-foreground/90 hover:bg-muted/60',
        )}
      >
        <button
          type="button"
          onClick={() => pick(project.label)}
          className="flex min-h-11 min-w-0 flex-1 items-center gap-2.5 rounded-lg px-3 text-left focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <span className="relative flex shrink-0 items-center justify-center">
            <FolderGit2 className={cn('size-4', working ? 'text-primary' : 'text-muted-foreground')} aria-hidden="true" />
            {working && <span className="pulse-dot absolute -top-0.5 -right-0.5 size-1.5 rounded-full bg-primary" aria-hidden="true" />}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[14px]">{projectTitle(project)}</span>
            {project.path && <Mono className="block truncate text-[11px] text-muted-foreground">{project.path}</Mono>}
          </span>
          {project.machineOnline === false && <WifiOff className="size-3.5 shrink-0 text-warning" aria-hidden="true" />}
          {project.waiting.length > 0 && <Count value={project.waiting.length} />}
          {active && <Check className="size-4 shrink-0 text-primary" aria-hidden="true" />}
        </button>
        <ProjectActionMenu project={project} groupKey={groupKey} orderedLabels={orderedLabels} />
      </div>
    )
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="bottom" className="max-h-[82dvh] gap-0 rounded-t-2xl p-0 pb-[env(safe-area-inset-bottom)] md:hidden">
        <SheetHeader className="border-b px-4 pt-2.5 pb-3 text-left">
          <div className="mx-auto mb-2 h-1 w-9 rounded-full bg-border" aria-hidden="true" />
          <SheetTitle className="text-[14px] font-semibold">{words.switchProject}</SheetTitle>
          <SheetDescription className="sr-only">{words.jumpHint}</SheetDescription>
          {machines.length > 1 && (
            <div className="seg-track mt-2 flex items-center gap-0.5 overflow-x-auto [scrollbar-width:none]" role="tablist" aria-label={words.switchScope}>
              <button
                type="button"
                role="tab"
                aria-selected={scope === 'all'}
                onClick={() => setScope('all')}
                className={cn(
                  'flex h-7 shrink-0 flex-1 items-center justify-center rounded-md px-2 text-[12px] transition-colors focus-visible:outline-none',
                  scope === 'all' ? 'seg-item-active font-medium' : 'text-muted-foreground hover:text-foreground',
                )}
              >
                {words.allMachines}
              </button>
              {machines.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  role="tab"
                  aria-selected={scope === m.id}
                  onClick={() => setScope(m.id)}
                  className={cn(
                    'flex h-7 shrink-0 flex-1 items-center justify-center gap-1.5 rounded-md px-2 text-[12px] transition-colors focus-visible:outline-none',
                    scope === m.id ? 'seg-item-active font-medium' : 'text-muted-foreground hover:text-foreground',
                  )}
                >
                  <span className={cn('size-1.5 shrink-0 rounded-full', m.online ? 'bg-positive' : 'bg-warning')} aria-hidden="true" />
                  <span className="max-w-[92px] truncate">{m.name}</span>
                </button>
              ))}
            </div>
          )}
        </SheetHeader>
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-3 py-3">
          {pinned.length > 0 && (
            <section>
              <p className="flex items-center justify-between px-3 pb-1 text-[11px] font-medium text-muted-foreground">
                <span>{words.pinnedSection}</span>
                <span className="tabular-nums">{pinned.length}</span>
              </p>
              <div className="space-y-0.5">
                {pinned.map((project) => renderRow(project, 'pinned', pinned.map((p) => p.label)))}
              </div>
            </section>
          )}
          {visibleMachines.map((machine) => {
            const unpinned = activeProjects
              .filter((p) => !p.pinned && (p.machineId || machines[0]?.id) === machine.id)
              .sort((a, b) => (a.order ?? 0) - (b.order ?? 0))
            const isCollapsed = Boolean(collapsed[machine.id])
            const groupKey = `machine:${machine.id}`
            const orderedLabels = unpinned.map((p) => p.label)
            return (
              <section key={machine.id}>
                <div className="flex items-center gap-1 px-2 pb-1 text-[11px] font-medium text-muted-foreground">
                  <button
                    type="button"
                    onClick={() => setCollapsed((prev) => ({ ...prev, [machine.id]: !prev[machine.id] }))}
                    className="flex h-8 min-w-0 flex-1 items-center gap-1.5 rounded-md px-1 text-left transition-colors hover:bg-muted/60 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                  >
                    {isCollapsed ? <ChevronRight className="size-3.5 shrink-0" aria-hidden="true" /> : <ChevronDown className="size-3.5 shrink-0" aria-hidden="true" />}
                    {machine.role === 'hub' ? <Server className="size-3 shrink-0" aria-hidden="true" /> : <Laptop className="size-3 shrink-0" aria-hidden="true" />}
                    <span className="truncate">{machine.name}</span>
                    <span className={cn('size-1.5 shrink-0 rounded-full', machine.online ? 'bg-positive' : 'bg-warning')} aria-hidden="true" />
                    <span className="ml-auto tabular-nums">{unpinned.length}</span>
                  </button>
                  {canWrite && machine.online && (
                    <button
                      type="button"
                      aria-label={`${words.addProject} · ${machine.name}`}
                      onClick={() => { onOpenChange(false); setAddProjectMachine(machine.id) }}
                      className="flex size-8 items-center justify-center rounded-md border bg-card text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                    >
                      <Plus className="size-3.5" aria-hidden="true" />
                    </button>
                  )}
                </div>
                {!isCollapsed && (
                  unpinned.length > 0 ? (
                    <div className="space-y-0.5">{unpinned.map((project) => renderRow(project, groupKey, orderedLabels))}</div>
                  ) : (
                    pinned.every((p) => p.machineId !== machine.id) && (
                      <p className="px-3 py-1.5 text-[12px] text-muted-foreground/70">{words.noneYet}</p>
                    )
                  )
                )}
              </section>
            )
          })}
          {archived.length > 0 && (
            <section className="border-t pt-3">
              <button
                type="button"
                onClick={() => setArchivedOpen((v) => !v)}
                className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-[12px] font-medium text-muted-foreground"
              >
                {archivedOpen ? <ChevronDown className="size-3.5" aria-hidden="true" /> : <ChevronRight className="size-3.5" aria-hidden="true" />}
                <Archive className="size-3.5" aria-hidden="true" />
                <span>{words.archivedSection}</span>
                <span className="ml-auto tabular-nums">{archived.length}</span>
              </button>
              {archivedOpen && (
                <div className="mt-1 space-y-0.5">
                  {archived.map((project) => (
                    <div key={project.label} className="flex items-center gap-2 rounded-lg px-3 py-1.5 text-muted-foreground">
                      <button type="button" onClick={() => pick(project.label)} className="flex min-w-0 flex-1 items-center gap-2 text-left text-[13px]">
                        <FolderGit2 className="size-3.5 shrink-0" aria-hidden="true" />
                        <span className="truncate">{projectTitle(project)}</span>
                      </button>
                      {canWrite && (
                        <Button size="xs" variant="outline" className="h-8" onClick={() => toggleArchiveProject(project.label)}>
                          <ArchiveRestore className="size-3.5" aria-hidden="true" />
                          <span>{words.unarchiveProject}</span>
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}
        </div>
        <div className="space-y-2 border-t bg-background/60 px-4 py-3 text-[12px]">
          {sampling && (
            <label className="block text-[11px] text-muted-foreground">
              {words.sampleWhen}
              <select
                className="mt-1 h-9 w-full rounded-md border bg-card px-2 text-[12px] text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                value={sample}
                onChange={(event) => { setSample(event.target.value as Sample); onOpenChange(false) }}
              >
                {SAMPLES.map((value) => <option key={value} value={value}>{words.samples[value]}</option>)}
              </select>
            </label>
          )}
          <div className="flex items-center justify-between gap-2">
            <Live />
            <button
              type="button"
              onClick={() => { onOpenChange(false); go({ view: 'devices', tab: 'nodes' }) }}
              className="inline-flex h-8 items-center gap-1.5 rounded-md border bg-card px-2.5 text-[11px] font-medium text-muted-foreground tabular-nums hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
            >
              <span className={cn('size-1.5 rounded-full', loading ? 'bg-muted-foreground' : onlineMachinesCount === machines.length ? 'bg-positive' : 'bg-warning')} aria-hidden="true" />
              <span>{loading ? words.asking : words.nodesOnlineSummary(onlineMachinesCount, Math.max(1, machines.length))}</span>
            </button>
          </div>
        </div>
      </SheetContent>
    </Sheet>
  )
}

function MobileSubTabs() {
  const { route, go, projects, machines, scope, setScope, waiting, deviceCount, words } = useApp()
  if ((route.view === 'inbox' || route.view === 'overview') && machines.length > 1) {
    return (
      <div className="border-b px-3 py-1.5 md:hidden">
        <div className="seg-track flex items-center gap-0.5 overflow-x-auto [scrollbar-width:none]" role="tablist" aria-label={words.switchScope}>
          <button
            type="button"
            role="tab"
            aria-selected={scope === 'all'}
            onClick={() => setScope('all')}
            className={cn(
              'inline-flex h-8 shrink-0 flex-1 items-center justify-center gap-1.5 rounded-md px-2.5 text-[12px] whitespace-nowrap transition-colors focus-visible:outline-none',
              scope === 'all' ? 'seg-item-active font-medium' : 'text-muted-foreground hover:text-foreground',
            )}
          >
            <span>{words.allMachines}</span>
            {route.view === 'inbox' && waiting > 0 && (
              <span className="rounded-full bg-warning/15 px-1.5 text-[10px] leading-[16px] font-medium text-warning tabular-nums">{waiting}</span>
            )}
          </button>
          {machines.map((m) => {
            const count = projects.filter((p) => !p.archived && p.machineId === m.id).reduce((sum, p) => sum + p.waiting.length, 0)
            return (
              <button
                key={m.id}
                type="button"
                role="tab"
                aria-selected={scope === m.id}
                onClick={() => setScope(m.id)}
                className={cn(
                  'inline-flex h-8 shrink-0 flex-1 items-center justify-center gap-1.5 rounded-md px-2.5 text-[12px] whitespace-nowrap transition-colors focus-visible:outline-none',
                  scope === m.id ? 'seg-item-active font-medium' : 'text-muted-foreground hover:text-foreground',
                )}
              >
                <span className={cn('size-1.5 shrink-0 rounded-full', m.online ? 'bg-positive' : 'bg-warning')} aria-hidden="true" />
                <span className="max-w-[92px] truncate">{m.name}</span>
                {route.view === 'inbox' && count > 0 && (
                  <span className="rounded-full bg-warning/15 px-1.5 text-[10px] leading-[16px] font-medium text-warning tabular-nums">{count}</span>
                )}
              </button>
            )
          })}
        </div>
      </div>
    )
  }
  if (route.view === 'project') {
    return (
      <div className="flex items-center gap-1 border-b px-4 py-1.5 md:hidden" role="tablist" aria-label={words.viewsOfProject}>
        {TABS.map((tab) => (
          <button key={tab} type="button" role="tab" aria-selected={route.tab === tab} onClick={() => go({ ...route, tab })}
            className={cn('h-7 flex-1 rounded-md text-[12px] transition-colors',
              route.tab === tab ? 'bg-muted font-medium text-foreground' : 'text-muted-foreground')}>
            {words[tab]}
          </button>
        ))}
      </div>
    )
  }
  if (route.view === 'devices') {
    return (
      <div className="flex items-center gap-1 border-b px-4 py-1.5 md:hidden" role="tablist" aria-label={words.nodesAndDevices}>
        {DEVICE_TABS.map((tab) => (
          <button key={tab} type="button" role="tab" aria-selected={route.tab === tab} onClick={() => go({ view: 'devices', tab })}
            className={cn('inline-flex h-7 flex-1 items-center justify-center gap-1.5 rounded-md text-[12px] transition-colors',
              route.tab === tab ? 'bg-muted font-medium text-foreground' : 'text-muted-foreground')}>
            <span>{tab === 'nodes' ? words.machinesTab : words.clientsTab}</span>
            <span className="rounded bg-secondary px-1 text-[10px] leading-[15px] text-muted-foreground tabular-nums">
              {tab === 'nodes' ? machines.length : deviceCount}
            </span>
          </button>
        ))}
      </div>
    )
  }
  return null
}

function Shell() {
  const { route, sampling, sample, projects, down, canWrite, answered, problem, loading, notice, words, language } = useApp()
  const [projectSheetOpen, setProjectSheetOpen] = useState(false)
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
    : problem.code === 'refused' ? words.problem.refused : null
  const project = route.view === 'project' ? projects.find((candidate) => candidate.label === route.project) : undefined

  return (
    <div className="flex h-full bg-background text-foreground">
      <Sidebar />
      {/* Inset-Surface App Shell: main card sheet floats over deep canvas */}
      <div className="flex min-w-0 flex-1 flex-col md:p-2 md:pl-0">
        <div className="inset-panel flex min-h-0 flex-1 flex-col overflow-hidden bg-card md:rounded-xl md:border">
          <Header onOpenProjectSheet={() => setProjectSheetOpen(true)} />
          <MobileSubTabs />
          {down && (
            <div className="flex items-start gap-2 border-b border-danger/40 bg-danger/10 px-4 py-2.5 md:px-6" role="alert">
              <WifiOff className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden="true" />
              <p><span className="font-medium">{answered ? words.downSince(clock(answered, language)) : words.down}</span> <span className="text-muted-foreground">{answered ? `${words.fromThen} ` : ''}{words.checkServer}{why ? ` (${why})` : ''}</span></p>
            </div>
          )}
          {!loading && !down && !canWrite && (
            <div className="flex items-center gap-2 border-b border-warning/30 bg-warning/8 px-4 py-2 text-[12px] text-warning md:px-6" role="status">
              <Lock className="size-3.5 shrink-0" aria-hidden="true" />
              <span>{words.readOnlyBanner}</span>
            </div>
          )}
          <main ref={mainRef} className="min-h-0 flex-1 overflow-y-auto pb-8">
            {loading ? <p className="px-4 py-10 text-muted-foreground md:px-6" role="status">{words.asking}</p>
              : route.view === 'overview' ? <OverviewView />
                : route.view === 'inbox' ? <InboxView />
                  : route.view === 'devices' ? <DevicesView tab={route.tab} />
                    : !project ? <UnknownProject label={route.project} />
                      : route.tab === 'activity' ? <ActivityView project={project} />
                        : route.tab === 'roles' ? <RolesView project={project} />
                          : <BoardView key={project.label} project={project} />}
          </main>
          <BottomBar />
        </div>
      </div>

      <SidePanel />
      <PrSheet />
      <DecisionDialog />
      <ModeDialog />
      <NewSessionDialog />
      <PairDialog />
      <AddProjectDialog />
      <RenameProjectDialog />
      <ForgetProjectDialog />
      <MobileProjectSheet open={projectSheetOpen} onOpenChange={setProjectSheetOpen} />
      <Palette />
      {notice && (
        <div role="status" className="fixed right-4 bottom-[calc(4rem+env(safe-area-inset-bottom))] z-50 rounded-md border bg-popover px-3 py-2 text-[12px] font-medium text-popover-foreground shadow-md md:bottom-4">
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
