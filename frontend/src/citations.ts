import type { Citation } from './types'

/** Short enough for a button: the file with its folder, and the lines. */
export function citationLabel({ path, start_line, end_line }: Citation): string {
  return `${path.split('/').slice(-2).join('/')}:${lineRange(start_line, end_line)}`
}

export function lineRange(start: number, end: number): string {
  return start === end ? `${start}` : `${start}–${end}`
}

/** The same lines on GitHub, in the version that was read. */
export function githubLink(repo: string, commit: string, citation: Citation): string {
  const path = citation.path.split('/').map(encodeURIComponent).join('/')
  // Without ?plain=1, GitHub shows Markdown files without line numbers.
  return (
    `https://github.com/${repo}/blob/${commit}/${path}?plain=1` +
    `#L${citation.start_line}-L${citation.end_line}`
  )
}
