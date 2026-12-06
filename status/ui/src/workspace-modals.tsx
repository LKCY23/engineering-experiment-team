// Dashboard workspace project management: 4-item action menu, Add Project, Rename, and Remove confirmation modals.
import { Archive, ArchiveRestore, FolderGit2, FolderPlus, Laptop, MoreHorizontal, Pencil, Pin, PinOff, Plus, Server, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { projectTitle } from './model'
import type { Project } from './model'
import { Mono } from './parts'
import { useApp } from './state'

/** Accessible 4-item project menu (Pin/Unpin, Rename, Archive/Unarchive, Remove from board). */
export function ProjectActionMenu({
  project,
  onStartInlineRename,
  className,
}: {
  project: Project
  onStartInlineRename?: () => void
  className?: string
}) {
  const { canWrite, togglePinProject, toggleArchiveProject, setRenameProjectTarget, setForgetTarget, words } = useApp()
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onPointer = (event: MouseEvent | TouchEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) setOpen(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    window.addEventListener('mousedown', onPointer)
    window.addEventListener('touchstart', onPointer, { passive: true })
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('mousedown', onPointer)
      window.removeEventListener('touchstart', onPointer)
      window.removeEventListener('keydown', onKey)
    }
  }, [open])

  if (!canWrite) return null
  const isOffline = project.machineOnline === false

  return (
    <div ref={containerRef} className={cn('relative shrink-0', className)} onClick={(e) => e.stopPropagation()}>
      <button
        type="button"
        aria-label={words.manageProject}
        aria-expanded={open}
        aria-haspopup="menu"
        onClick={(e) => { e.stopPropagation(); setOpen((v) => !v) }}
        className={cn(
          'flex size-6 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:size-9',
          open && 'bg-muted text-foreground',
        )}
      >
        <MoreHorizontal className="size-3.5 max-md:size-4" aria-hidden="true" />
      </button>

      {open && (
        <div
          role="menu"
          className="absolute top-full right-0 z-50 mt-1 w-44 rounded-lg border bg-popover p-1 text-[12px] text-popover-foreground shadow-lg"
        >
          {!project.archived && (
            <button
              type="button"
              role="menuitem"
              onClick={() => { setOpen(false); togglePinProject(project.label) }}
              className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left transition-colors hover:bg-muted focus-visible:bg-muted focus-visible:outline-none max-md:py-2.5 max-md:text-[13px]"
            >
              {project.pinned
                ? <PinOff className="size-3.5 text-muted-foreground" aria-hidden="true" />
                : <Pin className="size-3.5 text-muted-foreground" aria-hidden="true" />}
              <span>{project.pinned ? words.unpinProject : words.pinProject}</span>
            </button>
          )}
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOpen(false)
              if (onStartInlineRename) onStartInlineRename()
              else setRenameProjectTarget(project)
            }}
            className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left transition-colors hover:bg-muted focus-visible:bg-muted focus-visible:outline-none max-md:py-2.5 max-md:text-[13px]"
          >
            <Pencil className="size-3.5 text-muted-foreground" aria-hidden="true" />
            <span>{words.renameProject}</span>
          </button>
          <button
            type="button"
            role="menuitem"
            onClick={() => { setOpen(false); toggleArchiveProject(project.label) }}
            className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left transition-colors hover:bg-muted focus-visible:bg-muted focus-visible:outline-none max-md:py-2.5 max-md:text-[13px]"
          >
            {project.archived
              ? <ArchiveRestore className="size-3.5 text-muted-foreground" aria-hidden="true" />
              : <Archive className="size-3.5 text-muted-foreground" aria-hidden="true" />}
            <span>{project.archived ? words.unarchiveProject : words.archiveProject}</span>
          </button>
          <div className="my-1 border-t" role="separator" />
          <button
            type="button"
            role="menuitem"
            disabled={isOffline}
            onClick={() => { setOpen(false); setForgetTarget(project) }}
            className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-danger transition-colors hover:bg-danger/10 focus-visible:bg-danger/10 focus-visible:outline-none disabled:opacity-40 max-md:py-2.5 max-md:text-[13px]"
          >
            <Trash2 className="size-3.5" aria-hidden="true" />
            <span>{words.removeFromBoard}</span>
          </button>
        </div>
      )}
    </div>
  )
}

