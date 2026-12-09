import { useEffect, useRef, useState } from 'react'
import { eventNames, integer, videoTime } from './results'
import type { Detail } from './results'
import { apiUrl, published } from './api'
import { frameImage } from './resultMedia'

export type ReviewTarget = { frame: number } | { type: string }

export default function ReviewDialog({detail, target, close, inspect}: {
  detail: Detail; target: ReviewTarget; close: () => void; inspect: () => void
}) {
  const element = useRef<HTMLDialogElement>(null)
  const [imageError, setImageError] = useState(false)
  const [imageUrl, setImageUrl] = useState('')
  const frame = 'frame' in target ? target.frame : null
  const kind = 'type' in target ? target.type : null
  const counts = frame !== null ? detail.timeline?.[frame] : null

  useEffect(() => {
    const dialog = element.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])

  useEffect(() => {
    if (!published || frame === null || !detail.video_available) return
    const abort = new AbortController()
    let url: string | undefined
    frameImage(detail, frame, abort.signal).then(blob => {
      if (abort.signal.aborted) return
      url = URL.createObjectURL(blob)
      setImageUrl(url)
    }).catch(() => { if (!abort.signal.aborted) setImageError(true) })
    return () => { abort.abort(); if (url) URL.revokeObjectURL(url) }
  }, [detail, frame])

  const preview = published ? imageUrl : frame === null ? ''
    : apiUrl(`/api/runs/${encodeURIComponent(detail.id)}/frames/${frame}/image`)

  return <dialog ref={element} className="review-dialog" aria-labelledby="review-heading"
    onCancel={event => {event.preventDefault(); close()}}
    onKeyDown={event => {if (event.key === 'Escape') {event.preventDefault(); close()}}}>
    <div className="review-heading">
      <div><h2 id="review-heading">{frame !== null ? `Imagem ${integer.format(frame)}` : eventNames[kind ?? '']}</h2>
        <p>Vídeo {detail.video_id}{frame !== null && ` · ${videoTime(frame, detail.fps)} s`}</p></div>
      <button type="button" className="secondary-button" onClick={close}>Fechar</button>
    </div>
    {frame !== null && detail.video_available && !imageError && preview &&
      <img src={preview} width={detail.width} height={detail.height}
        alt={`Quadro ${frame} do vídeo original`} onError={() => setImageError(true)}/>}
    {published && frame !== null && detail.video_available && (!preview || imageError) &&
      <p role="status">{imageError ? 'Imagem indisponível.' : 'Carregando imagem…'}</p>}
    {counts && <p className="review-counts">{integer.format(counts.FN)} faltantes · {integer.format(counts.FP)} sem referência · {integer.format(counts.IDSW)} trocas de ID</p>}
    {kind && <p className="review-counts">{integer.format(detail.metrics?.counts[kind] ?? 0)} ocorrências ao longo do vídeo.</p>}
    <button type="button" className="primary-button" onClick={inspect}>Abrir na visualização</button>
  </dialog>
}
