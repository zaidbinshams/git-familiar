import { useEffect, useRef, useState } from 'react'
import { ApiError, getGuide, writeGuide } from './api'
import type { RepoGuide } from './types'

/**
 * Looks for the guide to a repo, and again when the repo has a new `commit`. `write` has
 * one written. `result` is null until we know whether there is one.
 */
export function useGuide(owner: string, name: string, commit: string | undefined) {
  const [result, setResult] = useState<RepoGuide | null>(null)
  const [isWriting, setIsWriting] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const leaving = useRef<AbortController>(null)

  useEffect(() => {
    const controller = new AbortController()
    leaving.current = controller
    return () => controller.abort()
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    getGuide(owner, name, controller.signal).then(
      // Loading the same guide again must not close what the visitor has opened.
      (loaded) =>
        setResult((before) =>
          before?.guide && before.commit === loaded.commit ? before : loaded,
        ),
      () => {
        // The button to write one is the way to try again, so it is enough to show that.
        if (!controller.signal.aborted) {
          setResult((before) => before ?? { commit: commit ?? '', guide: null })
        }
      },
    )
    return () => controller.abort()
  }, [owner, name, commit])

  async function write() {
    const signal = leaving.current?.signal
    setProblem(null)
    setIsWriting(true)
    try {
      setResult(await writeGuide(owner, name, signal))
    } catch (error) {
      if (signal?.aborted) return
      setProblem(error instanceof ApiError ? error.message : 'Something unexpected happened.')
    }
    setIsWriting(false)
  }

  return { result, isWriting, problem, write }
}
