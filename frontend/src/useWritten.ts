import { useEffect, useRef, useState } from 'react'
import { ApiError } from './api'

interface Source<T> {
  /** What is there already. */
  get: (owner: string, name: string, signal?: AbortSignal) => Promise<T>
  /** Has it written, if it isn't there yet. */
  write: (owner: string, name: string, signal?: AbortSignal) => Promise<T>
  isWritten: (result: T) => boolean
  /** To show the button when `get` fails. */
  nothing: T
}

/**
 * For guides and diagrams: looks whether there is one, and again when the repo has a new
 * `commit`. `write` has one written. `result` is null until we know whether there is one.
 */
export function useWritten<T extends { commit: string }>(
  source: Source<T>,
  owner: string,
  name: string,
  commit: string | undefined,
) {
  const [result, setResult] = useState<T | null>(null)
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
    source.get(owner, name, controller.signal).then(
      // Loading the same one again must not close what the visitor has opened.
      (loaded) =>
        setResult((before) =>
          before && source.isWritten(before) && before.commit === loaded.commit ? before : loaded,
        ),
      () => {
        // The button to write one is the way to try again, so it is enough to show that.
        if (!controller.signal.aborted) setResult((before) => before ?? source.nothing)
      },
    )
    return () => controller.abort()
  }, [source, owner, name, commit])

  async function write() {
    const signal = leaving.current?.signal
    setProblem(null)
    setIsWriting(true)
    try {
      setResult(await source.write(owner, name, signal))
    } catch (error) {
      if (signal?.aborted) return
      setProblem(error instanceof ApiError ? error.message : 'Something unexpected happened.')
    }
    setIsWriting(false)
  }

  return { result, isWriting, problem, write }
}
