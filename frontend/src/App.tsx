import { useEffect, useState } from 'react'
import { isServerUp } from './api'

const MESSAGES = {
  checking: 'Checking the server…',
  up: 'The server is running.',
  down: "Can't reach the server.",
}

export default function App() {
  const [server, setServer] = useState<keyof typeof MESSAGES>('checking')

  useEffect(() => {
    isServerUp().then((isUp) => setServer(isUp ? 'up' : 'down'))
  }, [])

  return (
    <main>
      <h1>Git Familiar</h1>
      <p>Get to know any public GitHub repo, with answers that point to the exact lines.</p>
      <p role="status">{MESSAGES[server]}</p>
    </main>
  )
}
