import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import RepoName from './components/RepoName'
import Workspace from './components/Workspace'
import { ANSWER, DIAGRAM, GUIDE, ISSUES, OVERVIEW, PLAN, READY } from './test-data'
import type { Answer, RepoStatus } from './types'

const FILES: Record<string, string> = {
  'src/app/login.py': 'import x\ndef sign_in():\n    check()\n\n',
  'tests/test_login.py': 'def test(): ...\n',
}

/** What the fake server does with a question. */
let answer: () => Promise<Response>
let questions: string[]
let filesOpened: string[]
/** What the fake server does when asked for an update. */
let update: () => Promise<Response>
let updates: object[]
let overview: () => Promise<Response>
/** What the fake server does when asked to write a guide. */
let write: () => Promise<Response>
/** Whether it has one already. */
let hasGuide: boolean
let draw: () => Promise<Response>
let issues: () => Promise<Response>
let plan: (address: string) => Promise<Response>

beforeEach(() => {
  questions = []
  filesOpened = []
  updates = []
  update = async () => Response.json({ ...READY, is_updating: true })
  answer = async () => Response.json(ANSWER)
  overview = async () => Response.json(OVERVIEW)
  write = async () => Response.json(GUIDE)
  hasGuide = false
  draw = async () => Response.json(DIAGRAM)
  issues = async () => Response.json({ issues: ISSUES })
  plan = async () => Response.json(PLAN)
  vi.stubGlobal('fetch', vi.fn(fakeServer))
  // Missing in the test browser
  Element.prototype.scrollIntoView = vi.fn()
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

async function fakeServer(address: string, init?: RequestInit): Promise<Response> {
  const url = new URL(address)
  if (url.pathname === '/api/repos/octocat/hello/questions') {
    questions.push(JSON.parse(String(init?.body)).question)
    return answer()
  }
  if (url.pathname.endsWith('/overview')) return overview()
  if (url.pathname.endsWith('/issues')) return issues()
  if (url.pathname.endsWith('/plan')) return plan(url.pathname)
  if (url.pathname.endsWith('/diagram')) {
    if (init?.method === 'POST') return draw()
    return Response.json({ ...DIAGRAM, is_drawn: false, diagram: null })
  }
  if (url.pathname.endsWith('/guide')) {
    if (init?.method === 'POST') return write()
    return Response.json(hasGuide ? GUIDE : { ...GUIDE, guide: null })
  }
  if (init?.method === 'POST') {
    updates.push(JSON.parse(String(init.body)))
    return update()
  }
  const path = url.searchParams.get('path')!
  if (url.searchParams.get('commit') !== ANSWER.commit) {
    return Response.json({ code: 'repo_updated', message: 'Lines may have moved.' }, { status: 409 })
  }
  filesOpened.push(path)
  if (path in FILES) return Response.json({ path, language: 'Python', text: FILES[path] })
  return Response.json({ code: 'file_not_read', message: 'Not among the files.' }, { status: 404 })
}

function ask(question: string) {
  const field = screen.getByRole('textbox')
  fireEvent.change(field, { target: { value: question } })
  fireEvent.keyDown(field, { key: 'Enter' })
}

test('the name of the repo is in the column that stays in view', () => {
  render(<Workspace status={READY} onUpdating={() => {}} />)

  const title = screen.getByRole('heading', { level: 1, name: 'octocat/hello' })
  expect(within(title).getByRole('link').getAttribute('href')).toBe(
    'https://github.com/octocat/hello',
  )
  expect(title.parentElement!.contains(screen.getByLabelText('Ask about the code'))).toBe(true)
  expect(title.parentElement!.contains(screen.getByRole('complementary'))).toBe(false)
})

test('the page scrolls to below the name, however high it is', () => {
  let report = () => {}
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(callback: () => void) {
        report = callback
      }
      observe() {}
      disconnect() {}
    },
  )
  const { unmount } = render(<RepoName owner="octocat" name="hello" />)
  Object.defineProperty(screen.getByRole('heading'), 'offsetHeight', { value: 97 })
  report()
  expect(document.documentElement.style.scrollPaddingTop).toBe('97px')

  unmount()
  expect(document.documentElement.style.scrollPaddingTop).toBe('')
})

