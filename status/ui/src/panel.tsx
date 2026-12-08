import { FileDiff, GitBranch, MessageSquare, PanelRight, Plus } from 'lucide-react'
import { useState } from 'react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { cn } from '@/lib/utils'
import { ConversationView } from './conversation'
import { matchesRoleTarget, roleKey } from './model'
import type { Happening, Project, Role, Task } from './model'
import { Checks, Mono, PrCheckPill, RoleBadge, SessionMark, TaskPath, TaskState } from './parts'
import { useApp, useWords } from './state'
import { CopyButton, PullRequestLink } from './views'
import { happened, since, span } from './words'

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t px-5 py-4">
      <h3 className="mb-2 text-[12px] font-medium text-muted-foreground">{title}</h3>
      {children}
    </section>
  )
}

function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[96px_minmax(0,1fr)] gap-x-3 gap-y-1.5">
      {rows.map(([name, value]) => (
        <div key={name} className="contents">
          <dt className="text-muted-foreground">{name}</dt>
          <dd className="min-w-0">{value}</dd>
        </div>
      ))}
    </dl>
  )
}

function Recent({ events }: { events: Happening[] }) {
  const words = useWords()
  if (!events.length) return <p className="text-muted-foreground">{words.nothingYet}</p>
  return (
    <ol className="space-y-1.5">
      {events.slice(0, 5).map((event, index) => (
        <li key={index} className="flex gap-3">
          <span className="w-12 shrink-0 text-right text-[12px] whitespace-nowrap text-muted-foreground tabular-nums">{span(words, event.ago)}</span>
          <span>{event.role && words.role(event.role)} <span className="text-muted-foreground">{happened(words, event)}</span></span>
        </li>
      ))}
    </ol>
  )
}

function TaskFacts({ project, task }: { project: Project; task: Task }) {
  const { open, words } = useApp()
  const pull = task.pr ? project.pulls?.[task.pr] : undefined
  const rows: [string, ReactNode][] = [
    [words.state, <TaskState key="state" task={task} />],
    ...(task.blocked ? [[words.blockedBy, task.blocked === true ? words.blockedOnBoard : task.blocked] as [string, ReactNode]] : []),
    [words.owner, words.role(task.owner)],
    ...(task.holder ? [[words.holdsBranch, words.holdsRound(words.holder[task.holder], task.round)] as [string, ReactNode]] : []),
    ...(task.branch ? [[words.branch, <span key="branch" className="inline-flex items-center gap-1"><GitBranch className="size-3 text-muted-foreground" aria-hidden="true" /><Mono>{task.branch}</Mono></span>] as [string, ReactNode]] : []),
    ...(task.pushAgo !== undefined ? [[words.lastPush, since(words, task.pushAgo)] as [string, ReactNode]] : []),
    ...(task.checks && !pull ? [[words.checksTitle, <Checks key="checks" checks={task.checks} />] as [string, ReactNode]] : []),
  ]
  return (
    <>
      <TaskPath task={task} labelled />
      <div className="mt-4"><Facts rows={rows} /></div>
      {pull && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {pull.checks.map((check) => <PrCheckPill key={check.name} check={check} />)}
        </div>
      )}
      {task.pr && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {pull && (
            <Button variant="outline" size="sm" className="max-md:h-10" onClick={() => open({ kind: 'pr', project: project.label, pr: task.pr! })}>
              <FileDiff data-icon="inline-start" aria-hidden="true" />{words.inspectDiff}
            </Button>
          )}
          <PullRequestLink number={task.pr} url={task.prUrl} />
        </div>
      )}
    </>
  )
}

function RolePanel({ project, role, initialTab = 'conversation' }: { project: Project; role: Role; initialTab?: 'conversation' | 'overview' }) {
  const words = useWords()
  const [tab, setTab] = useState<'conversation' | 'overview'>(initialTab)
  const asks = role.asks ? words.asks(role.asks) : role.waitingFor
  const task = project.tasks.find((candidate) => candidate.id === role.task)
  return (
    <>
      <SheetHeader className="border-b px-5 pt-5 pb-3">
        <div className="flex items-center gap-3 pr-6">
          <RoleBadge role={role.role} state={role.state} />
          <div className="min-w-0 flex-1">
            <SheetTitle className="truncate text-[16px]">{role.title ?? words.role(role.role)}</SheetTitle>
            <SheetDescription asChild>
              <div className="truncate text-[12px]">
                {role.title && <span className="text-muted-foreground">{words.role(role.role)} · </span>}
                <SessionMark role={role} />
                {asks && <span className="text-muted-foreground"> · {asks}</span>}
              </div>
            </SheetDescription>
          </div>
        </div>
        <div className="mt-3 flex items-center gap-1" role="tablist" aria-label={words.role(role.role)}>
          <button type="button" role="tab" aria-selected={tab === 'conversation'} onClick={() => setTab('conversation')}
            className={cn('inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 text-[12px] transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:h-10 max-md:px-3',
              tab === 'conversation' ? 'bg-muted font-medium text-foreground' : 'text-muted-foreground hover:bg-muted/60')}>
            <MessageSquare className="size-3.5" aria-hidden="true" />{words.conversationTab}
          </button>
          <button type="button" role="tab" aria-selected={tab === 'overview'} onClick={() => setTab('overview')}
            className={cn('inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 text-[12px] transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:h-10 max-md:px-3',
              tab === 'overview' ? 'bg-muted font-medium text-foreground' : 'text-muted-foreground hover:bg-muted/60')}>
            <PanelRight className="size-3.5" aria-hidden="true" />{words.overviewTab}
          </button>
        </div>
      </SheetHeader>

      {tab === 'conversation' ? (
        <ConversationView project={project} role={role} />
      ) : (
        <div className="min-h-0 flex-1 overflow-y-auto">
          <Block title={words.whereToAnswer}>
            <p className="mb-2">{words.sessionInApp(role.session)}</p>
            <CopyButton text={role.session} label={words.copySession} />
          </Block>
          {task && (
            <Block title={words.itsTask}>
              <p className="mb-3 flex items-center gap-2 text-[14px]"><Mono className="text-muted-foreground">{task.id}</Mono><span className="font-medium">{task.title}</span></p>
              <TaskFacts project={project} task={task} />
            </Block>
          )}
          <Block title={words.workers}>
            {role.workers.length ? role.workers.map((worker) => (
              <p key={worker.id} className="flex flex-wrap items-center gap-2"><span>{words.worker(worker.writes, worker.ended)}</span>{worker.branch ? <Mono className="text-muted-foreground">{worker.branch}</Mono> : <span className="text-muted-foreground">{words.noBranch}</span>}</p>
            )) : <p className="text-muted-foreground">{words.none}</p>}
          </Block>
          <Block title={words.recent}><Recent events={project.events.filter((event) => event.role === role.role)} /></Block>
        </div>
      )}
    </>
  )
}

