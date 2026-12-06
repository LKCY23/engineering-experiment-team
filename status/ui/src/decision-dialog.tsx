// Interactive board-decision dialog (`DecisionDialog`) and inline quick-decision bar (`InlineDecisionBar`).
import { ArrowUpRight, FileDiff, MessageSquare, Send } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { projectTitle } from './model'
import type { Project, Waiting } from './model'
import { Mono } from './parts'
import { useApp } from './state'
import { since } from './words'

/** Inline 1-line decision composer shown directly below `decide` items in InboxView. */
export function InlineDecisionBar({ project, item }: { project: Project; item: Waiting }) {
  const { submitDecision, canWriteProject, words } = useApp()
  const canWrite = canWriteProject(project.label)
  const [text, setText] = useState('')

  const send = () => {
    if (!canWrite || !text.trim()) return
    submitDecision(project.label, item.id, text)
    setText('')
  }

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-secondary/35 p-2">
      <Input
        value={text}
        disabled={!canWrite}
        onChange={(e) => setText(e.target.value)}
        placeholder={words.decisionInputPlaceholder}
        onKeyDown={(e) => { if (e.key === 'Enter' && text.trim()) send() }}
        className="h-8 min-w-[200px] flex-1 bg-background text-[12px]"
      />
      <Button size="sm" disabled={!canWrite || !text.trim()} onClick={send}>
        <Send className="size-3.5" aria-hidden="true" />
        <span>{words.sendDecisionButton}</span>
      </Button>
    </div>
  )
}

function DecisionDialogBody({ project, item, onClose }: { project: Project; item: Waiting; onClose: () => void }) {
  const { open, submitDecision, canWriteProject, words } = useApp()
  const canWrite = canWriteProject(project.label)
  const [text, setText] = useState('')

  useEffect(() => { setText('') }, [item.id])

  const coord = project.roles.find((r) => r.role === 'coordinator')
  const prNum = item.pr ?? item.refPr

  const send = () => {
    if (!canWrite || !text.trim()) return
    submitDecision(project.label, item.id, text)
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle className="flex flex-wrap items-center gap-2 text-[15px]">
          <span>{words.decisionTitle}</span>
          {item.itemNo && <Mono className="rounded border bg-secondary px-1.5 py-0.5 text-[11px] font-medium text-warning">{item.itemNo}</Mono>}
          <span className="text-[12px] font-normal text-muted-foreground">· {projectTitle(project)} · {since(words, item.ago)}</span>
        </DialogTitle>
        <DialogDescription className="sr-only">{item.title}</DialogDescription>
      </DialogHeader>

      <div className="space-y-4 py-1 text-[13px]">
        <section className="space-y-1.5">
          <p className="text-[11px] font-medium text-muted-foreground">{words.decisionWhatLabel}</p>
          <p className="leading-relaxed whitespace-pre-wrap text-foreground">{item.title}</p>
        </section>

        {item.blocks && (
          <section className="space-y-1">
            <p className="text-[11px] font-medium text-muted-foreground">{words.decisionBlocksLabel}</p>
            <p className="text-[12px] text-muted-foreground">{item.blocks}</p>
          </section>
        )}

        {item.where && (
          <section className="space-y-1 rounded-lg border border-warning/30 bg-warning/8 px-3 py-2.5">
            <p className="text-[11px] font-medium text-warning">{words.decisionHowLabel}</p>
            <p className="text-[12px] leading-relaxed text-foreground">{item.where}</p>
          </section>
        )}

        {prNum && (
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="outline" onClick={() => open({ kind: 'pr', project: project.label, pr: prNum })}>
              <FileDiff className="size-3.5" aria-hidden="true" />
              <span>{words.inspectRefPr(prNum)}</span>
              {item.refPrState === 'merged' && (
                <span className="ml-1 rounded bg-positive/15 px-1.5 py-0.5 text-[10px] leading-[14px] text-positive">
                  {words.prMergedBadge}
                </span>
              )}
            </Button>
            {item.url && (
              <Button asChild size="sm" variant="ghost">
                <a href={item.url} target="_blank" rel="noreferrer">
                  <span>{words.openOnGitHub}</span>
                  <ArrowUpRight className="size-3.5" aria-hidden="true" />
                </a>
              </Button>
            )}
          </div>
        )}

        <section className="space-y-2 border-t pt-3">
          <Textarea
            value={text}
            disabled={!canWrite}
            onChange={(e) => setText(e.target.value)}
            placeholder={words.decisionInputPlaceholder}
            rows={3}
            onKeyDown={(e) => {
              if ((e.metaKey || e.ctrlKey) && e.key === 'Enter' && text.trim()) {
                e.preventDefault()
                send()
              }
            }}
            className="text-[13px]"
          />
          <p className="text-[11px] text-muted-foreground">{words.composerHint}</p>
        </section>
      </div>

      <DialogFooter className="sm:justify-between">
        {coord ? (
          <Button
            size="sm"
            variant="ghost"
            onClick={() => open({ kind: 'role', project: project.label, id: 'coordinator', tab: 'conversation' })}
          >
            <MessageSquare className="size-3.5" aria-hidden="true" />
            <span>{words.openCoordinatorChat}</span>
          </Button>
        ) : <span />}
        <div className="flex items-center gap-2">
          <Button variant="outline" onClick={onClose}>{words.cancel}</Button>
          <Button disabled={!canWrite || !text.trim()} onClick={send}>
            <Send className="size-3.5" aria-hidden="true" />
            <span>{words.sendDecisionButton}</span>
          </Button>
        </div>
      </DialogFooter>
    </>
  )
}

export function DecisionDialog() {
  const { panel, open, projects } = useApp()
  const isDecision = panel?.kind === 'decision'
  const project = isDecision ? projects.find((p) => p.label === panel.project) : undefined
  const item = isDecision ? project?.waiting.find((w) => w.id === panel.id) : undefined

  return (
    <Dialog open={Boolean(project && item)} onOpenChange={(v) => { if (!v) open(null) }}>
      <DialogContent className="sm:max-w-xl">
        {project && item && <DecisionDialogBody project={project} item={item} onClose={() => open(null)} />}
      </DialogContent>
    </Dialog>
  )
}
