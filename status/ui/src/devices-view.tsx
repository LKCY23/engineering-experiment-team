// Unified 2-tab Nodes & Devices view (`/devices` -> Machines; `/devices/clients` -> Viewing devices).
import { Check, Copy, Laptop, MoreHorizontal, Pencil, Plus, RefreshCw, Server, Terminal, Trash2, WifiOff } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import type { MachineNode } from './model'
import { PairingSurface } from './pairing'
import { Mono } from './parts'
import { useApp } from './state'
import type { DevicesTab } from './state'
import { since } from './words'

function CopySnippet({ command }: { command: string }) {
  const { words } = useApp()
  const [copied, setCopied] = useState(false)
  return (
    <div className="flex items-center justify-between gap-2 rounded-lg border bg-background px-3 py-2">
      <Mono className="min-w-0 flex-1 overflow-x-auto text-[11px] whitespace-nowrap text-foreground">{command}</Mono>
      <button
        type="button"
        onClick={() => {
          void navigator.clipboard?.writeText(command).catch(() => {})
          setCopied(true)
          window.setTimeout(() => setCopied(false), 1500)
        }}
        className="inline-flex h-6 shrink-0 items-center gap-1 rounded px-2 text-[11px] text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      >
        {copied ? <Check className="size-3 text-positive" aria-hidden="true" /> : <Copy className="size-3" aria-hidden="true" />}
        <span>{copied ? words.copied : words.copyAddress}</span>
      </button>
    </div>
  )
}

