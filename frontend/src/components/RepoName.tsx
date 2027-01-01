import { useEffect, useRef } from 'react'

interface Props {
  owner: string
  name: string
}

/** The title of a repo's pages. Beside the chat, it stays in view. */
export default function RepoName({ owner, name }: Props) {
  const title = useRef<HTMLHeadingElement>(null)

  // Whatever the page scrolls to has to stop below the title, not behind it.
  // A long name takes more than one line, so its height has to be measured.
  useEffect(() => {
    const element = title.current!
    const page = document.documentElement
    const observer = new ResizeObserver(() => {
      page.style.scrollPaddingTop = `${element.offsetHeight}px`
    })
    observer.observe(element)
    return () => {
      observer.disconnect()
      page.style.scrollPaddingTop = ''
    }
  }, [])

  return (
    <h1 className="repo-name" ref={title}>
      <a href={`https://github.com/${owner}/${name}`}>
        <span>{owner}/</span>
        {name}
      </a>
    </h1>
  )
}
