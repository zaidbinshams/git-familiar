import { useEffect, useState } from 'react'
import { ApiError, getRepoStatus, indexRepo } from './api'
import { minutesLeft, type Moment } from './estimate'
import type { RepoStatus } from './types'

const POLL_MS = 2000

// The free server usually wakes up within a minute, but sometimes needs longer.
const MAX_WAKING_MS = 150_000

interface Result {
  status: RepoStatus | null
  error: ApiError | null
  /** The last request failed, but we keep trying. */
  isReconnecting: boolean
  minutesLeft: number | null
}

const NOTHING_YET: Result = {
  status: null,
  error: null,
  isReconnecting: false,
  minutesLeft: null,
}

export function isWorking(status: RepoStatus): boolean {
  return ['queued', 'downloading', 'embedding'].includes(status.state)
}

/**
 * Follows a repo until it is ready or has failed. `start` begins or continues the work.
 * `follow` looks again after an update was started, and keeps showing the repo.
 *
 * If the server restarts while someone is watching, the work goes on by itself.
 */
export function useRepoStatus(owner: string, name: string) {
  const [result, setResult] = useState(NOTHING_YET)
  const [run, setRun] = useState({ mustStart: false })

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller

    async function poll() {
      let mustStart = run.mustStart
      let wasWorking = false
      const startedAt = Date.now()
      // Measuring starts at the first change we see. Before that, we don't know how long
      // the current batch has been running already.
      let chunksBefore: number | null = null
      let measuredFrom: Moment | null = null

      while (!signal.aborted) {
        try {
          const status = mustStart
            ? await indexRepo(`${owner}/${name}`, signal)
            : await getRepoStatus(owner, name, signal)
          mustStart = wasWorking && status.state === 'interrupted'

          const now = { time: Date.now(), chunksDone: status.chunks_done }
          if (status.state === 'embedding') {
            if (chunksBefore !== null && now.chunksDone > chunksBefore) measuredFrom ??= now
            chunksBefore = now.chunksDone
          }
          if (!mustStart) {
            setResult({
              status,
              error: null,
              isReconnecting: false,
              minutesLeft: measuredFrom && minutesLeft(measuredFrom, now, status.chunks_total),
            })
            if (!isWorking(status) && !status.is_updating) return
            wasWorking = true
          }
        } catch (error) {
          if (signal.aborted) return
          const problem = toApiError(error)
          const canWait = Date.now() - startedAt < MAX_WAKING_MS
          if (!wasWorking && problem.code === 'server_waking' && canWait) {
            await pause(POLL_MS, signal) // The page says that it is waking up
            continue
          }
          if (!wasWorking) {
            setResult({ ...NOTHING_YET, error: problem })
            return
          }
          // The server restarted before anything was saved.
          mustStart = problem.code === 'repo_not_indexed'
          setResult((last) => ({ ...last, isReconnecting: true }))
        }
        await pause(POLL_MS, signal)
      }
    }

    poll()
    return () => controller.abort()
  }, [owner, name, run])

  function start() {
    setResult(NOTHING_YET)
    setRun({ mustStart: true })
  }

  function follow() {
    setRun({ mustStart: false })
  }

  return { ...result, start, follow }
}

function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error
  return new ApiError('unknown', 'Something unexpected happened. Try again.')
}

/** Ends early when the visitor leaves the page. */
function pause(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms)
    signal.addEventListener('abort', () => {
      clearTimeout(timer)
      resolve()
    })
  })
}
