import { ArrowUpRight, Check, ChevronRight, Circle, CircleCheck, CircleDot, Copy, FolderGit2, GitPullRequest } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { ago, column, COLUMNS } from './model'
import type { Project, Stage, Waiting } from './model'
import { Checks, Mono, RoleBadge, SectionTitle, SessionMark, TaskState, WAITING_WORD, WaitingIcon } from './parts'
import { useApp } from './state'

const ROW = 'flex w-full items-center gap-3 border-b px-4 text-left transition-colors hover:bg-muted focus-visible:bg-muted focus-visible:outline-none md:px-6'

export function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <Button variant="outline" size="sm" className="max-md:h-10 max-md:px-3" onClick={() => {
      try { void navigator.clipboard?.writeText(text) } catch { /* a preview without a clipboard */ }
      setCopied(true); window.setTimeout(() => setCopied(false), 1600)
    }}>
      {copied ? <Check data-icon="inline-start" aria-hidden="true" /> : <Copy data-icon="inline-start" aria-hidden="true" />}
      {copied ? 'Copied' : label}
    </Button>
  )
}

export function PullRequestLink({ number, url, size = 'sm' }: { number: number; url?: string; size?: 'sm' | 'xs' }) {
  // Sample data has no address to go to; a real pull request opens on GitHub, in a tab of its own.
  return (
    <Button asChild variant="outline" size={size} className="max-md:h-10 max-md:px-3">
      <a href={url ?? `#pull-request-${number}`} target={url ? '_blank' : undefined} rel="noreferrer" onClick={(event) => { if (!url) event.preventDefault() }}>
        <GitPullRequest data-icon="inline-start" aria-hidden="true" />
        Open #{number}
        <ArrowUpRight data-icon="inline-end" aria-hidden="true" />
      </a>
    </Button>
  )
}

function WaitingRow({ item, project }: { item: Waiting; project: Project }) {
  const { open } = useApp()
  const role = project.roles.find((candidate) => candidate.role === item.role)
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b px-4 py-2.5 md:flex-nowrap md:px-6">
      <button type="button" className="flex min-w-0 flex-1 items-center gap-3 rounded-sm text-left focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        onClick={() => item.task ? open({ kind: 'task', project: project.label, id: item.task }) : role && open({ kind: 'role', project: project.label, id: role.role })}>
        <WaitingIcon kind={item.kind} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[14px] font-medium">{item.title}</span>
          <span className="block truncate text-muted-foreground">
            <span className="text-warning">{WAITING_WORD[item.kind]}</span> · {item.where}
            {item.task && <> · <Mono>{item.task}</Mono></>}
          </span>
        </span>
        <span className="shrink-0 text-muted-foreground">{ago(item.ago)}</span>
      </button>
      <span className="flex w-full shrink-0 items-center gap-2 pl-7 md:w-auto md:pl-0">
        {item.pr ? <PullRequestLink number={item.pr} url={item.url} /> : role && <CopyButton text={role.session} label="Copy session name" />}
      </span>
    </div>
  )
}

function Empty({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-16 text-center">
      <CircleCheck className="size-8 text-muted-foreground/60" aria-hidden="true" />
      <p className="mt-3 text-[14px] font-medium">{title}</p>
      <p className="mt-1 max-w-sm text-muted-foreground">{children}</p>
    </div>
  )
}

/** An address of a project that is not on the list: an old bookmark, or a name typed wrong. */
export function UnknownProject({ label }: { label: string }) {
  const { go } = useApp()
  return (
    <Empty title={`No project named ${label} is on the list`}>
      It may have been taken off the list, or the address is not right.{' '}
      <button type="button" className="underline underline-offset-2 hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring" onClick={() => go({ view: 'overview' })}>See all projects</button>
    </Empty>
  )
}

