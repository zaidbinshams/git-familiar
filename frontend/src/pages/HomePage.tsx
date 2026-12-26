import { type SubmitEvent, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError, indexRepo, wakeServer } from '../api'
import Cat from '../components/Cat'
import PrivacyNote from '../components/PrivacyNote'
import { EXAMPLES } from '../examples'
import { useIsSlow } from '../useIsSlow'

export default function HomePage() {
  const navigate = useNavigate()
  const input = useRef<HTMLInputElement>(null)
  const [url, setUrl] = useState('')
  const [isSending, setIsSending] = useState(false)
  const isSlow = useIsSlow(isSending)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    document.title = 'Git Familiar'
    wakeServer()
  }, [])

  async function submit(event: SubmitEvent) {
    event.preventDefault()
    setProblem(null)
    setIsSending(true)
    try {
      const status = await indexRepo(url)
      navigate(`/${status.owner}/${status.name}`)
    } catch (error) {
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
