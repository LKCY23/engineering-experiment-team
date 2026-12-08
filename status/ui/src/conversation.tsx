// Unified native Claude session conversation timeline, inline approval/question bar, queue strip and composer.
import { Brain, Check, ChevronDown, ChevronRight, Clock, FileCode2, Hand, Laptop, MessageSquare, Pencil, Send, Slash, Square, Terminal, Trash2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { liveApi, mapServerQueue } from './api'
import { roleKey } from './model'
import type { Asks, Project, QueuedMessage, Role, ToolCallBlock, TurnMessage } from './model'
import { Mono } from './parts'
import { useApp, useWords } from './state'
import { since } from './words'

function ThinkingRow({ text, seconds }: { text: string; seconds?: number }) {
  const words = useWords()
  const [open, setOpen] = useState(false)
  return (
    <div className="mb-2">
      <button type="button" onClick={() => setOpen((now) => !now)}
        className="inline-flex items-center gap-1.5 rounded py-1 text-[12px] text-muted-foreground transition-colors hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:min-h-10">
        {open ? <ChevronDown className="size-3.5" aria-hidden="true" /> : <ChevronRight className="size-3.5" aria-hidden="true" />}
        <Brain className="size-3.5" aria-hidden="true" />
        <span>{words.thinkingLabel(seconds)}</span>
      </button>
      {open && (
        <p className="mt-1 border-l-2 border-border pl-3 text-[12px] leading-relaxed text-muted-foreground">{text}</p>
      )}
    </div>
  )
}

function ToolRow({ tool, project, sessionId, sampling }: { tool: ToolCallBlock; project: string; sessionId?: string; sampling: boolean }) {
  const words = useWords()
  const [open, setOpen] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [loadedOutput, setLoadedOutput] = useState<string | null>(null)
  const isShell = tool.name.toLowerCase() === 'bash'
  const full = tool.fullOutput ?? loadedOutput
  const shownOutput = expanded && full ? full : tool.output

  const toggleExpand = () => {
    if (!expanded && !full && !sampling && sessionId) {
      void liveApi.getToolOutput(project, sessionId, tool.id).then((res) => {
        setLoadedOutput(res.output)
        setExpanded(true)
      }).catch(() => { /* keep folded output on network error */ })
      return
    }
    setExpanded((now) => !now)
  }

  return (
    <div className="my-1.5 border-y border-border/70 bg-muted/30">
      <button type="button" onClick={() => setOpen((now) => !now)}
        className="flex w-full items-center gap-2 px-2.5 py-2 text-left text-[12px] transition-colors hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:min-h-10">
        {open ? <ChevronDown className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" /> : <ChevronRight className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />}
        {isShell ? <Terminal className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" /> : <FileCode2 className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />}
        <Mono className="shrink-0 font-medium text-foreground">{tool.name}</Mono>
        <Mono className="min-w-0 flex-1 truncate text-muted-foreground">{tool.summary}</Mono>
        <span className={cn('size-1.5 shrink-0 rounded-full', tool.error ? 'bg-danger' : 'bg-positive')} aria-hidden="true" />
      </button>
      {open && (
        <div className="border-t border-border/70 px-2.5 py-2">
          <pre className="max-h-56 overflow-auto font-mono text-[11px] leading-relaxed text-muted-foreground whitespace-pre-wrap break-words">{shownOutput}</pre>
          {tool.truncated && (full || (!sampling && sessionId)) && (
            <button type="button" onClick={toggleExpand}
              className="mt-1.5 text-[11px] font-medium text-primary hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
              {expanded ? words.collapseOutput : words.showFullOutput}
            </button>
          )}
        </div>
      )}
    </div>
  )
}

function MessageRow({ message, roleName, project, sessionId, sampling }: { message: TurnMessage; roleName: string; project: string; sessionId?: string; sampling: boolean }) {
  const words = useWords()
  const isUser = message.role === 'user'
  return (
    <article className={cn('border-b border-border/60 px-5 py-3.5', isUser && 'bg-muted/35')}>
      <div className="mb-1.5 flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span className={cn('font-medium', isUser ? 'text-foreground' : 'text-muted-foreground')}>
          {isUser ? words.authorLabel : words.role(roleName)}
        </span>
        <span className="tabular-nums">{since(words, message.ago)}</span>
      </div>
      {message.thinking && <ThinkingRow text={message.thinking} seconds={message.thinkingSeconds} />}
      {message.tools && message.tools.length > 0 && (
        <div className="mb-2">
          {message.tools.map((tool) => <ToolRow key={tool.id} tool={tool} project={project} sessionId={sessionId} sampling={sampling} />)}
        </div>
      )}
      <div className="max-w-[70ch] space-y-2 text-[13px] leading-relaxed">
        {message.text.map((paragraph, index) => <p key={index}>{paragraph}</p>)}
      </div>
      {message.streaming && (
        <p className="mt-2 inline-flex items-center gap-1.5 text-[12px] text-primary">
          <span className="size-1.5 rounded-full bg-primary motion-safe:animate-pulse" aria-hidden="true" />
          {words.streamingReply}
        </p>
      )}
    </article>
  )
}

/** Inline permission or structured `AskUserQuestion` block pinned directly above the composer. */
export function InlineAskBar({ project, waitingId, roleName, asks, compact = false, hasLiveApproval = true }: {
  project: string; waitingId: string; roleName?: string; asks: Asks; compact?: boolean; hasLiveApproval?: boolean
}) {
  const { open, resolveApproval, canWriteProject, words } = useApp()
  const canWrite = canWriteProject(project)
  const [selectedMap, setSelectedMap] = useState<Record<number, string[]>>({})
  const [customMap, setCustomMap] = useState<Record<number, string>>({})
  const questions = asks.questions ?? []

  if (asks.what === 'permission') {
    return (
      <div className={cn('space-y-2', !compact && 'border-t bg-muted/45 px-5 py-3')}>
        {asks.command && (
          <div className="flex items-center gap-2 overflow-x-auto rounded border bg-background px-2.5 py-1.5">
            <Terminal className="size-3.5 shrink-0 text-warning" aria-hidden="true" />
            <Mono className="text-foreground whitespace-nowrap">{asks.command}</Mono>
          </div>
        )}
        {!hasLiveApproval ? (
          <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-warning">
            <span className="inline-flex items-center gap-1.5">
              <Laptop className="size-3.5 shrink-0" aria-hidden="true" />
              <span>{words.permissionOnDesktopNote}</span>
            </span>
            {compact && roleName && (
              <Button size="sm" variant="outline" className="max-md:h-10" onClick={() => open({ kind: 'role', project, id: roleName, tab: 'conversation' })}>
                <MessageSquare data-icon="inline-start" aria-hidden="true" />{words.openConversation}
              </Button>
            )}
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-1.5">
            <Button size="sm" disabled={!canWrite} className="max-md:h-10" onClick={() => resolveApproval(project, waitingId, roleName, 'allow')}>
              <Check data-icon="inline-start" aria-hidden="true" />{words.allowOnce}
            </Button>
            <Button size="sm" variant="outline" disabled={!canWrite} className="max-md:h-10" onClick={() => resolveApproval(project, waitingId, roleName, 'allow_session')}>
              {words.allowSession}
            </Button>
            <Button size="sm" variant="ghost" disabled={!canWrite} className="text-danger hover:text-danger max-md:h-10" onClick={() => resolveApproval(project, waitingId, roleName, 'deny')}>
              <X data-icon="inline-start" aria-hidden="true" />{words.deny}
            </Button>
            <Button size="sm" variant="ghost" disabled={!canWrite} className="text-muted-foreground max-md:h-10" onClick={() => resolveApproval(project, waitingId, roleName, 'fallback_local')}>
              <Laptop data-icon="inline-start" aria-hidden="true" />{words.fallbackLocal}
            </Button>
          </div>
        )}
      </div>
    )
  }

  const answerForIndex = (index: number, multi = false): string => {
    const picked = selectedMap[index] ?? []
    const typed = (customMap[index] ?? '').trim()
    if (multi) {
      return [...picked, ...(typed ? [typed] : [])].join(', ')
    }
    return typed || picked[0] || ''
  }

  const toggleOption = (index: number, label: string, multi: boolean) => {
    setSelectedMap((prev) => {
      const current = prev[index] ?? []
      if (multi) {
        const next = current.includes(label) ? current.filter((item) => item !== label) : [...current, label]
        return { ...prev, [index]: next }
      }
      return { ...prev, [index]: [label] }
    })
    if (!multi) {
      setCustomMap((prev) => ({ ...prev, [index]: '' }))
    }
  }

  const hasQuestions = questions.length > 0
  const allAnswered = hasQuestions
    ? questions.every((q, idx) => Boolean(answerForIndex(idx, Boolean(q.multi))))
    : Boolean((customMap[0] ?? '').trim())

  const submitAnswers = () => {
    if (!canWrite || !allAnswered) return
    if (!hasQuestions) {
      const single = (customMap[0] ?? '').trim()
      if (single) resolveApproval(project, waitingId, roleName, 'allow', single)
      return
    }
    if (questions.length === 1) {
      const single = answerForIndex(0, Boolean(questions[0].multi))
      if (single) resolveApproval(project, waitingId, roleName, 'allow', single)
      return
    }
    const map: Record<string, string> = {}
    questions.forEach((q, idx) => {
      map[q.question] = answerForIndex(idx, Boolean(q.multi))
    })
    resolveApproval(project, waitingId, roleName, 'allow', map)
  }

  return (
    <div className={cn('space-y-3', !compact && 'border-t bg-muted/45 px-5 py-3')}>
      {hasQuestions ? (
        <div className="space-y-3">
          {questions.map((q, idx) => {
            const isMulti = Boolean(q.multi)
            const picked = selectedMap[idx] ?? []
            const typed = customMap[idx] ?? ''
            return (
              <div key={`${idx}-${q.question}`} className={cn('space-y-2', idx > 0 && 'border-t border-border/70 pt-3')}>
                <div className="flex flex-wrap items-center gap-1.5">
                  {questions.length > 1 && (
                    <span className="rounded bg-secondary px-1.5 py-0.5 text-[11px] font-medium text-muted-foreground tabular-nums">
                      {words.questionStepOf(idx + 1, questions.length)}
                    </span>
                  )}
                  {q.header && (
                    <span className="rounded border bg-background px-1.5 py-0.5 text-[11px] text-muted-foreground">
                      {q.header}
                    </span>
                  )}
                  {isMulti && (
                    <span className="text-[11px] text-muted-foreground">{words.multiSelectHint}</span>
                  )}
                </div>
                {q.question && <p className="text-[13px] font-medium text-foreground">{q.question}</p>}
                {q.options.length > 0 && (
                  <div className="space-y-1.5">
                    {q.options.map((opt) => {
                      const active = isMulti
                        ? picked.includes(opt.label)
                        : picked[0] === opt.label && !typed.trim()
                      return (
                        <button
                          key={opt.label}
                          type="button"
                          disabled={!canWrite}
                          aria-pressed={active}
                          onClick={() => toggleOption(idx, opt.label, isMulti)}
                          className={cn(
                            'flex w-full items-start gap-2.5 rounded-md border px-3 py-2 text-left text-[12px] transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none disabled:opacity-50 max-md:min-h-11',
                            active ? 'border-primary bg-primary/10 text-foreground' : 'bg-background hover:bg-muted',
                          )}
                        >
                          <span className={cn(
                            'mt-0.5 flex size-4 shrink-0 items-center justify-center border text-primary-foreground',
                            isMulti ? 'rounded' : 'rounded-full',
                            active ? 'border-primary bg-primary' : 'border-muted-foreground/40 bg-background',
                          )} aria-hidden="true">
                            {active && <Check className="size-2.5" />}
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="block font-medium">{opt.label}</span>
                            {opt.description && <span className="mt-0.5 block text-muted-foreground">{opt.description}</span>}
                          </span>
                        </button>
                      )
                    })}
                  </div>
                )}
                <Input
                  value={typed}
                  disabled={!canWrite}
                  onChange={(event) => setCustomMap((prev) => ({ ...prev, [idx]: event.target.value }))}
                  placeholder={words.customAnswerPlaceholder}
                  className="h-8 w-full bg-background text-[12px] max-md:h-10"
                />
              </div>
            )
          })}
          <div className="flex flex-wrap items-center justify-end gap-2">
            <Button size="sm" disabled={!canWrite || !allAnswered} className="max-md:h-10 max-md:w-full" onClick={submitAnswers}>
              <Send data-icon="inline-start" aria-hidden="true" />{words.reply}
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <Input
            value={customMap[0] ?? ''}
            disabled={!canWrite}
            onChange={(event) => setCustomMap((prev) => ({ ...prev, 0: event.target.value }))}
            placeholder={words.customAnswerPlaceholder}
            className="h-8 min-w-[180px] flex-1 bg-background text-[12px] max-md:h-10"
          />
          <Button size="sm" disabled={!canWrite || !allAnswered} className="max-md:h-10" onClick={submitAnswers}>
            <Send data-icon="inline-start" aria-hidden="true" />{words.reply}
          </Button>
        </div>
      )}
    </div>
  )
}

function QueueStrip({ project, roleName, items }: { project: string; roleName: string; items: QueuedMessage[] }) {
  const { editQueue, cancelQueue, canWriteProject, words } = useApp()
  const canWrite = canWriteProject(project)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  if (!items.length) return null
  return (
    <div className="border-t bg-muted/35 px-5 py-2.5">
      <p className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium text-warning">
        <Clock className="size-3.5" aria-hidden="true" />{words.queuedHeader(items.length)}
      </p>
      <ul className="space-y-1.5">
        {items.map((item) => (
          <li key={item.id} className="flex items-start gap-2 text-[12px]">
            {editingId === item.id ? (
              <div className="flex flex-1 items-center gap-1.5">
                <Input value={draft} onChange={(event) => setDraft(event.target.value)} className="h-7 flex-1 bg-background text-[12px]" />
                <Button size="xs" disabled={!canWrite || !draft.trim()} onClick={() => { editQueue(project, roleName, item.id, draft); setEditingId(null) }}>{words.save}</Button>
                <Button size="xs" variant="ghost" onClick={() => setEditingId(null)}>{words.cancel}</Button>
              </div>
            ) : (
              <>
                <span className="min-w-0 flex-1 text-foreground">{item.text}</span>
                <Button size="icon-xs" variant="ghost" disabled={!canWrite} aria-label={words.edit}
                  onClick={() => { setEditingId(item.id); setDraft(item.text) }}>
                  <Pencil className="size-3" aria-hidden="true" />
                </Button>
                <Button size="icon-xs" variant="ghost" disabled={!canWrite} aria-label={words.cancel}
                  onClick={() => cancelQueue(project, roleName, item.id)}>
                  <Trash2 className="size-3 text-muted-foreground" aria-hidden="true" />
                </Button>
              </>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

export function ConversationView({ project, role }: { project: Project; role: Role }) {
  const { sampling, loadOlderMessages, sendMessage, interruptSession, canWriteProject, words } = useApp()
  const canWrite = canWriteProject(project.label)
  const targetKey = roleKey(role)
  const [text, setText] = useState('')
  const [commandsOpen, setCommandsOpen] = useState(false)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const sessionKey = !sampling && role.sessionId ? `${project.label}:${role.sessionId}` : ''
  const [liveState, setLiveState] = useState<{
    key: string; messages: TurnMessage[] | null; hasMore: boolean; queue: QueuedMessage[]; streaming: boolean
  }>({ key: '', messages: null, hasMore: false, queue: [], streaming: false })
  const liveSeqRef = useRef<number>(0)
  const scrollRef = useRef<HTMLDivElement>(null)
  const lastSeqRef = useRef<number>(0)
  const waitingItem = project.waiting.find((item) =>
    item.asks && (item.sessionId && role.sessionId ? item.sessionId === role.sessionId : item.role === role.role),
  )

  useEffect(() => {
    if (!sessionKey || !role.sessionId) return
    let cancelled = false
    const sessionId = role.sessionId
    liveSeqRef.current = 0
    void liveApi.getMessages(project.label, sessionId, undefined, 60).then((res) => {
      if (cancelled) return
      liveSeqRef.current = res.next_live_seq
      setLiveState((prev) => ({
        key: sessionKey,
        messages: res.messages,
        hasMore: res.has_more,
        queue: prev.key === sessionKey ? prev.queue : [],
        streaming: prev.key === sessionKey ? prev.streaming : false,
      }))
    }).catch(() => { /* fall back to role.last */ })

    const poll = () => {
      void liveApi.getEvents(project.label, sessionId, liveSeqRef.current).then((res) => {
        if (cancelled) return
        liveSeqRef.current = res.next_seq
        const nextQueue = mapServerQueue(res.queue)
        const nextStreaming = res.state === 'working'
        setLiveState((prev) => {
          const base = prev.key === sessionKey ? prev : { key: sessionKey, messages: null, hasMore: false, queue: [], streaming: false }
          let list = base.messages
          if (res.events.length > 0) {
            list = [...(list ?? [])]
            for (const ev of res.events) {
              const nextSeq = (list[list.length - 1]?.seq ?? 0) + 1
              if (ev.type === 'user' && ev.text) {
                list.push({ seq: nextSeq, role: 'user', ago: 0, text: [ev.text] })
              } else if (ev.type === 'text_delta' && ev.text) {
                const last = list[list.length - 1]
                if (last && last.role === 'assistant' && last.streaming) {
                  list[list.length - 1] = { ...last, text: [last.text.join('') + ev.text] }
                } else {
                  list.push({ seq: nextSeq, role: 'assistant', ago: 0, streaming: true, text: [ev.text] })
                }
              } else if (ev.type === 'thinking_delta' && ev.thinking) {
                const last = list[list.length - 1]
                if (last && last.role === 'assistant' && last.streaming) {
                  list[list.length - 1] = { ...last, thinking: (last.thinking ?? '') + ev.thinking }
                } else {
                  list.push({ seq: nextSeq, role: 'assistant', ago: 0, streaming: true, thinking: ev.thinking, text: [] })
                }
              } else if (ev.type === 'turn_done' || ev.type === 'interrupted') {
                const last = list[list.length - 1]
                if (last && last.streaming) list[list.length - 1] = { ...last, streaming: false }
              }
            }
          }
          return { ...base, key: sessionKey, messages: list, queue: nextQueue, streaming: nextStreaming }
        })
      }).catch(() => { /* ignore transient poll failure */ })
    }
    poll()
    const timer = window.setInterval(poll, 1500)
    return () => { cancelled = true; window.clearInterval(timer) }
  }, [sessionKey, project.label, role.sessionId])

  const liveMatch = sessionKey !== '' && liveState.key === sessionKey
  const messages: TurnMessage[] = liveMatch && liveState.messages !== null
    ? liveState.messages
    : role.messages?.length
      ? role.messages
      : (role.last.length ? [{ seq: 1, role: 'assistant', ago: role.ago, text: role.last }] : [])
  const hasMore = sampling ? Boolean(role.hasMoreMessages) : (liveMatch ? liveState.hasMore : false)
  const activeQueue = sampling ? (role.queue ?? []) : (liveMatch ? liveState.queue : [])
  const isStreaming = sampling ? Boolean(role.streaming) : (liveMatch ? liveState.streaming : false)
  const willQueue = Boolean(role.busyExternally || isStreaming)
  const newest = messages[messages.length - 1]
  const newestSeq = newest?.seq ?? 0
  const newestSig = `${newestSeq}:${newest?.streaming ? 1 : 0}:${newest?.text.join('\n').length ?? 0}`

  useEffect(() => {
    const node = scrollRef.current
    if (!node) return
    if (newestSeq >= lastSeqRef.current) {
      node.scrollTop = node.scrollHeight
    }
    lastSeqRef.current = newestSeq
  }, [newestSeq, newestSig])

  const handleLoadEarlier = () => {
    if (sampling) {
      loadOlderMessages(project.label, targetKey)
      return
    }
    if (!role.sessionId || !messages.length) return
    const earliest = messages[0].seq
    void liveApi.getMessages(project.label, role.sessionId, earliest, 60).then((res) => {
      setLiveState((prev) => ({
        key: sessionKey,
        messages: [...res.messages, ...(prev.key === sessionKey ? (prev.messages ?? []) : [])],
        hasMore: res.has_more,
        queue: prev.key === sessionKey ? prev.queue : [],
        streaming: prev.key === sessionKey ? prev.streaming : false,
      }))
    }).catch(() => { /* ignore */ })
  }

  const submit = () => {
    if (!canWrite || !text.trim()) return
    sendMessage(project.label, targetKey, text)
    setText('')
    setCommandsOpen(false)
  }

  const fillCommand = (snippet: string) => {
    setText(snippet)
    setCommandsOpen(false)
    window.requestAnimationFrame(() => textareaRef.current?.focus())
  }

  const quickCommands = [
    { snippet: '/team-status', desc: words.commandStatusDesc },
    { snippet: '/team-mode manual', desc: words.commandManualDesc },
    { snippet: '/team-mode autopilot until ', desc: words.commandAutopilotDesc },
  ]

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto">
        {hasMore && (
          <div className="border-b px-5 py-2 text-center">
            <Button variant="ghost" size="xs" onClick={handleLoadEarlier}>
              {words.loadEarlier}
            </Button>
          </div>
        )}
        {messages.length ? messages.map((message) => (
          <MessageRow key={message.seq} message={message} roleName={role.role} project={project.label} sessionId={role.sessionId} sampling={sampling} />
        )) : (
          <p className="px-5 py-8 text-center text-muted-foreground">{words.saidNothing}</p>
        )}
      </div>

      {waitingItem && waitingItem.asks && (
        <div className="shrink-0">
          <div className="flex items-center gap-1.5 border-t bg-warning/10 px-5 py-1.5 text-[11px] font-medium text-warning">
            <Hand className="size-3.5" aria-hidden="true" />
            <span>{words.asks(waitingItem.asks)}</span>
          </div>
          <InlineAskBar
            project={project.label}
            waitingId={waitingItem.id}
            roleName={targetKey}
            asks={waitingItem.asks}
            hasLiveApproval={sampling || Boolean(waitingItem.approvalId)}
          />
        </div>
      )}

      {activeQueue.length > 0 && (
        <div className="shrink-0"><QueueStrip project={project.label} roleName={targetKey} items={activeQueue} /></div>
      )}

      <div className="shrink-0 border-t bg-card px-5 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        {role.busyExternally && (
          <p className="mb-2 text-[11px] text-warning">{words.externalBusyNote}</p>
        )}
        {commandsOpen && canWrite && (
          <div className="mb-2 flex flex-wrap gap-1.5" role="group" aria-label={words.quickCommands}>
            {quickCommands.map((cmd) => (
              <button
                key={cmd.snippet}
                type="button"
                onClick={() => fillCommand(cmd.snippet)}
                className="inline-flex min-h-8 items-center gap-1.5 rounded-md border bg-secondary/60 px-2.5 py-1 text-left text-[11px] transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-md:min-h-10"
              >
                <Mono className="font-medium text-foreground">{cmd.snippet.trim()}</Mono>
                <span className="text-muted-foreground">{cmd.desc}</span>
              </button>
            ))}
          </div>
        )}
        <Textarea
          ref={textareaRef}
          value={text}
          disabled={!canWrite}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
              event.preventDefault()
              submit()
            }
          }}
          rows={2}
          placeholder={willQueue ? words.composerBusyPlaceholder : words.composerPlaceholder}
          className="min-h-[60px] resize-none bg-background text-[13px]"
        />
        <div className="mt-2 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant={commandsOpen ? 'secondary' : 'ghost'}
              disabled={!canWrite}
              aria-expanded={commandsOpen}
              className="h-7 px-2 text-[11px] text-muted-foreground hover:text-foreground max-md:h-9 max-md:px-2.5"
              onClick={() => setCommandsOpen((prev) => !prev)}
            >
              <Slash className="size-3" aria-hidden="true" />
              <span>{words.quickCommands}</span>
            </Button>
            <span className="hidden text-[11px] text-muted-foreground md:inline">{words.composerHint}</span>
          </div>
          <div className="flex items-center gap-1.5">
            {(isStreaming || role.state === 'working') && (
              <Button size="sm" variant="outline" disabled={!canWrite} className="max-md:h-10"
                onClick={() => interruptSession(project.label, targetKey)}>
                <Square className="size-3" data-icon="inline-start" aria-hidden="true" />{words.interrupt}
              </Button>
            )}
            <Button size="sm" disabled={!canWrite || !text.trim()} className="max-md:h-10" onClick={submit}>
              <Send data-icon="inline-start" aria-hidden="true" />{willQueue ? words.queueMessage : words.send}
            </Button>
          </div>
        </div>
      </div>
    </div>
  )
}
