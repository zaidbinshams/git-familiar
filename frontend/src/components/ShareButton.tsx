import { useState } from 'react'

/** Copies the address of a guide. Phones show their own menu for sharing instead. */
export default function ShareButton({ owner, name }: { owner: string; name: string }) {
  const [message, setMessage] = useState('')
  const url = `${window.location.origin}/guide/${owner}/${name}`

  async function share() {
    if (navigator.share && window.matchMedia('(pointer: coarse)').matches) {
      // Closing the menu without sharing counts as an error, but isn't one.
      await navigator.share({ title: `A guide to ${owner}/${name}`, url }).catch(() => {})
      return
    }
    try {
      await navigator.clipboard.writeText(url)
      setMessage('Link copied')
    } catch {
      setMessage(url) // Some browsers don't allow it, so show the link to copy by hand
    }
  }

  return (
    <div className="share">
      <button type="button" className="quiet" onClick={share}>
        Share guide
      </button>
      <span className="muted" role="status">
        {message}
      </span>
    </div>
  )
}