function TaskPanel({ project, task }: { project: Project; task: Task }) {
  const { open, setNewSessionDialog, canWriteProject, words } = useApp()
  const canWrite = canWriteProject(project.label)
  const holders = project.roles.filter((role) => role.task === task.id && role.state !== 'ended')
  const coord = project.roles.find((role) => role.role === 'coordinator' && role.state !== 'ended')
    ?? project.roles.find((role) => role.role === 'coordinator')
  return (
    <>
      <SheetHeader className="px-5 pt-5 pb-4">
        <SheetDescription asChild><div><Mono className="text-muted-foreground">{task.id}</Mono> <span className="text-muted-foreground">· {words.kind(task.kind)}</span></div></SheetDescription>
        <SheetTitle className="text-[16px]">{task.title}</SheetTitle>
      </SheetHeader>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <Block title={words.whereItIs}><TaskFacts project={project} task={task} /></Block>
        <Block title={words.whoIsOnIt}>
          <div className="space-y-2">
            {holders.map((holder) => (
              <button
                key={roleKey(holder)}
                type="button"
                className="flex min-h-11 w-full items-center gap-3 rounded-md border p-2.5 text-left transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                onClick={() => open({ kind: 'role', project: project.label, id: roleKey(holder), tab: 'conversation' })}
              >
                <RoleBadge role={holder.role} state={holder.state} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{holder.title ?? words.role(holder.role)}</span>
                  <SessionMark role={holder} className="text-[12px]" />
                </span>
                <span className="inline-flex shrink-0 items-center gap-1 rounded-md border bg-secondary/60 px-2 py-1 text-[11px] font-medium text-foreground">
                  <MessageSquare className="size-3" aria-hidden="true" />
                  <span>{words.messageRole}</span>
                </span>
              </button>
            ))}
            <div className="flex flex-wrap items-center gap-2 pt-0.5">
              {coord && (
                <Button
                  size="sm"
                  variant="outline"
                  className="max-md:h-10"
                  onClick={() => open({ kind: 'role', project: project.label, id: roleKey(coord), tab: 'conversation' })}
                >
                  <MessageSquare data-icon="inline-start" aria-hidden="true" />
                  {words.openCoordinatorChat}
                </Button>
              )}
              {canWrite && task.step < 4 && (
                <Button
                  size="sm"
                  variant="outline"
                  className="max-md:h-10"
                  onClick={() => {
                    open(null)
                    setNewSessionDialog({ project: project.label, role: task.owner.toLowerCase(), taskId: task.id })
                  }}
                >
                  <Plus data-icon="inline-start" aria-hidden="true" />
                  {words.startTaskSession}
                </Button>
              )}
            </div>
          </div>
        </Block>
        <Block title={words.recent}><Recent events={project.events.filter((event) => event.task === task.id)} /></Block>
      </div>
    </>
  )
}

/** A role or a task opens beside the list, and Escape closes it. */
export function SidePanel() {
  const { panel, open, projects } = useApp()
  const project = panel && panel.kind !== 'pr' ? projects.find((candidate) => candidate.label === panel.project) : undefined
  const role = panel?.kind === 'role' && project ? project.roles.find((candidate) => matchesRoleTarget(candidate, panel.id)) : undefined
  const task = panel?.kind === 'task' && project ? project.tasks.find((candidate) => candidate.id === panel.id) : undefined
  const isRole = Boolean(project && role)
  return (
    <Sheet open={Boolean(project && (role || task))} onOpenChange={(now) => { if (!now) open(null) }}>
      <SheetContent className={cn('gap-0 p-0 data-[side=right]:w-full', isRole ? 'data-[side=right]:sm:max-w-[600px]' : 'data-[side=right]:sm:max-w-[480px]')}>
        {project && role && <RolePanel key={`${project.label}:${roleKey(role)}`} project={project} role={role} initialTab={panel?.kind === 'role' ? panel.tab : 'conversation'} />}
        {project && task && <TaskPanel project={project} task={task} />}
      </SheetContent>
    </Sheet>
  )
}
