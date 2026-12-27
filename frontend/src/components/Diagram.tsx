import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { drawDiagram, getDiagram } from '../api'
import { inReadingOrder, type Line, type Rect, toLines, toRows } from '../layout'
import type { Citation, RepoDiagram } from '../types'
import { useWritten } from '../useWritten'
import Cat from './Cat'
import CitationButton from './CitationButton'

const SOURCE = {
  get: getDiagram,
  write: drawDiagram,
  isWritten: (result: RepoDiagram) => result.is_drawn,
  nothing: { commit: '', is_drawn: false, diagram: null },
}

interface Props {
  owner: string
  name: string
  /** Unknown while the repo is being read. */
  commit: string | undefined
  open: Citation | null
  onOpen: (citation: Citation, commit: string) => void
}

/** The main parts of a repo and how they work together. Drawn when a visitor asks. */
export default function Diagram({ owner, name, commit, open, onOpen }: Props) {
  const { result, isWriting, problem, write } = useWritten(SOURCE, owner, name, commit)
  if (!result) return null

  return (
    <section className="architecture">
      <h2>Architecture</h2>
      {result.diagram ? (
        <Drawing
          diagram={result.diagram}
          open={open}
          onOpen={(citation) => onOpen(citation, result.commit)}
        />
      ) : result.is_drawn ? (
        <p>This repo has too few connected parts for a diagram.</p>
      ) : isWriting ? (
        <div className="searching" role="status">
          <Cat />
          <p>Following the code from part to part…</p>
        </div>
      ) : (
        <>
          <p>See the main parts of this project, and which of them use each other.</p>
          {problem && <p className="problem">{problem}</p>}
          <button type="button" className="quiet" onClick={write}>
            {problem ? 'Try again' : 'Draw the architecture'}
          </button>
        </>
      )}
    </section>
  )
}

interface DrawingProps {
  diagram: NonNullable<RepoDiagram['diagram']>
  open: Citation | null
  onOpen: (citation: Citation) => void
}

function Drawing({ diagram, open, onOpen }: DrawingProps) {
  const { boxes } = diagram
  const area = useRef<HTMLDivElement>(null)
  const [lines, setLines] = useState<(Line | null)[]>([])
  const [active, setActive] = useState<number | null>(null)
  const { rows, arrows } = useMemo(() => {
    const names = diagram.boxes.map((box) => box.name)
    const rows = toRows(names, diagram.arrows)
    return { rows, arrows: inReadingOrder(diagram.arrows, rows) }
  }, [diagram])

  // The browser places the boxes. The arrows follow, also when the width changes.
  useLayoutEffect(() => {
    const element = area.current!
    function measure() {
      const rects = new Map<string, Rect>()
      for (const box of element.querySelectorAll<HTMLElement>('[data-box]')) {
        const { offsetLeft: left, offsetTop: top, offsetWidth: width, offsetHeight: height } = box
        rects.set(box.dataset.box!, { left, top, width, height })
      }
      setLines(toLines(arrows, rects))
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    return () => observer.disconnect()
  }, [arrows])

  return (
    <>
      <p className="muted">
        AI chose the parts and the words. Every arrow is backed by a line where one part uses the
        other.
      </p>
      <div className="drawing" ref={area}>
        <svg aria-hidden="true">
          <defs>
            <marker id="tip" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" orient="auto">
              <path d="M0 0L8 4L0 8z" />
            </marker>
          </defs>
          {lines.map(
            (line, index) =>
              line && (
                <path
                  key={index}
                  className={index === active ? 'active' : undefined}
                  d={line.path}
                  markerEnd="url(#tip)"
                />
              ),
          )}
        </svg>
        {rows.map((row) => (
          <div className="row" key={row[0]}>
            {row.map((name) => {
              const box = boxes.find((other) => other.name === name)!
              const isPart = active !== null && [arrows[active].start, arrows[active].end].includes(name)
              return (
                <button
                  type="button"
                  key={name}
                  data-box={name}
                  className={`box${box.paths.length ? '' : ' outside'}${isPart ? ' active' : ''}`}
                  aria-pressed={box.citations[0] === open}
                  onClick={() => onOpen(box.citations[0])}
                >
                  <strong>{name}</strong>
                  <span>{box.text}</span>
                </button>
              )
            })}
          </div>
        ))}
        {lines.map(
          (line, index) =>
            line && (
              <span
                key={index}
                className={`number${index === active ? ' active' : ''}`}
                style={{ left: line.number.x, top: line.number.y }}
                aria-hidden="true"
              >
                {index + 1}
              </span>
            ),
        )}
      </div>
      <ol className="arrows">
        {arrows.map((arrow, index) => (
          <li
            key={index}
            onMouseEnter={() => setActive(index)}
            onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(index)}
            onBlur={() => setActive(null)}
          >
            <span>
              <strong>{arrow.start}</strong> {arrow.text} <strong>{arrow.end}</strong>
            </span>
            <CitationButton
              citation={arrow.citations[0]}
              isOpen={arrow.citations[0] === open}
              onOpen={() => onOpen(arrow.citations[0])}
            />
          </li>
        ))}
      </ol>
    </>
  )
}
