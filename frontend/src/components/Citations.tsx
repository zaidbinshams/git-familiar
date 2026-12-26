import type { Citation } from '../types'
import CitationButton from './CitationButton'

interface Props {
  citations: Citation[]
  /** The version of the repo that they are about. */
  commit: string
  open: Citation | null
  onOpen: (citation: Citation, commit: string) => void
}

export default function Citations({ citations, commit, open, onOpen }: Props) {
  return (
    <p className="citations">
      {citations.map((citation) => (
        <CitationButton
          key={`${citation.path}:${citation.start_line}-${citation.end_line}`}
          citation={citation}
          isOpen={citation === open}
          onOpen={() => onOpen(citation, commit)}
        />
      ))}
    </p>
  )
}
