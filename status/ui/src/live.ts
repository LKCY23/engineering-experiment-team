// The page asks the server for the status record every few seconds and keeps the last answer it got.
import { useEffect, useState } from 'react'
import { fromRecord } from './record'
import type { ServerStatus, Status } from './record'

const EVERY = 5000        // milliseconds between two questions
const DOWN_AFTER = 15000  // without an answer for this long, the page says so

export interface Live {
  status: Status | null
  /** When the server last answered, in milliseconds; null before the first answer. */
  answered: number | null
  /** The server has not answered for a while: what is shown is from `answered`. */
  down: boolean
  /** Why the last answer could not be used, in words for the author. */
  problem: string | null
  /** Now, ticking every second, so that "3m ago" keeps moving between two answers. */
  now: number
}

export function useLive(enabled: boolean): Live {
  const [status, setStatus] = useState<Status | null>(null)
  const [answered, setAnswered] = useState<number | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (!enabled) return
    let stopped = false
    const ask = async () => {
      try {
        const answer = await fetch('/status.json', { cache: 'no-store', credentials: 'same-origin' })
        if (!answer.ok) throw new Error(answer.status === 403 ? 'The server refused this page: open it again with the address the server printed.' : `The server answered ${answer.status}.`)
        const record = (await answer.json()) as ServerStatus
        if (stopped) return
        setStatus(fromRecord(record, Date.now()))
        setAnswered(Date.now())
        setProblem(null)
      } catch (error) {
        if (!stopped) setProblem(error instanceof Error ? error.message : 'The server did not answer.')
      }
    }
    void ask()
    const timer = window.setInterval(() => void ask(), EVERY)
    return () => { stopped = true; window.clearInterval(timer) }
  }, [enabled])

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])

  const down = enabled && (answered === null ? problem !== null : now - answered > DOWN_AFTER)
  return { status, answered, down, problem, now }
}
