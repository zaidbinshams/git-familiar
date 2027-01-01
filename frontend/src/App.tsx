import { useEffect } from 'react'
import { BrowserRouter, Link, Navigate, Route, Routes } from 'react-router'
import { wakeServer } from './api'
import GuidePage from './pages/GuidePage'
import HomePage from './pages/HomePage'
import RepoPage from './pages/RepoPage'

export default function App() {
  useEffect(() => {
    wakeServer()
  }, [])

  return (
    <BrowserRouter>
      <header>
        <Link to="/">Git Familiar</Link>
      </header>
      <Routes>
        <Route path="/" element={<HomePage />} />
        {/* The same address as on GitHub, after the domain. */}
        <Route path="/:owner/:name" element={<RepoPage />} />
        <Route path="/guide/:owner/:name" element={<GuidePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
