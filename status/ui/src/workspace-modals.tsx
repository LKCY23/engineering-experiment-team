// Dashboard workspace project management: 4-item action menu, Add Project, Rename, and Remove confirmation modals.
import { Archive, ArchiveRestore, ArrowDown, ArrowUp, FolderGit2, FolderPlus, Laptop, MoreHorizontal, Pencil, Pin, PinOff, Plus, Server, Trash2 } from 'lucide-react'
import { DropdownMenu as DropdownMenuPrimitive } from 'radix-ui'
import { useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { moveLabelInOrder } from './api'
import { projectTitle } from './model'
import type { Project } from './model'
import { Mono } from './parts'
import { useApp } from './state'

/** Accessible project menu (Pin/Unpin, Rename, Archive/Unarchive, mobile-only Move up/down, Remove from board). */
export function ProjectActionMenu({
  project,
  onStartInlineRename,
  groupKey,
  orderedLabels,
  className,
}: {
  project: Project
  onStartInlineRename?: () => void
  groupKey?: string
  orderedLabels?: string[]
  className?: string
}) {
  const { canWrite, togglePinProject, toggleArchiveProject, reorderProjects, setRenameProjectTarget, setForgetTarget, words } = useApp()

  if (!canWrite) return null
  const isOffline = project.machineOnline === false
  const canReorder = Boolean(groupKey && orderedLabels && orderedLabels.length > 1)
  const orderIdx = orderedLabels ? orderedLabels.indexOf(project.label) : -1
  const canMoveUp = canReorder && orderIdx > 0
  const canMoveDown = canReorder && orderIdx >= 0 && orderIdx < (orderedLabels?.length ?? 0) - 1
  const itemCls = 'flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-left outline-none transition-colors focus:bg-muted data-[disabled]:pointer-events-none data-[disabled]:opacity-40 max-md:py-2.5 max-md:text-[13px]'

  return (
    <div className={cn('relative shrink-0', className)} onClick={(e) => e.stopPropagation()}>
      <DropdownMenuPrimitive.Root>
        <DropdownMenuPrimitive.Trigger asChild>
          <button
            type="button"
            aria-label={words.manageProject}
            onClick={(e) => e.stopPropagation()}
            className="flex size-6 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none data-[state=open]:bg-muted data-[state=open]:text-foreground max-md:size-9"
          >
            <MoreHorizontal className="size-3.5 max-md:size-4" aria-hidden="true" />
          </button>
        </DropdownMenuPrimitive.Trigger>

        <DropdownMenuPrimitive.Portal>
          <DropdownMenuPrimitive.Content
            align="end"
            sideOffset={4}
            collisionPadding={10}
            onClick={(e) => e.stopPropagation()}
            className="z-[60] w-44 rounded-lg border bg-popover p-1 text-[12px] text-popover-foreground shadow-lg"
          >
            {!project.archived && (
              <DropdownMenuPrimitive.Item
                className={itemCls}
                onSelect={() => togglePinProject(project.label)}
              >
                {project.pinned
                  ? <PinOff className="size-3.5 text-muted-foreground" aria-hidden="true" />
                  : <Pin className="size-3.5 text-muted-foreground" aria-hidden="true" />}
                <span>{project.pinned ? words.unpinProject : words.pinProject}</span>
              </DropdownMenuPrimitive.Item>
            )}
            <DropdownMenuPrimitive.Item
              className={itemCls}
              onSelect={() => {
                if (onStartInlineRename) onStartInlineRename()
                else setRenameProjectTarget(project)
              }}
            >
              <Pencil className="size-3.5 text-muted-foreground" aria-hidden="true" />
              <span>{words.renameProject}</span>
            </DropdownMenuPrimitive.Item>
            <DropdownMenuPrimitive.Item
              className={itemCls}
              onSelect={() => toggleArchiveProject(project.label)}
            >
              {project.archived
                ? <ArchiveRestore className="size-3.5 text-muted-foreground" aria-hidden="true" />
                : <Archive className="size-3.5 text-muted-foreground" aria-hidden="true" />}
              <span>{project.archived ? words.unarchiveProject : words.archiveProject}</span>
            </DropdownMenuPrimitive.Item>
            {canReorder && groupKey && orderedLabels && (
              <>
                <DropdownMenuPrimitive.Separator className="my-1 border-t md:hidden" />
                <DropdownMenuPrimitive.Item
                  disabled={!canMoveUp}
                  className={cn(itemCls, 'md:hidden')}
                  onSelect={() => reorderProjects(groupKey, moveLabelInOrder(orderedLabels, project.label, -1))}
                >
                  <ArrowUp className="size-3.5 text-muted-foreground" aria-hidden="true" />
                  <span>{words.moveUp}</span>
                </DropdownMenuPrimitive.Item>
                <DropdownMenuPrimitive.Item
                  disabled={!canMoveDown}
                  className={cn(itemCls, 'md:hidden')}
                  onSelect={() => reorderProjects(groupKey, moveLabelInOrder(orderedLabels, project.label, 1))}
                >
                  <ArrowDown className="size-3.5 text-muted-foreground" aria-hidden="true" />
                  <span>{words.moveDown}</span>
                </DropdownMenuPrimitive.Item>
              </>
            )}
            <DropdownMenuPrimitive.Separator className="my-1 border-t" />
            <DropdownMenuPrimitive.Item
              disabled={isOffline}
              className={cn(itemCls, 'text-danger focus:bg-danger/10 focus:text-danger')}
              onSelect={() => setForgetTarget(project)}
            >
              <Trash2 className="size-3.5" aria-hidden="true" />
              <span>{words.removeFromBoard}</span>
            </DropdownMenuPrimitive.Item>
          </DropdownMenuPrimitive.Content>
        </DropdownMenuPrimitive.Portal>
      </DropdownMenuPrimitive.Root>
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
