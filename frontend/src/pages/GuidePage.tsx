import { useEffect } from 'react'
import { Link, Navigate, useParams } from 'react-router'
import ErrorPanel from '../components/ErrorPanel'
import Guide from '../components/Guide'
import { useCodePanel } from '../useCodePanel'
import { useIsSlow } from '../useIsSlow'
import { useRepoStatus } from '../useRepoStatus'

/** Only the guide of a repo. This is where shared links lead. */
export default function GuidePage() {
  const { owner = '', name = '' } = useParams()
  const { status, error, follow } = useRepoStatus(owner, name)
  const { open, openCode, panel } = useCodePanel(owner, name)
  const isSlow = useIsSlow(!status && !error)
  const repoPage = `/${owner}/${name}`

  useEffect(() => {
    document.title = `A guide to ${owner}/${name} · Git Familiar`
  }, [owner, name])

  // The page of the repo explains what to do when it wasn't downloaded yet.
  const isDownloaded = status && ['embedding', 'interrupted', 'ready'].includes(status.state)
  if (error?.code === 'repo_not_indexed' || (status && !isDownloaded)) {
    return <Navigate to={repoPage} replace />
  }

  return (
    <main>
      <h1 className="repo-name">
        <a href={`https://github.com/${owner}/${name}`}>
          <span>{owner}/</span>
          {name}
        </a>
      </h1>
      {error && <ErrorPanel error={error} onRetry={follow} />}
      {!status && !error && (
        <p role="status">
          Opening the guide…
          {isSlow && ' The free server is waking up. This can take a minute or two.'}
        </p>
      )}
      {status && (
        <div className="workspace">
          <Guide
            owner={owner}
            name={name}
            commit={status.details?.commit}
            open={open}
            onOpen={openCode}
          />
          <aside>
            {panel ?? (
              <section className="panel">
                <h2>Want to know more?</h2>
                <p>
                  Click the lines below a sentence to see the code here, or ask your own question
                  about this repo.
                </p>
                <p className="actions">
                  <Link to={repoPage}>Ask about the code</Link>
                </p>
              </section>
            )}
          </aside>
        </div>
      )}
    </main>
  )
}
