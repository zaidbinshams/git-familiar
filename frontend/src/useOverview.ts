import { useEffect, useState } from 'react'
import { ApiError, getOverview } from './api'
import type { Overview } from './types'

/**
 * Loads the overview of a repo, and again when it has a new `commit`. The one before
 * stays until then. `commit` is unknown while a repo is being read.
 */
export function useOverview(owner: string, name: string, commit: string | undefined) {
  const [overview, setOverview] = useState<Overview | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    getOverview(owner, name, controller.signal).then(
      (loaded) => {
        // Loading the same version again must not close what the visitor has opened.
        setOverview((before) => (before?.commit === loaded.commit ? before : loaded))
        setProblem(null)
      },
      (error) => {
        if (controller.signal.aborted) return
        setProblem(error instanceof ApiError ? error.message : 'Something unexpected happened.')
      },
    )
    return () => controller.abort()
  }, [owner, name, commit, attempt])

  return { overview, problem, retry: () => setAttempt((count) => count + 1) }
}
