import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, test, vi } from 'vitest'
import App from './App'

/** Replace the backend with a fake one. */
function fakeServer(answer: () => Promise<Response>) {
  vi.stubGlobal('fetch', vi.fn(answer))
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('says when the server is running', async () => {
  fakeServer(async () => Response.json({ status: 'ok' }))
  render(<App />)

  await screen.findByText('The server is running.')
})

test('says when the server cannot be reached', async () => {
  fakeServer(() => Promise.reject(new TypeError('Failed to fetch')))
  render(<App />)

  await screen.findByText("Can't reach the server.")
})

test('does not mistake a web page for the API', async () => {
  fakeServer(async () => new Response('<!doctype html>'))
  render(<App />)

  await screen.findByText("Can't reach the server.")
})
