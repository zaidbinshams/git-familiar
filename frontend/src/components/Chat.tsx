import { type KeyboardEvent, type SubmitEvent, useEffect, useRef, useState } from 'react'
import { ApiError, askQuestion } from '../api'
import type { Answer, Citation } from '../types'
import AnswerView from './AnswerView'
import Cat from './Cat'

const EXAMPLES = [
  'What does this project do?',
  'Where does the program start?',
  'How is data saved?',
]

interface Exchange {
  id: number
  question: string
  answer?: Answer
  problem?: string
}

interface Props {
  owner: string
  name: string
  open: Citation | null
  onOpen: (citation: Citation, commit: string) => void
}

export default function Chat({ owner, name, open, onOpen }: Props) {
  const [exchanges, setExchanges] = useState<Exchange[]>([])
  const [draft, setDraft] = useState('')
  const newest = useRef<HTMLElement>(null)
  const leaving = useRef<AbortController>(null)

  const last = exchanges.at(-1)
  const isWaiting = last !== undefined && !last.answer && !last.problem

  // Bring a new question to the top, so that its answer has room below it.
  useEffect(() => {
    if (exchanges.length > 0) newest.current?.scrollIntoView({ block: 'start' })
  }, [exchanges.length])

  useEffect(() => {
    const controller = new AbortController()
    leaving.current = controller
    return () => controller.abort()
  }, [])

  async function ask(question: string, id = exchanges.length) {
    const signal = leaving.current?.signal
    const show = (exchange: Exchange) =>
      setExchanges((all) => [...all.filter((other) => other.id !== id), exchange])

    show({ id, question })
    try {
      show({ id, question, answer: await askQuestion(owner, name, question, signal) })
    } catch (error) {
      if (signal?.aborted) return
      const isKnown = error instanceof ApiError
      show({ id, question, problem: isKnown ? error.message : 'Something unexpected happened.' })
    }
  }

  function submit(event: SubmitEvent) {
    event.preventDefault()
    const question = draft.trim()
    if (question.length < 3 || isWaiting) return
    setDraft('')
    ask(question)
  }

  function sendWithEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
    // While someone types Japanese, for example, Enter only confirms a word.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    event.currentTarget.form?.requestSubmit()
  }

  return (
    <div className="chat">
      {exchanges.map((exchange) => (
        <article key={exchange.id} ref={exchange === last ? newest : undefined}>
          <h2>{exchange.question}</h2>
          <div aria-live="polite">
            {exchange.answer && (
              <AnswerView answer={exchange.answer} open={open} onOpen={onOpen} />
            )}
            {exchange.problem && (
              <>
                <p className="problem">{exchange.problem}</p>
                {exchange === last && (
                  <button type="button" onClick={() => ask(exchange.question, exchange.id)}>
                    Try again
                  </button>
                )}
              </>
            )}
            {exchange === last && isWaiting && (
              <div className="searching">
                <Cat />
                <p>Looking through the code…</p>
              </div>
            )}
          </div>
        </article>
      ))}

      <form className="ask" onSubmit={submit}>
        <label htmlFor="question">{last ? 'Ask another question' : 'Ask about the code'}</label>
        <textarea
          id="question"
          rows={2}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={sendWithEnter}
          placeholder="Where does login happen?"
          maxLength={500}
          aria-describedby="question-note"
        />
        <div className="ask-row">
          <p id="question-note" className="muted">
            Each question stands alone. Earlier ones aren't remembered.
          </p>
          <button type="submit" disabled={isWaiting}>
            Ask
          </button>
        </div>
      </form>

      {!last && (
        <ul className="examples" aria-label="Examples">
          {EXAMPLES.map((example) => (
            <li key={example}>
              <button type="button" onClick={() => ask(example)}>
                {example}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
