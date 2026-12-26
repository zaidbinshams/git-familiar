import { type ReactNode, useState } from 'react'
import type { Citation, Folder, Overview as OverviewData, Technology } from '../types'
import CitationButton from './CitationButton'
import RichText from './RichText'

const ITEMS_SHOWN = 6

interface Props {
  overview: OverviewData
  open: Citation | null
  onOpen: (citation: Citation, commit: string) => void
}

/** What the repo is made of. Every fact leads to the line that shows it. */
export default function Overview({ overview, open, onOpen }: Props) {
  const { languages, technologies, entry_points, commands, scripts, folders, package_files } =
    overview

  const row = (source: Citation, content: ReactNode) => (
    <div className="fact">
      <div>{content}</div>
      <CitationButton
        citation={source}
        isOpen={source === open}
        onOpen={() => onOpen(source, overview.commit)}
      />
    </div>
  )
  const technology = ({ name, what, source }: Technology) =>
    row(
      source,
      <>
        {name} <span className="muted">{what}</span>
      </>,
    )

  return (
    <section className="overview">
      <h2>Overview</h2>
      <p className="muted">Read from the code and its package files, without AI.</p>

      {languages.length > 0 && (
        <>
          <h3>Languages</h3>
          <div className="languages" aria-hidden="true">
            {languages.map(({ name, percent }) => (
              <span key={name} style={{ flexGrow: percent }} />
            ))}
          </div>
          <LongList
            className="language-names"
            items={languages}
            render={({ name, percent }) => (
              <>
                {name} <span className="muted">{percent < 0.1 ? 'under 0.1' : percent}%</span>
              </>
            )}
          />
        </>
      )}

      <h3>Where it starts</h3>
      {entry_points.length > 0 ? (
        <LongList
          items={entry_points}
          render={({ what, source }) => row(source, <RichText text={what} />)}
        />
      ) : (
        <p className="muted">No starting point found. It may be a library.</p>
      )}

      {technologies.length > 0 && (
        <>
          <h3>Built with</h3>
          <LongList
            items={technologies.filter((item) => !item.only_for_development)}
            render={technology}
          />
          <Development items={technologies} render={technology} />
        </>
      )}

      {commands.length + scripts.length > 0 && (
        <>
          <h3>How to run it</h3>
          <p className="muted">Written by the authors of the repo. Read a command before you run it.</p>
          <LongList
            items={commands}
            shown={3}
            render={({ title, text, source }) => (
              <>
                {row(source, title)}
                <pre className="code">{text}</pre>
              </>
            )}
          />
          <LongList
            items={scripts}
            render={({ title, text, source }) => (
              <>
                {row(source, <code>{title}</code>)}
                <p className="script code muted">{text}</p>
              </>
            )}
          />
        </>
      )}

      {folders.length > 0 && (
        <>
          <h3>Folders</h3>
          <Folders folders={folders} />
        </>
      )}

      {package_files.length > 0 && (
        <>
          <h3>Package files</h3>
          <LongList
            items={package_files}
            render={({ kind, name, dependency_count: count, source }) =>
              row(
                source,
                <>
                  {name ?? kind}{' '}
                  <span className="muted">
                    {name && `${kind}, `}
                    {count} {count === 1 ? 'dependency' : 'dependencies'}
                  </span>
                </>,
              )
            }
          />
        </>
      )}
    </section>
  )
}

function Development({
  items,
  render,
}: {
  items: Technology[]
  render: (item: Technology) => ReactNode
}) {
  const tools = items.filter((item) => item.only_for_development)
  if (tools.length === 0) return null
  return (
    <>
      <h4>Only for development</h4>
      <LongList items={tools} render={render} />
    </>
  )
}

function Folders({ folders }: { folders: Folder[] }) {
  return (
    <LongList
      className="folders"
      items={folders}
      shown={10}
      render={({ path, file_count: count, language, purpose, folders: inside }) => (
        <>
          <span className="code">{path}/</span>{' '}
          <span className="muted">
            {count} {count === 1 ? 'file' : 'files'}
            {(purpose ?? language) && `, ${purpose ?? language}`}
          </span>
          {inside.length > 0 && <Folders folders={inside} />}
        </>
      )}
    />
  )
}

interface LongListProps<T> {
  items: T[]
  render: (item: T) => ReactNode
  shown?: number
  className?: string
}

/** The first few items, and a button for the others. */
function LongList<T>({ items, render, shown = ITEMS_SHOWN, className }: LongListProps<T>) {
  const [isComplete, setIsComplete] = useState(false)
  if (items.length === 0) return null
  // Hiding a single item would take as much room as showing it.
  const isShort = isComplete || items.length <= shown + 1
  return (
    <>
      <ul className={className}>
        {(isShort ? items : items.slice(0, shown)).map((item, index) => (
          <li key={index}>{render(item)}</li>
        ))}
      </ul>
      {!isShort && (
        <button type="button" className="quiet more" onClick={() => setIsComplete(true)}>
          Show all {items.length}
        </button>
      )}
    </>
  )
}
