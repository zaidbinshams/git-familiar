import type { ReactNode } from 'react'
import type { RepoStatus } from '../types'
import { useCodePanel } from '../useCodePanel'
import { useOverview } from '../useOverview'
import Chat from './Chat'
import Contribute from './Contribute'
import Diagram from './Diagram'
import Guide from './Guide'
import Overview from './Overview'
import RepoName from './RepoName'
import RepoSummary from './RepoSummary'

interface Props {
  status: RepoStatus
  /** Called when the visitor has started an update. */
  onUpdating: () => void
  /** Shown in place of the chat, until questions are possible. */
  children?: ReactNode
}

/** The page of a downloaded repo: its name and the chat, and beside them what there is to know. */
export default function Workspace({ status, onUpdating, children }: Props) {
  const { owner, name } = status
  const { overview, problem, retry } = useOverview(owner, name, status.details?.commit)
  const { open, openCode, panel } = useCodePanel(owner, name)

  return (
    <div className="workspace">
      <div className="side">
        <RepoName owner={owner} name={name} />
        {children ?? (
          <Chat owner={owner} name={name} open={open} onOpen={openCode} />
        )}
      </div>
      <aside>
        {/* Keeps its place behind the code, so that the page doesn't jump. */}
        <div className="about" style={{ visibility: open ? 'hidden' : undefined }}>
          <Guide
            owner={owner}
            name={name}
            commit={status.details?.commit}
            open={open}
            onOpen={openCode}
          />
          <Diagram
            owner={owner}
            name={name}
            commit={status.details?.commit}
            open={open}
            onOpen={openCode}
          />
          {overview && (
            <Overview overview={overview} open={open} onOpen={openCode} />
          )}
          {problem && !overview && (
            <section>
              <h2>Overview</h2>
              <p className="problem">{problem}</p>
              <button type="button" className="quiet" onClick={retry}>
                Load the overview again
              </button>
            </section>
          )}
          {/* Finding the code for an issue uses the search, like a question. */}
          {status.state === 'ready' && (
            <Contribute
              owner={owner}
              name={name}
              open={open}
              onOpen={openCode}
            />
          )}
          <RepoSummary status={status} onUpdating={onUpdating} />
        </div>
        {panel}
      </aside>
    </div>
  )
}
