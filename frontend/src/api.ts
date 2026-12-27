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

/** Free hosting puts an idle server to sleep. Call this early to wake it up. */
export function wakeServer(): void {
  fetch(`${API_URL}/api/health`).catch(() => {
    // If it is really down, the next request will report it.
  })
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
  if (body?.code) throw new ApiError(body.code, body.message)
  throw new ApiError('unknown', `The server answered with status ${response.status}.`)
}
