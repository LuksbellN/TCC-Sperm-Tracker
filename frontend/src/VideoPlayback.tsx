import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { buildTrailIndex, frameAtTime, observationsAt } from './playback'
import type { PlaybackData, TrailLength } from './playback'

type Props = {
  url: string; data: PlaybackData; playing: boolean; frame: number; speed: number;
  boxes: boolean; trails: boolean; trailLength: TrailLength; selected: number | null;
  onReady: () => void; onFrame: (frame: number) => void; onStop: () => void;
  onError: (message: string) => void; onSelect: (id: number) => void;
}

export default function VideoPlayback(props: Props) {
  const video = useRef<HTMLVideoElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const latest = useRef(props)
  latest.current = props
  const index = useMemo(() => buildTrailIndex(props.data.frames), [props.data])
  const shownFrame = useRef(props.frame)
  const [synchronized, setSynchronized] = useState(false)

  useLayoutEffect(() => {setSynchronized(false)}, [props.playing, props.data])

  useEffect(() => { if (video.current) video.current.playbackRate = props.speed }, [props.speed])

  useEffect(() => {
    const media = video.current, surface = canvas.current
    if (!media || !surface) return
    if (!props.playing) { if (!media.paused) media.pause(); return }
    const context = surface.getContext('2d')
    if (!context || typeof media.requestVideoFrameCallback !== 'function') {
      latest.current.onError('Reprodução sincronizada indisponível neste navegador. A inspeção por imagem permanece disponível.')
      return
    }
    let cancelled = false, firstFrame = true, callbackId: number | undefined
    const paint: VideoFrameRequestCallback = (_now, metadata) => {
      if (cancelled || !latest.current.playing) return
      if (!media.seeking) {
        const frame = frameAtTime(metadata.mediaTime, props.data.fps, props.data.frame_count)
        shownFrame.current = frame
        const settings = latest.current
        // Video pixels and trajectories are painted together from the same decoded frame.
        context.clearRect(0, 0, props.data.width, props.data.height)
        context.drawImage(media, 0, 0, props.data.width, props.data.height)
        for (const row of observationsAt(props.data.frames, index, frame, settings.trailLength)) {
          const highlighted = settings.selected === row.track_id
          context.save()
          context.globalAlpha = settings.selected === null || highlighted ? 1 : .25
          context.strokeStyle = highlighted ? '#5fe2be' : '#a9ddce'
          context.lineWidth = highlighted ? 1.7 : .7
          if (settings.trails && (settings.selected === null || highlighted)) {
            for (const segment of row.segments) {
              context.beginPath()
              segment.forEach(([x,y], i) => i ? context.lineTo(x,y) : context.moveTo(x,y))
              context.stroke()
            }
          }
          if (settings.boxes) context.strokeRect(row.box[0], row.box[1], row.box[2], row.box[3])
          if (highlighted) {
            context.fillStyle = '#fff'; context.font = '600 11px sans-serif'
            context.shadowColor = '#152d25'; context.shadowBlur = 3
            context.fillText(`ID ${row.track_id}`, row.box[0], Math.max(12, row.box[1]-4))
          }
          context.restore()
        }
        if (firstFrame) {firstFrame = false; setSynchronized(true)}
        settings.onFrame(frame)
      }
      callbackId = media.requestVideoFrameCallback(paint)
    }
    media.currentTime = latest.current.frame / props.data.fps
    media.playbackRate = latest.current.speed
    callbackId = media.requestVideoFrameCallback(paint)
    media.play().catch(() => {
      if (!cancelled) latest.current.onError('Não foi possível reproduzir o vídeo. A inspeção por imagem continua disponível.')
    })
    return () => {
      cancelled = true
      if (callbackId !== undefined && typeof media.cancelVideoFrameCallback === 'function') media.cancelVideoFrameCallback(callbackId)
      media.pause()
      context.clearRect(0, 0, props.data.width, props.data.height)
    }
  }, [props.playing, props.data, index])

  return <>
    <video ref={video} className={`playback-video ${props.playing ? 'visible' : ''}`}
      aria-label="Reprodutor do vídeo original" src={props.url} muted playsInline preload="metadata"
      onLoadedMetadata={() => {
        const media = video.current!
        if (media.videoWidth !== props.data.width || media.videoHeight !== props.data.height) {
          props.onError('Dimensões do vídeo incompatíveis com as trajetórias. A inspeção por imagem permanece disponível.')
        } else if (typeof media.requestVideoFrameCallback !== 'function') {
          props.onError('Reprodução sincronizada indisponível neste navegador. A inspeção por imagem permanece disponível.')
        } else props.onReady()
      }}
      onEnded={() => {if (latest.current.playing && video.current?.ended) {latest.current.onFrame(props.data.frame_count-1); latest.current.onStop()}}}
      onPause={() => {if (latest.current.playing && video.current?.paused && !video.current.ended) latest.current.onStop()}}
      onError={() => props.onError('Vídeo indisponível para reprodução. O arquivo original requer verificação; a inspeção por imagem continua disponível.')}/>
    <canvas ref={canvas} width={props.data.width} height={props.data.height}
      className={`playback-canvas ${props.playing && synchronized ? 'visible' : ''}`} aria-label="Reprodução do vídeo com trajetórias"
      onClick={e => {
        if (!props.boxes) return
        const rect = e.currentTarget.getBoundingClientRect()
        const scale = Math.min(rect.width / props.data.width, rect.height / props.data.height)
        const x = (e.clientX - rect.left - (rect.width-props.data.width*scale)/2) / scale
        const y = (e.clientY - rect.top - (rect.height-props.data.height*scale)/2) / scale
        const row = props.data.frames[shownFrame.current]?.find(({box:[bx,by,w,h]}) => x >= bx && x <= bx+w && y >= by && y <= by+h)
        if (row) props.onSelect(row.track_id)
      }}/>
    {props.playing && !synchronized && <div className="playback-curtain" role="status">Sincronizando imagem…</div>}
  </>
}
