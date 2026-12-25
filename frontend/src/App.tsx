import { BrowserRouter, Link, Navigate, Route, Routes } from 'react-router'
import HomePage from './pages/HomePage'
import RepoPage from './pages/RepoPage'

export default function App() {
  return (
    <BrowserRouter>
      <header>
        <Link to="/">Git Familiar</Link>
      </header>
      <Routes>
        <Route path="/" element={<HomePage />} />
        {/* The same address as on GitHub, after the domain. */}
        <Route path="/:owner/:name" element={<RepoPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
