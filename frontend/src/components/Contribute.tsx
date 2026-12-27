import { useEffect, useRef, useState } from 'react'
import { ApiError, getIssues, planIssue } from '../api'
import type { Citation, Issue, IssuePlan } from '../types'
import Cat from './Cat'
import { Claims, Parts } from './Claims'
import RichText from './RichText'

interface Props {
  owner: string
  name: string
  open: Citation | null
  onOpen: (citation: Citation, commit: string) => void
}

/** Open issues of the repo, and where to begin with the one that the visitor picks. */
export default function Contribute({ owner, name, open, onOpen }: Props) {
  const [issues, setIssues] = useState<Issue[] | null>(null)
  const [plans, setPlans] = useState<Record<number, IssuePlan>>({})
  const [waitingFor, setWaitingFor] = useState<'issues' | number | null>(null)
  const [problem, setProblem] = useState<{ at: 'issues' | number; text: string } | null>(null)
  const leaving = useRef<AbortController>(null)

  useEffect(() => {
    const controller = new AbortController()
    leaving.current = controller
    return () => controller.abort()
  }, [])

  async function load(what: 'issues' | number) {
    const signal = leaving.current?.signal
    setProblem(null)
    setWaitingFor(what)
    try {
      if (what === 'issues') {
        setIssues((await getIssues(owner, name, signal)).issues)
      } else {
        const plan = await planIssue(owner, name, what, signal)
        setPlans((all) => ({ ...all, [what]: plan }))
      }
    } catch (error) {
      if (signal?.aborted) return
      const isKnown = error instanceof ApiError
      setProblem({ at: what, text: isKnown ? error.message : 'Something unexpected happened.' })
    }
    setWaitingFor(null)
  }

  return (
    <section className="contribute">
      <h2>First contribution</h2>
      {issues === null && (
        <>
          <p>Find an open issue that nobody is assigned to, and see where to begin.</p>
          {problem && <p className="problem">{problem.text}</p>}
          <button
            type="button"
            className="quiet"
            disabled={waitingFor !== null}
            onClick={() => load('issues')}
          >
            {waitingFor ? 'Asking GitHub…' : problem ? 'Try again' : 'Find open issues'}
          </button>
        </>
      )}
      {issues?.length === 0 && (
        <p>There is no open issue that is free right now.</p>
      )}
      {issues && issues.length > 0 && (
        <ul className="issues">
          {issues.map((issue) => (
            <li key={issue.number}>
              <h3>
                <a
                  href={`https://github.com/${owner}/${name}/issues/${issue.number}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  <RichText text={issue.title} />
                </a>
              </h3>
              <p className="muted">{describe(issue)}</p>
              {content(issue)}
            </li>
          ))}
        </ul>
      )}
    </section>
  )

  function content({ number }: Issue) {
    if (waitingFor === number) {
      return (
        <div className="searching" role="status">
          <Cat />
          <p>Finding the code for this issue…</p>
        </div>
      )
    }
    if (number in plans) {
      const { commit, plan } = plans[number]
      const shared = { commit, open, onOpen }
      if (!plan) {
        return (
          <p>
            This looks like a question, or something outside the code, so there's no plan for it.
          </p>
        )
      }
      return (
        <div className="plan">
          <p>
            <RichText text={plan.goal} />
          </p>
          <p className="muted">
            A suggestion by AI. Nobody from the project has checked it, so read the whole issue and
            ask there before you start.
          </p>
          <h4>Files to read</h4>
          <Parts items={plan.files} isInOrder {...shared} />
          {plan.steps.length > 0 && (
            <>
              <h4>First steps</h4>
              <Claims items={plan.steps} {...shared} />
            </>
          )}
        </div>
      )
    }
    return (
      <>
        {problem?.at === number && <p className="problem">{problem.text}</p>}
        <button
          type="button"
          className="quiet"
          disabled={waitingFor !== null}
          onClick={() => load(number)}
        >
          {problem?.at === number ? 'Try again' : 'Where do I begin?'}
        </button>
      </>
    )
  }
}

function describe({ number, labels, comment_count: comments, created_at }: Issue): string {
  const date = new Date(created_at).toLocaleDateString([], { dateStyle: 'medium' })
  return [
    `#${number}`,
    `opened ${date}`,
    `${comments} ${comments === 1 ? 'comment' : 'comments'}`,
    ...labels,
  ].join(' · ')
}
