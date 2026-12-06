// Pull request inspection & diff sheet, plus high-risk R1/R4 commit-pinned merge confirmation dialog.
import { ArrowUpRight, FileDiff, GitBranch, GitCommitHorizontal, GitMerge, MessageSquare, ShieldAlert, XCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { isHardLimitPr, liveApi } from './api'
import type { Project, PullDetail, ReservedClass } from './model'
import { Mono, PrCheckPill, ReservedPill } from './parts'
import { useApp } from './state'
import { since } from './words'

export function ConfirmMergeDialog({
  open, onOpenChange, prNumber, title, headOid, reserved, onConfirm,
}: {
  open: boolean; onOpenChange: (open: boolean) => void
  prNumber: number; title: string; headOid: string; reserved: ReservedClass[]
  onConfirm: () => void
}) {
  const { words, canWrite } = useApp()
  const hard = isHardLimitPr(reserved)
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[460px]">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-[16px]">
            {hard && <ShieldAlert className="size-4 text-danger" aria-hidden="true" />}
            {words.confirmMergeTitle(prNumber)}
          </DialogTitle>
          <DialogDescription>{hard ? words.confirmHardLimit : words.confirmReservedNote}</DialogDescription>
        </DialogHeader>
        <div className="space-y-3 border-y py-3 text-[13px]">
          <p className="font-medium text-foreground">{title}</p>
          <div className="flex items-center justify-between gap-2 text-[12px]">
            <span className="text-muted-foreground">{words.headCommit}</span>
            <Mono className="text-foreground">{headOid.slice(0, 12)}</Mono>
          </div>
          {reserved.length > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
              <span className="text-muted-foreground">{words.reservedClasses}</span>
              <span className="flex flex-wrap gap-1">{reserved.map((cls) => <ReservedPill key={cls} cls={cls} labelled />)}</span>
            </div>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>{words.cancel}</Button>
          <Button variant={hard ? 'destructive' : 'default'} disabled={!canWrite} onClick={() => { onConfirm(); onOpenChange(false) }}>
            <GitMerge data-icon="inline-start" aria-hidden="true" />{words.confirmMergeButton}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function DiffViewer({ diff }: { diff: string }) {
  const lines = diff.split('\n')
  return (
    <div className="overflow-x-auto rounded-md border bg-background">
      <pre className="min-w-max py-2 font-mono text-[11px] leading-[1.6]">
        {lines.map((line, index) => {
          const added = line.startsWith('+') && !line.startsWith('+++')
          const removed = line.startsWith('-') && !line.startsWith('---')
          const hunk = line.startsWith('@@') || line.startsWith('diff --git')
          return (
            <div key={index} className={cn('px-3',
              added && 'bg-positive/12 text-positive',
              removed && 'bg-danger/12 text-danger',
              hunk && 'bg-muted/60 text-muted-foreground')}>
              {line || ' '}
            </div>
          )
        })}
      </pre>
    </div>
  )
}

function PrSheetBody({ project, detail }: { project: Project; detail: PullDetail }) {
  const { mergePr, commentPr, canWriteProject, words } = useApp()
  const canWrite = canWriteProject(project.label)
  const [commentOpen, setCommentOpen] = useState(false)
  const [comment, setComment] = useState('')
  const [confirmOpen, setConfirmOpen] = useState(false)

  const reviewGate = detail.checks.find((c) => c.name === 'review-gate')
  const checksReady = detail.checks.every((c) => c.state === 'passing')
  const needsConfirm = detail.reserved.length > 0

  const handleMergeClick = () => {
    if (!canWrite || detail.merged || detail.closed) return
    if (needsConfirm) {
      setConfirmOpen(true)
      return
    }
    mergePr(project.label, detail.number, detail.headOid, false)
  }

  return (
    <>
      <SheetHeader className="border-b px-5 pt-5 pb-4">
        <SheetDescription asChild>
          <div className="flex flex-wrap items-center gap-2 text-[12px] text-muted-foreground">
            <Mono className="text-foreground">#{detail.number}</Mono>
            <span className="inline-flex items-center gap-1"><GitBranch className="size-3" aria-hidden="true" /><Mono>{detail.branch}</Mono></span>
            <span className="inline-flex items-center gap-1"><GitCommitHorizontal className="size-3" aria-hidden="true" /><Mono>{detail.headOid.slice(0, 7)}</Mono></span>
          </div>
        </SheetDescription>
        <SheetTitle className="text-[16px] leading-snug">{detail.title}</SheetTitle>
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          {detail.checks.map((check) => <PrCheckPill key={check.name} check={check} />)}
          {detail.reserved.map((cls) => <ReservedPill key={cls} cls={cls} />)}
        </div>
      </SheetHeader>

      <div className="min-h-0 flex-1 overflow-y-auto">
        <section className="border-b px-5 py-4">
          <h3 className="mb-2 flex items-center gap-1.5 text-[12px] font-medium text-muted-foreground">
            <FileDiff className="size-3.5" aria-hidden="true" />
            <span>{words.prFiles}</span>
            <span className="font-normal tabular-nums">{detail.files.length}</span>
          </h3>
          <ul className="divide-y divide-border/70 border-y border-border/70">
            {detail.files.map((file) => (
              <li key={file.path} className="flex items-center justify-between gap-2 py-1.5 text-[12px]">
                <span className="flex min-w-0 items-center gap-2">
                  <Mono className="truncate text-foreground">{file.path}</Mono>
                  {file.reserved && <ReservedPill cls={file.reserved} />}
                </span>
                <span className="shrink-0 font-mono text-[11px] tabular-nums">
                  <span className="text-positive">+{file.additions}</span>{' '}
                  <span className="text-danger">-{file.deletions}</span>
                </span>
              </li>
            ))}
          </ul>
        </section>

        <section className="border-b px-5 py-4">
          <h3 className="mb-2 text-[12px] font-medium text-muted-foreground">{words.prDiff}</h3>
          <DiffViewer diff={detail.diff} />
        </section>

        {detail.comments && detail.comments.length > 0 && (
          <section className="border-b px-5 py-4">
            <h3 className="mb-2 text-[12px] font-medium text-muted-foreground">{words.prComments}</h3>
            <ul className="space-y-2">
              {detail.comments.map((entry, idx) => (
                <li key={idx} className="border-l-2 border-border pl-3 text-[12px]">
                  <span className="font-medium text-foreground">{words.role(entry.author)}</span>{' '}
                  <span className="text-muted-foreground tabular-nums">· {since(words, entry.ago)}</span>
                  <p className="mt-0.5 text-muted-foreground">{entry.body}</p>
                </li>
              ))}
            </ul>
          </section>
        )}

        {commentOpen && (
          <section className="px-5 py-4">
            <Textarea value={comment} disabled={!canWrite} onChange={(event) => setComment(event.target.value)}
              rows={3} placeholder={words.commentPlaceholder} className="bg-background text-[13px]" />
            <div className="mt-2 flex items-center justify-end gap-2">
              <Button size="sm" variant="ghost" onClick={() => { setCommentOpen(false); setComment('') }}>{words.cancel}</Button>
              <Button size="sm" disabled={!canWrite || !comment.trim()}
                onClick={() => { commentPr(project.label, detail.number, comment, false); setComment(''); setCommentOpen(false) }}>
                {words.postComment}
              </Button>
            </div>
          </section>
        )}
      </div>

      <footer className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-t bg-card px-5 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <div className="flex flex-wrap items-center gap-1.5">
          <Button size="sm" variant="outline" disabled={!canWrite} className="max-md:h-10" onClick={() => setCommentOpen((now) => !now)}>
            <MessageSquare data-icon="inline-start" aria-hidden="true" />{words.addComment}
          </Button>
          <Button size="sm" variant="ghost" disabled={!canWrite || detail.closed || detail.merged} className="text-danger hover:text-danger max-md:h-10"
            onClick={() => commentPr(project.label, detail.number, comment, true)}>
            <XCircle data-icon="inline-start" aria-hidden="true" />{words.closePull}
          </Button>
          {detail.url && (
            <Button asChild size="sm" variant="ghost" className="max-md:h-10">
              <a href={detail.url} target="_blank" rel="noreferrer">
                {words.openOnGitHub}<ArrowUpRight data-icon="inline-end" aria-hidden="true" />
              </a>
            </Button>
          )}
        </div>
        <Button size="sm" disabled={!canWrite || !checksReady || detail.merged || detail.closed} className="max-md:h-10 max-md:w-full" onClick={handleMergeClick}>
          <GitMerge data-icon="inline-start" aria-hidden="true" />
          {!checksReady && reviewGate?.state === 'pending' ? words.prWaitingReviewGate : words.mergeAtCommit(detail.headOid.slice(0, 7))}
        </Button>
      </footer>

      <ConfirmMergeDialog
        open={confirmOpen}
        onOpenChange={setConfirmOpen}
        prNumber={detail.number}
        title={detail.title}
        headOid={detail.headOid}
        reserved={detail.reserved}
        onConfirm={() => mergePr(project.label, detail.number, detail.headOid, true)}
      />
    </>
  )
}

export function PrSheet() {
  const { panel, open, projects, sampling, words } = useApp()
  const project = panel?.kind === 'pr' ? projects.find((candidate) => candidate.label === panel.project) : undefined
  const cachedDetail = panel?.kind === 'pr' && project ? project.pulls?.[panel.pr] : undefined
  const activeKey = !sampling && panel?.kind === 'pr' && !cachedDetail ? `${panel.project}:${panel.pr}` : ''
  const [liveState, setLiveState] = useState<{ key: string; detail: PullDetail | null; error: string | null }>({
    key: '', detail: null, error: null,
  })

  useEffect(() => {
    if (!activeKey || panel?.kind !== 'pr') return
    let cancelled = false
    void liveApi.getPrDetail(panel.project, panel.pr).then((detail) => {
      if (!cancelled) setLiveState({ key: activeKey, detail, error: null })
    }).catch((err: unknown) => {
      if (!cancelled) setLiveState({ key: activeKey, detail: null, error: err instanceof Error ? err.message : 'Failed to load' })
    })
    return () => { cancelled = true }
  }, [activeKey, panel])

  const liveDetail = liveState.key === activeKey ? liveState.detail : null
  const error = liveState.key === activeKey ? liveState.error : null
  const detail = cachedDetail ?? liveDetail
  const isOpen = panel?.kind === 'pr' && Boolean(project)
  return (
    <Sheet open={isOpen} onOpenChange={(now) => { if (!now) open(null) }}>
      <SheetContent className="gap-0 p-0 data-[side=right]:w-full data-[side=right]:sm:max-w-[680px]">
        {project && detail ? (
          <PrSheetBody project={project} detail={detail} />
        ) : (
          <div className="p-6 text-[13px] text-muted-foreground">
            {error ? error : words.asking}
          </div>
        )}
      </SheetContent>
    </Sheet>
  )
}
