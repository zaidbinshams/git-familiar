import { expect, test } from 'vitest'
import { citationLabel, githubLink } from './citations'

test.each([
  [{ path: 'main.py', start_line: 7, end_line: 7 }, 'main.py:7'],
  [{ path: 'backend/app/main.py', start_line: 7, end_line: 12 }, 'app/main.py:7–12'],
])('labels are short', (citation, label) => {
  expect(citationLabel(citation)).toBe(label)
})

test('the GitHub link leads to the exact version and lines', () => {
  const citation = { path: 'src/[id]/my file#1.ts', start_line: 3, end_line: 9 }

  expect(githubLink('octocat/hello', 'abc123', citation)).toBe(
    'https://github.com/octocat/hello/blob/abc123/src/%5Bid%5D/my%20file%231.ts?plain=1#L3-L9',
  )
})
