// The page asks the server for the status record every few seconds and keeps the last answer it got.
import { useCallback, useEffect, useRef, useState } from 'react'
import { fromRecord, UnknownForm } from './record'
import type { ServerStatus, Status } from './record'

const EVERY = 5000        // milliseconds between two questions
const DOWN_AFTER = 15000  // without an answer for this long, the page says so
const CACHE_KEY = 'team-status-last-record'
const MAX_CACHE_AGE = 5 * 60 * 1000

function readCached(enabled: boolean): { status: Status; answered: number } | null {
  if (!enabled) return null
  try {
    const raw = window.sessionStorage?.getItem(CACHE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as { at?: number; record?: ServerStatus }
    if (!parsed?.record || typeof parsed.at !== 'number' || Date.now() - parsed.at > MAX_CACHE_AGE) return null
    return { status: fromRecord(parsed.record, Date.now()), answered: parsed.at }
  } catch {
    return null
  }
}

/** Why the last answer could not be used. */
export type LiveProblem = { code: 'refused' } | { code: 'answered'; detail: string } | { code: 'form'; detail: string } | { code: 'silent' }

class Answered extends Error {
  status: number
  constructor(status: number) { super(`answered ${status}`); this.status = status }
}

function problemOf(error: unknown): LiveProblem {
  if (error instanceof Answered) return error.status === 403 ? { code: 'refused' } : { code: 'answered', detail: String(error.status) }
  if (error instanceof UnknownForm) return { code: 'form', detail: error.version }
  return { code: 'silent' }
}

export interface Live {
  status: Status | null
  /** When the server last answered, in milliseconds; null before the first answer. */
  answered: number | null
  /** The server has not answered for a while: what is shown is from `answered`. */
  down: boolean
  problem: LiveProblem | null
  /** Now, ticking every second, so that "3m ago" keeps moving between two answers. */
  now: number
  /** Trigger an immediate `/status.json` refresh after a mutation. */
  refresh: () => void
}

export function useLive(enabled: boolean): Live {
  const initialRef = useRef<{ status: Status; answered: number } | null | undefined>(undefined)
  if (initialRef.current === undefined) initialRef.current = readCached(enabled)
  const [status, setStatus] = useState<Status | null>(() => initialRef.current?.status ?? null)
  const [answered, setAnswered] = useState<number | null>(() => initialRef.current?.answered ?? null)
  const [problem, setProblem] = useState<LiveProblem | null>(null)
  const [now, setNow] = useState(() => Date.now())
  const askRef = useRef<(() => Promise<void>) | null>(null)

  useEffect(() => {
    if (!enabled) {
      askRef.current = null
      return
    }
    let stopped = false
    const ask = async () => {
      try {
        const answer = await fetch('/status.json', { cache: 'no-store', credentials: 'same-origin' })
        if (!answer.ok) throw new Answered(answer.status)
        const record = (await answer.json()) as ServerStatus
        if (stopped) return
        const at = Date.now()
        setStatus(fromRecord(record, at))
        setAnswered(at)
        setProblem(null)
        try { window.sessionStorage?.setItem(CACHE_KEY, JSON.stringify({ at, record })) } catch { /* ignore */ }
      } catch (error) {
        if (!stopped) {
          const prob = problemOf(error)
          setProblem(prob)
          if (prob.code === 'refused') {
            setStatus(null)
            setAnswered(null)
            try { window.sessionStorage?.removeItem(CACHE_KEY) } catch { /* ignore */ }
          }
        }
      }
    }
    askRef.current = ask
    void ask()
    const timer = window.setInterval(() => void ask(), EVERY)
    return () => { stopped = true; askRef.current = null; window.clearInterval(timer) }
  }, [enabled])

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])

  const refresh = useCallback(() => {
    if (askRef.current) void askRef.current()
  }, [])

  const down = enabled && (answered === null ? problem !== null : now - answered > DOWN_AFTER)
  return { status, answered, down, problem, now, refresh }
}
