import { Archive, ArchiveRestore, ArrowRight, ArrowUpRight, Bot, Check, ChevronDown, ChevronRight, Circle, CircleCheck, CircleDot, Clock, Copy, FileDiff, FolderGit2, GitMerge, GitPullRequest, Laptop, MessageSquare, Plus, Server, SlidersHorizontal, UserCheck, WifiOff, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { InlineAskBar } from './conversation'
import { column, projectTitle, roleKey } from './model'
import type { MachineNode, Project, Stage, Waiting } from './model'
import { Checks, Mono, PrCheckPill, ReservedPill, RoleBadge, SectionTitle, SessionMark, TaskState, WaitingIcon } from './parts'
import { ConfirmMergeDialog } from './pr-sheet'
import { useApp, useWords } from './state'
import type { OverviewFilter } from './state'
import { happened, since, span, waitingTitle, waitingWhere } from './words'
import { ProjectActionMenu } from './workspace-modals'

const ROW = 'flex w-full items-center gap-3 border-b px-4 text-left transition-colors hover:bg-muted/60 focus-visible:bg-muted/60 focus-visible:outline-none md:px-6'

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

function OfflineMachineBanner({ project }: { project: Project }) {
  const { machines, words } = useApp()
  if (project.machineOnline !== false) return null
  const machine = machines.find((m) => m.id === project.machineId)
  const name = machine?.name || project.machineName || ''
  const when = since(words, machine?.lastSeenAgo ?? 0)
  return (
    <div className="flex items-start gap-2.5 border-b border-warning/30 bg-warning/8 px-4 py-2.5 text-[12px] text-warning md:px-6" role="status">
      <WifiOff className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
      <p className="min-w-0">
        <span className="font-medium">{words.offlineBannerTitle(name)}</span>{' '}
        <span className="opacity-90">{words.offlineBannerBody(when)}</span>
      </p>
    </div>
  )
}

function WaitingRow({ item, project, compact = false }: { item: Waiting; project: Project; compact?: boolean }) {
  const { open, mergePr, approveDelegation, resolveApproval, submittedDecisions, canWriteProject, sampling, words } = useApp()
  const pendingDecision = item.kind === 'decide' ? submittedDecisions[`${project.label}:${item.id}`] : undefined
  const canWrite = canWriteProject(project.label)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const role = (item.sessionId ? project.roles.find((candidate) => candidate.sessionId === item.sessionId) : undefined)
    ?? project.roles.find((candidate) => candidate.role === item.role)
  const roleTarget = item.sessionId ?? (role ? roleKey(role) : item.role)
  const hasLiveApproval = sampling || Boolean(item.approvalId)
  const pull = item.pr ? project.pulls?.[item.pr] : undefined
  const checks = item.prChecks ?? pull?.checks
  const reserved = item.reserved ?? pull?.reserved ?? []
  const notRead = Boolean(item.notRead ?? pull?.notRead)
  const headOid = item.headOid ?? pull?.headOid ?? 'HEAD'
  const btnSize = compact ? 'xs' : 'sm'

  const openTarget = () => {
    if (item.pr) { open({ kind: 'pr', project: project.label, pr: item.pr }); return }
    if (item.kind === 'decide') { open({ kind: 'decision', project: project.label, id: item.id }); return }
    if (role && item.asks) { open({ kind: 'role', project: project.label, id: roleKey(role), tab: 'conversation' }); return }
    if (item.task) { open({ kind: 'task', project: project.label, id: item.task }); return }
    if (role) { open({ kind: 'role', project: project.label, id: roleKey(role), tab: 'conversation' }); return }
    open({ kind: 'decision', project: project.label, id: item.id })
  }

  return (
    <div className={cn('border-b px-4 md:px-6', compact ? 'py-2' : 'py-3')}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 md:flex-nowrap">
        <button type="button" className="flex min-w-0 flex-1 items-start gap-3 rounded-sm text-left focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none md:items-center" onClick={openTarget}>
          <WaitingIcon kind={item.kind} />
          <span className="min-w-0 flex-1">
            <span className={cn('font-medium', compact ? 'block truncate text-[13px]' : 'block text-[14px] leading-snug')}>{waitingTitle(words, item)}</span>
            <span className={cn('block text-[12px] text-muted-foreground', compact ? 'truncate' : 'mt-0.5')}>
              <span className="text-warning">{words.waitingKind[item.kind]}</span>
              {item.itemNo && <> · <Mono>{item.itemNo}</Mono></>}
              {' · '}{waitingWhere(words, item)}
              {item.task && <> · <Mono>{item.task}</Mono></>}
              {(item.pr ?? item.refPr) && <> · <Mono>#{item.pr ?? item.refPr}</Mono></>}
              {item.refPrState === 'merged' && !item.pr && <> · <span className="text-positive">{words.prMergedBadge}</span></>}
              {compact && reserved.length > 0 && <> · <Mono className="text-warning">{reserved.join(', ')}</Mono></>}
              {compact && item.asks?.command && <> · <Mono>{item.asks.command}</Mono></>}
              {compact && item.asks?.questions?.[0]?.question && <> · {item.asks.questions[0].question}</>}
              {compact && item.delegation && <> · {item.delegation.bounds}</>}
            </span>
          </span>
          <span className="shrink-0 text-[12px] text-muted-foreground tabular-nums">{span(words, item.ago)}</span>
        </button>

        <span className="flex w-full shrink-0 flex-wrap items-center justify-end gap-2 pl-7 md:w-auto md:justify-start md:gap-1.5 md:pl-0">
          {compact && item.asks?.what === 'permission' && hasLiveApproval && (
            <>
              <Button size={btnSize} disabled={!canWrite} className="max-md:h-9" onClick={() => resolveApproval(project.label, item.id, roleTarget, 'allow')}>
                <Check data-icon="inline-start" aria-hidden="true" />{words.allowOnce}
              </Button>
              <Button size={btnSize} variant="ghost" disabled={!canWrite} className="text-danger hover:text-danger max-md:h-9" onClick={() => resolveApproval(project.label, item.id, roleTarget, 'deny')}>
                <X data-icon="inline-start" aria-hidden="true" />{words.deny}
              </Button>
            </>
          )}
          {compact && item.asks?.what === 'permission' && !hasLiveApproval && role && (
            <Button size={btnSize} variant="outline" className="max-md:h-9" onClick={() => open({ kind: 'role', project: project.label, id: roleKey(role), tab: 'conversation' })}>
              <MessageSquare data-icon="inline-start" aria-hidden="true" />{words.openConversation}
            </Button>
          )}
          {compact && item.asks?.what === 'answer' && role && (
            <Button size={btnSize} variant="outline" className="max-md:h-9" onClick={() => open({ kind: 'role', project: project.label, id: roleKey(role), tab: 'conversation' })}>
              <MessageSquare data-icon="inline-start" aria-hidden="true" />{words.answerInSession}
            </Button>
          )}
          {item.pr && (
            <Button size={btnSize} variant="outline" className={compact ? 'max-md:h-9' : 'max-md:h-10'} onClick={() => open({ kind: 'pr', project: project.label, pr: item.pr! })}>
              <FileDiff data-icon="inline-start" aria-hidden="true" />{words.inspectDiff}
            </Button>
          )}
          {!item.pr && item.refPr && (
            <Button size={btnSize} variant="outline" className={compact ? 'max-md:h-9' : 'max-md:h-10'} onClick={() => open({ kind: 'pr', project: project.label, pr: item.refPr! })}>
              <FileDiff data-icon="inline-start" aria-hidden="true" />{words.inspectRefPr(item.refPr)}
            </Button>
          )}
          {item.pr && (
            <Button size={btnSize} disabled={!canWrite} className={compact ? 'max-md:h-9' : 'max-md:h-10'}
              onClick={() => {
                if (!item.headOid && !pull?.headOid) { open({ kind: 'pr', project: project.label, pr: item.pr! }); return }
                if (reserved.length > 0 || notRead) setConfirmOpen(true); else mergePr(project.label, item.pr!, headOid, false)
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
          {item.kind === 'decide' && !item.pr && !item.delegation && (
            <Button size={btnSize} variant={compact || pendingDecision ? 'outline' : 'default'} className={compact ? 'max-md:h-9' : 'max-md:h-10'}
              onClick={() => open({ kind: 'decision', project: project.label, id: item.id })}>
              <MessageSquare data-icon="inline-start" aria-hidden="true" />{pendingDecision ? words.decisionPendingBadge : words.decideAction}
            </Button>
          )}
          {!item.pr && !item.delegation && !item.asks && item.kind !== 'decide' && role && <CopyButton text={role.session} label={words.copySession} />}
        </span>
      </div>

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

      {!compact && item.blocks && item.kind === 'decide' && (
        <p className="mt-1.5 pl-7 text-[12px] text-muted-foreground">
          {words.decisionBlocksLabel}: {item.blocks}
        </p>
      )}

      {!compact && pendingDecision && (
        <p className="mt-1.5 pl-7 text-[12px] text-positive">
          {words.decisionPendingNote}“{pendingDecision}”
        </p>
      )}

      {!compact && item.asks && (
        <div className="mt-2.5 pl-7">
          <InlineAskBar compact project={project.label} waitingId={item.id} roleName={roleTarget} asks={item.asks} hasLiveApproval={hasLiveApproval} />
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
          notRead={notRead}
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
  const { canWrite, machines, setAddProjectMachine, words } = useApp()
  const onlineMachine = machines.find((m) => m.online)
  return (
    <Empty title={words.noProject}>
      <span>{words.noProjectMore} <Mono>python -m status.server add {words.projectFolder}</Mono></span>
      {canWrite && onlineMachine && (
        <span className="mt-4 block">
          <Button size="sm" onClick={() => setAddProjectMachine(onlineMachine.id)}>
            <Plus className="size-3.5" aria-hidden="true" />{words.addProject}
          </Button>
        </span>
      )}
    </Empty>
  )
}

export function InboxView() {
  const { projects, scope, machines, go, words } = useApp()
  const scoped = projects.filter((p) => !p.archived && (scope === 'all' || p.machineId === scope))
  if (!projects.length) return <NoProject />
  const activeWaiting = scoped.reduce((sum, p) => sum + p.waiting.length, 0)
  const working = scoped.flatMap((project) => project.roles).filter((role) => role.state === 'working').length
  if (!activeWaiting) {
    return <Empty title={words.nothingNeedsYou}>{words.nothingNeedsYouMore(working)}</Empty>
  }
  const multiMachine = machines.length > 1
  return (
    <div>
      {scoped.filter((project) => project.waiting.length).map((project) => (
        <section key={project.label} aria-label={projectTitle(project)}>
          <div className="flex flex-wrap items-center gap-2 px-4 pt-5 pb-2 md:px-6">
            <FolderGit2 className="size-3.5 text-muted-foreground" aria-hidden="true" />
            <button type="button" className="inline-flex items-center rounded-sm text-[13px] font-semibold hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:min-h-10"
              onClick={() => go({ view: 'project', project: project.label, tab: 'board' })}>{projectTitle(project)}</button>
            {multiMachine && project.machineName && (
              <span className={cn(
                'inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[11px]',
                project.machineOnline === false ? 'border-warning/35 bg-warning/10 text-warning' : 'bg-secondary text-muted-foreground',
              )}>
                <span>{project.machineName}</span>
                {project.machineOnline === false && <span>· {words.nodeReadOnlySnapshot}</span>}
              </span>
            )}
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

function ProjectControlBar({ project }: { project: Project }) {
  const { open, setModeDialog, setNewSessionDialog, canWriteProject, words } = useApp()
  const canWrite = canWriteProject(project.label)
  const mode = project.mode
  const autopilot = Boolean(mode?.autopilot)
  const allowed = mode?.allowedReserved ?? []
  const limit = mode?.workerLimit ?? 2
  const coord = project.roles.find((r) => r.role === 'coordinator' && r.state !== 'ended')
    ?? project.roles.find((r) => r.role === 'coordinator')
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5 md:px-6">
      <div className="flex flex-wrap items-center gap-1.5">
        <button type="button" onClick={() => setModeDialog(project.label)}
          className={cn('inline-flex h-7 items-center gap-1.5 rounded-md border px-2.5 text-[12px] font-medium transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:h-9',
            autopilot ? 'border-primary/50 bg-primary/10 text-primary' : 'bg-secondary/50 text-foreground')}>
          {autopilot ? <Bot className="size-3.5" aria-hidden="true" /> : <UserCheck className="size-3.5 text-muted-foreground" aria-hidden="true" />}
          <span>{autopilot ? words.autopilotMode : words.manualMode}</span>
          {autopilot && mode?.since !== undefined && <span className="font-normal text-muted-foreground tabular-nums">· {span(words, mode.since)}</span>}
          <SlidersHorizontal className="ml-0.5 size-3 text-muted-foreground" aria-hidden="true" />
        </button>
        {allowed.length > 0 && (
          <button type="button" onClick={() => setModeDialog(project.label)}
            className="inline-flex h-7 items-center gap-1 rounded-md border bg-secondary/40 px-2 text-[11px] text-muted-foreground transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:h-9">
            {words.allowedReservedCount(allowed)}
          </button>
        )}
        <button type="button" onClick={() => setModeDialog(project.label)}
          className="inline-flex h-7 items-center rounded-md border bg-secondary/40 px-2 text-[11px] text-muted-foreground tabular-nums transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:h-9">
          {words.workerCount(limit)}
        </button>
      </div>
      <div className="flex items-center gap-1.5">
        {(coord || canWrite) && (
          <Button
            size="sm"
            variant="outline"
            className="max-md:h-9"
            onClick={() => {
              if (coord) open({ kind: 'role', project: project.label, id: roleKey(coord), tab: 'conversation' })
              else setNewSessionDialog({ project: project.label, role: 'coordinator' })
            }}
          >
            <MessageSquare data-icon="inline-start" aria-hidden="true" />
            <span>{words.coordinatorChat}</span>
            {coord?.state === 'waiting' && <span className="size-1.5 rounded-full bg-warning" aria-hidden="true" />}
            {coord?.state === 'working' && <span className="pulse-dot size-1.5 rounded-full bg-primary" aria-hidden="true" />}
          </Button>
        )}
        <Button size="sm" variant="outline" disabled={!canWrite} className="max-md:h-9" onClick={() => setNewSessionDialog(project.label)}>
          <Plus data-icon="inline-start" aria-hidden="true" />{words.newSession}
        </Button>
      </div>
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

function StageStrip({ project, shown, show }: { project: Project; shown: number; show: (stage: number) => void }) {
  const words = useWords()
  const closed = project.stages.filter((stage) => stage.state === 'closed').length
  const current = useRef<HTMLLIElement>(null)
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
                  shown === stage.n ? 'border-primary/60 bg-muted' : 'bg-secondary/35')}>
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

export function BoardView({ project }: { project: Project }) {
  const { open, words } = useApp()
  const [shown, show] = useState(project.stage)
  const [mobileCol, setMobileCol] = useState<'all' | number>('all')
  const tasks = project.tasks.filter((task) => task.stage === shown)
  const colCounts = words.columns.map((_, index) => tasks.filter((task) => column(task) === index).length)
  return (
    <div>
      <OfflineMachineBanner project={project} />
      <ProjectControlBar project={project} />
      <StageStrip project={project} shown={shown} show={(stageNum) => { show(stageNum); setMobileCol('all') }} />
      {project.mode?.autopilot && (
        <p className="px-4 pt-3 text-[12px] font-medium md:px-6">
          {words.autopilot(span(words, project.mode.since), project.mode.end ? (Number.isNaN(Date.parse(project.mode.end)) ? project.mode.end : new Date(project.mode.end).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })) : null, project.mode.stage ?? null)}
        </p>
      )}
      {(project.problems ?? []).map((problem) => <p key={problem.text} className="px-4 pt-3 text-[12px] text-warning md:px-6">{problem.code === 'github' ? words.noGitHub : problem.text}</p>)}
      {shown === project.stage && <NeedsYou project={project} />}
      <SectionTitle count={tasks.length}>{words.stageTasks(shown)}</SectionTitle>
      <div className="mb-3 px-4 md:px-6 lg:hidden">
        <div className="seg-track flex items-center gap-0.5 overflow-x-auto [scrollbar-width:none]" role="tablist" aria-label={words.stageTasks(shown)}>
          <button
            type="button"
            role="tab"
            aria-selected={mobileCol === 'all'}
            onClick={() => setMobileCol('all')}
            className={cn(
              'inline-flex h-8 shrink-0 items-center gap-1.5 rounded-md px-2.5 text-[12px] whitespace-nowrap transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
              mobileCol === 'all' ? 'seg-item-active font-medium' : 'text-muted-foreground hover:text-foreground',
            )}
          >
            <span>{words.allColumns}</span>
            <span className="rounded bg-muted px-1 text-[10px] leading-[15px] text-muted-foreground tabular-nums">{tasks.length}</span>
          </button>
          {words.columns.map((name, index) => (
            <button
              key={name}
              type="button"
              role="tab"
              aria-selected={mobileCol === index}
              onClick={() => setMobileCol(index)}
              className={cn(
                'inline-flex h-8 shrink-0 items-center gap-1.5 rounded-md px-2.5 text-[12px] whitespace-nowrap transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
                mobileCol === index ? 'seg-item-active font-medium' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              <span>{name}</span>
              <span className="rounded bg-muted px-1 text-[10px] leading-[15px] text-muted-foreground tabular-nums">{colCounts[index]}</span>
            </button>
          ))}
        </div>
      </div>
      <div className="grid gap-3 px-4 md:px-6 lg:grid-cols-4">
        {words.columns.map((name, index) => {
          const cards = tasks.filter((task) => column(task) === index)
          const hideOnMobile = mobileCol !== 'all' ? mobileCol !== index : (tasks.length > 0 && cards.length === 0)
          return (
            <section key={name} aria-label={name} className={cn('min-w-0 rounded-lg border bg-secondary/35 p-2', hideOnMobile && 'max-lg:hidden')}>
              <h3 className="flex items-center justify-between px-1.5 pt-1 pb-2 text-[12px] font-medium"><span>{name}</span><span className="font-normal text-muted-foreground tabular-nums">{cards.length}</span></h3>
              <div className="space-y-1.5">
                {cards.map((task) => {
                  const role = project.roles.find((candidate) => candidate.task === task.id && candidate.state !== 'ended')
                  return (
                    <button key={task.id} type="button" onClick={() => open({ kind: 'task', project: project.label, id: task.id })}
                      className={cn('block w-full rounded-md border bg-card p-2.5 text-left transition-colors hover:bg-muted/70 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none', task.blocked && 'border-danger/50')}>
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
        <OfflineMachineBanner project={project} />
        <ProjectControlBar project={project} />
        <Empty title={words.noRoles}>
          {project.turnedOn === false ? words.notTurnedOn : words.fromNextStart}
        </Empty>
      </div>
    )
  }
  return (
    <div>
      <OfflineMachineBanner project={project} />
      <ProjectControlBar project={project} />
      <SectionTitle count={project.roles.length}>{words.roles}</SectionTitle>
      <div className="border-t">
        {project.roles.map((role, index) => {
          const task = project.tasks.find((candidate) => candidate.id === role.task)
          const queued = role.queue?.length ?? 0
          const hasSibling = project.roles.filter((candidate) => candidate.role === role.role).length > 1
          return (
            <button key={`${role.role}:${role.sessionId ?? index}`} type="button" className={cn(ROW, 'grid grid-cols-[auto_minmax(0,1fr)_auto] gap-x-3 gap-y-1 py-2.5 lg:grid-cols-[auto_190px_minmax(0,1.1fr)_minmax(0,1.3fr)_auto]')}
              onClick={() => open({ kind: 'role', project: project.label, id: roleKey(role), tab: 'conversation' })}>
              <RoleBadge role={role.role} state={role.state} />
              <span className="min-w-0">
                <span className="flex items-center gap-1.5 text-[14px] font-medium">
                  <span className="truncate">{hasSibling && role.title ? role.title : words.role(role.role)}</span>
                </span>
                {hasSibling && role.title && (
                  <span className="block truncate text-[11px] text-muted-foreground">{words.role(role.role)}</span>
                )}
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

function OverviewProjectRow({
  project,
  expanded,
  onToggleExpand,
}: {
  project: Project
  expanded: boolean
  onToggleExpand: () => void
}) {
  const { go, words } = useApp()
  const live = project.roles.filter((role) => role.state !== 'ended')
  const working = live.filter((role) => role.state === 'working').length
  const idle = Math.max(0, live.length - working - live.filter((r) => r.state === 'waiting').length)
  const nowStage = project.stages.find((stage) => stage.n === project.stage)
  const counts = nowStage ? stageCounts(project, nowStage) : { total: 0, merged: 0, dropped: 0 }

  return (
    <div className="border-b last:border-b-0">
      <div
        role="button"
        tabIndex={0}
        onClick={() => go({ view: 'project', project: project.label, tab: 'board' })}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go({ view: 'project', project: project.label, tab: 'board' }) } }}
        className="group grid cursor-pointer grid-cols-[minmax(0,1fr)_auto] items-center gap-x-5 gap-y-2.5 px-4 py-3.5 transition-colors hover:bg-secondary/45 focus-visible:bg-secondary/45 focus-visible:outline-none md:px-6 lg:grid-cols-[260px_minmax(0,1fr)_auto_auto]"
      >
        {/* Left: 36px icon tile + title + path */}
        <div className="flex min-w-0 items-center gap-3">
          <div className={cn(
            'relative flex size-9 shrink-0 items-center justify-center rounded-lg border bg-secondary/70 text-muted-foreground transition-colors group-hover:border-primary/40 group-hover:text-foreground',
            working > 0 && 'border-primary/35 text-primary',
          )}>
            <FolderGit2 className="size-4" aria-hidden="true" />
            {working > 0 && (
              <span className="pulse-dot absolute -top-0.5 -right-0.5 size-2 rounded-full bg-primary ring-2 ring-card" aria-hidden="true" />
            )}
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1.5">
              <span className="truncate text-[14px] font-semibold text-foreground">{projectTitle(project)}</span>
              {project.mode?.autopilot && (
                <span className="shrink-0 rounded bg-primary/15 px-1.5 py-0.5 text-[10px] leading-[14px] font-medium text-primary">
                  {words.autoShort}
                </span>
              )}
            </div>
            <p className="truncate text-[11px] text-muted-foreground tabular-nums">
              <span>{words.team(project.team)}</span>
              {project.path && <> · <Mono>{project.path}</Mono></>}
            </p>
          </div>
        </div>

        {/* Actions (Row 1 Col 2 on mobile/tablet; Col 4 on lg desktop) */}
        <div className="flex items-center gap-1 lg:order-last">
          <ProjectActionMenu project={project} />
          <ChevronRight className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
        </div>

        {/* Middle: proportional stage progress bar */}
        <div className="col-span-2 min-w-0 lg:col-span-1">
          <div className="flex gap-1" role="img" aria-label={words.stageOf(project.stage, project.stages.length)}>
            {project.stages.map((stage) => {
              const sc = stageCounts(project, stage)
              const pct = stage.state === 'closed' ? 100 : stage.state === 'open' && sc.total ? Math.max(12, Math.round((100 * sc.merged) / sc.total)) : 0
              return (
                <span key={stage.n} className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-border">
                  {pct > 0 && (
                    <span
                      className={cn('block h-full rounded-full', stage.state === 'closed' ? 'bg-positive' : 'bg-primary')}
                      style={{ width: `${pct}%` }}
                    />
                  )}
                </span>
              )
            })}
          </div>
          <p className="mt-1.5 truncate text-[12px] tabular-nums">
            <span className="font-medium text-foreground">{words.stageOf(project.stage, project.stages.length)}</span>
            <span className="text-muted-foreground">
              {nowStage?.title ? ` · ${nowStage.title}` : ''} · {words.tasksMerged(counts.merged, counts.total)}
            </span>
          </p>
        </div>

        {/* Right: semantic capsules + inline waiting expand */}
        <div className="col-span-2 flex flex-wrap items-center gap-2 text-[12px] tabular-nums lg:col-span-1 lg:justify-end">
          {project.waiting.length > 0 && (
            <button
              type="button"
              onClick={(e) => { e.stopPropagation(); onToggleExpand() }}
              aria-expanded={expanded}
              className="inline-flex h-6 items-center gap-1 rounded-full border border-warning/35 bg-warning/12 px-2.5 text-[11px] font-medium text-warning transition-colors hover:bg-warning/20 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:h-8 max-md:px-3"
            >
              <span>{words.inlineWaitingToggle(project.waiting.length)}</span>
              <ChevronDown className={cn('size-3 transition-transform', expanded && 'rotate-180')} aria-hidden="true" />
            </button>
          )}
          {working > 0 && (
            <span className="inline-flex h-6 items-center gap-1.5 rounded-full bg-primary/12 px-2.5 text-[11px] font-medium text-primary">
              <span className="pulse-dot size-1.5 rounded-full bg-primary" aria-hidden="true" />
              <span>{words.working(working)}</span>
            </span>
          )}
          {idle > 0 && (
            <span className="text-[12px] text-muted-foreground">{words.idle(idle)}</span>
          )}
        </div>
      </div>

      {/* Inline quick-approvals drawer */}
      {expanded && project.waiting.length > 0 && (
        <div className="border-t bg-secondary/25">
          {project.waiting.map((item) => <WaitingRow key={item.id} item={item} project={project} compact />)}
        </div>
      )}
    </div>
  )
}

function MachineGroupSection({
  machine,
  projects,
  showMachineHeader,
  expandedMap,
  onToggleExpand,
}: {
  machine: MachineNode
  projects: Project[]
  showMachineHeader: boolean
  expandedMap: Record<string, boolean>
  onToggleExpand: (label: string) => void
}) {
  const { setScope, setAddProjectMachine, canWrite, words } = useApp()
  const workingTotal = projects.reduce((sum, p) => sum + p.roles.filter((r) => r.state === 'working').length, 0)
  const waitingTotal = projects.reduce((sum, p) => sum + p.waiting.length, 0)

  return (
    <section className="overflow-hidden rounded-xl border bg-card">
      {showMachineHeader && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b bg-secondary/35 px-4 py-2.5 md:px-5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="flex size-7 items-center justify-center rounded-md border bg-card text-muted-foreground">
              {machine.role === 'hub' ? <Server className="size-3.5" aria-hidden="true" /> : <Laptop className="size-3.5" aria-hidden="true" />}
            </span>
            <span className="text-[13px] font-semibold">{machine.name}</span>
            <span className="rounded border bg-card px-1.5 py-0.5 text-[10px] text-muted-foreground">
              {machine.role === 'hub' ? words.hubRoleBadge : words.peerRoleBadge}
            </span>
            <span className={cn(
              'inline-flex items-center gap-1 text-[11px] font-medium',
              machine.online ? 'text-positive' : 'text-warning',
            )}>
              <span className={cn('size-1.5 rounded-full', machine.online ? 'bg-positive' : 'bg-warning')} aria-hidden="true" />
              <span>{machine.online ? words.nodeOnline : words.nodeOfflineSnapshot}</span>
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[12px] text-muted-foreground tabular-nums">
            <span>{projects.length}</span>
            {workingTotal > 0 && <span>· {words.working(workingTotal)}</span>}
            {waitingTotal > 0 && <span className="font-medium text-warning">· {words.inlineWaitingToggle(waitingTotal)}</span>}
            {canWrite && machine.online && (
              <Button size="xs" variant="outline" onClick={() => setAddProjectMachine(machine.id)}>
                <Plus className="size-3" aria-hidden="true" />{words.addProject}
              </Button>
            )}
            <Button size="xs" variant="ghost" className="text-muted-foreground hover:text-foreground" onClick={() => setScope(machine.id)}>
              <span>{words.machineViewAction}</span>
              <ArrowRight className="size-3" aria-hidden="true" />
            </Button>
          </div>
        </div>
      )}

      {!machine.online && (
        <div className="flex items-center gap-2 border-b border-warning/30 bg-warning/8 px-4 py-2 text-[12px] text-warning md:px-5">
          <WifiOff className="size-3.5 shrink-0" aria-hidden="true" />
          <span>{words.offlineBannerTitle(machine.name)} — {words.offlineBannerBody(since(words, machine.lastSeenAgo))}</span>
        </div>
      )}

      {projects.map((project) => (
        <OverviewProjectRow
          key={project.label}
          project={project}
          expanded={Boolean(expandedMap[project.label])}
          onToggleExpand={() => onToggleExpand(project.label)}
        />
      ))}
    </section>
  )
}

export function OverviewView() {
  const { go, projects, machines, scope, overviewFilter, setOverviewFilter, setAddProjectMachine, toggleArchiveProject, canWrite, unreadable, words } = useApp()
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})
  const [archivedOpen, setArchivedOpen] = useState(false)

  if (!projects.length && !unreadable.length) return <NoProject />

  const activeProjects = projects
    .filter((p) => !p.archived && (scope === 'all' || p.machineId === scope))
    .sort((a, b) => (a.order ?? 0) - (b.order ?? 0))
  const archivedProjects = projects.filter((p) => p.archived && (scope === 'all' || p.machineId === scope))

  const waitingCount = activeProjects.filter((p) => p.waiting.length > 0).length
  const workingCount = activeProjects.filter((p) => p.roles.some((r) => r.state === 'working')).length

  const filtered = activeProjects.filter((p) => {
    if (overviewFilter === 'waiting') return p.waiting.length > 0
    if (overviewFilter === 'working') return p.roles.some((r) => r.state === 'working')
    return true
  })

  const visibleMachines = scope === 'all' ? machines : machines.filter((m) => m.id === scope)
  const targetOnlineMachine = (scope !== 'all' ? machines.find((m) => m.id === scope && m.online) : machines.find((m) => m.online))

  const filters: { id: OverviewFilter; label: string; count: number }[] = [
    { id: 'all', label: words.overviewFilterAll, count: activeProjects.length },
    { id: 'waiting', label: words.overviewFilterWaiting, count: waitingCount },
    { id: 'working', label: words.overviewFilterWorking, count: workingCount },
  ]

  const toggleExpand = (label: string) => setExpanded((prev) => ({ ...prev, [label]: !prev[label] }))

  return (
    <div className="space-y-4 px-4 py-4 md:px-6">
      {/* Filter pills & Add Project CTA */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="seg-track inline-flex items-center gap-0.5" role="tablist" aria-label={words.allProjects}>
          {filters.map((f) => {
            const active = overviewFilter === f.id
            return (
              <button
                key={f.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setOverviewFilter(f.id)}
                className={cn(
                  'inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 text-[12px] transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
                  active ? 'seg-item-active font-medium' : 'text-muted-foreground hover:text-foreground',
                )}
              >
                <span>{f.label}</span>
                <span className="rounded bg-muted px-1 text-[10px] leading-[15px] text-muted-foreground tabular-nums">{f.count}</span>
              </button>
            )
          })}
        </div>
        {canWrite && targetOnlineMachine && (
          <Button size="sm" variant="outline" onClick={() => setAddProjectMachine(targetOnlineMachine.id)}>
            <Plus className="size-3.5" aria-hidden="true" />
            <span>{words.addProject}</span>
          </Button>
        )}
      </div>

      {unreadable.map((project) => (
        <div key={project.label} className="rounded-xl border border-danger/35 bg-danger/5 px-4 py-3">
          <p className="text-[14px] font-medium">{project.label}</p>
          <p className="text-danger">{words.unreadable(project.error)}</p>
        </div>
      ))}

      {filtered.length === 0 ? (
        <div className="rounded-xl border bg-card py-12 text-center text-muted-foreground">
          {words.noMatchingProjects}
        </div>
      ) : (
        <div className="space-y-4">
          {visibleMachines.map((machine) => {
            const groupProjects = filtered.filter((p) => (p.machineId || machines[0]?.id) === machine.id)
            if (groupProjects.length === 0) return null
            return (
              <MachineGroupSection
                key={machine.id}
                machine={machine}
                projects={groupProjects}
                showMachineHeader={machines.length > 1 || !machine.online}
                expandedMap={expanded}
                onToggleExpand={toggleExpand}
              />
            )
          })}
        </div>
      )}

      {archivedProjects.length > 0 && (
        <section className="rounded-xl border bg-card px-3 py-2.5 md:hidden">
          <button
            type="button"
            onClick={() => setArchivedOpen((v) => !v)}
            className="flex w-full items-center gap-2 py-1 text-[12px] font-medium text-muted-foreground"
          >
            {archivedOpen ? <ChevronDown className="size-3.5" aria-hidden="true" /> : <ChevronRight className="size-3.5" aria-hidden="true" />}
            <Archive className="size-3.5" aria-hidden="true" />
            <span>{words.archivedSection}</span>
            <span className="ml-auto tabular-nums">{archivedProjects.length}</span>
          </button>
          {archivedOpen && (
            <div className="mt-1.5 space-y-1 border-t pt-2">
              {archivedProjects.map((project) => (
                <div key={project.label} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-muted-foreground hover:bg-muted/60">
                  <button
                    type="button"
                    onClick={() => go({ view: 'project', project: project.label, tab: 'board' })}
                    className="flex min-w-0 flex-1 items-center gap-2 text-left text-[13px]"
                  >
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
      <OfflineMachineBanner project={project} />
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