export function InboxView() {
  const { projects, waiting, go } = useApp()
  if (!projects.length) {
    return <Empty title="No project is on the list yet">Turn the tool on for a project, in the team’s repository: <Mono>python -m status.server add &lt;project folder&gt;</Mono></Empty>
  }
  const working = projects.flatMap((project) => project.roles).filter((role) => role.state === 'working').length
  if (!waiting) {
    return <Empty title="Nothing needs you">{working} {working === 1 ? 'role is' : 'roles are'} working. This page tells you when one of them asks, or when something is ready to merge.</Empty>
  }
  return (
    <div>
      {projects.filter((project) => project.waiting.length).map((project) => (
        <section key={project.label} aria-label={project.label}>
          <div className="flex items-center gap-2 px-4 pt-5 pb-2 md:px-6">
            <FolderGit2 className="size-3.5 text-muted-foreground" aria-hidden="true" />
            <button type="button" className="rounded-sm text-[12px] font-medium hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              onClick={() => go({ view: 'project', project: project.label, tab: 'board' })}>{project.label}</button>
            <span className="text-[12px] text-muted-foreground">Stage {project.stage} · {project.waiting.length}</span>
          </div>
          <div className="border-t">
            {[...project.waiting].sort((a, b) => a.ago - b.ago).map((item) => <WaitingRow key={item.id} item={item} project={project} />)}
          </div>
        </section>
      ))}
    </div>
  )
}

function NeedsYou({ project }: { project: Project }) {
  if (!project.waiting.length) return null
  return (
    <>
      <SectionTitle count={project.waiting.length}>Needs you</SectionTitle>
      <div className="border-t">{project.waiting.map((item) => <WaitingRow key={item.id} item={item} project={project} />)}</div>
    </>
  )
}

function stageCounts(project: Project, stage: Stage) {
  const tasks = project.tasks.filter((task) => task.stage === stage.n)
  const dropped = tasks.filter((task) => task.state === 'Dropped').length
  return { total: tasks.length - dropped, merged: tasks.filter((task) => task.step === 4).length - dropped, dropped }
}

function StageIcon({ stage }: { stage: Stage }) {
  if (stage.state === 'closed') return <CircleCheck className="size-3.5 shrink-0 text-positive" aria-hidden="true" />
  if (stage.state === 'open') return <CircleDot className="size-3.5 shrink-0 text-primary" aria-hidden="true" />
  return <Circle className="size-3.5 shrink-0 text-muted-foreground/60" aria-hidden="true" />
}

/** The stages of the plan: where the whole project stands, and which stage the board shows. */
function StageStrip({ project, shown, show }: { project: Project; shown: number; show: (stage: number) => void }) {
  const closed = project.stages.filter((stage) => stage.state === 'closed').length
  const current = useRef<HTMLLIElement>(null)
  // On a narrow screen the strip scrolls sideways: begin at the stage that is shown, not at stage 1.
  useEffect(() => { current.current?.scrollIntoView({ block: 'nearest', inline: 'center' }) }, [])
  return (
    <div className="px-4 pt-4 md:px-6">
      <p className="mb-2 text-[12px] text-muted-foreground">The plan · {closed} of {project.stages.length} stages closed</p>
      <ol className="flex gap-1.5 overflow-x-auto pb-1 [scrollbar-width:none]">
        {project.stages.map((stage) => {
          const { total, merged, dropped } = stageCounts(project, stage)
          const line = (stage.state === 'ahead' ? 'Not started' : stage.state === 'closed' ? `Closed · ${merged} tasks merged` : `${merged} of ${total} tasks merged`)
            + (dropped ? `, ${dropped} dropped` : '')
          return (
            <li key={stage.n} ref={shown === stage.n ? current : undefined} className="min-w-44 flex-1">
              <button type="button" aria-pressed={shown === stage.n} disabled={stage.state === 'ahead'} onClick={() => show(stage.n)}
                className={cn('flex h-full w-full flex-col gap-1 rounded-md border p-2.5 text-left transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none enabled:hover:bg-muted disabled:opacity-60',
                  shown === stage.n ? 'border-primary/60 bg-muted' : 'bg-card')}>
                <span className="flex items-center gap-1.5 text-[12px] text-muted-foreground"><StageIcon stage={stage} />Stage {stage.n}</span>
                <span className="line-clamp-1 font-medium">{stage.title || `Stage ${stage.n}`}</span>
                <span className="flex h-1 overflow-hidden rounded-full bg-border" aria-hidden="true">
                  <span className={cn('h-full', stage.state === 'closed' ? 'bg-positive' : 'bg-primary')} style={{ width: `${total ? Math.round((100 * merged) / total) : 0}%` }} />
                </span>
                <span className="text-[12px] text-muted-foreground">{line}</span>
              </button>
            </li>
          )
        })}
      </ol>
    </div>
  )
}

