import { expect, test } from 'vitest'
import { inReadingOrder, type Rect, toLines, toRows } from './layout'

const arrows = (...pairs: string[]) =>
  pairs.map((pair) => ({ start: pair[0], end: pair[1], text: 'uses', citations: [] }))

test.each([
  ['a chain', ['c', 'b', 'a'], arrows('ab', 'bc'), [['a'], ['b'], ['c']]],
  ['below the lowest that uses it', ['a', 'b', 'c'], arrows('ab', 'ac', 'bc'), [['a'], ['b'], ['c']]],
  ['side by side', ['a', 'b', 'c'], arrows('ab', 'ac'), [['a'], ['b', 'c']]],
  ['a circle', ['a', 'b'], arrows('ab', 'ba'), [['a'], ['b']]],
  ['a circle behind a start', ['c', 'b', 'a'], arrows('ab', 'bc', 'cb'), [['a'], ['b'], ['c']]],
  ['few crossings', ['a', 'b', 'c', 'd'], arrows('ad', 'bc'), [['a', 'b'], ['d', 'c']]],
  ['nothing', [], [], []],
])('rows: %s', (_, names, given, expected) => {
  expect(toRows(names, given)).toEqual(expected)
})

const box = (left: number, top: number): Rect => ({ left, top, width: 100, height: 40 })

test('an arrow goes from edge to edge, with its number near the start', () => {
  const rects = new Map([['a', box(0, 0)], ['b', box(0, 100)]])

  const [down] = toLines(arrows('ab'), rects)
  expect(down).toEqual({ path: 'M50 40L50 100', number: { x: 50, y: 56 } })
  const [up] = toLines(arrows('ba'), rects)
  expect(up!.path).toBe('M50 100L50 40')
})

test('boxes in the same row are connected at their sides', () => {
  const rects = new Map([['a', box(0, 0)], ['b', box(200, 0)]])

  expect(toLines(arrows('ab'), rects)[0]!.path).toBe('M100 20L200 20')
  expect(toLines(arrows('ba'), rects)[0]!.path).toBe('M200 20L100 20')
})

test('several arrows at one side are spread, and do not cross', () => {
  const rects = new Map([['a', box(100, 0)], ['b', box(0, 100)], ['c', box(200, 100)]])

  const starts = toLines(arrows('ac', 'ab'), rects).map((line) => Number(line!.path.match(/^M([\d.]+)/)![1]))

  expect(starts[1]).toBeLessThan(starts[0]) // The one to the left starts further left
})

test('an arrow to a box that is not there is left out', () => {
  expect(toLines(arrows('ab'), new Map([['a', box(0, 0)]]))).toEqual([null])
})

test('an arrow goes around a box in between', () => {
  const rects = new Map([['a', box(100, 0)], ['b', box(100, 100)], ['c', box(100, 200)]])

  expect(toLines(arrows('ac'), rects)[0]!.path).toBe('M150 40L90 100L90 140L150 200')
  expect(toLines(arrows('ca'), rects)[0]!.path).toBe('M150 200L90 140L90 100L150 40')
})

test('arrows are numbered from the top', () => {
  const rows = [['a'], ['b', 'c']]

  const ordered = inReadingOrder(arrows('bc', 'ac', 'ab'), rows)

  expect(ordered.map(({ start, end }) => start + end)).toEqual(['ab', 'ac', 'bc'])
})

test('arrows in the same direction have their own lanes and do not cross', () => {
  const rects = new Map([['a', box(100, 0)], ['b', box(100, 100)], ['c', box(100, 200)], ['d', box(100, 300)]])

  const lines = toLines(arrows('ab', 'ac', 'ad'), rects).map((line) => line!)

  // The first goes straight down, the others pass on both sides of it.
  expect(lines[1].path).toContain('L90 100L90 140')
  expect(lines[2].path).toContain('L210 100L210 140L210 200L210 240')
  const starts = lines.map((line) => Number(line.path.match(/^M([\d.]+)/)![1]))
  expect(starts[1]).toBeLessThan(starts[0])
  expect(starts[0]).toBeLessThan(starts[2])
  expect(new Set(lines.map((line) => line.number.x)).size).toBe(3)
})

test('an arrow passes between two boxes of a row, without a zigzag', () => {
  const rects = new Map([
    ['a', box(60, 0)],
    ['b', box(0, 100)],
    ['c', box(120, 100)],
    ['d', box(120, 200)],
  ])

  const [first, second] = toLines(arrows('ad', 'ad'), rects).map((line) => line!.path)

  expect(first).toContain('L110 100L110 140L')
  expect(second).toContain('L116 100L116 140L') // Beside the first
  expect(first.split('L')).toHaveLength(4)
})
