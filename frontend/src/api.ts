// All calls to the backend live in this file.

import type { Answer, RepoFile, RepoStatus } from './types'

// Once deployed, /api on our own address is passed on to the backend.
const DEFAULT_URL = import.meta.env.DEV ? 'http://localhost:8000' : ''
const API_URL = import.meta.env.VITE_API_URL ?? DEFAULT_URL

export class ApiError extends Error {
  /** From backend/app/errors.py, or "network" or "unknown". */
  code: string

  constructor(code: string, message: string) {
    super(message)
    this.code = code
  }
}

/** Start indexing a repo, or go on with it. Returns at once. */
export function indexRepo(url: string, signal?: AbortSignal): Promise<RepoStatus> {
  return callApi('/api/repos', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
    signal,
  })
}

export function getRepoStatus(
  owner: string,
  name: string,
  signal?: AbortSignal,
): Promise<RepoStatus> {
  return callApi(repoPath(owner, name), { signal })
}

export function askQuestion(
  owner: string,
  name: string,
  question: string,
  signal?: AbortSignal,
): Promise<Answer> {
  return callApi(`${repoPath(owner, name)}/questions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
    signal,
  })
}

export function getFile(
  owner: string,
  name: string,
  path: string,
  signal?: AbortSignal,
): Promise<RepoFile> {
  const query = new URLSearchParams({ path })
  return callApi(`${repoPath(owner, name)}/file?${query}`, { signal })
}

function repoPath(owner: string, name: string): string {
  return `/api/repos/${encodeURIComponent(owner)}/${encodeURIComponent(name)}`
}

/** Free hosting puts an idle server to sleep. Call this early to wake it up. */
export function wakeServer(): void {
  fetch(`${API_URL}/api/health`).catch(() => {
    // If it is really down, the next request will report it.
  })
}

async function callApi<T>(path: string, init: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(API_URL + path, init)
  } catch (error) {
    if (init.signal?.aborted) throw error
    throw new ApiError('network', 'Check your connection and try again.')
  }

  // A proxy in front of the API may answer with something that isn't JSON.
  const body = await response.json().catch(() => null)
  if (response.ok && body) return body
  if (body?.code) throw new ApiError(body.code, body.message)
  throw new ApiError('unknown', `The server answered with status ${response.status}.`)
}
