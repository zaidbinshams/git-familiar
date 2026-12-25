import { useEffect } from 'react'
import { useNavigate, useParams } from 'react-router'
import ErrorPanel from '../components/ErrorPanel'
import IndexingProgress from '../components/IndexingProgress'
import RepoSummary from '../components/RepoSummary'
import { isWorking, useRepoStatus } from '../useRepoStatus'

export default function RepoPage() {
  const navigate = useNavigate()
  const { owner = '', name = '' } = useParams()
  const { status, error, isReconnecting, minutesLeft, start } = useRepoStatus(owner, name)

  // GitHub may spell the name differently, or the repo may have been renamed.
  const realOwner = status?.owner ?? owner
  const realName = status?.name ?? name
  useEffect(() => {
    document.title = `${realOwner}/${realName} · Git Familiar`
    if (realOwner !== owner || realName !== name) {
      navigate(`/${realOwner}/${realName}`, { replace: true })
    }
  }, [realOwner, realName, owner, name, navigate])

  return (
    <main>
      <h1 className="repo-name">
        <a href={`https://github.com/${realOwner}/${realName}`}>
          <span>{realOwner}/</span>
          {realName}
        </a>
      </h1>
      {content()}
    </main>
  )

  function content() {
    if (error?.code === 'repo_not_indexed') {
      return (
        <section className="panel">
          <h2>This repo hasn't been read yet</h2>
          <p>Reading it takes between a few seconds and about 10 minutes, depending on its size.</p>
          <p className="actions">
            <button type="button" onClick={start}>
              Read this repo
            </button>
          </p>
        </section>
      )
    }
    const problem = error ?? status?.error
    if (problem) return <ErrorPanel error={problem} onRetry={start} />
    if (!status) return <p role="status">Looking up this repo…</p>
    if (isWorking(status)) {
      return (
        <IndexingProgress
          status={status}
          minutesLeft={minutesLeft}
          isReconnecting={isReconnecting}
        />
      )
    }
    if (status.state === 'interrupted') {
      return (
        <section className="panel">
          <h2>Reading this repo was interrupted</h2>
          <p>
            {status.chunks_done} of {status.chunks_total} parts are done and saved.
          </p>
          <p className="actions">
            <button type="button" onClick={start}>
              Carry on
            </button>
          </p>
        </section>
      )
    }
    return <RepoSummary status={status} />
  }
}
