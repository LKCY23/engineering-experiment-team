import { ArrowUpRight, Bot, Check, ChevronRight, Circle, CircleCheck, CircleDot, Clock, Copy, FileDiff, FolderGit2, GitMerge, GitPullRequest, MessageSquare, Plus, SlidersHorizontal, UserCheck, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { InlineAskBar } from './conversation'
import { column } from './model'
import type { Project, Stage, Waiting } from './model'
import { Checks, Mono, PrCheckPill, ReservedPill, RoleBadge, SectionTitle, SessionMark, TaskState, WaitingIcon } from './parts'
import { ConfirmMergeDialog } from './pr-sheet'
import { useApp, useWords } from './state'
import { happened, span, waitingTitle, waitingWhere } from './words'

const ROW = 'flex w-full items-center gap-3 border-b px-4 text-left transition-colors hover:bg-muted focus-visible:bg-muted focus-visible:outline-none md:px-6'

export function CopyButton({ text, label }: { text: string; label: string }) {
  const words = useWords()
  const [copied, setCopied] = useState(false)
  return (
    <Button variant="outline" size="sm" className="max-md:h-10 max-md:px-3" onClick={() => {
      try { void navigator.clipboard?.writeText(text) } catch { /* a preview without a clipboard */ }
      setCopied(true); window.setTimeout(() => setCopied(false), 1600)
    }}>
      {copied ? <Check data-icon="inline-start" aria-hidden="true" /> : <Copy data-icon="inline-start" aria-hidden="true" />}
      {copied ? words.copied : label}
    </Button>
  )
}

export function PullRequestLink({ number, url, size = 'sm' }: { number: number; url?: string; size?: 'sm' | 'xs' }) {
  const words = useWords()
  // Sample data has no address to go to; a real pull request opens on GitHub, in a tab of its own.
  return (
    <Button asChild variant="outline" size={size} className="max-md:h-10 max-md:px-3">
      <a href={url ?? `#pull-request-${number}`} target={url ? '_blank' : undefined} rel="noreferrer" onClick={(event) => { if (!url) event.preventDefault() }}>
        <GitPullRequest data-icon="inline-start" aria-hidden="true" />
        {words.openPull(number)}
        <ArrowUpRight data-icon="inline-end" aria-hidden="true" />
      </a>
    </Button>
  )
}

function WaitingRow({ item, project, compact = false }: { item: Waiting; project: Project; compact?: boolean }) {
  const { open, mergePr, approveDelegation, resolveApproval, canWrite, words } = useApp()
  const [confirmOpen, setConfirmOpen] = useState(false)
  const role = project.roles.find((candidate) => candidate.role === item.role)
  const pull = item.pr ? project.pulls?.[item.pr] : undefined
  const checks = item.prChecks ?? pull?.checks
  const reserved = item.reserved ?? pull?.reserved ?? []
  const headOid = item.headOid ?? pull?.headOid ?? 'HEAD'
  const btnSize = compact ? 'xs' : 'sm'

  const openTarget = () => {
    if (item.pr) { open({ kind: 'pr', project: project.label, pr: item.pr }); return }
    if (role && item.asks) { open({ kind: 'role', project: project.label, id: role.role, tab: 'conversation' }); return }
    if (item.task) { open({ kind: 'task', project: project.label, id: item.task }); return }
    if (role) open({ kind: 'role', project: project.label, id: role.role, tab: 'conversation' })
  }

  return (
    <div className={cn('border-b px-4 md:px-6', compact ? 'py-2' : 'py-3')}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 md:flex-nowrap">
        <button type="button" className="flex min-w-0 flex-1 items-center gap-3 rounded-sm text-left focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none" onClick={openTarget}>
          <WaitingIcon kind={item.kind} />
          <span className="min-w-0 flex-1">
            <span className={cn('font-medium', compact ? 'block truncate text-[13px]' : 'line-clamp-2 text-[14px] md:line-clamp-1')}>{waitingTitle(words, item)}</span>
            <span className="block truncate text-[12px] text-muted-foreground">
              <span className="text-warning">{words.waitingKind[item.kind]}</span> · {waitingWhere(words, item)}
              {item.task && <> · <Mono>{item.task}</Mono></>}
              {item.pr && <> · <Mono>#{item.pr}</Mono></>}
              {compact && reserved.length > 0 && <> · <Mono className="text-warning">{reserved.join(', ')}</Mono></>}
              {compact && item.asks?.command && <> · <Mono>{item.asks.command}</Mono></>}
              {compact && item.asks?.questions?.[0]?.question && <> · {item.asks.questions[0].question}</>}
              {compact && item.delegation && <> · {item.delegation.bounds}</>}
            </span>
          </span>
          <span className="shrink-0 text-[12px] text-muted-foreground tabular-nums">{span(words, item.ago)}</span>
        </button>

        <span className="flex w-full shrink-0 flex-wrap items-center gap-1.5 pl-7 md:w-auto md:pl-0">
          {compact && item.asks?.what === 'permission' && (
            <>
              <Button size={btnSize} disabled={!canWrite} className="max-md:h-9" onClick={() => resolveApproval(project.label, item.id, item.role, 'allow')}>
                <Check data-icon="inline-start" aria-hidden="true" />{words.allowOnce}
              </Button>
              <Button size={btnSize} variant="ghost" disabled={!canWrite} className="text-danger hover:text-danger max-md:h-9" onClick={() => resolveApproval(project.label, item.id, item.role, 'deny')}>
                <X data-icon="inline-start" aria-hidden="true" />{words.deny}
              </Button>
            </>
          )}
          {compact && item.asks?.what === 'answer' && role && (
            <Button size={btnSize} variant="outline" className="max-md:h-9" onClick={() => open({ kind: 'role', project: project.label, id: role.role, tab: 'conversation' })}>
              <MessageSquare data-icon="inline-start" aria-hidden="true" />{words.answerInSession}
            </Button>
          )}
          {item.pr && (
            <Button size={btnSize} variant="outline" className={compact ? 'max-md:h-9' : 'max-md:h-10'} onClick={() => open({ kind: 'pr', project: project.label, pr: item.pr! })}>
              <FileDiff data-icon="inline-start" aria-hidden="true" />{words.inspectDiff}
            </Button>
          )}
          {item.pr && (
            <Button size={btnSize} disabled={!canWrite} className={compact ? 'max-md:h-9' : 'max-md:h-10'}
              onClick={() => {
                if (!item.headOid && !pull?.headOid) { open({ kind: 'pr', project: project.label, pr: item.pr! }); return }
                if (reserved.length > 0) setConfirmOpen(true); else mergePr(project.label, item.pr!, headOid, false)
              }}>
              <GitMerge data-icon="inline-start" aria-hidden="true" />{words.mergePull(item.pr)}
            </Button>
          )}
          {!compact && item.pr && item.url && <PullRequestLink number={item.pr} url={item.url} />}
          {item.delegation && (
            <Button size={btnSize} disabled={!canWrite} className={compact ? 'max-md:h-9' : 'max-md:h-10'}
              onClick={() => approveDelegation(project.label, item.id, item.delegation!.id)}>
              <Check data-icon="inline-start" aria-hidden="true" />{words.approveDelegation(item.delegation.id)}
            </Button>
          )}
          {!item.pr && !item.delegation && !item.asks && role && <CopyButton text={role.session} label={words.copySession} />}
        </span>
      </div>

      {/* Expanded details shown in full Inbox view only */}
      {!compact && item.pr && (checks?.length || reserved.length > 0) && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5 pl-7">
          {checks?.map((check) => <PrCheckPill key={check.name} check={check} />)}
          {reserved.map((cls) => <ReservedPill key={cls} cls={cls} />)}
        </div>
      )}

      {!compact && item.delegation && (
        <p className="mt-1.5 pl-7 text-[12px] text-muted-foreground">
          {words.delegationBounds}: {item.delegation.bounds}
        </p>
      )}

      {!compact && item.asks && (
        <div className="mt-2.5 pl-7">
          <InlineAskBar compact project={project.label} waitingId={item.id} roleName={item.role} asks={item.asks} />
        </div>
      )}

      {item.pr && (
        <ConfirmMergeDialog
          open={confirmOpen}
          onOpenChange={setConfirmOpen}
          prNumber={item.pr}
          title={item.title}
          headOid={headOid}
          reserved={reserved}
          onConfirm={() => mergePr(project.label, item.pr!, headOid, true)}
        />
      )}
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
  const { go, words } = useApp()
  return (
    <Empty title={words.unknownProject(label)}>
      {words.unknownProjectMore}{' '}
      <button type="button" className="underline underline-offset-2 hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring" onClick={() => go({ view: 'overview' })}>{words.seeAll}</button>
    </Empty>
  )
}

function NoProject() {
  const words = useWords()
  return <Empty title={words.noProject}>{words.noProjectMore} <Mono>python -m status.server add {words.projectFolder}</Mono></Empty>
}

export function InboxView() {
  const { projects, waiting, go, words } = useApp()
  if (!projects.length) return <NoProject />
  const working = projects.flatMap((project) => project.roles).filter((role) => role.state === 'working').length
  if (!waiting) {
    return <Empty title={words.nothingNeedsYou}>{words.nothingNeedsYouMore(working)}</Empty>
  }
  return (
    <div>
      {projects.filter((project) => project.waiting.length).map((project) => (
        <section key={project.label} aria-label={project.label}>
          <div className="flex items-center gap-2 px-4 pt-5 pb-2 md:px-6">
            <FolderGit2 className="size-3.5 text-muted-foreground" aria-hidden="true" />
            <button type="button" className="inline-flex items-center rounded-sm text-[12px] font-medium hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:min-h-10"
              onClick={() => go({ view: 'project', project: project.label, tab: 'board' })}>{project.label}</button>
            <span className="text-[12px] text-muted-foreground tabular-nums">{words.stage(project.stage)} · {project.waiting.length}</span>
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
  const words = useWords()
  if (!project.waiting.length) return null
  return (
    <>
      <SectionTitle count={project.waiting.length}>{words.needsYou}</SectionTitle>
      <div className="border-t">{project.waiting.map((item) => <WaitingRow key={item.id} item={item} project={project} compact />)}</div>
    </>
  )
}

/** Interactive project control bar: mode capsule, standing allow-reserved indicator, worker limit and + New session. */
function ProjectControlBar({ project }: { project: Project }) {
  const { setModeDialog, setNewSessionDialog, canWrite, words } = useApp()
  const mode = project.mode
  const autopilot = Boolean(mode?.autopilot)
  const allowed = mode?.allowedReserved ?? []
  const limit = mode?.workerLimit ?? 2
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5 md:px-6">
      <div className="flex flex-wrap items-center gap-1.5">
        <button type="button" onClick={() => setModeDialog(project.label)}
          className={cn('inline-flex h-7 items-center gap-1.5 rounded-md border px-2.5 text-[12px] font-medium transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:h-9',
            autopilot ? 'border-primary/50 bg-primary/10 text-primary' : 'bg-card text-foreground')}>
          {autopilot ? <Bot className="size-3.5" aria-hidden="true" /> : <UserCheck className="size-3.5 text-muted-foreground" aria-hidden="true" />}
          <span>{autopilot ? words.autopilotMode : words.manualMode}</span>
          {autopilot && mode?.since !== undefined && <span className="font-normal text-muted-foreground tabular-nums">· {span(words, mode.since)}</span>}
          <SlidersHorizontal className="ml-0.5 size-3 text-muted-foreground" aria-hidden="true" />
        </button>
        {allowed.length > 0 && (
          <button type="button" onClick={() => setModeDialog(project.label)}
            className="inline-flex h-7 items-center gap-1 rounded-md border bg-card px-2 text-[11px] text-muted-foreground transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:h-9">
            {words.allowedReservedCount(allowed)}
          </button>
        )}
        <button type="button" onClick={() => setModeDialog(project.label)}
          className="inline-flex h-7 items-center rounded-md border bg-card px-2 text-[11px] text-muted-foreground tabular-nums transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:h-9">
          {words.workerCount(limit)}
        </button>
      </div>
      <Button size="sm" variant="outline" disabled={!canWrite} className="max-md:h-9" onClick={() => setNewSessionDialog(project.label)}>
        <Plus data-icon="inline-start" aria-hidden="true" />{words.newSession}
      </Button>
    </div>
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
  const words = useWords()
  const closed = project.stages.filter((stage) => stage.state === 'closed').length
  const current = useRef<HTMLLIElement>(null)
  // On a narrow screen the strip scrolls sideways: begin at the stage that is shown, not at stage 1.
  useEffect(() => { current.current?.scrollIntoView({ block: 'nearest', inline: 'center' }) }, [])
  return (
    <div className="px-4 pt-4 md:px-6">
      <p className="mb-2 text-[12px] text-muted-foreground tabular-nums">{words.plan(closed, project.stages.length)}</p>
      <ol className="flex gap-1.5 overflow-x-auto pb-1 [scrollbar-width:none]">
        {project.stages.map((stage) => {
          const { total, merged, dropped } = stageCounts(project, stage)
          const line = (stage.state === 'ahead' ? words.stageAhead : stage.state === 'closed' ? words.stageClosed(merged) : words.tasksMerged(merged, total))
            + (dropped ? words.dropped(dropped) : '')
          return (
            <li key={stage.n} ref={shown === stage.n ? current : undefined} className="min-w-44 flex-1">
              <button type="button" aria-pressed={shown === stage.n} disabled={stage.state === 'ahead'} onClick={() => show(stage.n)}
                className={cn('flex h-full w-full flex-col gap-1 rounded-md border p-2.5 text-left transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none enabled:hover:bg-muted disabled:opacity-60',
                  shown === stage.n ? 'border-primary/60 bg-muted' : 'bg-card')}>
                <span className="flex items-center gap-1.5 text-[12px] text-muted-foreground"><StageIcon stage={stage} />{words.stage(stage.n)}</span>
                <span className="line-clamp-1 font-medium">{stage.title || words.stage(stage.n)}</span>
                <span className="flex h-1 overflow-hidden rounded-full bg-border" aria-hidden="true">
                  <span className={cn('h-full', stage.state === 'closed' ? 'bg-positive' : 'bg-primary')} style={{ width: `${total ? Math.round((100 * merged) / total) : 0}%` }} />
                </span>
                <span className="text-[12px] text-muted-foreground tabular-nums">{line}</span>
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
  const { open, words } = useApp()
  const [shown, show] = useState(project.stage)
  const tasks = project.tasks.filter((task) => task.stage === shown)
  return (
    <div>
      <ProjectControlBar project={project} />
      <StageStrip project={project} shown={shown} show={show} />
      {project.mode?.autopilot && (
        <p className="px-4 pt-3 text-[12px] font-medium md:px-6">
          {words.autopilot(span(words, project.mode.since), project.mode.end ? (Number.isNaN(Date.parse(project.mode.end)) ? project.mode.end : new Date(project.mode.end).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })) : null, project.mode.stage ?? null)}
        </p>
      )}
      {(project.problems ?? []).map((problem) => <p key={problem.text} className="px-4 pt-3 text-[12px] text-warning md:px-6">{problem.code === 'github' ? words.noGitHub : problem.text}</p>)}
      {shown === project.stage && <NeedsYou project={project} />}
      <SectionTitle count={tasks.length}>{words.stageTasks(shown)}</SectionTitle>
      <div className="grid gap-3 px-4 md:px-6 lg:grid-cols-4">
        {words.columns.map((name, index) => {
          const cards = tasks.filter((task) => column(task) === index)
          return (
            <section key={name} aria-label={name} className="min-w-0 rounded-lg border bg-card/40 p-2">
              <h3 className="flex items-center justify-between px-1.5 pt-1 pb-2 text-[12px] font-medium"><span>{name}</span><span className="font-normal text-muted-foreground tabular-nums">{cards.length}</span></h3>
              <div className="space-y-1.5">
                {cards.map((task) => {
                  const role = project.roles.find((candidate) => candidate.task === task.id && candidate.state !== 'ended')
                  return (
                    <button key={task.id} type="button" onClick={() => open({ kind: 'task', project: project.label, id: task.id })}
                      className={cn('block w-full rounded-md border bg-card p-2.5 text-left transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none', task.blocked && 'border-danger/50')}>
                      <span className="flex items-center justify-between gap-2"><Mono className="text-muted-foreground">{task.id}</Mono>{task.pr && <span className="text-[12px] text-muted-foreground tabular-nums">#{task.pr}</span>}</span>
                      <span className="mt-0.5 block font-medium">{task.title}</span>
                      <span className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]">
                        <span className="inline-flex items-center gap-1.5 text-muted-foreground"><RoleBadge role={task.owner} size="sm" />{words.role(task.owner)}</span>
                        {role ? <SessionMark role={role} /> : task.step < 4 && <span className="text-muted-foreground">{words.noSession}</span>}
                      </span>
                      {(task.blocked || task.checks || task.holder) && (
                        <span className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]">
                          {task.blocked && <TaskState task={task} />}
                          {task.holder && task.step < 4 && <span className="text-muted-foreground">{words.round(task.round, words.holder[task.holder])}</span>}
                          {task.step < 4 && <Checks checks={task.checks} />}
                        </span>
                      )}
                    </button>
                  )
                })}
                {!cards.length && <p className="px-1.5 py-2 text-[12px] text-muted-foreground">{words.none}</p>}
              </div>
            </section>
          )
        })}
      </div>
    </div>
  )
}

export function RolesView({ project }: { project: Project }) {
  const { open, words } = useApp()
  if (!project.roles.length) {
    return (
      <div>
        <ProjectControlBar project={project} />
        <Empty title={words.noRoles}>
          {project.turnedOn === false ? words.notTurnedOn : words.fromNextStart}
        </Empty>
      </div>
    )
  }
  return (
    <div>
      <ProjectControlBar project={project} />
      <SectionTitle count={project.roles.length}>{words.roles}</SectionTitle>
      <div className="border-t">
        {project.roles.map((role) => {
          const task = project.tasks.find((candidate) => candidate.id === role.task)
          const queued = role.queue?.length ?? 0
          return (
            <button key={role.role} type="button" className={cn(ROW, 'grid grid-cols-[auto_minmax(0,1fr)_auto] gap-x-3 gap-y-1 py-2.5 lg:grid-cols-[auto_190px_minmax(0,1.1fr)_minmax(0,1.3fr)_auto]')}
              onClick={() => open({ kind: 'role', project: project.label, id: role.role, tab: 'conversation' })}>
              <RoleBadge role={role.role} state={role.state} />
              <span className="min-w-0">
                <span className="block truncate text-[14px] font-medium">{words.role(role.role)}</span>
                <span className="flex flex-wrap items-center gap-x-2 text-[12px]">
                  <SessionMark role={role} />
                  {queued > 0 && (
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-warning tabular-nums">
                      <Clock className="size-3" aria-hidden="true" />{words.queuedCount(queued)}
                    </span>
                  )}
                </span>
              </span>
              <ChevronRight className="size-4 text-muted-foreground lg:order-last" aria-hidden="true" />
              <span className="col-span-3 min-w-0 pl-10 lg:col-span-1 lg:pl-0">
                {task ? (
                  <>
                    <span className="flex items-center gap-2"><Mono className="text-muted-foreground">{task.id}</Mono><span className="truncate">{role.title ?? task.title}</span></span>
                    <span className="mt-0.5 flex flex-wrap items-center gap-x-3 text-[12px]">
                      <TaskState task={task} />
                      {task.pr && <span className="text-muted-foreground tabular-nums">#{task.pr}</span>}
                      <Checks checks={task.checks} />
                    </span>
                  </>
                ) : <span className="text-muted-foreground">{words.theRecords}</span>}
              </span>
              <span className="col-span-3 line-clamp-2 min-w-0 pl-10 text-muted-foreground lg:col-span-1 lg:pl-0">
                {role.asks ? (
                  <>
                    <span className="font-medium text-warning">{words.asks(role.asks)}</span>
                    {role.asks.command && <> · <Mono>{role.asks.command}</Mono></>}
                    {role.asks.questions?.[0]?.question && <> · {role.asks.questions[0].question}</>}
                  </>
                ) : (role.last[role.last.length - 1] ?? words.saidNothing)}
              </span>
            </button>
          )
        })}
      </div>
    </div>
  )
}

/** Every project on one screen: how far its plan is, and what its sessions are doing. */
export function OverviewView() {
  const { projects, unreadable, go, words } = useApp()
  if (!projects.length && !unreadable.length) return <NoProject />
  return (
    <div className="border-t">
      {unreadable.map((project) => (
        <div key={project.label} className="border-b px-4 py-3 md:px-6">
          <p className="text-[14px] font-medium">{project.label}</p>
          <p className="text-danger">{words.unreadable(project.error)}</p>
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
              <span className="text-[12px] text-muted-foreground">{words.team(project.team)}</span>
            </span>
            <ChevronRight className="size-4 text-muted-foreground lg:order-last" aria-hidden="true" />
            <span className="col-span-2 min-w-0 lg:col-span-1">
              <span className="flex gap-1" role="img" aria-label={words.stageOf(project.stage, project.stages.length)}>
                {project.stages.map((stage) => <span key={stage.n} className={cn('h-1.5 flex-1 rounded-full', stage.state === 'closed' && 'bg-positive', stage.state === 'open' && 'bg-primary', stage.state === 'ahead' && 'bg-border')} />)}
              </span>
              <span className="mt-1.5 block truncate tabular-nums"><span className="font-medium">{words.stageOf(project.stage, project.stages.length)}</span> <span className="text-muted-foreground">{now?.title ? `· ${now.title} ` : ''}· {words.tasksMerged(counts.merged, counts.total)}</span></span>
            </span>
            <span className="col-span-2 flex flex-wrap gap-x-3 text-[12px] tabular-nums lg:col-span-1">
              {asking > 0 && <span className="font-medium text-warning">{words.needYou(asking)}</span>}
              <span className="text-muted-foreground">{words.working(working)}</span>
              <span className="text-muted-foreground">{words.idle(live.length - working - asking)}</span>
              {project.waiting.length > asking && <span className="font-medium text-warning">{words.toMerge(project.waiting.length - asking)}</span>}
            </span>
          </button>
        )
      })}
    </div>
  )
}

export function ActivityView({ project }: { project: Project }) {
  const { open, words } = useApp()
  const groups = [
    { name: words.today, items: project.events.filter((event) => event.ago < 1440) },
    { name: words.earlier, items: project.events.filter((event) => event.ago >= 1440) },
  ].filter((group) => group.items.length)
  return (
    <div>
      {groups.map((group) => (
        <section key={group.name}>
          <SectionTitle>{group.name}</SectionTitle>
          <ol className="border-t">
            {group.items.map((event, index) => (
              <li key={index} className="flex min-h-10 items-center gap-3 border-b px-4 py-1.5 md:px-6">
                <span className="w-12 shrink-0 text-right text-[12px] whitespace-nowrap text-muted-foreground tabular-nums">{span(words, event.ago)}</span>
                {event.role && <RoleBadge role={event.role} size="sm" />}
                <span className="min-w-0 flex-1">
                  {event.role && <span className="font-medium">{words.role(event.role)}</span>} <span className="text-muted-foreground">{happened(words, event)}</span>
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
