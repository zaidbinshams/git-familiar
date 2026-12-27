// The shape of the API's answers. Keep in step with backend/app/models.py and
// models.py in backend/core/answers/, backend/core/overview/, backend/core/guide/,
// backend/core/diagram/ and backend/core/contribute/.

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
  /** Newer code is being read. This version stays usable meanwhile. */
  is_updating: boolean
  /** If the repo is ready, this is why the last update failed. */
  error: ErrorResponse | null
  /** Only when the repo is ready or interrupted. */
  details: {
    commit: string
    downloaded_at: string
    file_count: number
    /** Reason -> number of files */
    skipped: Record<string, number>
    /** It is old enough to look for new code. */
    can_update: boolean
  } | null
}

export interface Citation {
  path: string
  start_line: number
  end_line: number
}

export interface Claim {
  text: string
  citations: Citation[]
}

export interface Answer {
  /** The version of the repo that the answer is about. */
  commit: string
  /** `not_verified`: there was an answer, but none of it passed the checks. */
  status: 'answered' | 'not_found' | 'not_verified'
  claims: Claim[]
  /** The closest code, best first. */
  searched: Citation[]
}

export interface Technology {
  name: string
  /** Such as "web framework" */
  what: string
  only_for_development: boolean
  source: Citation
}

export interface Command {
  title: string
  text: string
  source: Citation
}

export interface Folder {
  path: string
  file_count: number
  language: string | null
  /** Only for well-known names, such as docs */
  purpose: string | null
  folders: Folder[]
}

export interface Overview {
  /** The version of the repo that the overview is about. */
  commit: string
  languages: { name: string; lines: number; percent: number }[]
  technologies: Technology[]
  entry_points: { what: string; source: Citation }[]
  /** From the README and the guide for contributors */
  commands: Command[]
  /** From package.json and Makefiles */
  scripts: Command[]
  folders: Folder[]
  package_files: {
    kind: string
    name: string | null
    dependency_count: number
    source: Citation
  }[]
}

/** A file or folder, and what there is to know about it. */
export interface Part extends Claim {
  path: string
}

export interface RepoGuide {
  /** The version of the repo that the guide is about. */
  commit: string
  /** Empty until someone asks for it. */
  guide: {
    summary: Claim[]
    architecture: Claim[]
    key_parts: Part[]
    /** The first one to read first */
    reading_order: Part[]
  } | null
}

export interface DiagramBox extends Claim {
  name: string
  /** Files and folders. Empty for a service outside the repo. */
  paths: string[]
}

/** `start` uses `end`. Both are names of boxes. */
export interface DiagramArrow extends Claim {
  start: string
  end: string
}

export interface RepoDiagram {
  /** The version of the repo that the diagram is about. */
  commit: string
  is_drawn: boolean
  /** Empty if it isn't drawn yet, or if the repo is too small for one. */
  diagram: { boxes: DiagramBox[]; arrows: DiagramArrow[] } | null
}

export interface Issue {
  number: number
  title: string
  labels: string[]
  comment_count: number
  created_at: string
  is_for_beginners: boolean
}

export interface IssuePlan {
  /** The version of the repo that the plan is about. */
  commit: string
  /** Empty if the issue is a question or not about this code. */
  plan: { goal: string; files: Part[]; steps: Claim[] } | null
}

export interface RepoFile {
  path: string
  language: string
  text: string
}