/** The whole team's work in one stage, in four columns, each card with who is on it right now. */
export function BoardView({ project }: { project: Project }) {
  const { open } = useApp()
  const [shown, show] = useState(project.stage)
  const tasks = project.tasks.filter((task) => task.stage === shown)
  return (
    <div>
      <StageStrip project={project} shown={shown} show={show} />
      {(project.problems ?? []).map((problem) => <p key={problem} className="px-4 pt-3 text-[12px] text-warning md:px-6">{problem}</p>)}
      {shown === project.stage && <NeedsYou project={project} />}
      <SectionTitle count={tasks.length}>Stage {shown}: tasks</SectionTitle>
      <div className="grid gap-3 px-4 md:px-6 lg:grid-cols-4">
        {COLUMNS.map((name, index) => {
          const cards = tasks.filter((task) => column(task) === index)
          return (
            <section key={name} aria-label={name} className="min-w-0 rounded-lg border bg-card/40 p-2">
              <h3 className="flex items-center justify-between px-1.5 pt-1 pb-2 text-[12px] font-medium"><span>{name}</span><span className="font-normal text-muted-foreground">{cards.length}</span></h3>
              <div className="space-y-1.5">
                {cards.map((task) => {
                  const role = project.roles.find((candidate) => candidate.task === task.id && candidate.state !== 'ended')
                  return (
                    <button key={task.id} type="button" onClick={() => open({ kind: 'task', project: project.label, id: task.id })}
                      className={cn('block w-full rounded-md border bg-card p-2.5 text-left transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none', task.blocked && 'border-danger/50')}>
                      <span className="flex items-center justify-between gap-2"><Mono className="text-muted-foreground">{task.id}</Mono>{task.pr && <span className="text-[12px] text-muted-foreground">#{task.pr}</span>}</span>
                      <span className="mt-0.5 block font-medium">{task.title}</span>
                      <span className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]">
                        <span className="inline-flex items-center gap-1.5 text-muted-foreground capitalize"><RoleBadge role={task.owner} size="sm" />{task.owner}</span>
                        {role ? <SessionMark role={role} /> : task.step < 4 && <span className="text-muted-foreground">No session on it</span>}
                      </span>
                      {(task.blocked || task.checks || task.holder) && (
                        <span className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]">
                          {task.blocked && <TaskState task={task} />}
                          {task.holder && task.step < 4 && <span className="text-muted-foreground">Round {task.round}, the {task.holder} holds</span>}
                          {task.step < 4 && <Checks checks={task.checks} />}
                        </span>
                      )}
                    </button>
                  )
                })}
                {!cards.length && <p className="px-1.5 py-2 text-[12px] text-muted-foreground">None</p>}
              </div>
            </section>
          )
        })}
      </div>
    </div>
  )
}

