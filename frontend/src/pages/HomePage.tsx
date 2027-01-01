import { type SubmitEvent, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError, indexRepo } from '../api'
import Cat from '../components/Cat'
import PrivacyNote from '../components/PrivacyNote'
import { EXAMPLES } from '../examples'
import type { RepoStatus } from '../types'
import { useIsSlow } from '../useIsSlow'
import { MAX_WAKING_MS, pause, POLL_MS } from '../waiting'

export default function HomePage() {
  const navigate = useNavigate()
  const input = useRef<HTMLInputElement>(null)
  const leaving = useRef<AbortSignal>(null)
  const [url, setUrl] = useState('')
  const [isSending, setIsSending] = useState(false)
  const isSlow = useIsSlow(isSending)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    document.title = 'Git Familiar'
    const controller = new AbortController()
    leaving.current = controller.signal
    return () => controller.abort()
  }, [])

  async function submit(event: SubmitEvent) {
    event.preventDefault()
    const signal = leaving.current!
    setProblem(null)
    setIsSending(true)
    try {
      const status = await startReading(url, signal)
      navigate(`/${status.owner}/${status.name}`)
    } catch (error) {
      if (signal.aborted) return
      const isKnown = error instanceof ApiError
      const isOffline = isKnown && error.code === 'network'
      setProblem(
        (isOffline ? "Can't reach the server. " : '') +
          (isKnown ? error.message : 'Something unexpected happened. Try again.'),
      )
      input.current?.focus()
    } finally {
      setIsSending(false)
    }
  }

  return (
    <main className="home">
      <h1>Get familiar with any repo</h1>
      <p className="lead">
        Paste a public GitHub link. Git Familiar reads the code, then answers your questions with the
        exact files and lines.
      </p>

      <form onSubmit={submit}>
        <Cat isAsleep={!url && !isSending} />
        <label htmlFor="url">GitHub repo</label>
        <div className="field">
          <input
            id="url"
            ref={input}
            className="code"
            value={url}
            onChange={(event) => setUrl(event.target.value)}
            placeholder="https://github.com/owner/name"
            required
            maxLength={500}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            aria-invalid={problem !== null}
            aria-describedby="url-note"
          />
          <button type="submit" disabled={isSending}>
            {isSending ? 'Starting…' : 'Read this repo'}
          </button>
        </div>
        <p id="url-note" className={problem ? 'problem' : 'muted'} role="status">
          {problem ??
            (isSlow
              ? 'The free server is waking up. This can take a minute.'
              : 'Public repos with up to about 1 MB of code.')}
        </p>
      </form>

      <section className="try">
        <h2>Or start with one that's already read</h2>
        <ul>
          {EXAMPLES.map(({ repo, about }) => (
            <li key={repo}>
              <Link className="code" to={`/${repo}`}>
                {repo}
              </Link>
              <span className="muted">{about}</span>
            </li>
          ))}
        </ul>
      </section>
      <PrivacyNote />
    </main>
  )
}

/** Starts right away, or as soon as the server has woken up. */
async function startReading(url: string, signal: AbortSignal): Promise<RepoStatus> {
  const startedAt = Date.now()
  while (true) {
    try {
      return await indexRepo(url, signal)
    } catch (error) {
      const isAsleep = error instanceof ApiError && error.code === 'server_waking'
      if (signal.aborted || !isAsleep || Date.now() - startedAt > MAX_WAKING_MS) throw error
    }
    await pause(POLL_MS, signal)
    signal.throwIfAborted() // The visitor opened another page
  }
}
