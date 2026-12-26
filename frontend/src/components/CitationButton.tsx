import { citationLabel } from '../citations'
import type { Citation } from '../types'

interface Props {
  citation: Citation
  isOpen: boolean
  onOpen: () => void
}

export default function CitationButton({ citation, isOpen, onOpen }: Props) {
  return (
    <button
      type="button"
      className="citation code"
      title={citation.path}
      aria-pressed={isOpen}
      onClick={onOpen}
    >
      {citationLabel(citation)}
    </button>
  )
}
