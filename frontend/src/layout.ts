import type { DiagramArrow } from './types'

/**
 * Puts boxes into rows, so that arrows point down where possible: each box is one row
 * below the lowest box that uses it. In a circle, one arrow has to point up.
 */
export function toRows(names: string[], arrows: DiagramArrow[]): string[][] {
  const down = withoutCircles(names, arrows)
  const rowOf = new Map(names.map((name) => [name, 0]))
  // Each round moves boxes down by at least one row. Without circles, that ends.
  for (let round = 0; round < names.length; round++) {
    for (const { start, end } of down) {
      rowOf.set(end, Math.max(rowOf.get(end)!, rowOf.get(start)! + 1))
    }
  }

  const rows: string[][] = []
  for (const name of names) (rows[rowOf.get(name)!] ??= []).push(name)

  // Below the boxes that use it, a box needs shorter arrows that cross less often.
  for (let row = 1; row < rows.length; row++) {
    const above = rows.slice(0, row).flatMap((boxes) =>
      boxes.map((name, index) => [name, (index + 0.5) / boxes.length] as const),
    )
    const placeOf = new Map(above)
    const wish = (name: string) => {
      const places = down.filter((arrow) => arrow.end === name).map((a) => placeOf.get(a.start) ?? 0.5)
      return places.reduce((sum, place) => sum + place, 0) / (places.length || 1)
    }
    rows[row].sort((a, b) => wish(a) - wish(b))
  }
  return rows
}

/** In the order to read them: from the top, and from left to right. */
export function inReadingOrder<T extends { start: string; end: string }>(
  arrows: T[],
  rows: string[][],
): T[] {
  const order = rows.flat()
  const place = ({ start, end }: T) => order.indexOf(start) * order.length + order.indexOf(end)
  return [...arrows].sort((a, b) => place(a) - place(b))
}

/** Leaves out arrows that lead back to where they came from. */
function withoutCircles(names: string[], arrows: DiagramArrow[]): DiagramArrow[] {
  const kept: DiagramArrow[] = []
  const leadsTo = (from: string, to: string): boolean =>
    from === to || kept.some((arrow) => arrow.start === from && leadsTo(arrow.end, to))
  // Things start at the boxes that nobody uses. From there, follow the arrows.
  const order = names.filter((name) => !arrows.some((arrow) => arrow.end === name))
  for (const name of order) {
    for (const { start, end } of arrows) {
      if (start === name && !order.includes(end)) order.push(end)
    }
  }
  order.push(...names.filter((name) => !order.includes(name)))
  const sorted = [...arrows].sort((a, b) => order.indexOf(a.start) - order.indexOf(b.start))
  for (const arrow of sorted) if (!leadsTo(arrow.end, arrow.start)) kept.push(arrow)
  return kept
}

export interface Rect {
  left: number
  top: number
  width: number
  height: number
}

export interface Line {
  /** For the `d` of an SVG path. */
  path: string
  /** Where its number goes, close to its start. */
  number: { x: number; y: number }
}

const NUMBER_DISTANCE = 16
/** Arrows next to each other have their own lanes: beside a row, and between two boxes. */
const LANES_BESIDE = [10, 16, 22, 28, 34]
const LANES_BETWEEN = [0, 6, -6]

interface Point {
  x: number
  y: number
}