function NodeMenu({
  node,
  onRename,
  onRemove,
}: {
  node: MachineNode
  onRename: () => void
  onRemove: () => void
}) {
  const { canWrite, words } = useApp()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onPointer = (e: MouseEvent | TouchEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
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
  return (
    <div ref={ref} className="relative shrink-0">
      <button
        type="button"
        aria-label={words.renameNode}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="flex size-8 items-center justify-center rounded-md border bg-background text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      >
        <MoreHorizontal className="size-4" aria-hidden="true" />
      </button>
      {open && (
        <div role="menu" className="absolute top-full right-0 z-50 mt-1 w-40 rounded-lg border bg-popover p-1 text-[12px] text-popover-foreground shadow-lg">
          <button
            type="button"
            role="menuitem"
            onClick={() => { setOpen(false); onRename() }}
            className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left transition-colors hover:bg-muted max-md:py-2.5 max-md:text-[13px]"
          >
            <Pencil className="size-3.5 text-muted-foreground" aria-hidden="true" />
            <span>{words.renameNode}</span>
          </button>
          {node.role === 'peer' && (
            <>
              <div className="my-1 border-t" role="separator" />
              <button
                type="button"
                role="menuitem"
                onClick={() => { setOpen(false); onRemove() }}
                className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-danger transition-colors hover:bg-danger/10 max-md:py-2.5 max-md:text-[13px]"
              >
                <Trash2 className="size-3.5" aria-hidden="true" />
                <span>{words.removeNode}</span>
              </button>
            </>
          )}
        </div>
      )}
    </div>
  )
}

function MachinesTab() {
  const {
    machines, projects, canWrite, sampling, nextTunnelPort, hubHost, words,
    setAddProjectMachine, testMachine, renameMachine, removeMachine, connectMachine, toggleSampleMachineOffline,
  } = useApp()
  const [wizardOpen, setWizardOpen] = useState(false)
  const [testingId, setTestingId] = useState<string | null>(null)
  const [rttBadge, setRttBadge] = useState<Record<string, number>>({})
  const [renameTarget, setRenameTarget] = useState<MachineNode | null>(null)
  const [renameDraft, setRenameDraft] = useState('')
  const [removeTarget, setRemoveTarget] = useState<MachineNode | null>(null)

  // Connect wizard form state
  const [nodeName, setNodeName] = useState('')
  const [nodeUrl, setNodeUrl] = useState(`http://127.0.0.1:${nextTunnelPort}`)
  const [nodeToken, setNodeToken] = useState('')
  const [connecting, setConnecting] = useState(false)

  useEffect(() => {
    setNodeUrl(`http://127.0.0.1:${nextTunnelPort}`)
  }, [nextTunnelPort])

  const handleTest = async (id: string) => {
    setTestingId(id)
    const res = await testMachine(id)
    setTestingId(null)
    if (res.ok && res.rttMs !== null) {
      setRttBadge((prev) => ({ ...prev, [id]: res.rttMs! }))
    }
  }

  const handleConnect = async () => {
    if (!nodeName.trim() || !nodeUrl.trim() || !nodeToken.trim() || connecting) return
    setConnecting(true)
    const res = await connectMachine({ name: nodeName, url: nodeUrl, token: nodeToken, tunnelPort: nextTunnelPort })
    setConnecting(false)
    if (res.ok) {
      setWizardOpen(false)
      setNodeName('')
      setNodeToken('')
    }
  }

  const step1Cmd = 'uv run python -m status.server start --port 8765 --reach local && uv run python -m status.server peer-info'
  const step2Cmd = `ssh -N -R 127.0.0.1:${nextTunnelPort}:127.0.0.1:8765 ${hubHost}`

  return (
    <div className="space-y-4 px-4 py-4 md:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-xl text-[13px] text-muted-foreground">{words.machinesIntro}</p>
        <div className="flex items-center gap-2">
          {sampling && machines.some((m) => m.role === 'peer') && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                const peer = machines.find((m) => m.role === 'peer')
                if (peer) toggleSampleMachineOffline(peer.id)
              }}
            >
              <WifiOff className="size-3.5" aria-hidden="true" />
              <span>{machines.find((m) => m.role === 'peer')?.online ? words.nodeOfflineSnapshot : words.nodeOnline}</span>
            </Button>
          )}
          {canWrite && (
            <Button size="sm" onClick={() => setWizardOpen((v) => !v)}>
              <Plus className="size-3.5" aria-hidden="true" />
              <span>{words.connectMachine}</span>
            </Button>
          )}
        </div>
      </div>

      {wizardOpen && (
        <section className="space-y-4 rounded-xl border bg-secondary/40 p-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-[14px] font-semibold">
                <Terminal className="size-4 text-primary" aria-hidden="true" />
                <span>{words.connectWizardTitle}</span>
              </h2>
              <p className="mt-0.5 text-[12px] text-muted-foreground">{words.connectWizardDesc}</p>
            </div>
            <Button size="sm" variant="ghost" onClick={() => setWizardOpen(false)}>{words.close}</Button>
          </div>

          <div className="space-y-3">
            <div className="space-y-1.5">
              <p className="text-[12px] font-medium text-muted-foreground">{words.connectStep1}</p>
              <CopySnippet command={step1Cmd} />
            </div>
            <div className="space-y-1.5">
              <p className="text-[12px] font-medium text-muted-foreground">{words.connectStep2}</p>
              <CopySnippet command={step2Cmd} />
            </div>
            <div className="space-y-2">
              <p className="text-[12px] font-medium text-muted-foreground">{words.connectStep3}</p>
              <div className="grid gap-2.5 sm:grid-cols-3">
                <div className="space-y-1">
                  <label htmlFor="node-name-input" className="text-[11px] text-muted-foreground">{words.nodeNameLabel}</label>
                  <Input id="node-name-input" value={nodeName} onChange={(e) => setNodeName(e.target.value)} placeholder={words.nodeNamePlaceholder} />
                </div>
                <div className="space-y-1">
                  <label htmlFor="node-url-input" className="text-[11px] text-muted-foreground">{words.nodeUrlLabel}</label>
                  <Input id="node-url-input" value={nodeUrl} onChange={(e) => setNodeUrl(e.target.value)} className="font-mono text-[12px]" />
                </div>
                <div className="space-y-1">
                  <label htmlFor="node-token-input" className="text-[11px] text-muted-foreground">{words.nodeTokenLabel}</label>
                  <Input id="node-token-input" type="password" value={nodeToken} onChange={(e) => setNodeToken(e.target.value)} placeholder={words.nodeTokenPlaceholder} className="font-mono text-[12px]" />
                </div>
              </div>
              <div className="flex justify-end pt-1">
                <Button size="sm" disabled={!nodeName.trim() || !nodeUrl.trim() || !nodeToken.trim() || connecting} onClick={() => void handleConnect()}>
                  {words.verifyAndConnect}
                </Button>
              </div>
            </div>
          </div>
        </section>
      )}

      <div className="overflow-hidden rounded-xl border bg-card divide-y">
        {machines.map((node) => {
          const activeCount = projects.filter((p) => p.machineId === node.id && !p.archived).length
          const archivedCount = projects.filter((p) => p.machineId === node.id && p.archived).length
          const testing = testingId === node.id
          const rtt = rttBadge[node.id] ?? node.rttMs
          return (
            <div key={node.id} className="p-4 transition-colors hover:bg-secondary/30">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex min-w-0 items-center gap-3">
                  <div className={cn(
                    'flex size-9 shrink-0 items-center justify-center rounded-lg border',
                    node.online ? 'bg-secondary text-foreground' : 'border-warning/35 bg-warning/10 text-warning',
                  )}>
                    {node.role === 'hub' ? <Server className="size-4" aria-hidden="true" /> : <Laptop className="size-4" aria-hidden="true" />}
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate text-[14px] font-semibold">{node.name}</span>
                      <span className="rounded border bg-secondary px-1.5 py-0.5 text-[11px] text-muted-foreground">
                        {node.role === 'hub' ? words.hubRoleBadge : words.peerRoleBadge}
                      </span>
                      <span className={cn(
                        'inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium tabular-nums',
                        node.online ? 'bg-positive/12 text-positive' : 'bg-warning/15 text-warning',
                      )}>
                        <span className={cn('size-1.5 rounded-full', node.online ? 'bg-positive' : 'bg-warning')} aria-hidden="true" />
                        <span>{node.online ? words.nodeOnline : words.nodeOfflineSnapshot}</span>
                        {node.online && rtt !== null && rtt !== undefined && node.role === 'peer' && (
                          <span className="opacity-80">· {words.latencyMs(rtt)}</span>
                        )}
                      </span>
                    </div>
                    <p className="mt-1 flex flex-wrap items-center gap-x-2 text-[12px] text-muted-foreground tabular-nums">
                      <Mono>{node.endpoint}</Mono>
                      <span>·</span>
                      <span>{words.machineProjectStats(activeCount, archivedCount)}</span>
                      <span>·</span>
                      <span>{node.online && canWrite ? words.nodeWritable : words.nodeReadOnlySnapshot}</span>
                      {!node.online && (
                        <>
                          <span>·</span>
                          <span>{since(words, node.lastSeenAgo)}</span>
                        </>
                      )}
                    </p>
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  {canWrite && node.online && (
                    <Button size="sm" variant="outline" onClick={() => setAddProjectMachine(node.id)}>
                      <Plus className="size-3.5" aria-hidden="true" />
                      <span>{words.addProject}</span>
                    </Button>
                  )}
                  {node.role === 'peer' && (
                    <Button size="sm" variant="outline" disabled={testing} onClick={() => void handleTest(node.id)}>
                      <RefreshCw className={cn('size-3.5', testing && 'animate-spin')} aria-hidden="true" />
                      <span>{testing ? words.testingConnection : words.testConnection}</span>
                    </Button>
                  )}
                  <NodeMenu
                    node={node}
                    onRename={() => { setRenameTarget(node); setRenameDraft(node.name) }}
                    onRemove={() => setRemoveTarget(node)}
                  />
                </div>
              </div>

              {!node.online && node.error && (
                <div className="mt-3 flex items-center gap-2 rounded-lg border border-warning/30 bg-warning/8 px-3 py-2 text-[12px] text-warning">
                  <WifiOff className="size-3.5 shrink-0" aria-hidden="true" />
                  <Mono className="truncate">{node.error}</Mono>
                </div>
              )}
            </div>
          )
        })}
      </div>

      {/* Rename machine dialog */}
      <Dialog open={renameTarget !== null} onOpenChange={(v) => { if (!v) setRenameTarget(null) }}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="text-[15px]">{words.renameNodeTitle}</DialogTitle>
          </DialogHeader>
          <div className="py-2">
            <Input
              value={renameDraft}
              onChange={(e) => setRenameDraft(e.target.value)}
              autoFocus
              onKeyDown={(e) => {
                if (e.key === 'Enter' && renameTarget && renameDraft.trim()) {
                  renameMachine(renameTarget.id, renameDraft)
                  setRenameTarget(null)
                }
              }}
            />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setRenameTarget(null)}>{words.cancel}</Button>
            <Button disabled={!renameDraft.trim()} onClick={() => {
              if (renameTarget) renameMachine(renameTarget.id, renameDraft)
              setRenameTarget(null)
            }}>{words.save}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Remove peer node confirmation dialog */}
      <Dialog open={removeTarget !== null} onOpenChange={(v) => { if (!v) setRemoveTarget(null) }}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="text-[15px]">{removeTarget ? words.confirmRemoveNodeTitle(removeTarget.name) : ''}</DialogTitle>
            <DialogDescription>{words.confirmRemoveNodeDesc}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setRemoveTarget(null)}>{words.cancel}</Button>
            <Button variant="destructive" onClick={() => {
              if (removeTarget) removeMachine(removeTarget.id)
              setRemoveTarget(null)
            }}>{words.confirmRemoveNodeButton}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export function DevicesView({ tab }: { tab: DevicesTab }) {
  const { words } = useApp()
  if (tab === 'clients') {
    return (
      <div className="px-4 py-5 md:px-6">
        <p className="mb-4 max-w-2xl text-[13px] text-muted-foreground">{words.pairDialogDesc}</p>
        <PairingSurface embedded />
      </div>
    )
  }
  return <MachinesTab />
}
