import type { Citation, RepoGuide } from '../types'
import { getGuide, writeGuide } from '../api'
import { useWritten } from '../useWritten'
import Cat from './Cat'
import { Claims, Parts } from './Claims'
import ShareButton from './ShareButton'

const SOURCE = {
  get: getGuide,
  write: writeGuide,
  isWritten: (result: RepoGuide) => result.guide !== null,
  nothing: { commit: '', guide: null },
}

interface Props {
  owner: string
  name: string
  /** Unknown while the repo is being read. */
  commit: string | undefined
  open: Citation | null
  onOpen: (citation: Citation, commit: string) => void
}

/** A guide for someone who is new to the repo. Gemini writes it when a visitor asks. */
export default function Guide({ owner, name, commit, open, onOpen }: Props) {
  const { result, isWriting, problem, write } = useWritten(SOURCE, owner, name, commit)
  if (!result) return null

  return (
    <section className="guide">
      <h2>Guide</h2>
      {result.guide ? (
        <>
          <ShareButton owner={owner} name={name} />
          <GuideText commit={result.commit} guide={result.guide} open={open} onOpen={onOpen} />
        </>
      ) : isWriting ? (
        <div className="searching" role="status">
          <Cat />
          <p>Reading the most important files…</p>
        </div>
      ) : (
        <>
          <p>What this project does, how it fits together, and what to read first.</p>
          {problem && <p className="problem">{problem}</p>}
          <button type="button" className="quiet" onClick={write}>
            {problem ? 'Try again' : 'Write the guide'}
          </button>
          <p className="muted">AI writes it in about 10 seconds. Then it's saved for everyone.</p>
        </>
      )}
    </section>
  )
}

type TextProps = { commit: string; guide: NonNullable<RepoGuide['guide']> } & Pick<
  Props,
  'open' | 'onOpen'
>

function GuideText({ commit, guide, open, onOpen }: TextProps) {
  const shared = { commit, open, onOpen }

  return (
    <>
      <p className="muted">
        Written by AI, so it can contain mistakes. Each part links to the lines it is based on.
      </p>
      <h3>What it does</h3>
      <Claims items={guide.summary} {...shared} />
      {guide.architecture.length > 0 && (
        <>
          <h3>How it fits together</h3>
          <Claims items={guide.architecture} {...shared} />
        </>
      )}
      {guide.key_parts.length > 0 && (
        <>
          <h3>Key parts</h3>
          <Parts items={guide.key_parts} {...shared} />
        </>
      )}
      {guide.reading_order.length > 0 && (
        <>
          <h3>What to read first</h3>
          <Parts items={guide.reading_order} isInOrder {...shared} />
        </>
      )}
    </>
  )
}
