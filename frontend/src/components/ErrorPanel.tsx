import { Link } from 'react-router'
import type { ErrorResponse } from '../types'

const TITLES: Record<string, string> = {
  repo_not_found: "We can't find this repo",
  repo_too_large: 'Too much to read',
  nothing_to_read: "There's no code to read here",
  github_unavailable: "GitHub isn't answering",
  ai_busy: 'The AI is busy',
  ai_quota_reached: 'Out of AI requests for today',
  ai_unavailable: "The AI isn't available",
  storage_unavailable: "Can't open saved repos",
  too_many_requests: "That's a lot of repos",
  region_blocked: 'Not available in your region',
  network: "Can't reach the server",
  server_waking: 'The server is still asleep',
}

// Trying again would give the same answer.
const FINAL = [
  'invalid_repo_url',
  'repo_not_found',
  'repo_too_large',
  'nothing_to_read',
  'region_blocked',
]

interface Props {
  error: ErrorResponse
  onRetry: () => void
}

export default function ErrorPanel({ error, onRetry }: Props) {
  return (
    <section className="panel" role="alert">
      <h2>{TITLES[error.code] ?? 'Something went wrong'}</h2>
      <p>{error.message}</p>
      <p className="actions">
        {!FINAL.includes(error.code) && (
          <button type="button" onClick={onRetry}>
            Try again
          </button>
        )}
        <Link to="/">Choose another repo</Link>
      </p>
    </section>
  )
}
