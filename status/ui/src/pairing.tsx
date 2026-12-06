// Mobile device pairing dialog (`PairDialog`) and unauthenticated pairing gate (`PairingGate`).
import { AlertCircle, Check, Copy, Globe, Languages, Laptop, Lock, Moon, RefreshCw, Shield, Smartphone, Sun, Wifi } from 'lucide-react'
import { useRef, useState } from 'react'
import type { ClipboardEvent, KeyboardEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { cn } from '@/lib/utils'
import type { PairRouteKind } from './model'
import { Mono } from './parts'
import { QrCodeSvg } from './qr'
import { useApp } from './state'
import { LANGUAGE_NAME, LANGUAGES, LOCALE, since } from './words'

function routeIcon(kind: PairRouteKind) {
  if (kind === 'https') return <Globe className="size-3.5 shrink-0" aria-hidden="true" />
  if (kind === 'tailscale') return <Shield className="size-3.5 shrink-0" aria-hidden="true" />
  return <Wifi className="size-3.5 shrink-0" aria-hidden="true" />
}

function formatCountdown(seconds: number): string {
  const safe = Math.max(0, seconds)
  const mm = String(Math.floor(safe / 60)).padStart(2, '0')
  const ss = String(safe % 60).padStart(2, '0')
  return `${mm}:${ss}`
}

export function PairingSurface({ embedded = false, onClose }: { embedded?: boolean; onClose?: () => void }) {
  const {
    pairRoutes, devices, pairTicket, lastPairedName, now, sampling, words,
    refreshPairTicket, expirePairTicket, revokeDevice, simulatePairScan,
  } = useApp()
  const defaultRoute = pairRoutes.find((r) => r.recommended)?.id ?? pairRoutes[0]?.id ?? 'https'
  const [routeId, setRouteId] = useState<PairRouteKind>(defaultRoute)
  const [copied, setCopied] = useState(false)
  const [confirmRevokeId, setConfirmRevokeId] = useState<string | null>(null)

  const activeRoute = pairRoutes.find((r) => r.id === routeId) ?? pairRoutes[0]
  const remaining = Math.max(0, Math.ceil((pairTicket.expiresAt - now) / 1000))
  const expired = remaining <= 0
  const qrValue = activeRoute ? `${activeRoute.origin}/pair?c=${pairTicket.ticket}` : pairTicket.ticket
  const codeDisplay = `${pairTicket.code.slice(0, 3)} ${pairTicket.code.slice(3)}`

  const copyOrigin = () => {
    if (!activeRoute) return
    void navigator.clipboard?.writeText(activeRoute.origin).catch(() => {})
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1500)
  }

  return (
    <>
      {!embedded && (
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-[16px]">
            <Smartphone className="size-4 text-muted-foreground" aria-hidden="true" />
            <span>{words.pairDialogTitle}</span>
          </DialogTitle>
          <DialogDescription>{words.pairDialogDesc}</DialogDescription>
        </DialogHeader>
      )}

      <div className={cn('space-y-4 text-[13px]', embedded ? 'max-w-2xl' : 'py-1')}>
        {/* Section 1: Mobile entry route selector */}
        {pairRoutes.length > 1 && (
          <section className="space-y-2 border-t pt-3">
            <p className="text-[12px] font-medium text-muted-foreground">{words.pairRouteLabel}</p>
            <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label={words.pairRouteLabel}>
              {pairRoutes.map((route) => {
                const selected = route.id === activeRoute?.id
                return (
                  <button key={route.id} type="button" role="radio" aria-checked={selected} onClick={() => setRouteId(route.id)}
                    className={cn(
                      'inline-flex h-7 items-center gap-1 rounded-md border px-2 text-[12px] transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
                      selected ? 'border-primary bg-primary/10 font-medium text-foreground' : 'bg-background text-muted-foreground hover:bg-muted',
                    )}>
                    {routeIcon(route.id)}
                    <span>{words.pairRouteKind[route.id]}</span>
                    {route.recommended && (
                      <span className="rounded bg-muted px-1 text-[10px] leading-[15px] text-muted-foreground">{words.pairRecommended}</span>
                    )}
                  </button>
                )
              })}
            </div>
          </section>
        )}

        {/* Section 2: QR code + 6-digit one-time pairing code */}
        <section className="space-y-3 border-t pt-3.5">
          {lastPairedName && (
            <div className="flex items-center gap-2 rounded-md border border-positive/40 bg-positive/10 px-3 py-2 text-[12px] text-positive" role="status">
              <Check className="size-4 shrink-0" aria-hidden="true" />
              <span>{words.devicePairedBanner(lastPairedName)}</span>
            </div>
          )}

          <div className="grid grid-cols-1 items-center gap-4 sm:grid-cols-[144px_minmax(0,1fr)]">
            <div className="relative mx-auto flex size-[144px] shrink-0 items-center justify-center rounded-md border bg-white p-2.5 text-[#111215] sm:mx-0">
              <QrCodeSvg value={qrValue} label={words.pairDialogTitle} className={cn('size-full transition-opacity', expired && 'opacity-20')} />
              {expired && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 rounded-md bg-black/75 p-2 text-center">
                  <span className="text-[11px] font-medium text-white">{words.codeExpired}</span>
                  <Button size="sm" onClick={refreshPairTicket} className="h-7 px-2.5 text-[11px]">
                    <RefreshCw className="size-3" aria-hidden="true" />{words.regenerateCode}
                  </Button>
                </div>
              )}
            </div>

            <div className="min-w-0 space-y-2.5">
              <p className="text-[12px] leading-snug text-muted-foreground">{words.pairCodeHint}</p>

              {activeRoute && (
                <div className="flex items-center justify-between gap-2 rounded-md border bg-background px-2.5 py-1.5">
                  <Mono className="truncate text-[12px] text-foreground">{activeRoute.origin}</Mono>
                  <button type="button" onClick={copyOrigin}
                    className="inline-flex h-6 shrink-0 items-center gap-1 rounded px-1.5 text-[11px] text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
                    {copied ? <Check className="size-3 text-positive" aria-hidden="true" /> : <Copy className="size-3" aria-hidden="true" />}
                    <span>{copied ? words.copied : words.copyAddress}</span>
                  </button>
                </div>
              )}

              <div className="flex items-baseline justify-between gap-2 pt-0.5">
                <Mono className={cn('text-[22px] leading-none font-semibold tracking-[0.14em] tabular-nums text-foreground', expired && 'opacity-35')}>
                  {codeDisplay}
                </Mono>
                <Button size="sm" variant="outline" className="h-7 px-2 text-[11px]" onClick={refreshPairTicket}>
                  <RefreshCw className="size-3" aria-hidden="true" />{words.refreshCode}
                </Button>
              </div>

              <div role="status" className={cn(
                'flex items-center gap-1.5 text-[12px] tabular-nums',
                expired ? 'text-danger' : remaining <= 15 ? 'text-warning' : 'text-muted-foreground',
              )}>
                <span className={cn('size-1.5 shrink-0 rounded-full', expired ? 'bg-danger' : remaining <= 15 ? 'bg-warning' : 'bg-positive')} aria-hidden="true" />
                <span>
                  {expired ? words.codeExpired
                    : remaining <= 15 ? words.codeExpiringSoon(formatCountdown(remaining))
                      : words.codeValidFor(formatCountdown(remaining))}
                </span>
              </div>
            </div>
          </div>
        </section>

        {/* Section 3: Authorized devices list */}
        <section className="space-y-2 border-t pt-3">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[12px] font-medium text-muted-foreground tabular-nums">{words.authorizedDevices(devices.length)}</p>
            <span className="text-[11px] text-muted-foreground">{words.deviceSlidingNote}</span>
          </div>
          <div className="divide-y border-t">
            {devices.map((device) => {
              const confirming = confirmRevokeId === device.id
              return (
                <div key={device.id} className="flex min-h-[42px] items-center justify-between gap-3 py-2">
                  <div className="flex min-w-0 items-center gap-2.5">
                    {device.kind === 'computer'
                      ? <Laptop className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                      : <Smartphone className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />}
                    <div className="min-w-0">
                      <p className="truncate text-[13px] font-medium text-foreground">{device.name}</p>
                      <p className="truncate text-[11px] text-muted-foreground tabular-nums">
                        {words.pairRouteKind[device.via]} · {since(words, device.activeAgo)}
                      </p>
                    </div>
                  </div>
                  <div className="shrink-0">
                    {device.current ? (
                      <span className="rounded border bg-muted px-1.5 py-0.5 text-[11px] text-muted-foreground">{words.thisDevice}</span>
                    ) : device.id === 'master' ? (
                      <span className="rounded border bg-muted px-1.5 py-0.5 text-[11px] text-muted-foreground">{words.pairRouteKind.local}</span>
                    ) : confirming ? (
                      <span className="inline-flex items-center gap-1.5">
                        <span className="text-[11px] text-danger">{words.confirmRevokeAsk}</span>
                        <Button size="sm" variant="destructive" className="h-6 px-2 text-[11px]"
                          onClick={() => { revokeDevice(device.id); setConfirmRevokeId(null) }}>{words.revokeDevice}</Button>
                        <Button size="sm" variant="outline" className="h-6 px-2 text-[11px]"
                          onClick={() => setConfirmRevokeId(null)}>{words.cancel}</Button>
                      </span>
                    ) : (
                      <Button size="sm" variant="ghost" className="h-7 px-2 text-[12px] text-danger hover:bg-danger/10 hover:text-danger"
                        onClick={() => setConfirmRevokeId(device.id)}>{words.revokeDevice}</Button>
                    )}
                  </div>
                </div>
              )
            })}
            {devices.length <= 1 && (
              <p className="py-3 text-[12px] text-muted-foreground">{words.noPairedPhones}</p>
            )}
          </div>
        </section>
      </div>

      {!embedded ? (
        <DialogFooter className="sm:justify-between">
          {sampling ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <Button size="sm" variant="outline" onClick={simulatePairScan}>{words.simulateScanDemo}</Button>
              <Button size="sm" variant="ghost" className="text-muted-foreground" onClick={expirePairTicket}>{words.fastForwardExpiryDemo}</Button>
            </div>
          ) : <span />}
          {onClose && <Button variant="outline" onClick={onClose}>{words.close}</Button>}
        </DialogFooter>
      ) : sampling ? (
        <div className="mt-4 flex flex-wrap items-center gap-1.5 border-t pt-3">
          <Button size="sm" variant="outline" onClick={simulatePairScan}>{words.simulateScanDemo}</Button>
          <Button size="sm" variant="ghost" className="text-muted-foreground" onClick={expirePairTicket}>{words.fastForwardExpiryDemo}</Button>
        </div>
      ) : null}
    </>
  )
}

