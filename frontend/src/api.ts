// All calls to the backend live in this file.

// Once deployed, /api on our own address is passed on to the backend.
const DEFAULT_URL = import.meta.env.DEV ? 'http://localhost:8000' : ''
const API_URL = import.meta.env.VITE_API_URL ?? DEFAULT_URL

/** Whether the backend is running and answers as expected. */
export async function isServerUp(): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/api/health`)
    const body = await response.json()
    return response.ok && body.status === 'ok'
  } catch {
    // No connection, or an answer that isn't JSON.
    return false
  }
}
