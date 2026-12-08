import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { integer, percent } from './results'
import type { Detail } from './results'
import { apiUrl } from './api'
import { MetricSkeleton } from './ExecutionSkeleton'

export type SimulationInput = {
  video_id: string; frame_count: number; evaluation_available: boolean
  max_age: number; iou_threshold: number
}
type Job = {
  id: string; max_age: number; iou_threshold: number
  status: 'tracking' | 'evaluating' | 'done' | 'failed'
  evaluation: 'complete' | 'unavailable' | 'failed' | null
  run_id: string | null; error: string | null
  reused?: boolean
}

function isRunning(job: Job | null) {
  return job?.status === 'tracking' || job?.status === 'evaluating'
}

export default function Simulation({input, visible, onResult, onCompleted}: {
  input: SimulationInput; visible: boolean; onResult: (id: string) => void; onCompleted: () => void
}) {
  const [age, setAge] = useState(String(input.max_age))
  const [iou, setIou] = useState(input.iou_threshold.toLocaleString('pt-BR'))
  const [job, setJob] = useState<Job | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [pollError, setPollError] = useState(false)
  const [retry, setRetry] = useState(0)
  const [result, setResult] = useState<Detail | null>(null)
  const [resultError, setResultError] = useState(false)
  const [previewRetry, setPreviewRetry] = useState(0)
  const announced = useRef<string | null>(null)
  const busy = sending || isRunning(job)
  const completedId = job?.status === 'done' ? job.run_id : null
  const preview = result?.id === completedId ? result : null

  useEffect(() => {
    if (sending || (!visible && !busy)) return
    const abort = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function update() {
      try {
        const response = await fetch(apiUrl(`/api/simulations/${encodeURIComponent(input.video_id)}`), { signal: abort.signal })
        if (!response.ok) throw new Error()
        const value = await response.json() as {job: Job | null}
        if (abort.signal.aborted) return
        setPollError(false)
        setLoaded(true)
        setJob(value.job)
        if (isRunning(value.job)) timer = setTimeout(update, 900)
      } catch {
        if (!abort.signal.aborted) {
          setPollError(true)
          timer = setTimeout(update, 2500)
        }
      }
    }
    void update()
    return () => { abort.abort(); clearTimeout(timer) }
  }, [input.video_id, sending, retry, visible, busy])

  useEffect(() => {
    if (!completedId) return
    if (announced.current !== completedId) {
      announced.current = completedId
      onCompleted()
    }
    const abort = new AbortController()
    setResultError(false)
    fetch(apiUrl(`/api/runs/${encodeURIComponent(completedId)}`), { signal: abort.signal }).then(response => {
      if (!response.ok) throw new Error()
      return response.json() as Promise<Detail>
    }).then(value => {
      if (!abort.signal.aborted) setResult(value)
    }).catch(() => {
      if (!abort.signal.aborted) setResultError(true)
    })
    return () => abort.abort()
  }, [completedId, onCompleted, previewRetry])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !loaded) return
    const max_age = Number(age)
    const iou_threshold = Number(iou.replace(',', '.'))
    if (age.trim() === '' || !Number.isInteger(max_age) || max_age < 0 || max_age > input.frame_count) {
      setError(`Informe uma memória entre 0 e ${input.frame_count} quadros.`)
      return
    }
    if (!/^\d*(?:[.,]\d+)?$/.test(iou.trim()) || !(iou_threshold > 0 && iou_threshold <= 1)) {
      setError('Informe um IoU maior que 0 e de até 1.')
      return
    }
    setSending(true)
    setError('')
    try {
      const response = await fetch(apiUrl('/api/simulations'), {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({video_id:input.video_id, max_age, iou_threshold}),
      })
      const value = await response.json()
      if (!response.ok) throw new Error(typeof value.detail === 'string' ? value.detail : 'Confira os parâmetros e tente novamente.')
      setJob(value.job)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Não foi possível iniciar a simulação.')
    } finally {
      setSending(false)
    }
  }

  return <>
    <header className="simulation-intro">
      <h2>Simular rastreamento</h2>
      <p>Teste como a memória de quadros e o limiar de IoU afetam as trajetórias do vídeo {input.video_id}, usando as mesmas detecções.</p>
    </header>
    <div className="simulation-grid">
    <form className="lab-panel simulation-form" onSubmit={submit}>
      <h2>Configurar execução</h2>
      <fieldset disabled={busy}>
        <div className="simulation-parameter">
          <div><label htmlFor="simulation-age">Memória de quadros</label>
            <p id="simulation-age-help">Quanto tempo um ID fica ativo quando a detecção desaparece.</p></div>
          <div className="parameter-value"><input id="simulation-age" type="number" min="0" max={input.frame_count} step="1" required
            value={age} onChange={event => setAge(event.target.value)} aria-describedby="simulation-age-help"/><span>quadros</span></div>
        </div>
        <div className="simulation-parameter">
          <div><label htmlFor="simulation-iou">IoU mínimo de associação</label>
            <p id="simulation-iou-help">Sobreposição mínima entre a caixa prevista e a detectada. Digite um valor maior que 0 e de até 1.</p></div>
          <div className="parameter-value"><input id="simulation-iou" type="text" inputMode="decimal" required
            value={iou} onChange={event => setIou(event.target.value)} aria-describedby="simulation-iou-help"/></div>
        </div>
      </fieldset>
      {error && <p role="alert" className="simulation-error">{error}</p>}
      <div className="simulation-actions">
        <button type="submit" className="primary-button" disabled={!loaded || busy}>
          {busy ? 'Executando…' : 'Executar simulação'}
        </button>
        <button type="button" className="text-button" disabled={busy} onClick={() => {
          setAge(String(input.max_age)); setIou(input.iou_threshold.toLocaleString('pt-BR')); setError('')
        }}>Restaurar padrão</button>
      </div>
      {(busy || completedId) && <a className="simulation-progress-link" href="#simulation-progress">
        {completedId ? 'Ver resumo da simulação ↓' : 'Acompanhar a execução ↓'}
      </a>}
    </form>
    <section className="lab-panel simulation-output" id="simulation-progress" tabIndex={-1} aria-labelledby="simulation-status-title">
      <h2 id="simulation-status-title">Progresso e resultado</h2>
      <ol className="simulation-steps" aria-label="Etapas da simulação">
        <li aria-current={job?.status === 'tracking' ? 'step' : undefined}><span aria-hidden="true">{job?.status === 'evaluating' || completedId ? '✓' : '1'}</span>Gerar trajetórias</li>
        <li aria-current={job?.status === 'evaluating' ? 'step' : undefined}><span aria-hidden="true">{job?.evaluation === 'complete' ? '✓' : '2'}</span>{input.evaluation_available ? 'Avaliar com VISEM' : 'Avaliação sem referência local'}</li>
      </ol>
      <div className="simulation-status" role="status" aria-live="polite">
        {sending ? 'Enviando parâmetros…' : !loaded ? 'Consultando a última simulação…' : !job
          ? 'Aguardando uma simulação.' : job.status === 'tracking' ? 'Gerando trajetórias…'
            : job.status === 'evaluating' ? 'Avaliando com a referência VISEM…'
              : job.status === 'failed' ? job.error : job.reused ? 'Resultado reaproveitado para os mesmos parâmetros.'
                : job.evaluation === 'complete' ? 'Trajetórias e avaliação disponíveis.' : job.evaluation === 'failed'
                  ? 'Trajetórias disponíveis. A avaliação falhou.' : 'Trajetórias disponíveis. Avaliação pendente.'}
      </div>
      {job && <p className="simulation-settings">Memória de {job.max_age} quadros · IoU {job.iou_threshold.toLocaleString('pt-BR', {minimumFractionDigits:2})}</p>}
      {completedId && !preview && !resultError && <span className="sr-only" role="status">Carregando resumo da execução…</span>}
      {!resultError && !preview && (busy || completedId) && <MetricSkeleton count={input.evaluation_available ? 4 : 1}/>}
      {resultError && completedId && <button type="button" className="text-button" onClick={() => setPreviewRetry(value => value + 1)}>Tentar carregar resumo novamente</button>}
      {preview && <dl className="simulation-preview">
        <div><dt>Trajetórias</dt><dd>{integer.format(preview.track_count)}</dd></div>
        {preview.metrics && (['MOTA', 'IDF1', 'HOTA'] as const).map(metric => <div key={metric}>
          <dt>{metric}</dt><dd>{percent(preview.metrics?.scores[metric])}</dd></div>)}
      </dl>}
      {pollError && <button type="button" className="text-button" onClick={() => setRetry(value => value + 1)}>Atualizar acompanhamento</button>}
      {completedId && <button className="secondary-button" type="button"
        onClick={() => onResult(completedId)}>Abrir na aba Resultados →</button>}
    </section>
  </div>
  </>
}