export function PairDialog() {
  const { pairDialog, setPairDialog } = useApp()
  return (
    <Dialog open={pairDialog} onOpenChange={setPairDialog}>
      <DialogContent className="sm:max-w-[520px]">
        {pairDialog && <PairingSurface onClose={() => setPairDialog(false)} />}
      </DialogContent>
    </Dialog>
  )
}

export function PairingGate() {
  const { sampling, setSample, pairTicket, initialPairError, submitPairCode, dark, setDark, language, setLanguage, words } = useApp()
  const [digits, setDigits] = useState<string[]>(['', '', '', '', '', ''])
  const [errorText, setErrorText] = useState<string | null>(() => initialPairError)
  const [submitting, setSubmitting] = useState(false)
  const inputsRef = useRef<Array<HTMLInputElement | null>>([])
  const other = LANGUAGES.find((candidate) => candidate !== language)!

  const joined = digits.join('')

  const trySubmit = async (nextDigits: string[]) => {
    const code = nextDigits.join('')
    if (code.length !== 6 || submitting) return
    setSubmitting(true)
    try {
      const result = await submitPairCode(code)
      if (!result.ok) {
        setErrorText(words.gateInvalidCode(result.attemptsLeft))
      } else {
        setErrorText(null)
      }
    } catch {
      setErrorText(words.gateInvalidCode(0))
    } finally {
      setSubmitting(false)
    }
  }

  const handleChange = (index: number, raw: string) => {
    const clean = raw.replace(/\D/g, '')
    const next = [...digits]
    if (!clean) {
      next[index] = ''
      setDigits(next)
      setErrorText(null)
      return
    }
    clean.slice(0, 6 - index).split('').forEach((ch, offset) => {
      next[index + offset] = ch
    })
    setDigits(next)
    setErrorText(null)
    const focusAt = Math.min(5, index + clean.length)
    inputsRef.current[focusAt]?.focus()
    if (next.every((d) => d.length === 1)) void trySubmit(next)
  }

  const handleKeyDown = (index: number, event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Backspace' && !digits[index] && index > 0) {
      const next = [...digits]
      next[index - 1] = ''
      setDigits(next)
      inputsRef.current[index - 1]?.focus()
    } else if (event.key === 'Enter' && joined.length === 6) {
      void trySubmit(digits)
    }
  }

  const handlePaste = (event: ClipboardEvent<HTMLInputElement>) => {
    event.preventDefault()
    const clean = event.clipboardData.getData('text').replace(/\D/g, '').slice(0, 6)
    if (!clean) return
    const next = ['', '', '', '', '', '']
    clean.split('').forEach((ch, idx) => { next[idx] = ch })
    setDigits(next)
    setErrorText(null)
    inputsRef.current[Math.min(5, clean.length)]?.focus()
    if (clean.length === 6) void trySubmit(next)
  }

  const fillSample = () => {
    const next = pairTicket.code.split('').slice(0, 6)
    setDigits(next)
    setErrorText(null)
    inputsRef.current[5]?.focus()
  }

  return (
    <div className="flex min-h-full flex-col bg-background text-foreground">
      <header className="flex h-12 shrink-0 items-center justify-between gap-2 border-b px-4 md:px-6">
        <span className="inline-flex items-center gap-1.5 text-[12px] font-medium text-muted-foreground">
          <Lock className="size-3.5" aria-hidden="true" />
          <span>{words.gateBadge}</span>
        </span>
        <div className="flex items-center gap-1">
          {sampling && (
            <Button variant="ghost" size="sm" className="h-8 text-[12px] text-muted-foreground" onClick={() => setSample('normal')}>
              {words.exitUnpairedSample}
            </Button>
          )}
          <Button variant="ghost" size="sm" className="h-9 font-normal text-muted-foreground" lang={LOCALE[other]} onClick={() => setLanguage(other)}>
            <Languages data-icon="inline-start" aria-hidden="true" />{LANGUAGE_NAME[other]}
          </Button>
          <Button variant="ghost" size="icon-sm" className="size-9" aria-label={dark ? words.toLight : words.toDark} onClick={() => setDark(!dark)}>
            {dark ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
          </Button>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-[380px] flex-1 flex-col justify-center px-5 py-8">
        <div className="space-y-5">
          <div className="space-y-1.5">
            <h1 className="text-[18px] font-semibold tracking-tight text-foreground">{words.title}</h1>
            <p className="text-[13px] leading-relaxed text-muted-foreground">{words.gateDesc}</p>
          </div>

          {errorText && (
            <div className="flex items-start gap-2 rounded-md border border-danger/40 bg-danger/10 px-3 py-2.5 text-[12px] leading-snug text-danger" role="alert">
              <AlertCircle className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
              <span>{errorText}</span>
            </div>
          )}

          <div className="space-y-2.5">
            <div className="flex items-center justify-between gap-2 text-[12px]">
              <label htmlFor="pair-otp-0" className="font-medium text-muted-foreground">{words.gateOtpLabel}</label>
              {sampling && (
                <button type="button" onClick={fillSample}
                  className="text-[11px] font-medium text-primary hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
                  {words.gateFillSample(`${pairTicket.code.slice(0, 3)} ${pairTicket.code.slice(3)}`)}
                </button>
              )}
            </div>
            <div className="grid grid-cols-6 gap-2" role="group" aria-label={words.gateOtpLabel}>
              {digits.map((digit, index) => (
                <input
                  key={index}
                  id={`pair-otp-${index}`}
                  ref={(el) => { inputsRef.current[index] = el }}
                  value={digit}
                  inputMode="numeric"
                  maxLength={1}
                  autoComplete={index === 0 ? 'one-time-code' : 'off'}
                  aria-label={`${words.gateOtpLabel} ${index + 1}`}
                  onChange={(event) => handleChange(index, event.target.value)}
                  onKeyDown={(event) => handleKeyDown(index, event)}
                  onPaste={handlePaste}
                  className={cn(
                    'h-12 w-full rounded-md border bg-card text-center font-mono text-[18px] font-semibold tabular-nums text-foreground transition-colors focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/40 focus-visible:outline-none',
                    errorText && 'border-danger',
                  )}
                />
              ))}
            </div>
          </div>

          <Button className="h-11 w-full text-[13px]" disabled={joined.length !== 6 || submitting} onClick={() => void trySubmit(digits)}>
            {words.gateSubmit}
          </Button>

          {sampling && (
            <div className="flex justify-center">
              <button type="button" onClick={() => setErrorText(words.gateExpiredQr)}
                className="text-[11px] text-muted-foreground underline-offset-4 hover:text-foreground hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
                {words.gateTestExpiredDemo}
              </button>
            </div>
          )}

          <p className="border-t pt-3.5 text-[11px] leading-relaxed text-muted-foreground">
            {words.gateFooter}
          </p>
        </div>
      </main>
    </div>
  )
}
