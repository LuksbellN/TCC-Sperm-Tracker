import { useEffect, useRef, useState } from 'react'
import type { Run } from './results'
import { apiUrl } from './api'

export type ImportedResult = { run: Run; video_available: boolean; reused?: boolean }

export default function ImportDialog({ close, imported }: { close: () => void; imported: (value: ImportedResult) => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const picker = useRef<HTMLButtonElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [dragging, setDragging] = useState(false)

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    dialog.current?.showModal()
    picker.current?.focus()
    return () => previous?.focus()
  }, [])

  function selectFile(value?: File) {
    setError(''); setFile(null)
    if (!value) return
    if (!value.name.toLowerCase().endsWith('.zip')) { setError('Selecionar um arquivo .zip de resultado.'); return }
    if (value.size > 128 * 1024 * 1024) { setError('O pacote ultrapassa o limite de 128 MB.'); return }
    if (!value.size) { setError('O arquivo está vazio. Selecionar outro pacote.'); return }
    setFile(value)
  }

  async function submit() {
    if (!file || busy) return
    setBusy(true); setError('')
    try {
      const response = await fetch(apiUrl('/api/imports'), {method:'POST', headers:{'Content-Type':'application/zip'}, body:file})
      const value = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(typeof value.detail === 'string' ? value.detail : 'Não foi possível importar o pacote.')
      if (!value.run?.id || !value.run?.video_id || !['tracked','evaluated'].includes(value.run?.status))
        throw new Error('A resposta da importação está incompleta. Atualizar as execuções antes de tentar novamente.')
      imported(value)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Falha na importação. Tentar novamente.')
      setBusy(false)
    }
  }

  return <dialog className="import-dialog" ref={dialog} aria-labelledby="import-title" onCancel={event => {event.preventDefault(); if (!busy) close()}}>
    <div className="dialog-heading"><h2 id="import-title">Importar resultado</h2><button className="icon-button" aria-label="Fechar importação" disabled={busy} onClick={close}>×</button></div>
    <p className="dialog-intro">Carregar uma execução concluída para explorar o vídeo, as trajetórias e as métricas.</p>
    <input className="sr-only" ref={input} type="file" accept=".zip,application/zip" aria-label="Pacote de resultados (.zip)" tabIndex={-1} disabled={busy} onChange={event => selectFile(event.target.files?.[0])}/>
    <div className={`file-drop ${dragging ? 'dragging' : ''} ${file ? 'has-file' : ''}`} onDragOver={event => {event.preventDefault(); if (!busy) setDragging(true)}} onDragLeave={() => setDragging(false)} onDrop={event => {event.preventDefault(); setDragging(false); if (!busy) selectFile(event.dataTransfer.files[0])}}>
      <svg width="30" height="30" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 16V4m-4 4 4-4 4 4M4 15v5h16v-5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg>
      <strong>{file ? file.name : 'Arrastar o pacote .zip até aqui'}</strong>
      <span>{file ? `${(file.size / 1024 / 1024).toLocaleString('pt-BR', {maximumFractionDigits:1})} MB · pronto para conferência` : 'ou selecionar um arquivo do computador'}</span>
      <button className="secondary-button" ref={picker} disabled={busy} onClick={() => {if (input.current) {input.current.value=''; input.current.click()}}}>{file ? 'Trocar arquivo' : 'Selecionar arquivo'}</button>
    </div>
    <details className="package-help"><summary>Qual arquivo pode ser importado?</summary><p>O pacote .zip gerado em <b>Baixar pacote</b> reúne a execução, o rastreamento associado e o vídeo original, quando disponível. Uma pasta de rastreamento concluído compactada em .zip também é aceita.</p><p>Avaliações precisam incluir o rastreamento de origem. Arquivos incompletos são rejeitados antes de abrir o resultado. Limite: 128 MB por pacote.</p></details>
    {error && <p role="alert" className="import-error">{error}</p>}
    {busy && <p className="import-progress" role="status"><span className="loading-dot"/>Importando e conferindo os arquivos…</p>}
    <div className="dialog-actions"><button className="text-button" disabled={busy} onClick={close}>Cancelar</button><button className="primary-button" disabled={!file || busy} onClick={submit}>{busy ? 'Conferindo…' : 'Importar e abrir'}</button></div>
  </dialog>
}