test('answers a question, claim by claim', async () => {
  render(<Workspace status={READY} onUpdating={() => {}} />)

  ask('  Where is login? ')

  screen.getByText('Looking through the code…')
  expect((await screen.findByText('sign_in')).tagName).toBe('CODE')
  screen.getByRole('heading', { name: 'Where is login?' })
  screen.getByRole('button', { name: 'app/login.py:2–3' })
  screen.getByRole('button', { name: 'tests/test_login.py:1' })
  expect(questions).toEqual(['Where is login?'])
  expect(screen.queryByText('Looking through the code…')).toBeNull()
})

test('an example can be asked with one click', async () => {
  render(<Workspace status={READY} onUpdating={() => {}} />)

  fireEvent.click(screen.getByRole('button', { name: 'How is data saved?' }))

  await screen.findByText('sign_in')
  expect(questions).toEqual(['How is data saved?'])
  expect(screen.queryByRole('button', { name: 'What does this project do?' })).toBeNull()
})

test('a citation opens the file with exactly the cited lines highlighted', async () => {
  render(<Workspace status={READY} onUpdating={() => {}} />)
  ask('Where is login?')
  const citation = await screen.findByRole('button', { name: 'app/login.py:2–3' })

  fireEvent.click(citation)

  const panel = screen.getByLabelText('Lines 2–3 of src/app/login.py')
  const lines = await within(panel).findAllByRole('listitem')
  expect(lines).toHaveLength(4)
  expect(lines.filter((line) => line.className === 'cited').map((line) => line.textContent)).toEqual(
    ['def sign_in():', '    check()'],
  )
  expect(citation.getAttribute('aria-pressed')).toBe('true')
  expect(within(panel).getByRole('link').getAttribute('href')).toContain(
    '/octocat/hello/blob/abcdef1234567890/src/app/login.py',
  )
})

test('another citation replaces the file, and closing leads back', async () => {
  render(<Workspace status={READY} onUpdating={() => {}} />)
  ask('Where is login?')
  fireEvent.click(await screen.findByRole('button', { name: 'app/login.py:2–3' }))
  await screen.findByText('def sign_in():')

  const second = screen.getByRole('button', { name: 'tests/test_login.py:1' })
  second.focus()
  fireEvent.click(second)
  await screen.findByText('def test(): ...')
  screen.getByLabelText('Line 1 of tests/test_login.py')
  expect(screen.queryByText('def sign_in():')).toBeNull()
  expect(filesOpened).toEqual(['src/app/login.py', 'tests/test_login.py'])

  fireEvent.keyDown(screen.getByText('def test(): ...'), { key: 'Escape' })
  screen.getByRole('heading', { name: 'What was read' })
  expect(document.activeElement).toBe(second)
})

