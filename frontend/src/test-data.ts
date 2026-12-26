// Shared by the tests. Not part of the website.

import type { Answer, RepoStatus } from './types'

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
