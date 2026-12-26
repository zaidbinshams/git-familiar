import { useEffect, useRef, useState } from 'react'
import { ApiError, getFile } from '../api'
import { githubLink, lineRange } from '../citations'
import type { Citation } from '../types'

interface Props {
  owner: string
  name: string
  /** The version of the repo that the answer is about. */
  commit: string
  citation: Citation
  onClose: () => void
}

type Loaded = { key: string } & ({ lines: string[] } | { problem: string })

/** A whole file, scrolled to the cited lines. */
export default function CodePanel({ owner, name, commit, citation, onClose }: Props) {
  const { path, start_line: start, end_line: end } = citation
  const lines = `${start === end ? 'Line' : 'Lines'} ${lineRange(start, end)}`
  const key = `${commit}:${path}`
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const panel = useRef<HTMLElement>(null)
  const firstCited = useRef<HTMLLIElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    getFile(owner, name, commit, path, controller.signal).then(
      (file) => setLoaded({ key, lines: file.text.replace(/\n$/, '').split('\n') }),
      (error) => {
        if (controller.signal.aborted) return
        const isKnown = error instanceof ApiError
        setLoaded({ key, problem: isKnown ? error.message : 'This file could not be opened.' })
      },
    )
    return () => controller.abort()
  }, [owner, name, commit, path, key])

  // Until a new file has arrived, `loaded` still holds the one before.
  const file = loaded?.key === key ? loaded : null

  useEffect(() => {
    panel.current?.focus({ preventScroll: true })
  }, [citation])

  useEffect(() => {
    // Moves only the list. scrollIntoView could move the whole page as well.
    const list = firstCited.current?.parentElement
    if (list) list.scrollTop = firstCited.current!.offsetTop - list.clientHeight / 6
  }, [citation, file])

  return (
    <section
      className="code-panel"
      ref={panel}
      tabIndex={-1}
      aria-label={`${lines} of ${path}`}
      onKeyDown={(event) => event.key === 'Escape' && onClose()}
    >
      <header>
        <h2 className="code">{path}</h2>
        <button type="button" className="quiet" onClick={onClose}>
          Close
        </button>
        <p className="muted">
          {lines} ·{' '}
          <a href={githubLink(`${owner}/${name}`, commit, citation)} target="_blank" rel="noreferrer">
            View on GitHub
          </a>
        </p>
      </header>
      {!file && <p role="status">Opening the file…</p>}
      {file && 'problem' in file && <p className="problem">{file.problem}</p>}
      {file && 'lines' in file && (
        <ol className="lines code">
          {file.lines.map((line, index) => {
            const number = index + 1
            const isCited = number >= start && number <= end
            return (
              <li
                key={number}
                ref={number === start ? firstCited : undefined}
                className={isCited ? 'cited' : undefined}
              >
                <span>{line || '\n'}</span>
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}