/** Draws each arrow between two boxes. Several at the same side are spread along it. */
export function toLines(arrows: DiagramArrow[], rects: Map<string, Rect>): (Line | null)[] {
  type Side = 'top' | 'bottom' | 'left' | 'right'
  const sides = arrows.map(({ start, end }): [Side, Side] | null => {
    const [a, b] = [rects.get(start), rects.get(end)]
    if (!a || !b) return null
    if (b.top >= a.top + a.height) return ['bottom', 'top']
    if (a.top >= b.top + b.height) return ['top', 'bottom']
    return a.left < b.left ? ['right', 'left'] : ['left', 'right']
  })
  const center = (name: string) => {
    const { left, top, width, height } = rects.get(name)!
    return { x: left + width / 2, y: top + height / 2 }
  }

  // First the way around other boxes, then where the arrows touch their own boxes.
  const lanes = new Map<string, number>()
  const detours = arrows.map(({ start, end }, index) => {
    if (!sides[index]) return []
    const others = [...rects].filter(([name]) => name !== start && name !== end)
    const boxes = others.map(([, rect]) => rect)
    return goAround(center(start), center(end), boxes, lanes)
  })

  /** The point on a box where an arrow touches it. */
  function point(index: number, isStart: boolean): Point {
    const box = isStart ? arrows[index].start : arrows[index].end
    const side = sides[index]![isStart ? 0 : 1]
    const isFlat = side === 'top' || side === 'bottom'
    // All arrows at this side, in the order of where they lead to.
    const here = arrows
      .flatMap((arrow, other) => {
        const own = sides[other]
        if (!own) return []
        const corners = detours[other]
        if (arrow.start === box && own[0] === side) {
          return [{ other, to: corners[0] ?? center(arrow.end) }]
        }
        if (arrow.end === box && own[1] === side) {
          return [{ other, to: corners.at(-1) ?? center(arrow.start) }]
        }
        return []
      })
      .sort((a, b) => (isFlat ? a.to.x - b.to.x : a.to.y - b.to.y))
    const share = (here.findIndex(({ other }) => other === index) + 1) / (here.length + 1)
    const { left, top, width, height } = rects.get(box)!
    if (isFlat) return { x: left + width * share, y: side === 'top' ? top : top + height }
    return { x: side === 'left' ? left : left + width, y: top + height * share }
  }

  return arrows.map((_, index) => {
    if (!sides[index]) return null
    const points = [point(index, true), ...detours[index], point(index, false)]
    const [from, next] = points
    // Measured away from the box, so that a flat arrow has its number beside the box too.
    const isFlat = ['top', 'bottom'].includes(sides[index]![0])
    const distance = Math.abs(isFlat ? next.y - from.y : next.x - from.x) || 1
    const part = Math.min(NUMBER_DISTANCE / distance, 0.5)
    return {
      path: 'M' + points.map(({ x, y }) => `${round(x)} ${round(y)}`).join('L'),
      number: { x: round(from.x + (next.x - from.x) * part), y: round(from.y + (next.y - from.y) * part) },
    }
  })
}

/**
 * An arrow behind a box looks as if it ended there. So it passes through the nearest gap of
 * each row on its way. Returns the corners. `lanes` counts the arrows in each gap.
 */
function goAround(from: Point, to: Point, boxes: Rect[], lanes: Map<string, number>): Point[] {
  const isDown = to.y > from.y
  const between = boxes.filter(
    ({ top, height }) => top > Math.min(from.y, to.y) && top + height < Math.max(from.y, to.y),
  )
  const tops = [...new Set(between.map(({ top }) => top))].sort((a, b) => (isDown ? a - b : b - a))

  const corners: Point[] = []
  const ownLanes = new Map<string, number>()
  for (const top of tops) {
    const row = between.filter((box) => box.top === top).sort((a, b) => a.left - b.left)
    const bottom = top + Math.max(...row.map(({ height }) => height))
    const last = corners.at(-1) ?? from
    const xAt = (y: number) => last.x + ((to.x - last.x) * (y - last.y)) / (to.y - last.y)
    const [near, far] = [xAt(top), xAt(bottom)].sort((a, b) => a - b)
    if (!row.some(({ left, width }) => far > left && near < left + width)) continue

    // The gaps: left of the row, between its boxes, and right of it.
    const end = row.at(-1)!
    const gaps = [
      { x: row[0].left, away: -1, key: 'left' },
      ...row.slice(1).map((box, index) => {
        const before = row[index]
        const x = (before.left + before.width + box.left) / 2
        return { x, away: 0, key: `${top} ${index}` }
      }),
      { x: end.left + end.width, away: 1, key: 'right' },
    ]
    const middle = (near + far) / 2
    const used = (key: string) => lanes.get(key) ?? 0
    const gap = gaps.reduce((best, other) => {
      const isCloser = Math.abs(other.x - middle) - Math.abs(best.x - middle)
      // If both are equally far, take the one with fewer arrows.
      return isCloser < -1 || (isCloser <= 1 && used(other.key) < used(best.key)) ? other : best
    })

    // An arrow that passes several rows on the same side stays in its lane.
    if (!ownLanes.has(gap.key)) {
      ownLanes.set(gap.key, used(gap.key))
      lanes.set(gap.key, used(gap.key) + 1)
    }
    const lane = ownLanes.get(gap.key)!
    const x =
      gap.away === 0
        ? gap.x + LANES_BETWEEN[lane % LANES_BETWEEN.length]
        : gap.x + gap.away * LANES_BESIDE[Math.min(lane, LANES_BESIDE.length - 1)]
    const both = [{ x, y: top }, { x, y: bottom }]
    corners.push(...(isDown ? both : both.reverse()))
  }
  return corners
}

function round(value: number): number {
  return Math.round(value * 10) / 10
}
