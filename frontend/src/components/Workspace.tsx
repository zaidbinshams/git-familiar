import { useRef, useState } from 'react'
import type { Citation, RepoStatus } from '../types'
import Chat from './Chat'
import CodePanel from './CodePanel'
import RepoSummary from './RepoSummary'

interface Props {
  status: RepoStatus
  /** Called when the visitor has started an update. */
  onUpdating: () => void
}

/** The page of a repo that is ready: the chat, and beside it the code it cites. */
export default function Workspace({ status, onUpdating }: Props) {
  const [open, setOpen] = useState<{ citation: Citation; commit: string } | null>(null)
  const openedFrom = useRef<Element | null>(null)
  const { owner, name } = status

  function openCode(citation: Citation, commit: string) {
    openedFrom.current = document.activeElement
    setOpen({ citation, commit })
  }

  function closeCode() {
    setOpen(null)
    // Go back to the citation, so that keyboard users don't lose their place.
    if (openedFrom.current instanceof HTMLElement) openedFrom.current.focus()
  }

  return (
    <div className="workspace">
      <Chat owner={owner} name={name} open={open?.citation ?? null} onOpen={openCode} />
      <aside>
        {open ? (
          <CodePanel
            owner={owner}
            name={name}
            commit={open.commit}
            citation={open.citation}
            onClose={closeCode}
          />
        ) : (
          <RepoSummary status={status} onUpdating={onUpdating} />
        )}
      </aside>
    </div>
  )
}
