import { expect, test } from 'vitest'
import { timeline, type Point, type Span } from './reviewTimeline'

const point = (index: number, segment: number | null = 1): Point => ({
  index, ns: String(9007199254740992n + BigInt(index)),
  hybrid: { segment, nominal_interval_mm: segment ? [3, 5] : null },
})
const span: Span = { segment: 1, first: 30, last: 33, closed_at: 34, reason: 'gap' }

test('clips the drawing, preserves global support and splits a gap even with the same segment', () => {
  const view = timeline([32, 33, 34, 35].map(i => point(i)), [
    span, { ...span, first: 34, last: 35, closed_at: null, reason: 'eof' },
  ])
  expect(view.map(p => p.joined)).toEqual([false, true, false, true])
  expect(view.map(p => p.stop)).toEqual([false, true, true, true])
  expect(view[0].span?.first).toBe(30)
  expect(view[1].label).toBe('Salto de reloj')
  expect(view[1].x).toBeCloseTo(10 + 460 / 3)
  expect(view[3].x).toBe(470)
})

test('loss, singleton and a different segment do not extend a path', () => {
  const view = timeline([point(30), point(31, null), point(32, 2), point(33)], [span])
  expect(view.every(p => !p.joined)).toBe(true)
  expect(view[1].top).toBeNull()
  expect(view[2].label).toBe('Observación aislada')
  expect(timeline([point(0)], [])[0].x).toBe(240)
})

test('keeps elapsed time and flat bounds without extrapolating across missing support', () => {
  const frames = [point(0), point(1), point(2)]
  frames[2].ns = point(4).ns
  for (const f of frames) f.hybrid.nominal_interval_mm = [1, 1]
  expect(timeline(frames, []).map(p => [p.x, p.top, p.joined])).toEqual([
    [10, 60, false], [125, 60, false], [470, 60, false],
  ])
})
