import { useEffect, useRef, useState } from 'react'
import { eventNames, integer, videoTime } from './results'
import type { Detail } from './results'
import { apiUrl } from './api'

export type ReviewTarget = { frame: number } | { type: string }

export default function ReviewDialog({detail, target, close, inspect}: {
  detail: Detail; target: ReviewTarget; close: () => void; inspect: () => void
}) {
  const element = useRef<HTMLDialogElement>(null)
  const [imageError, setImageError] = useState(false)
  const frame = 'frame' in target ? target.frame : null
  const kind = 'type' in target ? target.type : null
  const counts = frame !== null ? detail.timeline?.[frame] : null

  useEffect(() => {
    const dialog = element.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])

  return <dialog ref={element} className="review-dialog" aria-labelledby="review-heading"
    onCancel={event => {event.preventDefault(); close()}}
    onKeyDown={event => {if (event.key === 'Escape') {event.preventDefault(); close()}}}>
    <div className="review-heading">
      <div><h2 id="review-heading">{frame !== null ? `Imagem ${integer.format(frame)}` : eventNames[kind ?? '']}</h2>
        <p>Vídeo {detail.video_id}{frame !== null && ` · ${videoTime(frame, detail.fps)} s`}</p></div>
      <button type="button" className="secondary-button" onClick={close}>Fechar</button>
    </div>
    {frame !== null && detail.video_available && !imageError &&
      <img src={apiUrl(`/api/runs/${encodeURIComponent(detail.id)}/frames/${frame}/image`)} width={detail.width} height={detail.height}
        alt={`Quadro ${frame} do vídeo original`} onError={() => setImageError(true)}/>}
    {counts && <p className="review-counts">{integer.format(counts.FN)} faltantes · {integer.format(counts.FP)} sem referência · {integer.format(counts.IDSW)} trocas de ID</p>}
    {kind && <p className="review-counts">{integer.format(detail.metrics?.counts[kind] ?? 0)} ocorrências ao longo do vídeo.</p>}
    <button type="button" className="primary-button" onClick={inspect}>Abrir na visualização</button>
  </dialog>
}
