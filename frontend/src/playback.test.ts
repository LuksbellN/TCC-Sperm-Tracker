import { describe, expect, it } from 'vitest'
import { buildTrailIndex, observationsAt, frameAtTime } from './playback'

describe('saved playback overlays', () => {
  const frames = Array.from({length: 65}, (_, f) => f === 59 ? [] :
    [{track_id: 7, box: [f, 10, 4, 6]}])
  it('keeps the full past, splits gaps and never reveals the future', () => {
    const index = buildTrailIndex(frames)
    const full = observationsAt(frames, index, 60, 'all')[0]
    expect(full.segments[0][0]).toEqual([2, 13])
    expect(full.segments[0]).toHaveLength(59)
    expect(full.segments[1]).toEqual([[62,13]])
    expect(observationsAt(frames, index, 60, '50')[0].segments.flat()).toHaveLength(50)
    expect(observationsAt(frames, index, 59, 'all')).toEqual([])
  })
  it('uses the media timestamp and clamps sequence boundaries', () => {
    expect(frameAtTime(1 / 49, 49, 1470)).toBe(1)
    expect(frameAtTime(1, 49, 1470)).toBe(49)
    expect(frameAtTime(30, 49, 1470)).toBe(1469)
    expect(frameAtTime(-1, 49, 1470)).toBe(0)
  })
})
