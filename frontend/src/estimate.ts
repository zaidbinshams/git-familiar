export interface Moment {
  time: number // In milliseconds
  chunksDone: number
}

/** Guess the rest from the speed so far. Null until there is some progress to go by. */
export function minutesLeft(start: Moment, now: Moment, chunksTotal: number): number | null {
  const done = now.chunksDone - start.chunksDone
  const minutes = (now.time - start.time) / 60_000
  if (done <= 0 || minutes <= 0) return null
  return ((chunksTotal - now.chunksDone) * minutes) / done
}

export function describeMinutes(minutes: number): string {
  if (minutes < 1) return 'Less than a minute left'
  const rounded = Math.round(minutes)
  return `About ${rounded} ${rounded === 1 ? 'minute' : 'minutes'} left`
}
