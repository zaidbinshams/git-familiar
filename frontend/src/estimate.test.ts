import { expect, test } from 'vitest'
import { describeMinutes, minutesLeft } from './estimate'

test('uses the speed so far', () => {
  const start = { time: 0, chunksDone: 20 }
  const now = { time: 60_000, chunksDone: 60 } // 40 chunks a minute

  expect(minutesLeft(start, now, 160)).toBe(2.5)
})

test('says nothing before there is progress', () => {
  const start = { time: 0, chunksDone: 20 }

  expect(minutesLeft(start, start, 160)).toBeNull()
  expect(minutesLeft(start, { time: 60_000, chunksDone: 20 }, 160)).toBeNull()
})

test.each([
  [0.4, 'Less than a minute left'],
  [1.2, 'About 1 minute left'],
  [2.6, 'About 3 minutes left'],
])('describes %d minutes', (minutes, text) => {
  expect(describeMinutes(minutes)).toBe(text)
})
