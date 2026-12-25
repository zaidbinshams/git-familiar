import type { RepoStatus } from '../types'
import Cat from './Cat'

/** What was read, and what was left out. */
export default function RepoSummary({ status }: { status: RepoStatus }) {
  const { details } = status
  if (!details) return null
  const skipped = Object.entries(details.skipped).sort((a, b) => b[1] - a[1])

  return (
    <section className="summary">
      <div className="summary-title">
        <Cat />
        <div>
          <div role="status">
            <h2>Ready</h2>
          </div>
          <p>The chat is coming next. For now, this is what was read.</p>
        </div>
      </div>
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
    </section>
  )
}
