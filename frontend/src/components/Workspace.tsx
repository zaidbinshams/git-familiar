import { type ReactNode, useEffect, useRef, useState } from 'react'
import type { Citation, RepoStatus } from '../types'
import { useOverview } from '../useOverview'
import Chat from './Chat'
import CodePanel from './CodePanel'
import Contribute from './Contribute'
import Guide from './Guide'
import Overview from './Overview'
import RepoSummary from './RepoSummary'

interface Props {
  status: RepoStatus
  /** Called when the visitor has started an update. */
  onUpdating: () => void
  /** Shown in place of the chat, until questions are possible. */
  children?: ReactNode
}

/** The page of a downloaded repo: the chat, and beside it what there is to know. */
export default function Workspace({ status, onUpdating, children }: Props) {
  const [open, setOpen] = useState<{ citation: Citation; commit: string } | null>(null)
  const openedFrom = useRef<Element | null>(null)
  const { owner, name } = status
  const { overview, problem, retry } = useOverview(owner, name, status.details?.commit)
  const isOpen = open !== null

  function openCode(citation: Citation, commit: string) {
    openedFrom.current = document.activeElement
    setOpen({ citation, commit })
  }

  useEffect(() => {
    // Go back to the citation, so that keyboard users don't lose their place. Only after
    // closing, because hidden buttons can't get the focus.
    if (!isOpen && openedFrom.current instanceof HTMLElement) openedFrom.current.focus()
  }, [isOpen])

  return (
    <div className="workspace">
      {children ?? (
        <Chat owner={owner} name={name} open={open?.citation ?? null} onOpen={openCode} />
      )}
      <aside>
        {/* Keeps its place behind the code, so that the page doesn't jump. */}
        <div className="about" style={{ visibility: isOpen ? 'hidden' : undefined }}>
          <Guide
            owner={owner}
            name={name}
            commit={status.details?.commit}
            open={open?.citation ?? null}
            onOpen={openCode}
          />
          {overview && (
            <Overview overview={overview} open={open?.citation ?? null} onOpen={openCode} />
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
              open={open?.citation ?? null}
              onOpen={openCode}
            />
          )}
          <RepoSummary status={status} onUpdating={onUpdating} />
        </div>
        {open && (
          <CodePanel
            owner={owner}
            name={name}
            commit={open.commit}
            citation={open.citation}
            onClose={() => setOpen(null)}
          />
        )}
      </aside>
    </div>
  )
}