test.each([
  ['not_found', "I couldn't find this in the code."],
  ['not_verified', /couldn't back it up/],
] as const)('says so when the status is %s', async (status, text) => {
  answer = async () => Response.json({ ...ANSWER, status, claims: [] } satisfies Answer)
  render(<Workspace status={READY} onUpdating={() => {}} />)

  ask('Where are the payments?')

  await screen.findByText(text)
  screen.getByRole('button', { name: 'README.md:1–9' })
  expect(screen.queryByRole('button', { name: 'setup.py:1–5' })).toBeNull() // Only the first 3
})

test('a failed question can be tried again', async () => {
  answer = async () =>
    Response.json({ code: 'ai_busy', message: 'The AI is busy.' }, { status: 503 })
  render(<Workspace status={READY} onUpdating={() => {}} />)
  ask('Where is login?')
  await screen.findByText('The AI is busy.')

  answer = async () => Response.json(ANSWER)
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

  await screen.findByText('sign_in')
  expect(questions).toEqual(['Where is login?', 'Where is login?'])
  expect(screen.getAllByRole('heading', { name: 'Where is login?' })).toHaveLength(1)
})

test('only one question at a time', async () => {
  answer = () => new Promise(() => {})
  render(<Workspace status={READY} onUpdating={() => {}} />)

  ask('First question')
  ask('Second question')

  expect(questions).toEqual(['First question'])
  expect(screen.getByRole<HTMLTextAreaElement>('textbox').value).toBe('Second question') // Kept
})

test('Shift+Enter starts a new line, and tiny questions are not sent', () => {
  render(<Workspace status={READY} onUpdating={() => {}} />)
  const field = screen.getByRole('textbox')

  fireEvent.change(field, { target: { value: 'Where is login?' } })
  fireEvent.keyDown(field, { key: 'Enter', shiftKey: true })
  ask('a')

  expect(questions).toEqual([])
})

test('code from a repo is shown as text, never run', async () => {
  FILES['src/app/login.py'] = '<img src=x onerror="alert(1)">\nb\nc\n'
  const text = 'It shows `<b>x</b>` and <script>alert(1)</script>.'
  answer = async () => Response.json({ ...ANSWER, claims: [{ ...ANSWER.claims[0], text }] })
  const { container } = render(<Workspace status={READY} onUpdating={() => {}} />)

  ask('Where is login?')
  fireEvent.click(await screen.findByRole('button', { name: 'app/login.py:2–3' }))
  await screen.findByText('<img src=x onerror="alert(1)">')

  expect(container.querySelector('img, script, b')).toBeNull()
})

const OLD: RepoStatus = { ...READY, details: { ...READY.details!, can_update: true } }

test('an old repo can be checked for new code', async () => {
  const onUpdating = vi.fn()
  const { rerender } = render(<Workspace status={READY} onUpdating={onUpdating} />)
  expect(screen.queryByRole('button', { name: 'Check for new code' })).toBeNull() // Too new

  rerender(<Workspace status={OLD} onUpdating={onUpdating} />)
  fireEvent.click(screen.getByRole('button', { name: 'Check for new code' }))

  await vi.waitFor(() => expect(onUpdating).toHaveBeenCalledOnce())
  expect(updates).toEqual([{ url: 'octocat/hello', update: true }])
  rerender(<Workspace status={{ ...OLD, is_updating: true }} onUpdating={onUpdating} />)
  screen.getByText(/Looking for new code/)
  screen.getByRole('textbox') // Questions are still possible
})

test('explains why an update did not start, or failed later', async () => {
  update = async () =>
    Response.json({ code: 'too_many_requests', message: 'Try later.' }, { status: 429 })
  render(<Workspace status={OLD} onUpdating={() => {}} />)
  fireEvent.click(screen.getByRole('button', { name: 'Check for new code' }))
  await screen.findByText(/Try later/)
  cleanup()

  const error = { code: 'ai_quota_reached', message: 'Used up.' }
  render(<Workspace status={{ ...OLD, error }} onUpdating={() => {}} />)
  screen.getByText(/Used up/)
})

test('an answer about an older version still links to the right lines on GitHub', async () => {
  answer = async () => Response.json({ ...ANSWER, commit: '0ld' })
  render(<Workspace status={READY} onUpdating={() => {}} />)
  ask('Where is login?')

  fireEvent.click(await screen.findByRole('button', { name: 'app/login.py:2–3' }))

  await screen.findByText('Lines may have moved.')
  const link = screen.getByRole('link', { name: 'View on GitHub' })
  expect(link.getAttribute('href')).toContain('/octocat/hello/blob/0ld/src/app/login.py')
})

test('the overview leads to the lines behind each fact, and back', async () => {
  render(<Workspace status={READY} onUpdating={() => {}} />)
  await screen.findByRole('heading', { name: 'Overview' })
  screen.getByText('under 0.1%')
  screen.getByText('9 files, Python')
  screen.getByText('2 files, tests')
  const start = screen.getByRole('button', { name: 'app/login.py:2' })

  start.focus()
  fireEvent.click(start)
  await screen.findByLabelText('Line 2 of src/app/login.py')
  expect(screen.queryByRole('heading', { name: 'Overview' })).toBeNull() // Behind the code

  fireEvent.click(screen.getByRole('button', { name: 'Close' }))
  screen.getByRole('heading', { name: 'Overview' })
  expect(document.activeElement).toBe(start)
})

test('long lists of the overview can be opened', async () => {
  render(<Workspace status={READY} onUpdating={() => {}} />)
  await screen.findByText('make step-5')
  expect(screen.queryByText('make step-6')).toBeNull()

  fireEvent.click(screen.getByRole('button', { name: 'Show all 9' }))

  screen.getByText('make step-8')
})

test('the chat works without the overview, which can be loaded again', async () => {
  overview = async () => Response.json({ code: 'x', message: 'No luck.' }, { status: 503 })
  render(<Workspace status={READY} onUpdating={() => {}} />)
  await screen.findByText('No luck.')
  screen.getByRole('textbox')

  overview = async () => Response.json(OVERVIEW)
  fireEvent.click(screen.getByRole('button', { name: 'Load the overview again' }))

  await screen.findByText('make step-0')
  expect(screen.queryByText('No luck.')).toBeNull()
})

test('a new version gets a new overview', async () => {
  const { rerender } = render(<Workspace status={READY} onUpdating={() => {}} />)
  await screen.findByText('FastAPI')

  const folders = [{ ...OVERVIEW.folders[1], path: 'brand-new' }]
  overview = async () => Response.json({ ...OVERVIEW, commit: 'new', folders })
  const details = { ...READY.details!, commit: 'new' }
  rerender(<Workspace status={{ ...READY, details }} onUpdating={() => {}} />)

  await screen.findByText('brand-new/')
})

test('a guide is written when someone asks, and leads to the code', async () => {
  render(<Workspace status={READY} onUpdating={() => {}} />)

  fireEvent.click(await screen.findByRole('button', { name: 'Write the guide' }))
  screen.getByText('Reading the most important files…')

  await screen.findByText('Start here.')
  screen.getByText(/can contain mistakes/)
  const order = screen.getByRole('heading', { name: 'What to read first' }).nextElementSibling!
  expect(order.tagName).toBe('OL')
  expect(within(order as HTMLElement).getAllByRole('heading').map((h) => h.textContent)).toEqual([
    'src/app/login.py',
    'setup.py',
  ])

  fireEvent.click(screen.getByRole('button', { name: 'app/login.py:3' }))
  await screen.findByLabelText('Line 3 of src/app/login.py')
})

test('a guide that is there already is shown at once', async () => {
  hasGuide = true
  render(<Workspace status={READY} onUpdating={() => {}} />)

  await screen.findByText('It has one step.')
  expect(screen.queryByRole('button', { name: 'Write the guide' })).toBeNull()
})

test('a guide that could not be written can be tried again', async () => {
  write = async () => Response.json({ code: 'ai_busy', message: 'Busy.' }, { status: 503 })
  render(<Workspace status={READY} onUpdating={() => {}} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Write the guide' }))
  await screen.findByText('Busy.')

  write = async () => Response.json(GUIDE)
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

  await screen.findByText('It has one step.')
  expect(screen.queryByText('Busy.')).toBeNull()
})

test('writing goes on when the repo becomes ready meanwhile', async () => {
  let finish = () => {}
  write = () => new Promise((resolve) => (finish = () => resolve(Response.json(GUIDE))))
  const reading: RepoStatus = { ...READY, state: 'embedding', details: null }
  const { rerender } = render(
    <Workspace status={reading} onUpdating={() => {}}>
      <p>Progress</p>
    </Workspace>,
  )
  fireEvent.click(await screen.findByRole('button', { name: 'Write the guide' }))

  rerender(<Workspace status={READY} onUpdating={() => {}} />)
  screen.getByText('Reading the most important files…')
  finish()

  await screen.findByText('It has one step.')
})

test('an issue gets a plan that leads to the code', async () => {
  const planned: string[] = []
  plan = async (address) => {
    planned.push(address)
    return Response.json(PLAN)
  }
  render(<Workspace status={READY} onUpdating={() => {}} />)

  fireEvent.click(screen.getByRole('button', { name: 'Find open issues' }))
  const link = await screen.findByRole('link', { name: 'Fix sign_in' })
  expect(link.getAttribute('href')).toBe('https://github.com/octocat/hello/issues/7')
  screen.getByText(/#7 · opened .* · 1 comment · good first issue/)

  fireEvent.click(screen.getAllByRole('button', { name: 'Where do I begin?' })[0])
  await screen.findByText('Login should work.')
  screen.getByText(/Nobody from the project has checked it/)
  expect(planned).toEqual(['/api/repos/octocat/hello/issues/7/plan'])
  expect(screen.getAllByRole('button', { name: 'Where do I begin?' })).toHaveLength(1)

  const files = screen.getByRole('heading', { name: 'Files to read' }).nextElementSibling!
  fireEvent.click(within(files as HTMLElement).getByRole('button', { name: 'app/login.py:2' }))
  await screen.findByLabelText('Line 2 of src/app/login.py')
})

test('says so when there is no plan or no issue', async () => {
  plan = async () => Response.json({ ...PLAN, plan: null })
  render(<Workspace status={READY} onUpdating={() => {}} />)
  fireEvent.click(screen.getByRole('button', { name: 'Find open issues' }))
  fireEvent.click((await screen.findAllByRole('button', { name: 'Where do I begin?' }))[1])
  await screen.findByText(/looks like a question/)
  cleanup()

  issues = async () => Response.json({ issues: [] })
  render(<Workspace status={READY} onUpdating={() => {}} />)
  fireEvent.click(screen.getByRole('button', { name: 'Find open issues' }))
  await screen.findByText(/no open issue/)
})

test('problems with issues and plans can be tried again', async () => {
  const busy = async () => Response.json({ code: 'x', message: 'Too many.' }, { status: 502 })
  issues = busy
  plan = busy
  render(<Workspace status={READY} onUpdating={() => {}} />)
  fireEvent.click(screen.getByRole('button', { name: 'Find open issues' }))
  await screen.findByText('Too many.')

  issues = async () => Response.json({ issues: ISSUES })
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  fireEvent.click((await screen.findAllByRole('button', { name: 'Where do I begin?' }))[0])
  await screen.findByText('Too many.')

  plan = async () => Response.json(PLAN)
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await screen.findByText('Login should work.')
})

test('the architecture is drawn when someone asks, and leads to the code', async () => {
  const { container } = render(<Workspace status={READY} onUpdating={() => {}} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Draw the architecture' }))
  screen.getByText('Following the code from part to part…')

  await screen.findByText('loads users from', { exact: false })
  const rows = [...container.querySelectorAll('.row')].map((row) =>
    [...row.querySelectorAll('strong')].map((name) => name.textContent),
  )
  expect(rows).toEqual([['Login'], ['Store', 'Mail service']]) // What uses others is above
  expect(container.querySelectorAll('.drawing svg > path')).toHaveLength(2)

  // Each entry of the list shows which arrow it is.
  fireEvent.focus(screen.getByRole('button', { name: 'app/login.py:3' }))
  expect(container.querySelectorAll('.drawing svg > .active')).toHaveLength(1)
  expect(container.querySelectorAll('.box.active')).toHaveLength(2)

  fireEvent.click(screen.getByRole('button', { name: /^Login/ }))
  await screen.findByLabelText('Line 1 of src/app/login.py')
  fireEvent.click(screen.getByRole('button', { name: 'Close' }))
  fireEvent.click(screen.getByRole('button', { name: 'app/login.py:3' }))
  await screen.findByLabelText('Line 3 of src/app/login.py')
})

test('says so when a repo is too small for a diagram, or drawing fails', async () => {
  draw = async () => Response.json({ code: 'ai_busy', message: 'Busy.' }, { status: 503 })
  render(<Workspace status={READY} onUpdating={() => {}} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Draw the architecture' }))
  await screen.findByText('Busy.')

  draw = async () => Response.json({ ...DIAGRAM, diagram: null })
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await screen.findByText(/too few connected parts/)
})
