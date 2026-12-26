import { useState } from 'react'
import { ApiError, updateRepo } from '../api'
import type { RepoStatus } from '../types'

interface Props {
  status: RepoStatus
  /** Called when the visitor has started an update. */
  onUpdating: () => void
}

/** What was read, and what was left out. */
export default function RepoSummary({ status, onUpdating }: Props) {
  const { details } = status
  if (!details) return null
  const skipped = Object.entries(details.skipped).sort((a, b) => b[1] - a[1])

  return (
    <section className="summary">
      <h2>What was read</h2>
      <dl>
        <dt>Files read</dt>
        <dd>
          {details.file_count}, in {status.chunks_total} parts
        </dd>
        <dt>Version</dt>
        <dd>
          <a
            className="code"
            href={`https://github.com/${status.owner}/${status.name}/tree/${details.commit}`}
          >
            {details.commit.slice(0, 7)}
          </a>
          , downloaded {new Date(details.downloaded_at).toLocaleString([], {
            dateStyle: 'medium',
            timeStyle: 'short',
          })}
        </dd>
        <dt>Left out</dt>
        <dd>
          {skipped.length === 0 ? (
            'Nothing'
          ) : (
            <ul>
              {skipped.map(([reason, count]) => (
                <li key={reason}>
                  {count} {count === 1 ? 'file' : 'files'}: {reason}
                </li>
              ))}
            </ul>
          )}
        </dd>
      </dl>
      <Update status={status} onUpdating={onUpdating} />
    </section>
  )
}

function Update({ status, onUpdating }: Props) {
  const [isSending, setIsSending] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  async function update() {
    setProblem(null)
    setIsSending(true)
    try {
      await updateRepo(status.owner, status.name)
      onUpdating()
    } catch (error) {
      const isKnown = error instanceof ApiError
      setProblem(isKnown ? error.message : 'Something unexpected happened. Try again.')
    } finally {
      setIsSending(false)
    }
  }

  const failure = problem ?? status.error?.message
  return (
    <div className="update" role="status">
      {status.is_updating ? (
        <p>Looking for new code… You can keep asking questions.</p>
      ) : (
        <>
          {failure && <p className="problem">The last update didn't work. {failure}</p>}
          {status.details?.can_update && (
            <button type="button" className="quiet" onClick={update} disabled={isSending}>
              Check for new code
            </button>
          )}
        </>
      )}
    </div>
  )
}
