import { CircleAlert, CircleCheck, CircleDashed, CirclePause, CircleX, Clock, GitPullRequest, Hand, ListChecks, Loader, ShieldAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'
import { LOCKED_RESERVED, STEPS } from './model'
import type { PrCheck, ReservedClass, Role, SessionState, Task, WaitingKind } from './model'
import { useWords } from './state'
import { span } from './words'

/** A task id, a branch or a pull-request number: the only text set in the data face. */
export function Mono({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn('font-mono text-[12px] tracking-tight', className)}>{children}</span>
}

const STATE_TONE: Record<SessionState, string> = {
  working: 'text-primary', waiting: 'text-warning', idle: 'text-muted-foreground', ended: 'text-muted-foreground', stale: 'text-muted-foreground', failed: 'text-danger',
}

function StateIcon({ state, className }: { state: SessionState; className?: string }) {
  const size = cn('size-3.5 shrink-0', className)
  if (state === 'working') return <Loader className={cn(size, 'motion-safe:animate-spin motion-safe:[animation-duration:2.4s]')} aria-hidden="true" />
  if (state === 'waiting') return <Hand className={size} aria-hidden="true" />
  if (state === 'idle') return <CirclePause className={size} aria-hidden="true" />
  if (state === 'ended') return <CircleCheck className={size} aria-hidden="true" />
  if (state === 'failed') return <CircleAlert className={size} aria-hidden="true" />
  return <CircleDashed className={size} aria-hidden="true" />
}

/** A session's live state: an icon, a word and how long, never a colour alone. */
export function SessionMark({ role, className }: { role: Pick<Role, 'state' | 'ago'>; className?: string }) {
  const words = useWords()
  return (
    <span className={cn('inline-flex items-center gap-1.5 whitespace-nowrap tabular-nums', STATE_TONE[role.state], className)}>
      <StateIcon state={role.state} />
      <span className={cn(role.state === 'waiting' && 'font-medium')}>{words.sessionState[role.state]}</span>
      {role.state !== 'ended' && <span className="text-muted-foreground">· {span(words, role.ago)}</span>}
    </span>
  )
}

/** A role's mark: two letters on a quiet square, with its state at the corner. */
export function RoleBadge({ role, state, size = 'md' }: { role: string; state?: SessionState; size?: 'sm' | 'md' }) {
  return (
    <span className={cn('relative inline-flex shrink-0 items-center justify-center rounded-md border bg-muted font-medium uppercase text-muted-foreground',
      size === 'md' ? 'size-7 text-[11px]' : 'size-5 text-[9px]')} aria-hidden="true">
      {role.slice(0, 2)}
      {state && state !== 'ended' && (
        <span className={cn('absolute -right-0.5 -bottom-0.5 size-2 rounded-full ring-2 ring-background',
          state === 'working' && 'bg-primary', state === 'waiting' && 'bg-warning', state === 'failed' && 'bg-danger', (state === 'idle' || state === 'stale') && 'bg-muted-foreground')} />
      )}
    </span>
  )
}

/** Where a task is on its way from proposed to merged. */
export function TaskPath({ task, labelled = false }: { task: Pick<Task, 'step' | 'blocked' | 'state'>; labelled?: boolean }) {
  const words = useWords()
  const text = words.stepOf(words.taskState(task.state), task.step + 1, STEPS)
  return (
    <div>
      <div className="flex items-center gap-0.5" role="img" aria-label={text}>
        {words.steps.map((name, index) => (
          <span key={name} className={cn('h-1 rounded-full', labelled ? 'flex-1' : 'w-3.5',
            index < task.step && 'bg-muted-foreground/60',
            index === task.step && (task.blocked ? 'bg-danger' : task.step === 4 ? 'bg-positive' : 'bg-primary'),
            index > task.step && 'bg-border')} />
        ))}
      </div>
      {labelled && (
        <div className="mt-1.5 flex justify-between text-[11px] text-muted-foreground">
          {words.steps.map((name, index) => <span key={name} className={cn(index === task.step && 'font-medium text-foreground')}>{name}</span>)}
        </div>
      )}
    </div>
  )
}

export function TaskState({ task }: { task: Pick<Task, 'state' | 'blocked' | 'step'> }) {
  const words = useWords()
  return (
    <span className={cn('inline-flex items-center gap-1.5 whitespace-nowrap', task.blocked ? 'font-medium text-danger' : task.step === 4 ? 'text-positive' : 'text-muted-foreground')}>
      {task.blocked && <CircleAlert className="size-3.5" aria-hidden="true" />}
      {words.taskState(task.state)}
    </span>
  )
}

export function Checks({ checks }: { checks?: Task['checks'] }) {
  const words = useWords()
  if (!checks) return null
  return (
    <span className={cn('inline-flex items-center gap-1 whitespace-nowrap', checks === 'passing' && 'text-positive', checks === 'failing' && 'text-danger', checks === 'running' && 'text-muted-foreground')}>
      {checks === 'passing' && <CircleCheck className="size-3.5" aria-hidden="true" />}
      {checks === 'failing' && <CircleX className="size-3.5" aria-hidden="true" />}
      {checks === 'running' && <Loader className="size-3.5 motion-safe:animate-spin motion-safe:[animation-duration:2.4s]" aria-hidden="true" />}
      {words.checks[checks]}
    </span>
  )
}

/** One of the checks that a delivery waits for (`delivery.checks` of the project map). */
export function PrCheckPill({ check }: { check: PrCheck }) {
  const words = useWords()
  return (
    <span className={cn('inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] whitespace-nowrap',
      check.state === 'passing' && 'border-positive/30 text-positive',
      check.state === 'failing' && 'border-danger/40 text-danger',
      check.state === 'pending' && 'border-warning/40 text-warning',
      check.state === 'running' && 'border-border text-muted-foreground')}>
      {check.state === 'passing' && <CircleCheck className="size-3 shrink-0" aria-hidden="true" />}
      {check.state === 'failing' && <CircleX className="size-3 shrink-0" aria-hidden="true" />}
      {check.state === 'pending' && <Clock className="size-3 shrink-0" aria-hidden="true" />}
      {check.state === 'running' && <Loader className="size-3 shrink-0 motion-safe:animate-spin motion-safe:[animation-duration:2.4s]" aria-hidden="true" />}
      <Mono className="text-[11px]">{check.name}</Mono>
      <span className="text-muted-foreground">· {words.checkState[check.state]}</span>
    </span>
  )
}

/** A reserved path class badge (`R1`–`R6`); hard limits `R1` and `R4` carry a quiet shield mark. */
export function ReservedPill({ cls, labelled = false }: { cls: ReservedClass; labelled?: boolean }) {
  const words = useWords()
  const hard = LOCKED_RESERVED.includes(cls)
  return (
    <span className={cn('inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] whitespace-nowrap',
      hard ? 'border-danger/40 text-danger' : 'border-warning/35 text-warning')}>
      {hard && <ShieldAlert className="size-3 shrink-0" aria-hidden="true" />}
      <Mono className="text-[11px] font-medium">{cls}</Mono>
      {labelled && <span className="text-muted-foreground">{words.reservedClassName[cls]}</span>}
    </span>
  )
}

export function WaitingIcon({ kind }: { kind: WaitingKind }) {
  const className = 'size-4 shrink-0 text-warning'
  if (kind === 'merge') return <GitPullRequest className={className} aria-hidden="true" />
  if (kind === 'approve') return <ListChecks className={className} aria-hidden="true" />
  if (kind === 'answer') return <Hand className={className} aria-hidden="true" />
  return <CircleAlert className={className} aria-hidden="true" />
}

export function SectionTitle({ children, count, action }: { children: ReactNode; count?: number; action?: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-2 px-4 pt-6 pb-2 md:px-6">
      <h2 className="flex items-baseline gap-2 text-[12px] font-medium text-muted-foreground">
        {children}
        {count !== undefined && <span className="font-normal tabular-nums">{count}</span>}
      </h2>
      {action}
    </div>
  )
}
