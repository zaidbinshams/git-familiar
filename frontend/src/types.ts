// The shape of the API's answers. Keep in step with backend/app/models.py.

export type RepoState =
  | 'queued'
  | 'downloading'
  | 'embedding'
  | 'ready'
  | 'interrupted'
  | 'failed'

export interface ErrorResponse {
  code: string
  message: string
}

export interface RepoStatus {
  owner: string
  name: string
  state: RepoState
  repos_ahead: number
  chunks_done: number
  chunks_total: number
  error: ErrorResponse | null
  /** Only when the repo is ready or interrupted. */
  details: {
    commit: string
    downloaded_at: string
    file_count: number
    /** Reason -> number of files */
    skipped: Record<string, number>
  } | null
}
