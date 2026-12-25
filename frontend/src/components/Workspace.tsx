import { useRef, useState } from 'react'
import type { Citation, RepoStatus } from '../types'
import Chat from './Chat'
import CodePanel from './CodePanel'
import RepoSummary from './RepoSummary'

/** The page of a repo that is ready: the chat, and beside it the code it cites. */
export default function Workspace({ status }: { status: RepoStatus }) {
  const [open, setOpen] = useState<Citation | null>(null)
  const openedFrom = useRef<Element | null>(null)
  const { owner, name, details } = status
  if (!details) return null

  function openCode(citation: Citation) {
    openedFrom.current = document.activeElement
    setOpen(citation)
  }

  function closeCode() {
    setOpen(null)
    // Go back to the citation, so that keyboard users don't lose their place.
    if (openedFrom.current instanceof HTMLElement) openedFrom.current.focus()
  }

  return (
    <div className="workspace">
      <Chat owner={owner} name={name} open={open} onOpen={openCode} />
      <aside>
        {open ? (
          <CodePanel
            owner={owner}
            name={name}
            commit={details.commit}
            citation={open}
            onClose={closeCode}
          />
        ) : (
          <RepoSummary status={status} />
        )}
      </aside>
    </div>
  )
}
