import { describeMinutes } from '../estimate'
import type { RepoStatus } from '../types'
import Cat from './Cat'

interface Props {
  status: RepoStatus
  minutesLeft: number | null
  isReconnecting: boolean
}

export default function IndexingProgress({ status, minutesLeft, isReconnecting }: Props) {
  const { state, chunks_done: done, chunks_total: total } = status
  const percent = total ? Math.round((done / total) * 100) : 0

  return (
    <section>
      <div className="track-with-cat">
        <div className="walker" style={{ left: `${percent}%` }}>
          <Cat isAsleep={state === 'queued'} />
        </div>
        <div
          className="track"
          role="progressbar"
          aria-label="Reading the code"
          aria-valuenow={percent}
        >
          <div className="track-fill" style={{ width: `${percent}%` }} />
        </div>
      </div>

      {/* Read aloud when it changes. The numbers below would be too much. */}
      <div role="status">
        <h2>{title(state)}</h2>
      </div>
      <p>{detail(status, minutesLeft)}</p>
      <p className="muted">
        {isReconnecting
          ? 'The connection was lost. Trying again…'
          : 'You can close this page and come back to it later. Finished parts are kept.'}
      </p>
    </section>
  )
}

function title(state: RepoStatus['state']): string {
  if (state === 'queued') return 'Waiting for its turn'
  if (state === 'downloading') return 'Downloading from GitHub'
  return 'Reading the code'
}

function detail(status: RepoStatus, minutesLeft: number | null): string {
  if (status.state === 'queued') {
    const count = status.repos_ahead
    if (count === 0) return 'It is next.'
    return count === 1 ? '1 repo is ahead of this one.' : `${count} repos are ahead of this one.`
  }
  if (status.state === 'downloading') return 'Picking the files worth reading.'
  const parts = `${status.chunks_done} of ${status.chunks_total} parts read.`
  return minutesLeft === null ? parts : `${parts} ${describeMinutes(minutesLeft)}.`
}