export function AddProjectDialog() {
  const { addProjectMachine, setAddProjectMachine, machines, addProjectOnMachine, words } = useApp()
  const onlineMachines = machines.filter((m) => m.online)
  const [machineId, setMachineId] = useState<string>('')
  const [path, setPath] = useState('')
  const [title, setTitle] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (!addProjectMachine) return
    const valid = onlineMachines.find((m) => m.id === addProjectMachine) ?? onlineMachines[0]
    setMachineId(valid?.id ?? '')
    setPath('')
    setTitle('')
    setSubmitting(false)
  }, [addProjectMachine])

  const selectedMachine = machines.find((m) => m.id === machineId) ?? onlineMachines[0]
  const discovered = selectedMachine?.discoveredRepos ?? []

  const submit = async (targetPath: string, targetTitle?: string) => {
    if (!selectedMachine || !targetPath.trim() || submitting) return
    setSubmitting(true)
    const ok = await addProjectOnMachine(selectedMachine.id, targetPath, targetTitle)
    setSubmitting(false)
    if (ok) setAddProjectMachine(null)
  }

  return (
    <Dialog open={addProjectMachine !== null} onOpenChange={(v) => { if (!v) setAddProjectMachine(null) }}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-[15px]">
            <FolderPlus className="size-4 text-primary" aria-hidden="true" />
            <span>{words.addProjectTitle}</span>
          </DialogTitle>
          <DialogDescription>{words.addProjectDesc}</DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-1 text-[13px]">
          {onlineMachines.length > 1 && (
            <div className="space-y-1.5">
              <label className="text-[12px] font-medium text-muted-foreground">{words.targetMachineLabel}</label>
              <div className="flex flex-wrap gap-1.5">
                {onlineMachines.map((m) => {
                  const active = m.id === selectedMachine?.id
                  return (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setMachineId(m.id)}
                      className={cn(
                        'inline-flex h-8 items-center gap-1.5 rounded-md border px-2.5 text-[12px] transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
                        active ? 'border-primary bg-primary/10 font-medium text-foreground' : 'bg-background text-muted-foreground hover:bg-muted',
                      )}
                    >
                      {m.role === 'hub' ? <Server className="size-3.5" aria-hidden="true" /> : <Laptop className="size-3.5" aria-hidden="true" />}
                      <span>{m.name}</span>
                    </button>
                  )
                })}
              </div>
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="add-project-path" className="text-[12px] font-medium text-muted-foreground">{words.projectPathLabel}</label>
            <Input
              id="add-project-path"
              value={path}
              onChange={(e) => setPath(e.target.value)}
              placeholder={words.projectPathPlaceholder}
              className="font-mono text-[12px]"
              onKeyDown={(e) => { if (e.key === 'Enter' && path.trim()) void submit(path, title) }}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="add-project-title" className="text-[12px] font-medium text-muted-foreground">{words.projectDisplayNameLabel}</label>
            <Input
              id="add-project-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={words.projectDisplayNamePlaceholder}
              onKeyDown={(e) => { if (e.key === 'Enter' && path.trim()) void submit(path, title) }}
            />
          </div>

          {discovered.length > 0 && (
            <div className="space-y-2 border-t pt-3">
              <p className="text-[12px] font-medium text-muted-foreground">{words.discoveredReposLabel}</p>
              <div className="max-h-44 space-y-1.5 overflow-y-auto">
                {discovered.map((repo) => (
                  <div key={repo.path} className="flex items-center justify-between gap-3 rounded-lg border bg-secondary/40 px-3 py-2">
                    <div className="flex min-w-0 items-center gap-2.5">
                      <FolderGit2 className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                      <div className="min-w-0">
                        <p className="truncate text-[13px] font-medium">{repo.title}</p>
                        <Mono className="block truncate text-[11px] text-muted-foreground">{repo.displayPath}</Mono>
                      </div>
                    </div>
                    <Button size="sm" variant="outline" disabled={submitting} onClick={() => void submit(repo.path)}>
                      <Plus className="size-3.5" aria-hidden="true" />{words.addProject}
                    </Button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => setAddProjectMachine(null)}>{words.cancel}</Button>
          <Button disabled={!selectedMachine || !path.trim() || submitting} onClick={() => void submit(path, title)}>
            {words.addProjectSubmit}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export function RenameProjectDialog() {
  const { renameProjectTarget, setRenameProjectTarget, renameProject, words } = useApp()
  const [draft, setDraft] = useState('')

  useEffect(() => {
    if (renameProjectTarget) setDraft(projectTitle(renameProjectTarget))
  }, [renameProjectTarget])

  const submit = () => {
    if (!renameProjectTarget) return
    renameProject(renameProjectTarget.label, draft)
    setRenameProjectTarget(null)
  }

  return (
    <Dialog open={renameProjectTarget !== null} onOpenChange={(v) => { if (!v) setRenameProjectTarget(null) }}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="text-[15px]">{words.renameProjectTitle}</DialogTitle>
          <DialogDescription>{words.emptyTitleResetHint}</DialogDescription>
        </DialogHeader>
        <div className="py-2">
          <Input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            autoFocus
            onKeyDown={(e) => { if (e.key === 'Enter') submit() }}
          />
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => setRenameProjectTarget(null)}>{words.cancel}</Button>
          <Button onClick={submit}>{words.save}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export function ForgetProjectDialog() {
  const { forgetTarget, setForgetTarget, confirmForgetProject, words } = useApp()
  const name = forgetTarget ? projectTitle(forgetTarget) : ''

  return (
    <Dialog open={forgetTarget !== null} onOpenChange={(v) => { if (!v) setForgetTarget(null) }}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="text-[15px]">{words.removeProjectTitle(name)}</DialogTitle>
          <DialogDescription>{words.removeProjectDesc}</DialogDescription>
        </DialogHeader>
        {forgetTarget?.path && (
          <div className="rounded-md border bg-secondary/50 px-3 py-2 text-[12px]">
            <Mono className="text-muted-foreground">{forgetTarget.path}</Mono>
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={() => setForgetTarget(null)}>{words.cancel}</Button>
          <Button
            variant="destructive"
            onClick={() => {
              if (forgetTarget) confirmForgetProject(forgetTarget)
              setForgetTarget(null)
            }}
          >
            {words.removeProjectButton}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
