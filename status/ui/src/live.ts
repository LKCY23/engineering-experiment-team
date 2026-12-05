// The page asks the server for the status record every few seconds and keeps the last answer it got.
import { useCallback, useEffect, useRef, useState } from 'react'
import { fromRecord, UnknownForm } from './record'
import type { ServerStatus, Status } from './record'

const EVERY = 5000        // milliseconds between two questions
const DOWN_AFTER = 15000  // without an answer for this long, the page says so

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
  const [status, setStatus] = useState<Status | null>(null)
  const [answered, setAnswered] = useState<number | null>(null)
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
        setStatus(fromRecord(record, Date.now()))
        setAnswered(Date.now())
        setProblem(null)
      } catch (error) {
        if (!stopped) setProblem(problemOf(error))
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