export function RolesView({ project }: { project: Project }) {
  const { open } = useApp()
  if (!project.roles.length) {
    return (
      <Empty title="No session of this project has been seen">
        {project.turnedOn === false ? 'The status tool is not turned on for this project.' : 'A session is recorded from its next start; one that was already running sends nothing.'}
      </Empty>
    )
  }
  return (
    <div>
      <NeedsYou project={project} />
      <SectionTitle count={project.roles.length}>Roles</SectionTitle>
      <div className="border-t">
        {project.roles.map((role) => {
          const task = project.tasks.find((candidate) => candidate.id === role.task)
          return (
            <button key={role.role} type="button" className={cn(ROW, 'grid grid-cols-[auto_minmax(0,1fr)_auto] gap-x-3 gap-y-1 py-2.5 lg:grid-cols-[auto_170px_minmax(0,1.1fr)_minmax(0,1.3fr)_auto]')}
              onClick={() => open({ kind: 'role', project: project.label, id: role.role })}>
              <RoleBadge role={role.role} state={role.state} />
              <span className="min-w-0">
                <span className="block truncate text-[14px] font-medium capitalize">{role.role}</span>
                <SessionMark role={role} className="text-[12px]" />
              </span>
              <ChevronRight className="size-4 text-muted-foreground lg:order-last" aria-hidden="true" />
              <span className="col-span-3 min-w-0 pl-10 lg:col-span-1 lg:pl-0">
                {task ? (
                  <>
                    <span className="flex items-center gap-2"><Mono className="text-muted-foreground">{task.id}</Mono><span className="truncate">{task.title}</span></span>
                    <span className="mt-0.5 flex flex-wrap items-center gap-x-3 text-[12px]">
                      <TaskState task={task} />
                      {task.pr && <span className="text-muted-foreground">#{task.pr}</span>}
                      <Checks checks={task.checks} />
                    </span>
                  </>
                ) : <span className="text-muted-foreground">The records</span>}
              </span>
              <span className="col-span-3 line-clamp-2 min-w-0 pl-10 text-muted-foreground lg:col-span-1 lg:pl-0">{role.last[role.last.length - 1]}</span>
            </button>
          )
        })}
      </div>
    </div>
  )
}

/** Every project on one screen: how far its plan is, and what its sessions are doing. */
export function OverviewView() {
  const { projects, go } = useApp()
  const { unreadable } = useApp()
  if (!projects.length && !unreadable.length) return <Empty title="No project is on the list yet">Turn the tool on for a project, in the team’s repository: <Mono>python -m status.server add &lt;project folder&gt;</Mono></Empty>
  return (
    <div className="border-t">
      {unreadable.map((project) => (
        <div key={project.label} className="border-b px-4 py-3 md:px-6">
          <p className="text-[14px] font-medium">{project.label}</p>
          <p className="text-danger">This project could not be read: {project.error}</p>
        </div>
      ))}
      {projects.map((project) => {
        const live = project.roles.filter((role) => role.state !== 'ended')
        const working = live.filter((role) => role.state === 'working').length
        const asking = live.filter((role) => role.state === 'waiting').length
        const now = project.stages.find((stage) => stage.n === project.stage)
        const counts = now ? stageCounts(project, now) : { total: 0, merged: 0, dropped: 0 }
        return (
          <button key={project.label} type="button" onClick={() => go({ view: 'project', project: project.label, tab: 'board' })}
            className={cn(ROW, 'grid grid-cols-[minmax(0,1fr)_auto] gap-x-6 gap-y-2 py-3 lg:grid-cols-[220px_minmax(0,1fr)_200px_auto]')}>
            <span className="min-w-0">
              <span className="flex items-center gap-2 text-[14px] font-medium"><FolderGit2 className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" /><span className="truncate">{project.label}</span></span>
              <span className="text-[12px] text-muted-foreground">Team {project.team}</span>
            </span>
            <ChevronRight className="size-4 text-muted-foreground lg:order-last" aria-hidden="true" />
            <span className="col-span-2 min-w-0 lg:col-span-1">
              <span className="flex gap-1" role="img" aria-label={`Stage ${project.stage} of ${project.stages.length}`}>
                {project.stages.map((stage) => <span key={stage.n} className={cn('h-1.5 flex-1 rounded-full', stage.state === 'closed' && 'bg-positive', stage.state === 'open' && 'bg-primary', stage.state === 'ahead' && 'bg-border')} />)}
              </span>
              <span className="mt-1.5 block truncate"><span className="font-medium">Stage {project.stage} of {project.stages.length}</span> <span className="text-muted-foreground">{now?.title ? `· ${now.title} ` : ''}· {counts.merged} of {counts.total} tasks merged</span></span>
            </span>
            <span className="col-span-2 flex flex-wrap gap-x-3 text-[12px] lg:col-span-1">
              {asking > 0 && <span className="font-medium text-warning">{asking} need you</span>}
              <span className="text-muted-foreground">{working} working</span>
              <span className="text-muted-foreground">{live.length - working - asking} idle</span>
              {project.waiting.length > asking && <span className="font-medium text-warning">{project.waiting.length - asking} to merge or approve</span>}
            </span>
          </button>
        )
      })}
    </div>
  )
}

export function ActivityView({ project }: { project: Project }) {
  const { open } = useApp()
  const groups = [
    { name: 'Today', items: project.events.filter((event) => event.ago < 1440) },
    { name: 'Earlier', items: project.events.filter((event) => event.ago >= 1440) },
  ].filter((group) => group.items.length)
  return (
    <div>
      {groups.map((group) => (
        <section key={group.name}>
          <SectionTitle>{group.name}</SectionTitle>
          <ol className="border-t">
            {group.items.map((event, index) => (
              <li key={index} className="flex min-h-10 items-center gap-3 border-b px-4 py-1.5 md:px-6">
                <span className="w-8 shrink-0 text-right text-[12px] text-muted-foreground">{ago(event.ago)}</span>
                {event.role && <RoleBadge role={event.role} size="sm" />}
                <span className="min-w-0 flex-1">
                  <span className="font-medium capitalize">{event.role}</span> <span className="text-muted-foreground">{event.text}</span>
                </span>
                {event.task && (
                  <button type="button" className="shrink-0 rounded-sm text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                    onClick={() => open({ kind: 'task', project: project.label, id: event.task! })}><Mono>{event.task}</Mono></button>
                )}
              </li>
            ))}
          </ol>
        </section>
      ))}
    </div>
  )
}
