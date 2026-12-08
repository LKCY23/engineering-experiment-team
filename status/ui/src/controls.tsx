// Project-level control dialogs: Manual/Autopilot + standing allow-reserved + worker limit, and + New native session.
import { Bot, Check, FolderGit2, Lock, Minus, Plus, SlidersHorizontal, UserCheck } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { ALLOWABLE_RESERVED, LOCKED_RESERVED, projectTitle, RESERVED_CLASSES, STARTABLE_ROLES } from './model'
import type { Project, ReservedClass } from './model'
import { Mono } from './parts'
import { useApp } from './state'
import { LOCALE } from './words'

function formatEnd(end: string | undefined, locale: string): string | null {
  if (!end) return null
  const parsed = Date.parse(end)
  return Number.isNaN(parsed) ? end : new Date(parsed).toLocaleString(locale, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

function ModeDialogBody({ project, onClose }: { project: Project; onClose: () => void }) {
  const { switchMode, setAllowedReserved, setWorkerLimit, canWriteProject, words, language } = useApp()
  const canWrite = canWriteProject(project.label)
  const mode = project.mode ?? { autopilot: false, since: 0, allowedReserved: [], workerLimit: 2 }
  const formattedEnd = formatEnd(mode.end, LOCALE[language])
  const [stopPhrase, setStopPhrase] = useState(formattedEnd ?? '')
  const allowed = mode.allowedReserved ?? []
  const limit = mode.workerLimit ?? 2

  const toggleClass = (cls: ReservedClass) => {
    if (!canWrite || LOCKED_RESERVED.includes(cls)) return
    const next = allowed.includes(cls) ? allowed.filter((c) => c !== cls) : [...allowed, cls]
    setAllowedReserved(project.label, next)
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle className="flex items-center gap-2 text-[16px]">
          <SlidersHorizontal className="size-4 text-muted-foreground" aria-hidden="true" />
          <span>{words.modeControlsTitle}</span>
          <Mono className="text-muted-foreground">· {projectTitle(project)}</Mono>
        </DialogTitle>
        <DialogDescription>{words.modeControlsDesc}</DialogDescription>
      </DialogHeader>

      <div className="space-y-4 py-1 text-[13px]">
        {/* Operating mode */}
        <section className="space-y-2.5 border-t pt-3">
          <p className="text-[12px] font-medium text-muted-foreground">{words.modeSwitchLabel}</p>
          <div className="grid grid-cols-2 gap-2">
            <button type="button" disabled={!canWrite} onClick={() => { if (mode.autopilot) switchMode(project.label, false) }}
              className={cn('flex items-center gap-2 rounded-md border px-3 py-2 text-left transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none disabled:opacity-50',
                !mode.autopilot ? 'border-primary bg-primary/10 font-medium text-foreground' : 'bg-background text-muted-foreground hover:bg-muted')}>
              <UserCheck className="size-4 shrink-0" aria-hidden="true" />
              <span>{words.manualMode}</span>
            </button>
            <button type="button" disabled={!canWrite} onClick={() => { if (!mode.autopilot) switchMode(project.label, true, stopPhrase) }}
              className={cn('flex items-center gap-2 rounded-md border px-3 py-2 text-left transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none disabled:opacity-50',
                mode.autopilot ? 'border-primary bg-primary/10 font-medium text-foreground' : 'bg-background text-muted-foreground hover:bg-muted')}>
              <Bot className="size-4 shrink-0" aria-hidden="true" />
              <span>{words.autopilotMode}</span>
            </button>
          </div>

          {!mode.autopilot ? (
            <div className="flex items-center gap-2">
              <Input value={stopPhrase} disabled={!canWrite} onChange={(event) => setStopPhrase(event.target.value)}
                placeholder={words.stopPhrasePlaceholder} aria-label={words.stopPhraseLabel} className="h-8 flex-1 text-[12px]" />
              <Button size="sm" disabled={!canWrite} onClick={() => switchMode(project.label, true, stopPhrase)}>
                {words.switchToAutopilot}
              </Button>
            </div>
          ) : (
            <div className="flex items-center justify-between gap-2 rounded-md border bg-muted/40 px-3 py-2 text-[12px]">
              <span className="text-muted-foreground tabular-nums">{formattedEnd ?? words.autopilotMode}</span>
              <Button size="sm" variant="outline" disabled={!canWrite} onClick={() => switchMode(project.label, false)}>
                {words.switchToManual}
              </Button>
            </div>
          )}

          {!mode.autopilot && mode.lastReport && (
            <div className="space-y-1 border-l-2 border-border pl-3 text-[12px] text-muted-foreground">
              <p className="font-medium text-foreground">{words.lastAutopilotReport}</p>
              <p>{words.reportMerged}: <span className="tabular-nums">{mode.lastReport.merged.length}</span> · {words.reportDecided}: <span className="tabular-nums">{mode.lastReport.decided.length}</span> · {words.reportWaiting}: <span className="tabular-nums">{mode.lastReport.waiting.length}</span></p>
            </div>
          )}
        </section>

        {/* Standing allow-reserved classes (v0.16.0) */}
        <section className="space-y-2 border-t pt-3">
          <p className="text-[12px] font-medium text-muted-foreground">{words.standingReservedLabel}</p>
          <p className="text-[12px] text-muted-foreground">{words.standingReservedHint}</p>
          <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
            {RESERVED_CLASSES.map((cls) => {
              const locked = !ALLOWABLE_RESERVED.includes(cls)
              const active = allowed.includes(cls)
              return (
                <button key={cls} type="button" disabled={!canWrite || locked} onClick={() => toggleClass(cls)}
                  aria-pressed={active}
                  className={cn('flex flex-col gap-0.5 rounded-md border px-2.5 py-2 text-left text-[12px] transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-55',
                    active && !locked ? 'border-primary bg-primary/10 text-foreground' : 'bg-background hover:bg-muted')}>
                  <span className="flex items-center justify-between gap-1">
                    <Mono className="font-medium">{cls}</Mono>
                    {locked ? <Lock className="size-3 text-danger" aria-hidden="true" /> : active && <Check className="size-3 text-primary" aria-hidden="true" />}
                  </span>
                  <span className="truncate text-[11px] text-muted-foreground">{locked ? words.hardLimitLocked : words.reservedClassName[cls]}</span>
                </button>
              )
            })}
          </div>
        </section>

        {/* Parallel writing-worker limit */}
        <section className="flex items-center justify-between gap-3 border-t pt-3">
          <div className="min-w-0">
            <p className="text-[12px] font-medium text-foreground">{words.workerLimitLabel}</p>
            <p className="text-[11px] text-muted-foreground">{words.workerLimitHint}</p>
          </div>
          <div className="flex shrink-0 items-center gap-1.5">
            <Button size="icon-sm" variant="outline" disabled={!canWrite || limit <= 0} aria-label="-" onClick={() => setWorkerLimit(project.label, limit - 1)}>
              <Minus className="size-3.5" aria-hidden="true" />
            </Button>
            <span className="w-7 text-center text-[14px] font-medium tabular-nums">{limit}</span>
            <Button size="icon-sm" variant="outline" disabled={!canWrite || limit >= 6} aria-label="+" onClick={() => setWorkerLimit(project.label, limit + 1)}>
              <Plus className="size-3.5" aria-hidden="true" />
            </Button>
          </div>
        </section>
      </div>

      <DialogFooter>
        <Button variant="outline" onClick={onClose}>{words.close}</Button>
      </DialogFooter>
    </>
  )
}

export function ModeDialog() {
  const { modeDialog, setModeDialog, projects } = useApp()
  const project = modeDialog ? projects.find((p) => p.label === modeDialog) : undefined
  return (
    <Dialog open={Boolean(project)} onOpenChange={(now) => { if (!now) setModeDialog(null) }}>
      <DialogContent className="sm:max-w-[500px]">
        {project && <ModeDialogBody project={project} onClose={() => setModeDialog(null)} />}
      </DialogContent>
    </Dialog>
  )
}

function NewSessionBody({
  project, initialRole, initialTaskId, onClose,
}: {
  project: Project; initialRole?: string; initialTaskId?: string; onClose: () => void
}) {
  const { startSession, canWriteProject, words } = useApp()
  const canWrite = canWriteProject(project.label)
  const validRole = initialRole && (STARTABLE_ROLES as readonly string[]).includes(initialRole) ? initialRole : 'developer'
  const [role, setRole] = useState<string>(validRole)
  const [taskId, setTaskId] = useState<string>(initialTaskId ?? '')
  const [prompt, setPrompt] = useState('')
  const openTasks = project.tasks.filter((task) => task.step < 4)
  const worktreeName = `.claude/worktrees/${role}${taskId ? `-${taskId.toLowerCase()}` : ''}`

  const submit = () => {
    if (!canWrite) return
    startSession(project.label, role, taskId || undefined, prompt)
    onClose()
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle className="text-[16px]">{words.newSessionTitle}</DialogTitle>
        <DialogDescription>{words.newSessionDesc}</DialogDescription>
      </DialogHeader>
      <div className="space-y-3 py-1 text-[13px]">
        <label className="block space-y-1">
          <span className="text-[12px] font-medium text-muted-foreground">{words.chooseRole}</span>
          <select value={role} onChange={(event) => setRole(event.target.value)}
            className="h-9 w-full rounded-md border bg-background px-2.5 text-[13px] focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
            {STARTABLE_ROLES.map((item) => <option key={item} value={item}>{words.role(item)}</option>)}
          </select>
        </label>
        <label className="block space-y-1">
          <span className="text-[12px] font-medium text-muted-foreground">{words.chooseTask}</span>
          <select value={taskId} onChange={(event) => setTaskId(event.target.value)}
            className="h-9 w-full rounded-md border bg-background px-2.5 text-[13px] focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
            <option value="">{words.noTaskOption}</option>
            {openTasks.map((task) => <option key={task.id} value={task.id}>{task.id} · {task.title}</option>)}
          </select>
        </label>
        <div className="flex items-center justify-between gap-2 rounded-md border bg-muted/40 px-3 py-2 text-[12px]">
          <span className="inline-flex items-center gap-1.5 text-muted-foreground"><FolderGit2 className="size-3.5" aria-hidden="true" />{words.worktreePreview}</span>
          <Mono className="truncate text-foreground">{worktreeName}</Mono>
        </div>
        <label className="block space-y-1">
          <span className="text-[12px] font-medium text-muted-foreground">{words.initialPromptLabel}</span>
          <Textarea value={prompt} onChange={(event) => setPrompt(event.target.value)} rows={3}
            placeholder={words.initialPromptPlaceholder} className="bg-background text-[13px]" />
        </label>
      </div>
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>{words.cancel}</Button>
        <Button disabled={!canWrite} onClick={submit}>{words.startSessionButton}</Button>
      </DialogFooter>
    </>
  )
}

export function NewSessionDialog() {
  const { newSessionDialog, setNewSessionDialog, projects } = useApp()
  const project = newSessionDialog ? projects.find((p) => p.label === newSessionDialog.project) : undefined
  return (
    <Dialog open={Boolean(project)} onOpenChange={(now) => { if (!now) setNewSessionDialog(null) }}>
      <DialogContent className="sm:max-w-[460px]">
        {project && (
          <NewSessionBody
            key={`${project.label}:${newSessionDialog?.role ?? ''}:${newSessionDialog?.taskId ?? ''}`}
            project={project}
            initialRole={newSessionDialog?.role}
            initialTaskId={newSessionDialog?.taskId}
            onClose={() => setNewSessionDialog(null)}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}
