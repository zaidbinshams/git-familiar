import { type ReactNode, useEffect } from 'react'
import { useNavigate, useParams } from 'react-router'
import ErrorPanel from '../components/ErrorPanel'
import IndexingProgress from '../components/IndexingProgress'
import RepoName from '../components/RepoName'
import Workspace from '../components/Workspace'
import type { RepoStatus } from '../types'
import { useIsSlow } from '../useIsSlow'
import { isWorking, useRepoStatus } from '../useRepoStatus'

export default function RepoPage() {
  const navigate = useNavigate()
  const { owner = '', name = '' } = useParams()
  const { status, error, isReconnecting, minutesLeft, start, follow } = useRepoStatus(
    owner,
    name,
  )
  const isSlow = useIsSlow(!status && !error)

  // GitHub may spell the name differently, or the repo may have been renamed.
  const realOwner = status?.owner ?? owner
  const realName = status?.name ?? name
  useEffect(() => {
    document.title = `${realOwner}/${realName} · Git Familiar`
    if (realOwner !== owner || realName !== name) {
      navigate(`/${realOwner}/${realName}`, { replace: true })
    }
  }, [realOwner, realName, owner, name, navigate])

  return <main>{content()}</main>

  function content() {
    if (error?.code === 'repo_not_indexed') {
      return withName(
        <section className="panel">
          <h2>This repo hasn't been read yet</h2>
          <p>Reading it takes between a few seconds and about 10 minutes, depending on its size.</p>
          <p className="actions">
            <button type="button" onClick={start}>
              Read this repo
            </button>
          </p>
        </section>,
      )
    }
    // A repo that is ready can have an error too: its last update failed.
    const problem = error ?? (status?.state === 'failed' ? status.error : null)
    if (problem) return withName(<ErrorPanel error={problem} onRetry={start} />)
    if (!status) {
      return withName(
        <p role="status">
          Looking up this repo…
          {isSlow && ' The free server is waking up. This can take a minute or two.'}
        </p>,
      )
    }
    const progress = isWorking(status) && (
      <IndexingProgress
        status={status}
        minutesLeft={minutesLeft}
        isReconnecting={isReconnecting}
      />
    )
    // Before the download, there is nothing else to show.
    if (progress && status.state !== 'embedding') return withName(progress)
    // It shows the name itself, beside the overview.
    return (
      <Workspace status={status} onUpdating={follow}>
        {progress || (status.state === 'interrupted' && interrupted(status)) || undefined}
      </Workspace>
    )
  }

  function withName(content: ReactNode) {
    return (
      <>
        <RepoName owner={realOwner} name={realName} />
        {content}
      </>
    )
  }

  function interrupted(status: RepoStatus) {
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
}
