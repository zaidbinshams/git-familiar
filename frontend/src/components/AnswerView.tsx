import type { Answer, Citation } from '../types'
import Citations from './Citations'
import RichText from './RichText'

const CLOSEST_SHOWN = 3

interface Props {
  answer: Answer
  open: Citation | null
  onOpen: (citation: Citation, commit: string) => void
}

export default function AnswerView({ answer, open, onOpen }: Props) {
  const shared = { commit: answer.commit, open, onOpen }

  if (answer.status !== 'answered') {
    return (
      <>
        <p>
          {answer.status === 'not_found'
            ? "I couldn't find this in the code."
            : "I found a possible answer, but couldn't back it up with the code, so I'm not showing it."}
        </p>
        <p className="muted">The closest code I looked at:</p>
        <Citations citations={answer.searched.slice(0, CLOSEST_SHOWN)} {...shared} />
      </>
    )
  }

  return answer.claims.map((claim, index) => (
    <div className="claim" key={index}>
      <p>
        <RichText text={claim.text} />
      </p>
      <Citations citations={claim.citations} {...shared} />
    </div>
  ))
}
