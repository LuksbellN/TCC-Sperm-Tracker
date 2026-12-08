import { useCallback, useEffect, useState } from 'react'
import { apiUrl, getJson, hasApi, hosted } from './api'
import type { Run } from './results'
import type { SimulationInput } from './Simulation'

type Catalogue = { runs: Run[]; aliases?: Record<string, string> }

export function useRunCatalogue(enabled: boolean) {
  const [runs, setRuns] = useState<Run[]>([])
  const [requestedRun, setRunId] = useState('')
  const [simulationInputs, setSimulationInputs] = useState<SimulationInput[]>([])
  const [canWrite, setCanWrite] = useState(!hosted)
  const [catalogueReload, setCatalogueReload] = useState(0)
  const [catalogueReady, setCatalogueReady] = useState(false)
  const [catalogueError, setCatalogueError] = useState('')

  useEffect(() => {
    if (!enabled || !hasApi) return
    const abort = new AbortController()
    if (hosted) getJson<{writes: boolean}>(apiUrl('/api/capabilities'), abort.signal).then(value => {
      if (!abort.signal.aborted) setCanWrite(value.writes === true)
    }).catch(() => { if (!abort.signal.aborted) setCanWrite(false) })
    getJson<{videos: SimulationInput[]}>(apiUrl('/api/simulation-inputs'), abort.signal).then(value => {
      if (!abort.signal.aborted && Array.isArray(value.videos)) setSimulationInputs(value.videos)
    }).catch(() => {})
    return () => abort.abort()
  }, [catalogueReload, enabled])

  useEffect(() => {
    if (!enabled) return
    if (!hasApi) { setCatalogueReady(true); return }
    const abort = new AbortController()
    setCatalogueError(''); setCatalogueReady(false)
    getJson<Catalogue>(apiUrl('/api/runs'), abort.signal).then(value => {
      if (abort.signal.aborted) return
      setRuns(value.runs)
      setRunId(previous => {
        const current = value.aliases && Object.hasOwn(value.aliases, previous) ? value.aliases[previous] : previous
        return value.runs.some(run => run.id === current) ? current : ''
      })
      setCatalogueReady(true)
    }).catch(reason => { if (!abort.signal.aborted) { setCatalogueError(reason.message); setCatalogueReady(true) } })
    return () => abort.abort()
  }, [catalogueReload, enabled])

  const refreshCatalogue = useCallback(() => setCatalogueReload(n => n + 1), [])
  return {runs, setRuns, requestedRun, setRunId, simulationInputs, canWrite,
    catalogueReady, setCatalogueReady, catalogueError, refreshCatalogue}
}
