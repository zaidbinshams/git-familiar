export const POLL_MS = 2000

// The free server usually wakes up within a minute, but sometimes needs longer.
export const MAX_WAKING_MS = 150_000

/** Ends early when the visitor leaves the page. */
export function pause(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms)
    signal?.addEventListener('abort', () => {
      clearTimeout(timer)
      resolve()
    })
  })
}
