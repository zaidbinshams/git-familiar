// All calls to the backend live in this file.

import type {
  Answer,
  Issue,
  IssuePlan,
  Overview,
  RepoDiagram,
  RepoFile,
  RepoGuide,
  RepoStatus,
} from './types'
import { MAX_WAKING_MS, pause } from './waiting'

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
  return post('/api/repos', { url }, signal)
}

/** Look for new code in a repo that is ready. It stays usable meanwhile. */
export function updateRepo(owner: string, name: string): Promise<RepoStatus> {
  return post('/api/repos', { url: `${owner}/${name}`, update: true })
}

export function getRepoStatus(
  owner: string,
  name: string,
  signal?: AbortSignal,
): Promise<RepoStatus> {
  return callApi(repoPath(owner, name), { signal })
}

/** Available as soon as the repo is downloaded, so before questions are possible. */
export function getOverview(
  owner: string,
  name: string,
  signal?: AbortSignal,
): Promise<Overview> {
  return callApi(`${repoPath(owner, name)}/overview`, { signal })
}

export function getGuide(owner: string, name: string, signal?: AbortSignal): Promise<RepoGuide> {
  return callApi(`${repoPath(owner, name)}/guide`, { signal })
}

/** Takes up to a minute. If there is a guide already, it is returned at once. */
export function writeGuide(
  owner: string,
  name: string,
  signal?: AbortSignal,
): Promise<RepoGuide> {
  return post(`${repoPath(owner, name)}/guide`, {}, signal)
}

export function getDiagram(
  owner: string,
  name: string,
  signal?: AbortSignal,
): Promise<RepoDiagram> {
  return callApi(`${repoPath(owner, name)}/diagram`, { signal })
}

/** Takes up to a minute. If there is a diagram already, it is returned at once. */
export function drawDiagram(
  owner: string,
  name: string,
  signal?: AbortSignal,
): Promise<RepoDiagram> {
  return post(`${repoPath(owner, name)}/diagram`, {}, signal)
}

/** A few open issues that nobody is assigned to, those for beginners first. */
export function getIssues(
  owner: string,
  name: string,
  signal?: AbortSignal,
): Promise<{ issues: Issue[] }> {
  return callApi(`${repoPath(owner, name)}/issues`, { signal })
}

export function planIssue(
  owner: string,
  name: string,
  number: number,
  signal?: AbortSignal,
): Promise<IssuePlan> {
  return post(`${repoPath(owner, name)}/issues/${number}/plan`, {}, signal)
}

export function askQuestion(
  owner: string,
  name: string,
  question: string,
  signal?: AbortSignal,
): Promise<Answer> {
  return post(`${repoPath(owner, name)}/questions`, { question }, signal)
}

/** Fails if the repo has been updated since `commit`, because lines may have moved. */
export function getFile(
  owner: string,
  name: string,
  commit: string,
  path: string,
  signal?: AbortSignal,
): Promise<RepoFile> {
  const query = new URLSearchParams({ path, commit })
  return callApi(`${repoPath(owner, name)}/file?${query}`, { signal })
}

function repoPath(owner: string, name: string): string {
  return `/api/repos/${encodeURIComponent(owner)}/${encodeURIComponent(name)}`
}

let isWaking = false

/**
 * Free hosting puts an idle server to sleep. Call this early to wake it up.
 *
 * While the server sleeps, its host refuses many requests at once, and those don't wake it.
 * So this keeps asking until one gets through, which then takes about half a minute.
 */
export async function wakeServer(): Promise<void> {
  if (isWaking) return
  isWaking = true
  const startedAt = Date.now()
  try {
    while (Date.now() - startedAt < MAX_WAKING_MS) {
      const answer = await fetch(`${API_URL}/api/health`, { cache: 'no-store' })
      // 451: this region is blocked, so there is nothing to wait for.
      if (answer.ok || answer.status === 451) return
      // Redirected to the server's own address, where fewer requests are refused: see
      // functions/api. With "no-cors" we can send it, but not see how it was answered.
      await fetch(`${API_URL}/api/health?wake`, { mode: 'no-cors', cache: 'no-store' }).catch(
        () => {}, // Perhaps blocked by the browser. The loop goes on without it.
      )
      await pause(1000)
    }
  } catch {
    // The visitor is offline. The next request will report it.
  } finally {
    isWaking = false
  }
}

function post<T>(path: string, body: object, signal?: AbortSignal): Promise<T> {
  return callApi(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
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
  // It may also have fallen asleep while the page was open.
  if (body?.code === 'server_waking') wakeServer()
  if (body?.code) throw new ApiError(body.code, body.message)
  throw new ApiError('unknown', `The server answered with status ${response.status}.`)
}
