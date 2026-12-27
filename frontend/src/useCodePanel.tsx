import { type ReactNode, useEffect, useRef, useState } from 'react'
import CodePanel from './components/CodePanel'
import type { Citation } from './types'

interface Result {
  /** The citation whose code is open. */
  open: Citation | null
  openCode: (citation: Citation, commit: string) => void
  panel: ReactNode
}

/** Opens the code behind a citation, and leads back to it afterwards. */
export function useCodePanel(owner: string, name: string): Result {
  const [open, setOpen] = useState<{ citation: Citation; commit: string } | null>(null)
  const openedFrom = useRef<Element | null>(null)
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

  return {
    open: open?.citation ?? null,
    openCode,
    panel: open && (
      <CodePanel
        owner={owner}
        name={name}
        commit={open.commit}
        citation={open.citation}
        onClose={() => setOpen(null)}
      />
    ),
  }
}
