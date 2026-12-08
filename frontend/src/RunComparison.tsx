import { useEffect, useState } from 'react'
import PortalSelect from './PortalSelect'
import { integer, percent, runLabel } from './results'
import type { Detail, Metrics, Run } from './results'
import { apiUrl } from './api'

const scoreNames = ['HOTA', 'IDF1', 'MOTA'] as const
const signed = new Intl.NumberFormat('pt-BR', {maximumFractionDigits:2, signDisplay:'exceptZero'})

function delta(base: number, alternative: number, isCount = false) {
  const change = isCount ? alternative - base : Math.round((alternative - base) * 10000) / 100
  const label = isCount ? signed.format(change) : `${signed.format(change)} p.p.`
  const favorable = isCount ? change < 0 : change > 0
  return <span className="comparison-delta" data-direction={change === 0 ? 'equal' : favorable ? 'better' : 'worse'}>{label}</span>
}

export default function RunComparison({ active, runs, visible }: {active: Detail; runs: Run[]; visible: boolean}) {
  const run = runs.find(candidate => candidate.id === active.id)
  const options = runs.filter(other => other.id !== active.id && run?.comparison_group &&
    other.comparison_group === run.comparison_group)
  const [selection, setSelection] = useState('')
  const [metrics, setMetrics] = useState<Record<string, Metrics>>({})
  const [failed, setFailed] = useState('')
  const [retry, setRetry] = useState(0)
  const alternative = options.find(option => option.id === selection) ?? options[0]
  const alternativeId = alternative?.id ?? ''
  const other = metrics[alternativeId]
  const error = failed === alternativeId
  const current = active.metrics

  useEffect(() => {
    if (!visible || !alternativeId || other) return
    const abort = new AbortController()
    fetch(apiUrl(`/api/runs/${encodeURIComponent(alternativeId)}`), {signal: abort.signal}).then(response => {
      if (!response.ok) throw new Error()
      return response.json() as Promise<Detail>
    }).then(value => {
      if (abort.signal.aborted) return
      if (!value.metrics) throw new Error()
      const loaded = value.metrics
      setMetrics(previous => ({...previous, [alternativeId]:loaded}))
    }).catch(() => {
      if (!abort.signal.aborted) setFailed(alternativeId)
    })
    return () => abort.abort()
  }, [alternativeId, other, retry, visible])

  if (!current) return null
  return <section className="compare-runs lab-panel" aria-labelledby="compare-runs-heading">
    <header className="compare-heading">
      <h2 id="compare-runs-heading">Comparar execuções</h2>
      <p>Compare configurações avaliadas com as mesmas detecções e a mesma referência VISEM.</p>
    </header>
    {alternative ? <>
      <div className="compare-pair">
        <div className="compare-base">
          <span>Execução base</span>
          <strong>{runLabel(run ?? active)}</strong>
        </div>
        <PortalSelect label="Execução alternativa" value={alternative.id} onChange={value => {setSelection(value); setFailed('')}}
          options={options.map(option => ({value:option.id, label:runLabel(option)}))}/>
      </div>
      <div className="local-comparison-scroll" tabIndex={0} role="region" aria-label="Métricas lado a lado">
        <table className="local-comparison-table" aria-busy={!other && !error}>
          <thead><tr><th scope="col">Métrica</th><th scope="col">Base</th><th scope="col">Alternativa</th><th scope="col">Diferença</th></tr></thead>
          <tbody>{scoreNames.map(name => <tr key={name}>
            <th scope="row">{name}</th><td>{percent(current.scores[name])}</td>
            <td>{percent(other?.scores[name])}</td>
            <td>{other ? delta(current.scores[name], other.scores[name]) : '—'}</td>
          </tr>)}
            <tr><th scope="row">Trocas de ID</th><td>{integer.format(current.counts.IDSW)}</td>
              <td>{other ? integer.format(other.counts.IDSW) : '—'}</td>
              <td>{other ? delta(current.counts.IDSW, other.counts.IDSW, true) : '—'}</td>
            </tr>
          </tbody>
        </table>
      </div>
      {error ? <p role="alert">Não foi possível carregar a alternativa. <button type="button" className="text-button"
        onClick={() => {setFailed(''); setRetry(value => value + 1)}}>Tentar novamente</button></p>
        : !other ? <p role="status">Carregando métricas da alternativa…</p>
          : <p className="compare-reading">A diferença é calculada da base para a alternativa. Nas métricas, a unidade é ponto percentual. Em trocas de ID, menos ocorrências indicam maior continuidade.</p>}
    </> : <p className="compare-empty">Ainda não há outra execução compatível para este vídeo.</p>}
  </section>
}
