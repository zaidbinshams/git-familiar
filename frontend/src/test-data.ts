// Shared by the tests. Not part of the website.

import type { Answer, Issue, IssuePlan, Overview, RepoDiagram, RepoGuide, RepoStatus } from './types'

export const READY: RepoStatus = {
  owner: 'octocat',
  name: 'hello',
  state: 'ready',
  repos_ahead: 0,
  chunks_done: 40,
  chunks_total: 40,
  is_updating: false,
  error: null,
  details: {
    commit: 'abcdef1234567890',
    downloaded_at: '2026-12-25T10:00:00Z',
    file_count: 12,
    skipped: { lockfile: 1, 'not text': 3 },
    can_update: false,
  },
}

export const ANSWER: Answer = {
  commit: 'abcdef1234567890',
  status: 'answered',
  claims: [
    {
      text: 'Login happens in `sign_in`.',
      citations: [{ path: 'src/app/login.py', start_line: 2, end_line: 3 }],
    },
    {
      text: 'It is tested.',
      citations: [{ path: 'tests/test_login.py', start_line: 1, end_line: 1 }],
    },
  ],
  searched: [
    { path: 'src/app/login.py', start_line: 1, end_line: 4 },
    { path: 'tests/test_login.py', start_line: 1, end_line: 2 },
    { path: 'README.md', start_line: 1, end_line: 9 },
    { path: 'setup.py', start_line: 1, end_line: 5 },
  ],
}

const line = (path: string, number: number) => ({ path, start_line: number, end_line: number })

export const OVERVIEW: Overview = {
  commit: 'abcdef1234567890',
  languages: [
    { name: 'Python', lines: 900, percent: 99.95 },
    { name: 'Shell', lines: 1, percent: 0 },
  ],
  technologies: [
    {
      name: 'FastAPI',
      what: 'web framework',
      only_for_development: false,
      source: line('requirements.txt', 1),
    },
    {
      name: 'pytest',
      what: 'tests',
      only_for_development: true,
      source: line('requirements.txt', 2),
    },
  ],
  entry_points: [{ what: 'Command `hello`', source: line('src/app/login.py', 2) }],
  commands: [
    {
      title: 'Install',
      text: 'cd hello\npip install .',
      source: { path: 'README.md', start_line: 5, end_line: 6 },
    },
  ],
  scripts: Array.from({ length: 9 }, (_, index) => ({
    title: `make step-${index}`,
    text: `echo ${index}`,
    source: line('Makefile', index + 1),
  })),
  folders: [
    {
      path: 'src/app',
      file_count: 9,
      language: 'Python',
      purpose: null,
      folders: [
        { path: 'src/app/db', file_count: 1, language: null, purpose: null, folders: [] },
      ],
    },
    { path: 'tests', file_count: 2, language: 'Python', purpose: 'tests', folders: [] },
  ],
  package_files: [
    { kind: 'Python', name: null, dependency_count: 1, source: line('requirements.txt', 1) },
  ],
}

export const GUIDE: RepoGuide = {
  commit: 'abcdef1234567890',
  guide: {
    summary: [{ text: 'It says `hello`.', citations: [line('README.md', 1)] }],
    architecture: [{ text: 'It has one step.', citations: [line('README.md', 2)] }],
    key_parts: [{ path: 'src/app', text: 'All of it.', citations: [line('src/app/login.py', 1)] }],
    reading_order: [
      { path: 'src/app/login.py', text: 'Start here.', citations: [line('src/app/login.py', 3)] },
      { path: 'setup.py', text: 'Then this.', citations: [line('setup.py', 1)] },
    ],
  },
}

export const ISSUES: Issue[] = [
  {
    number: 7,
    title: 'Fix `sign_in`',
    labels: ['good first issue'],
    comment_count: 1,
    created_at: '2026-01-15T10:00:00Z',
    is_for_beginners: true,
  },
  {
    number: 9,
    title: 'Is this alive?',
    labels: [],
    comment_count: 0,
    created_at: '2026-01-15T10:00:00Z',
    is_for_beginners: false,
  },
]

export const PLAN: IssuePlan = {
  commit: 'abcdef1234567890',
  plan: {
    goal: 'Login should work.',
    files: [{ path: 'src/app/login.py', text: 'It is here.', citations: [line('src/app/login.py', 2)] }],
    steps: [{ text: 'Run the test.', citations: [line('tests/test_login.py', 1)] }],
  },
}

export const DIAGRAM: RepoDiagram = {
  commit: 'abcdef1234567890',
  is_drawn: true,
  diagram: {
    boxes: [
      { name: 'Store', paths: ['src/db'], text: 'Saves.', citations: [line('src/db/store.py', 4)] },
      { name: 'Login', paths: ['src/app'], text: 'Signs in.', citations: [line('src/app/login.py', 1)] },
      { name: 'Mail service', paths: [], text: 'Sends.', citations: [line('src/app/mail.py', 9)] },
    ],
    arrows: [
      { start: 'Login', end: 'Store', text: 'loads users from', citations: [line('src/app/login.py', 3)] },
      { start: 'Login', end: 'Mail service', text: 'asks', citations: [line('src/app/mail.py', 9)] },
    ],
  },
}
