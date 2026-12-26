import { useEffect, useState } from 'react'

// A request that takes longer than this usually means that the server was asleep.
const SLOW_MS = 4000

/** True once `isWaiting` has been true for so long that visitors want to know why. */
export function useIsSlow(isWaiting: boolean): boolean {
  const [isSlow, setIsSlow] = useState(false)

  useEffect(() => {
    if (!isWaiting) return
    const timer = setTimeout(() => setIsSlow(true), SLOW_MS)
    return () => {
      clearTimeout(timer)
      setIsSlow(false)
    }
  }, [isWaiting])

  return isSlow
}
