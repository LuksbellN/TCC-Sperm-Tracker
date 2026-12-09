import { apiUrl, published } from './api'
import type { Detail } from './results'

export function videoUrl(detail: Detail) {
  return published ? `/published/media/${encodeURIComponent(detail.video_id)}.mp4`
    : apiUrl(`/api/runs/${encodeURIComponent(detail.id)}/video`)
}

export async function frameImage(detail: Detail, frame: number, signal: AbortSignal): Promise<Blob> {
  if (published && frame !== 0) return captureFrame(detail, frame, signal)
  const url = published ? `/published/media/${encodeURIComponent(detail.video_id)}.jpg`
    : apiUrl(`/api/runs/${encodeURIComponent(detail.id)}/frames/${frame}/image`)
  const response = await fetch(url, {signal})
  if (!response.ok) throw new Error('Não foi possível abrir a imagem original. Vídeo original indisponível para esta consulta.')
  return response.blob()
}

function captureFrame(detail: Detail, frame: number, signal: AbortSignal): Promise<Blob> {
  signal.throwIfAborted()
  return new Promise((resolve, reject) => {
    const video = document.createElement('video')
    const release = () => {
      window.clearTimeout(timeout)
      signal.removeEventListener('abort', stop)
      video.onloadedmetadata = video.onseeked = video.onerror = null
      video.removeAttribute('src')
      video.load()
    }
    const fail = () => {
      release()
      reject(new Error('Não foi possível abrir a imagem original.'))
    }
    const stop = () => { release(); reject(signal.reason) }
    const timeout = window.setTimeout(fail, 15000)
    signal.addEventListener('abort', stop, {once: true})
    video.onerror = fail
    video.onloadedmetadata = () => {
      if (video.videoWidth !== detail.width || video.videoHeight !== detail.height) { fail(); return }
      // Seek inside the frame interval to avoid rounding at the boundary.
      video.currentTime = (frame + 0.5) / detail.fps
    }
    video.onseeked = () => {
      const canvas = document.createElement('canvas')
      canvas.width = detail.width
      canvas.height = detail.height
      const context = canvas.getContext('2d')
      if (!context) { fail(); return }
      context.drawImage(video, 0, 0)
      canvas.toBlob(blob => { if (blob) { release(); resolve(blob) } else fail() }, 'image/png')
    }
    video.preload = 'auto'
    video.muted = true
    video.src = videoUrl(detail)
  })
}
