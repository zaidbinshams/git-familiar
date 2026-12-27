import type { Citation, Claim, Part } from '../types'
import Citations from './Citations'
import RichText from './RichText'

interface Shared {
  /** The version of the repo that they are about. */
  commit: string
  open: Citation | null
  onOpen: (citation: Citation, commit: string) => void
}

/** Statements, each with the lines it is based on. */
export function Claims({ items, ...shared }: Shared & { items: Claim[] }) {
  return items.map((claim, index) => (
    <div className="claim" key={index}>
      <p>
        <RichText text={claim.text} />
      </p>
      <Citations citations={claim.citations} {...shared} />
    </div>
  ))
}

/** Files or folders, and what there is to know about each. A list of steps has numbers. */
export function Parts({
  items,
  isInOrder = false,
  ...shared
}: Shared & { items: Part[]; isInOrder?: boolean }) {
  const List = isInOrder ? 'ol' : 'ul'
  return (
    <List className="parts">
      {items.map((part) => (
        <li key={part.path}>
          <h4 className="code">{part.path}</h4>
          <p>
            <RichText text={part.text} />
          </p>
          <Citations citations={part.citations} {...shared} />
        </li>
      ))}
    </List>
  )
}
