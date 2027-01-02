import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import { DIAGRAM, GUIDE, OVERVIEW, READY } from './test-data'
import type { RepoStatus } from './types'

type Answer = Partial<RepoStatus> | { http: number; code: string } | Error

/** What the fake server answers, in order. The last answer is repeated. */
let answers: Answer[]
let posted: string[]
let hasGuide: boolean
let health: (url: string) => Promise<Response>

beforeEach(() => {
  vi.useFakeTimers()
  answers = []
  posted = []
  hasGuide = false
  health = async () => Response.json({ status: 'ok' })
  vi.stubGlobal('fetch', vi.fn(fakeServer))
  // Missing in the test browser
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  window.history.replaceState(null, '', '/')
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

async function fakeServer(url: string, init?: RequestInit): Promise<Response> {
  if (url.includes('/api/health')) return health(url)
  if (url.endsWith('/overview')) return Response.json(OVERVIEW)
  if (url.endsWith('/diagram')) return Response.json({ ...DIAGRAM, is_drawn: false, diagram: null })
  if (url.endsWith('/guide')) return Response.json(hasGuide ? GUIDE : { ...GUIDE, guide: null })
  if (init?.method === 'POST') posted.push(JSON.parse(String(init.body)).url)
  const answer = answers.length > 1 ? answers.shift()! : answers[0]
  if (answer instanceof Error) throw answer
  if ('http' in answer) {
    return Response.json({ code: answer.code, message: 'Details.' }, { status: answer.http })
  }
  return Response.json({ ...READY, details: null, chunks_done: 0, chunks_total: 0, ...answer })
}

async function neverAnswers(url: string): Promise<Response> {
  return url.includes('/api/health') ? health(url) : new Promise(() => {})
}

const NOT_INDEXED: Answer = { http: 404, code: 'repo_not_indexed' }
const OFFLINE = new TypeError('Failed to fetch')

async function open(path: string) {
  window.history.replaceState(null, '', path)
  render(<App />)
  await wait(0)
}

/** Let time pass, and everything that happens in it. */
function wait(ms: number) {
  return act(() => vi.advanceTimersByTimeAsync(ms))
}

async function submit(url: string) {
  fireEvent.change(screen.getByLabelText('GitHub repo'), { target: { value: url } })
  fireEvent.click(screen.getByRole('button', { name: 'Read this repo' }))
  await wait(0)
}

const progress = () => screen.getByRole('progressbar').getAttribute('aria-valuenow')

test('a pasted link leads to the page of the repo', async () => {
  answers = [{ state: 'downloading' }]
  await open('/')

  await submit('https://github.com/octocat/hello')

  expect(posted).toEqual(['https://github.com/octocat/hello'])
  expect(window.location.pathname).toBe('/octocat/hello')
  screen.getByRole('heading', { name: 'Downloading from GitHub' })
})

test('a wrong link is explained at the field, which gets the focus', async () => {
  answers = [{ http: 400, code: 'invalid_repo_url' }]
  await open('/')

  await submit('hello')

  screen.getByText('Details.')
  const input = screen.getByLabelText('GitHub repo')
  expect(document.activeElement).toBe(input)
  expect(input.getAttribute('aria-invalid')).toBe('true')
  expect(window.location.pathname).toBe('/')
})

test('explains why the first request can take long', async () => {
  await open('/')
  vi.stubGlobal('fetch', neverAnswers)

  await submit('octocat/hello')
  await wait(5000)

  screen.getByText(/server is waking up/)
})

test('shows the progress until the repo is ready', async () => {
  answers = [
    { state: 'queued', repos_ahead: 2 },
    { state: 'embedding', chunks_done: 0, chunks_total: 40 },
    { state: 'embedding', chunks_done: 10, chunks_total: 40 },
    { state: 'embedding', chunks_done: 20, chunks_total: 40 },
    READY,
  ]
  await open('/octocat/hello')
  screen.getByText('2 repos are ahead of this one.')

  await wait(2000)
  expect(progress()).toBe('0')
  await wait(2000)
  expect(progress()).toBe('25')
  screen.getByText('10 of 40 parts read.') // The first batch says nothing about the speed
  await wait(2000)
  screen.getByText('20 of 40 parts read. Less than a minute left.')
  screen.getByRole('heading', { name: 'Overview' }) // Something to read meanwhile
  await wait(2000)
  screen.getByRole('heading', { name: 'What was read' })
  screen.getByText('3 files: not text')

  const requests = vi.mocked(fetch).mock.calls.length
  await wait(60_000)
  expect(fetch).toHaveBeenCalledTimes(requests) // Nothing left to ask for
})

test('a repo is only read when someone asks for it', async () => {
  answers = [NOT_INDEXED, { state: 'downloading' }]
  await open('/octocat/hello')
  expect(posted).toEqual([])

  fireEvent.click(screen.getByRole('button', { name: 'Read this repo' }))
  await wait(0)

  expect(posted).toEqual(['octocat/hello'])
  screen.getByRole('heading', { name: 'Downloading from GitHub' })
})

test('an interrupted repo can be carried on', async () => {
  answers = [
    { state: 'interrupted', chunks_done: 20, chunks_total: 40 },
    { state: 'embedding', chunks_done: 20, chunks_total: 40 },
  ]
  await open('/octocat/hello')
  screen.getByText('20 of 40 parts are done and saved.')

  fireEvent.click(screen.getByRole('button', { name: 'Carry on' }))
  await wait(0)

  expect(progress()).toBe('50')
})

test.each([
  ['after some parts were saved', { state: 'interrupted' } as Answer],
  ['before anything was saved', NOT_INDEXED],
])('goes on by itself when the server restarts %s', async (_, afterRestart) => {
  answers = [
    { state: 'embedding', chunks_done: 20, chunks_total: 40 },
    OFFLINE,
    afterRestart,
    READY,
  ]
  await open('/octocat/hello')

  await wait(2000)
  screen.getByText(/connection was lost/)
  expect(progress()).toBe('50') // Still there

  await wait(4000)
  expect(posted).toEqual(['octocat/hello'])
  screen.getByRole('heading', { name: 'What was read' })
})

test('a problem that may pass can be tried again', async () => {
  answers = [
    { state: 'failed', error: { code: 'ai_busy', message: 'Try later.' } },
    { state: 'embedding', chunks_done: 1, chunks_total: 4 },
  ]
  await open('/octocat/hello')
  screen.getByRole('heading', { name: 'The AI is busy' })

  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await wait(0)

  expect(progress()).toBe('25')
})

test('a problem that stays offers another repo instead', async () => {
  answers = [{ state: 'failed', error: { code: 'repo_too_large', message: 'Over 1 MB.' } }]
  await open('/octocat/hello')

  screen.getByText('Over 1 MB.')
  expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull()
  fireEvent.click(screen.getByRole('link', { name: 'Choose another repo' }))
  screen.getByLabelText('GitHub repo')
})

test('the address follows a renamed repo', async () => {
  answers = [{ ...READY, owner: 'new', name: 'name' }]
  await open('/old/name')

  expect(window.location.pathname).toBe('/new/name')
  screen.getByRole('heading', { name: 'new/name' })
})

test('an example leads to its page without starting anything', async () => {
  answers = [{ ...READY, owner: 'pallets', name: 'flask' }]
  await open('/')

  fireEvent.click(screen.getByRole('link', { name: 'pallets/flask' }))
  await wait(0)

  expect(vi.mocked(fetch).mock.lastCall![0]).toContain('/api/repos/pallets/flask')
  expect(posted).toEqual([])
})

test('says that the server is waking up when a page takes long', async () => {
  vi.stubGlobal('fetch', neverAnswers)
  await open('/octocat/hello')
  expect(screen.queryByText(/waking up/)).toBeNull()

  await wait(5000)

  screen.getByText(/waking up/)
})

test('an update is followed while the chat stays', async () => {
  const old = { ...READY, details: { ...READY.details!, can_update: true } }
  const updated = { ...READY, details: { ...READY.details!, commit: '1234567890' } }
  answers = [old, { ...old, is_updating: true }, { ...old, is_updating: true }, updated]
  await open('/octocat/hello')
  fireEvent.change(screen.getByRole('textbox'), { target: { value: 'My draft' } })

  fireEvent.click(screen.getByRole('button', { name: 'Check for new code' }))
  await wait(0)
  screen.getByText(/Looking for new code/)
  await wait(2000)

  screen.getByRole('link', { name: '1234567' })
  expect(screen.queryByText(/Looking for new code/)).toBeNull()
  expect(screen.getByRole<HTMLTextAreaElement>('textbox').value).toBe('My draft')
})

test('a shared link shows only the guide, and leads on to the repo', async () => {
  answers = [READY]
  hasGuide = true
  await open('/guide/octocat/hello')

  screen.getByText('Start here.')
  expect(document.title).toBe('A guide to octocat/hello · Git Familiar')
  expect(screen.queryByRole('textbox')).toBeNull() // No chat
  expect(screen.queryByRole('heading', { name: 'Overview' })).toBeNull()

  fireEvent.click(screen.getByRole('link', { name: 'Ask about the code' }))
  await wait(0)
  expect(window.location.pathname).toBe('/octocat/hello')
  screen.getByRole('textbox')
})

test('after an update, a shared link offers to write the guide again', async () => {
  answers = [READY]
  await open('/guide/octocat/hello')

  screen.getByRole('button', { name: 'Write the guide' })
  expect(screen.queryByRole('button', { name: 'Share guide' })).toBeNull()
})

test('a shared link to an unknown repo leads to its page', async () => {
  answers = [NOT_INDEXED]
  await open('/guide/octocat/hello')

  expect(window.location.pathname).toBe('/octocat/hello')
  screen.getByRole('button', { name: 'Read this repo' })
})

test('a shared link can be opened again when the server is down', async () => {

  answers = [OFFLINE]
  await open('/guide/octocat/hello')
  screen.getByRole('heading', { name: "Can't reach the server" })
  answers = [READY]
  hasGuide = true
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await wait(0)
  screen.getByText('Start here.')
})

test('the button copies the link, or shows it if that is not allowed', async () => {
  answers = [READY]
  hasGuide = true
  const writeText = vi.fn<(text: string) => Promise<void>>(async () => {})
  vi.stubGlobal('navigator', { clipboard: { writeText } })
  await open('/octocat/hello')

  fireEvent.click(screen.getByRole('button', { name: 'Share guide' }))
  await wait(0)
  expect(writeText).toHaveBeenCalledWith('http://localhost:3000/guide/octocat/hello')
  screen.getByText('Link copied')

  writeText.mockRejectedValue(new Error('not allowed'))
  fireEvent.click(screen.getByRole('button', { name: 'Share guide' }))
  await wait(0)
  screen.getByText('http://localhost:3000/guide/octocat/hello')
})

const ASLEEP: Answer = { http: 503, code: 'server_waking' }

test('waits by itself until the server has woken up', async () => {
  answers = [ASLEEP, ASLEEP, ASLEEP, ASLEEP, READY]
  await open('/octocat/hello')
  await wait(4500)
  screen.getByText(/server is waking up/)
  expect(screen.queryByRole('alert')).toBeNull()

  await wait(4000)

  screen.getByRole('heading', { name: 'What was read' })
})

test('gives up on a server that does not wake up, and can try again', async () => {
  answers = [ASLEEP]
  await open('/octocat/hello')
  await wait(140_000)
  expect(screen.queryByRole('alert')).toBeNull()

  await wait(15_000)
  screen.getByRole('heading', { name: 'The server is still asleep' })
  const requests = vi.mocked(fetch).mock.calls.length
  await wait(60_000)
  expect(fetch).toHaveBeenCalledTimes(requests)
})

/** The calls that wake the server: 'site' through our own address, 'direct' to the server. */
const wakeCalls = () =>
  vi
    .mocked(fetch)
    .mock.calls.map(([url]) => String(url))
    .filter((url) => url.includes('/api/health'))
    .map((url) => (url.endsWith('?wake') ? 'direct' : 'site'))

const refused = () => Response.json({ code: 'server_waking', message: '' }, { status: 503 })

test.each(['/', '/octocat/hello', '/guide/octocat/hello'])(
  'calls the server as soon as %s is opened, once if it is awake',
  async (path) => {
    answers = [READY]
    await open(path)
    await wait(10_000)

    expect(wakeCalls()).toEqual(['site'])
  },
)

test('keeps calling a sleeping server until it answers', async () => {
  const replies = [refused(), refused(), refused(), refused(), Response.json({ status: 'ok' })]
  health = async () => replies.shift()!
  await open('/')
  await wait(10_000)

  expect(wakeCalls()).toEqual(['site', 'direct', 'site', 'direct', 'site'])
})

test.each([429, 500, 502])('keeps calling after an unexpected status %s', async (status) => {
  let isAwake = false
  health = async () => new Response('', { status: isAwake ? 200 : status })
  await open('/')
  await wait(500)
  isAwake = true
  await wait(10_000)

  expect(wakeCalls()).toEqual(['site', 'direct', 'site'])
})

test('does not keep calling from a blocked region', async () => {
  health = async () => Response.json({ code: 'region_blocked', message: '' }, { status: 451 })
  await open('/')
  await wait(10_000)

  expect(wakeCalls()).toEqual(['site'])
})

test('goes on when the browser blocks the direct call', async () => {
  let isAwake = false
  health = async (url) => {
    if (url.endsWith('?wake')) throw OFFLINE
    return isAwake ? Response.json({ status: 'ok' }) : refused()
  }
  await open('/')
  await wait(2500)
  isAwake = true
  await wait(10_000)

  expect(wakeCalls()).toEqual(['site', 'direct', 'site', 'direct', 'site', 'direct', 'site'])
})

test('waits for a call that is waking the server instead of sending more', async () => {
  let wakeUp = () => {}
  health = () => new Promise((resolve) => (wakeUp = () => resolve(Response.json({}))))
  answers = [ASLEEP]
  await open('/octocat/hello')
  await wait(28_000)

  expect(wakeCalls()).toEqual(['site'])
  wakeUp() // So that the next test can send its own
  await wait(0)
})

test('stops calling a server that does not wake up', async () => {
  health = async () => refused()
  await open('/')
  await wait(160_000)
  const calls = wakeCalls().length

  await wait(60_000)

  expect(calls).toBeGreaterThan(200)
  expect(wakeCalls()).toHaveLength(calls)
})

test('wakes a server that fell asleep while the page was open', async () => {
  answers = [{ http: 404, code: 'repo_not_indexed' }, ASLEEP]
  await open('/octocat/hello')
  expect(wakeCalls()).toHaveLength(1)

  fireEvent.click(screen.getByRole('button', { name: 'Read this repo' }))
  await wait(0)

  expect(wakeCalls()).toHaveLength(2)
})

test('a link pasted while the server sleeps is read once it is awake', async () => {
  answers = [ASLEEP, ASLEEP, ASLEEP, ASLEEP, { state: 'downloading' }]
  await open('/')
  await submit('octocat/hello')
  await wait(4500)
  screen.getByText(/server is waking up/)
  expect(window.location.pathname).toBe('/')

  await wait(4000)

  expect(window.location.pathname).toBe('/octocat/hello')
})

test('a pasted link is forgotten when the visitor opens another page meanwhile', async () => {
  answers = [ASLEEP]
  await open('/')
  await submit('octocat/hello')
  fireEvent.click(screen.getByRole('link', { name: 'pallets/flask' }))
  const sent = posted.length

  answers = [{ owner: 'pallets', name: 'flask' }]
  await wait(10_000)

  expect(posted).toHaveLength(sent)
  expect(window.location.pathname).toBe('/pallets/flask')
})
