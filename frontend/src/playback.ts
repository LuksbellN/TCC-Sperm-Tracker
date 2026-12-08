export type SavedObservation = { track_id: number; box: number[] }
export type Observation = SavedObservation & { center: number[]; segments: number[][][] }
export type PlaybackData = { fps: number; frame_count: number; width: number; height: number; frames: SavedObservation[][] }
export type TrailLength = '50' | 'all'
export type TrailIndex = Map<number, number[][]>
export function buildTrailIndex(frames: SavedObservation[][]): TrailIndex {
  const index: TrailIndex = new Map()
  frames.forEach((rows, frame) => rows.forEach(({track_id, box}) => {
    const points = index.get(track_id) ?? []
    points.push([frame, box[0] + box[2]/2, box[1] + box[3]/2])
    index.set(track_id, points)
  }))
  return index
}
export function observationsAt(frames: SavedObservation[][], index: TrailIndex, frame: number, length: TrailLength): Observation[] {
  return (frames[frame] ?? []).map(row => {
    const points = index.get(row.track_id) ?? []
    let low = 0, high = points.length
    while (low < high) {
      const middle = (low + high) >>> 1
      if (points[middle][0] <= frame) low = middle + 1
      else high = middle
    }
    const segments: number[][][] = []
    let previous = -2
    for (let i = length === 'all' ? 0 : Math.max(0, low-50); i < low; i++) {
      const [f, x, y] = points[i]
      if (f !== previous+1) segments.push([])
      segments[segments.length-1].push([x,y])
      previous = f
    }
    const [x,y,w,h] = row.box
    return {...row, center: [x+w/2,y+h/2], segments}
  })
}
export function frameAtTime(time: number, fps: number, count: number) {
  return Math.max(0, Math.min(count-1, Math.floor(time*fps+1e-4)))
}
