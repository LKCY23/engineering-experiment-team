import { GitBranch } from 'lucide-react'
import type { ReactNode } from 'react'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { ago } from './model'
import type { Happening, Project, Role, Task } from './model'
import { Checks, Mono, RoleBadge, SessionMark, TaskPath, TaskState } from './parts'
import { useApp } from './state'
import { CopyButton, PullRequestLink } from './views'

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
  if (!events.length) return <p className="text-muted-foreground">Nothing yet.</p>
  return (
    <ol className="space-y-1.5">
      {events.slice(0, 5).map((event, index) => (
        <li key={index} className="flex gap-3">
          <span className="w-8 shrink-0 text-right text-[12px] text-muted-foreground">{ago(event.ago)}</span>
          <span><span className="capitalize">{event.role}</span> <span className="text-muted-foreground">{event.text}</span></span>
        </li>
      ))}
    </ol>
  )
}

function TaskFacts({ task }: { task: Task }) {
  return (
    <>
      <TaskPath task={task} labelled />
      <div className="mt-4">
        <Facts rows={[
          ['State', <TaskState task={task} />],
          ...(task.blocked ? [['Blocked by', task.blocked] as [string, ReactNode]] : []),
          ['Owner', <span className="capitalize">{task.owner}</span>],
          ...(task.holder ? [['Holds the branch', <span>The {task.holder}, review round {task.round}</span>] as [string, ReactNode]] : []),
          ...(task.branch ? [['Branch', <span className="inline-flex items-center gap-1"><GitBranch className="size-3 text-muted-foreground" aria-hidden="true" /><Mono>{task.branch}</Mono></span>] as [string, ReactNode]] : []),
          ...(task.pushAgo !== undefined ? [['Last push', `${ago(task.pushAgo)} ago`] as [string, ReactNode]] : []),
          ...(task.checks ? [['Checks', <Checks checks={task.checks} />] as [string, ReactNode]] : []),
        ]} />
      </div>
      {task.pr && <div className="mt-4"><PullRequestLink number={task.pr} url={task.prUrl} /></div>}
    </>
  )
}

function RolePanel({ project, role }: { project: Project; role: Role }) {
  const task = project.tasks.find((candidate) => candidate.id === role.task)
  return (
    <>
      <SheetHeader className="px-5 pt-5 pb-4">
        <div className="flex items-center gap-3">
          <RoleBadge role={role.role} state={role.state} />
          <div className="min-w-0">
            <SheetTitle className="text-[16px] capitalize">{role.role}</SheetTitle>
            <SheetDescription asChild><div className="text-[13px]"><SessionMark role={role} />{role.waitingFor && <span className="text-muted-foreground"> · {role.waitingFor}</span>}</div></SheetDescription>
          </div>
        </div>
      </SheetHeader>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <Block title={`Its last message · ${ago(role.ago)} ago`}>
          <div className="max-w-[70ch] space-y-3 text-[14px] leading-relaxed">{role.last.map((paragraph, index) => <p key={index}>{paragraph}</p>)}</div>
          <p className="mt-3 text-[12px] text-muted-foreground">Only the newest message is kept here. The rest of the conversation is in the session.</p>
        </Block>
        <Block title="Where to answer">
          <p className="mb-2">The session “{role.session}”, in the Claude app.</p>
          <CopyButton text={role.session} label="Copy session name" />
        </Block>
        {task && (
          <Block title="Its task">
            <p className="mb-3 flex items-center gap-2 text-[14px]"><Mono className="text-muted-foreground">{task.id}</Mono><span className="font-medium">{task.title}</span></p>
            <TaskFacts task={task} />
          </Block>
        )}
        <Block title="Workers">
          {role.workers.length ? role.workers.map((worker) => (
            <p key={worker.id} className="flex flex-wrap items-center gap-2"><span>One writing worker, {worker.ended ? 'ended' : 'running'}</span><Mono className="text-muted-foreground">{worker.branch}</Mono></p>
          )) : <p className="text-muted-foreground">None.</p>}
        </Block>
        <Block title="Recent activity"><Recent events={project.events.filter((event) => event.role === role.role)} /></Block>
      </div>
    </>
  )
}

function TaskPanel({ project, task }: { project: Project; task: Task }) {
  const { open } = useApp()
  const holder = project.roles.find((role) => role.task === task.id && role.state !== 'ended')
  return (
    <>
      <SheetHeader className="px-5 pt-5 pb-4">
        <SheetDescription asChild><div><Mono className="text-muted-foreground">{task.id}</Mono> <span className="text-muted-foreground capitalize">· {task.kind}</span></div></SheetDescription>
        <SheetTitle className="text-[16px]">{task.title}</SheetTitle>
      </SheetHeader>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <Block title="Where it is"><TaskFacts task={task} /></Block>
        {holder && (
          <Block title="Who is on it now">
            <button type="button" className="flex w-full items-center gap-3 rounded-md border p-2.5 text-left transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              onClick={() => open({ kind: 'role', project: project.label, id: holder.role })}>
              <RoleBadge role={holder.role} state={holder.state} />
              <span className="min-w-0 flex-1"><span className="block font-medium capitalize">{holder.role}</span><SessionMark role={holder} className="text-[12px]" /></span>
            </button>
          </Block>
        )}
        <Block title="Recent activity"><Recent events={project.events.filter((event) => event.task === task.id)} /></Block>
      </div>
    </>
  )
}

/** A role or a task opens beside the list, and Escape closes it. */
export function SidePanel() {
  const { panel, open, projects } = useApp()
  const project = panel && projects.find((candidate) => candidate.label === panel.project)
  const role = panel?.kind === 'role' && project ? project.roles.find((candidate) => candidate.role === panel.id) : undefined
  const task = panel?.kind === 'task' && project ? project.tasks.find((candidate) => candidate.id === panel.id) : undefined
  return (
    <Sheet open={Boolean(project && (role || task))} onOpenChange={(now) => { if (!now) open(null) }}>
      <SheetContent className="w-full gap-0 p-0 sm:max-w-[460px]">
        {project && role && <RolePanel project={project} role={role} />}
        {project && task && <TaskPanel project={project} task={task} />}
      </SheetContent>
    </Sheet>
  )
}
