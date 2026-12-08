import { useEffect, useState } from 'react'
import { apiUrl, getJson } from './api'
import { detectorLabel, integer, percent } from './results'
import type { Detail, Metrics, Run } from './results'

export default function DetectorComparison({ active, runs, onSelect }: {
  active: Detail; runs: Run[]; onSelect: (id: string) => void
}) {
  const base = runs.find(run => run.id === active.id)
  const group = base?.detector_comparison_group
  const eligible = group ? runs.filter(run => run.detector_comparison_group === group) : []
  const canCompare = new Set(eligible.map(detectorLabel)).size > 1
  const alternatives = canCompare ? eligible.filter(run => run.id !== active.id) : []
  const ids = alternatives.map(run => encodeURIComponent(run.id)).join('/')
  const [details, setDetails] = useState<Record<string, Metrics | null>>({})
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!ids) return
    const abort = new AbortController()
    const requests = ids.split('/').map(async id => {
      const result = await getJson<Detail>(apiUrl(`/api/runs/${id}`), abort.signal).catch(() => null)
      return [decodeURIComponent(id), result?.metrics ?? null] as const
    })
    Promise.all(requests).then(values => { if (!abort.signal.aborted) setDetails(Object.fromEntries(values)) })
    return () => abort.abort()
  }, [ids, attempt])

  if (!active.metrics) return null
  const results = eligible.map(run => ({ run, metrics: run.id === active.id ? active.metrics : details[run.id] }))
  const loading = alternatives.some(run => details[run.id] === undefined)
  const failed = alternatives.some(run => details[run.id] === null)
  const ranked = results.slice().sort((left, right) => (right.metrics?.scores.HOTA ?? -Infinity) - (left.metrics?.scores.HOTA ?? -Infinity))
  const winner = ranked[0]
  const next = ranked.find(row => detectorLabel(row.run) !== detectorLabel(winner?.run ?? row.run))
  const difference = winner?.metrics && next?.metrics ? (winner.metrics.scores.HOTA - next.metrics.scores.HOTA) * 100 : 0

  return <section className="compare-runs lab-panel" aria-labelledby="detector-comparison-heading">
    <header className="compare-heading">
      <h2 id="detector-comparison-heading">Comparar detectores</h2>
      <p>Mesmo vídeo, mesmos parâmetros do rastreador e mesma referência VISEM.</p>
    </header>
    {canCompare ? <>
      {!loading && !failed && next && difference >= .005 && <p><strong>{detectorLabel(winner.run)}</strong> teve o maior HOTA, com {difference.toLocaleString('pt-BR', {maximumFractionDigits:2})} p.p. acima de {detectorLabel(next.run)}.</p>}
      <div className="local-comparison-scroll" tabIndex={0} role="region" aria-label="Resultados por detector">
        <table className="local-comparison-table" aria-busy={loading}>
          <thead><tr><th scope="col">Detector</th><th scope="col">HOTA</th><th scope="col">IDF1</th><th scope="col">MOTA</th><th scope="col">Trocas de ID</th><th scope="col">Execução</th></tr></thead>
          <tbody>{ranked.map(({run, metrics}) => <tr key={run.id}>
            <th scope="row">{detectorLabel(run)}</th><td>{percent(metrics?.scores.HOTA)}</td><td>{percent(metrics?.scores.IDF1)}</td><td>{percent(metrics?.scores.MOTA)}</td>
            <td>{metrics ? integer.format(metrics.counts.IDSW) : '—'}</td>
            <td>{run.id === active.id ? 'Em análise' : <button type="button" className="text-button" onClick={() => onSelect(run.id)} aria-label={`Analisar execução com ${detectorLabel(run)}`}>Analisar</button>}</td>
          </tr>)}</tbody>
        </table>
      </div>
      {failed && <p role="alert">Uma execução ficou indisponível. <button type="button" className="text-button" onClick={() => setAttempt(n => n + 1)}>Tentar novamente</button></p>}
    </> : <p className="compare-empty">{base && detectorLabel(base) ? `Detector desta execução: ${detectorLabel(base)}. ` : ''}A comparação aparece quando outro detector for avaliado com esta configuração.</p>}
  </section>
}
