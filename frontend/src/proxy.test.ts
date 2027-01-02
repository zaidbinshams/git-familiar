// @vitest-environment node
// Tests for functions/api/[[path]].ts. They live here because Cloudflare would treat
// every file inside functions/ as part of the website.
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { onRequest } from '../functions/api/[[path]]'

const env = { BACKEND_URL: 'https://backend.example', PROXY_SECRET: 'test-secret' }
const backend = vi.fn<typeof fetch>()

beforeEach(() => {
  backend.mockReset()
  backend.mockImplementation(async () => Response.json({ ok: true }))
  vi.stubGlobal('fetch', backend)
})
afterEach(() => {
  vi.unstubAllGlobals()
})

const FILE = '/api/repos/octocat/hello/file?path=a%20b.py'

function visit(country: string | null | undefined, init?: RequestInit, path = FILE) {
  const request = new Request(`https://site.example${path}`, init)
  return onRequest({ request: Object.assign(request, { cf: { country } }), env })
}

test.each(['DE', 'FR', 'NO', 'CH', 'GB', 'RE', 'T1', 'XX', null, undefined])(
  'does not contact the backend for visitors from %s',
  async (country) => {
    const response = await visit(country)

    expect(response.status).toBe(451)
    expect((await response.json()).code).toBe('region_blocked')
    expect(backend).not.toHaveBeenCalled()
  },
)

test.each(['IN', 'US', 'BR'])('serves visitors from %s', async (country) => {
  expect((await visit(country)).status).toBe(200)
})

test('passes the request on with the secret', async () => {
  await visit('IN', { method: 'POST', body: '{"question":"Why?"}' })

  const [url, init] = backend.mock.calls[0]
  expect(String(url)).toBe('https://backend.example/api/repos/octocat/hello/file?path=a%20b.py')
  expect(init?.method).toBe('POST')
  expect(init?.body).toBe('{"question":"Why?"}')
  expect(new Headers(init?.headers).get('X-Proxy-Secret')).toBe('test-secret')
})

test('passes on the address Cloudflare saw, not one the visitor made up', async () => {
  await visit('IN', {
    headers: { 'CF-Connecting-IP': '203.0.113.7', 'X-Visitor-IP': '1.2.3.4' },
  })

  const headers = new Headers(backend.mock.calls[0][1]?.headers)
  expect(headers.get('X-Visitor-IP')).toBe('203.0.113.7')
})

test('passes backend errors through unchanged', async () => {
  backend.mockResolvedValue(Response.json({ code: 'repo_not_found' }, { status: 404 }))

  const response = await visit('IN')

  expect(response.status).toBe(404)
  expect(await response.json()).toEqual({ code: 'repo_not_found' })
})

test('reports a backend that does not answer', async () => {
  backend.mockRejectedValue(new TypeError('connection refused'))

  const response = await visit('IN')

  expect(response.status).toBe(503)
  expect((await response.json()).code).toBe('server_waking')
})

test.each([429, 502, 503, 504])("explains Render's own page with status %s", async (status) => {
  const headers = { 'Content-Type': 'text/html; charset=utf-8' }
  backend.mockResolvedValue(new Response('<h1>Bad Gateway</h1>', { status, headers }))

  expect((await (await visit('IN')).json()).code).toBe('server_waking')
})

test('an error of our own with the same status stays as it is', async () => {
  backend.mockResolvedValue(Response.json({ code: 'github_unavailable' }, { status: 502 }))

  const response = await visit('IN')

  expect(response.status).toBe(502)
  expect((await response.json()).code).toBe('github_unavailable')
})

test('our own limit per visitor is not mistaken for a sleeping server', async () => {
  backend.mockResolvedValue(Response.json({ code: 'too_many_requests' }, { status: 429 }))

  const response = await visit('IN')

  expect(response.status).toBe(429)
  expect((await response.json()).code).toBe('too_many_requests')
})

test('sends the browser to the backend itself to wake it up', async () => {
  const response = await visit('IN', undefined, '/api/health?wake')

  expect(response.status).toBe(307)
  expect(response.headers.get('Location')).toBe('https://backend.example/api/health')
  expect(JSON.stringify([...response.headers])).not.toContain('test-secret')
  expect(backend).not.toHaveBeenCalled()
})

test('a blocked visitor is not sent to the backend either', async () => {
  const response = await visit('DE', undefined, '/api/health?wake')

  expect(response.status).toBe(451)
  expect(response.headers.get('Location')).toBeNull()
})

test.each(['/api/health', '/api/repos/octocat/hello?wake'])('passes %s on as usual', async (path) => {
  expect((await visit('IN', undefined, path)).status).toBe(200)
  expect(String(backend.mock.calls[0][0])).toBe(`https://backend.example${path}`)
})
