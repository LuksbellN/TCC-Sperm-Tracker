import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { MouseEvent } from 'react'
import { Pipeline, EventDetail, integer, eventNames, shortEventNames, videoTime, percent, runLabel } from './results'
import type { Track, Detail, EventRow } from './results'
import VideoPlayback from './VideoPlayback'
import MethodDiagrams from './MethodDiagrams'
import RunLibrary, { LibraryIcon } from './RunLibrary'
import PortalSelect from './PortalSelect'
import ImportDialog from './ImportDialog'
import type { ImportedResult } from './ImportDialog'
import type { PlaybackData, TrailLength } from './playback'
import { buildTrailIndex, observationsAt } from './playback'
import Simulation from './Simulation'
import ExecutionResults from './ExecutionResults'
import Home from './Home'
import ExecutionSkeleton, { FrameSkeleton } from './ExecutionSkeleton'
import ReviewDialog from './ReviewDialog'
import type { ReviewTarget } from './ReviewDialog'
import { apiUrl, getJson, published } from './api'
import { frameImage, videoUrl } from './resultMedia'
import { useRunCatalogue } from './useRunCatalogue'
import ufuLogo from './logo-ufu.svg?url'

type Observation = { track_id: number; box: number[]; center: number[]; segments: number[][][] }
type Frame = { frame_id: number; timestamp_s: number; observations: Observation[]; event_counts: Record<string, number> | null }
type EventPage = { total: number; items: EventRow[] }

const playbackSpeeds = [
  {value:'0.25', label:'0,25×'}, {value:'0.5', label:'0,5×'},
  {value:'1', label:'1× · original'}, {value:'2', label:'2×'},
]
const trailLengths = [
  {value:'50', label:'Últimas 50 posições'},
  {value:'all', label:'Desde o início até aqui'},
] as const
const eventOptions = [
  {value:'', label:'Todos os casos'},
  ...Object.entries(eventNames).map(([value, label]) => ({value, label})),
]
const viewerScores = [
  ['MOTA', 'Detecções e trocas de ID'],
  ['IDF1', 'Consistência dos IDs'],
  ['HOTA', 'Detecção e associação'],
] as const
const allWorkspaceTabs = [
  ['viewer', 'Visualização'], ['simulation', 'Simulação'], ['results', 'Resultados'],
  ['method', 'Método'],
] as const
type View = typeof allWorkspaceTabs[number][0]
const workspaceTabs = allWorkspaceTabs.filter(([key]) => !published || key !== 'simulation')

function isLabLocation() {
  return new URLSearchParams(window.location.search).get('area') === 'laboratorio'
}

function Arrow({ direction }: { direction: 'left' | 'right' }) {
  return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
    <path d={direction === 'left' ? 'M14 6l-6 6 6 6' : 'M10 6l6 6-6 6'} stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
}

export default function App() {
  const [inLab, setInLab] = useState(isLabLocation)
  const {runs, setRuns, requestedRun, setRunId, simulationInputs, canWrite,
    catalogueReady, setCatalogueReady, catalogueError, refreshCatalogue} = useRunCatalogue(inLab)
  const [view, setView] = useState<View>('viewer')
  const [selectedVideo, setSelectedVideo] = useState<string | null>(null)
  const [importing, setImporting] = useState(false)
  const [libraryOpen, setLibraryOpen] = useState(false)
  const [notice, setNotice] = useState('')
  const [detail, setDetail] = useState<Detail | null>(null)
  const [review, setReview] = useState<ReviewTarget | null>(null)
  const [returnPosition, setReturnPosition] = useState<number | null>(null)
  const [runError, setRunError] = useState<{ id: string; message: string } | null>(null)
  const [reload, setReload] = useState(0)
  const [focusTarget, setFocusTarget] = useState<'comparison' | 'viewer' | 'heading' | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const comparisonTab = useRef<HTMLButtonElement>(null)
  const viewerHeading = useRef<HTMLHeadingElement>(null)
  const libraryTrigger = useRef<HTMLButtonElement>(null)
  const importTrigger = useRef<HTMLButtonElement>(null)
  const [frame, setFrame] = useState(0)
  const [painted, setPainted] = useState<(Frame & { image: string | null }) | null>(null)
  const [loadingFrame, setLoadingFrame] = useState(false)
  const [frameError, setFrameError] = useState('')
  const [selected, setSelected] = useState<number | null>(null)
  const [boxes, setBoxes] = useState(true)
  const [trails, setTrails] = useState(true)
  const [search, setSearch] = useState('')
  const [tab, setTab] = useState<'tracks' | 'events'>('tracks')
  const [eventType, setEventType] = useState('')
  const [offset, setOffset] = useState(0)
  const [events, setEvents] = useState<EventPage | null>(null)
  const publishedEvents = useRef<{ id: string; rows: EventRow[] } | null>(null)
  const [eventError, setEventError] = useState('')
  const [selectedEvent, setSelectedEvent] = useState<EventRow | null>(null)
  const [reference, setReference] = useState(true)
  const [onlyFrame, setOnlyFrame] = useState(false)
  const [playback, setPlayback] = useState<{id: string; data: PlaybackData} | null>(null)
  const [videoReady, setVideoReady] = useState(false)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [trailLength, setTrailLength] = useState<TrailLength>('50')
  const [playbackError, setPlaybackError] = useState('')
  const playableEvaluations = runs.filter(run => run.status === 'evaluated' && run.video_available)
  const videos = Array.from(new Set([
    ...playableEvaluations.map(run => run.video_id),
    ...simulationInputs.filter(input => input.evaluation_available).map(input => input.video_id),
  ])).sort((left, right) => left.localeCompare(right, 'pt-BR', {numeric:true}))
  const videoId = selectedVideo ?? playableEvaluations[0]?.video_id ?? videos[0] ?? ''
  const videoRuns = runs.filter(run => run.video_id === videoId)
  const selectedRun = videoRuns.find(run => run.id === requestedRun) ?? videoRuns[0]
  const selectingSimulation = Boolean(requestedRun && !catalogueReady && !runs.some(run => run.id === requestedRun))
  const runId = inLab && !selectingSimulation ? selectedRun?.id ?? '' : ''
  const active = detail?.id === runId && detail.video_id === videoId ? detail : null
  const error = runError?.id === runId ? runError.message : ''
  const loadingRun = !active && !error && !(catalogueError && !runId) && Boolean(runId || !catalogueReady)
  const expectEvaluation = selectingSimulation || selectedRun?.status !== 'tracked'
  const simulationInput = simulationInputs.find(input => input.video_id === videoId)
  const localView = view === 'viewer' || view === 'results' || view === 'method'
  const focusedEvent = selectedEvent?.frame_id === frame ? selectedEvent : null
  const sequence = playback?.id === active?.id ? playback?.data : null
  const publishedSequence = published ? sequence : null
  const publishedTrails = useMemo(() => publishedSequence && buildTrailIndex(publishedSequence.frames), [publishedSequence])
  const loadPlayback = view === 'viewer' && (published || Boolean(painted?.image)) && !sequence

  useEffect(() => {
    function onPopState() {
      setInLab(isLabLocation())
      setPlaying(false)
      setReview(null)
      setLibraryOpen(false)
      setImporting(false)
    }
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  useEffect(() => {
    const abort = new AbortController()
    setPlaying(false); setRunError(null); setReview(null); setReturnPosition(null)
    if (runId) getJson<Detail>(apiUrl(`/api/runs/${encodeURIComponent(runId)}`), abort.signal).then(value => {
      if (abort.signal.aborted) return
      if (value.id !== runId) throw new Error('O resultado recebido difere da execução selecionada.')
      setDetail(value); setPainted(null); setSelected(null); setFrame(0); setOffset(0); setSearch('')
      setSelectedEvent(null); setEventType(''); setTab('tracks'); setReference(true); setOnlyFrame(false)
      setPlayback(null); setVideoReady(false); setPlaybackError(''); setEvents(null)
    }).catch(reason => { if (!abort.signal.aborted) setRunError({ id: runId, message: reason.message }) })
    return () => abort.abort()
  }, [runId, reload])

  useEffect(() => {
    const abort = new AbortController()
    if (loadPlayback && active?.video_available) getJson<PlaybackData>(apiUrl(`/api/runs/${encodeURIComponent(active.id)}/playback`), abort.signal)
      .then(data => {
        if (abort.signal.aborted) return
        if (data.frame_count !== active.frame_count || data.frames.length !== active.frame_count ||
            data.width !== active.width || data.height !== active.height || data.fps !== active.fps)
          throw new Error('Dados de reprodução incompatíveis com a execução.')
        setPlayback({id:active.id, data})
      }).catch(reason => {
        if (abort.signal.aborted) return
        setPlaybackError(reason.message)
        if (published) setFrameError(reason.message)
      })
    return () => abort.abort()
  }, [active, loadPlayback, reload])

  useEffect(() => {
    const abort = new AbortController()
    let imageUrl: string | undefined
    if (!active || playing || (published && (!publishedSequence || !publishedTrails))) return
    setLoadingFrame(true); setFrameError('')
    const base = apiUrl(`/api/runs/${encodeURIComponent(active.id)}/frames/${frame}`)
    const image = active.video_available ? frameImage(active, frame, abort.signal) : Promise.resolve(null)
    const frameData = publishedSequence && publishedTrails ? Promise.resolve({
      frame_id: frame, timestamp_s: frame / active.fps,
      observations: observationsAt(publishedSequence.frames, publishedTrails, frame, trailLength),
      event_counts: active.timeline?.[frame] ?? null,
    }) : getJson<Frame>(`${base}${trailLength === 'all' ? '?trail_length=all' : ''}`, abort.signal)
    Promise.all([frameData, image]).then(([data, blob]) => {
      if (abort.signal.aborted) return
      imageUrl = blob ? URL.createObjectURL(blob) : undefined
      setPainted({ ...data, image: imageUrl ?? null }); setLoadingFrame(false)
    }).catch(reason => { if (!abort.signal.aborted) { setFrameError(reason.message); setLoadingFrame(false) } })
    return () => { abort.abort(); if (imageUrl) URL.revokeObjectURL(imageUrl) }
  }, [active, frame, reload, playing, trailLength, publishedSequence, publishedTrails])

  useEffect(() => {
    const abort = new AbortController()
    setEvents(null); setEventError('')
    if (active && tab === 'events' && active.metrics && !playing) {
      const base = `/api/runs/${encodeURIComponent(active.id)}/events` as const
      const saved = publishedEvents.current
      const page = published
        ? (saved?.id === active.id ? Promise.resolve(saved.rows) : getJson<EventRow[]>(apiUrl(base), abort.signal)).then(rows => {
            abort.signal.throwIfAborted()
            publishedEvents.current = {id: active.id, rows}
            const selected = rows.filter(row => (!eventType || row.event === eventType) && (!onlyFrame || row.frame_id === frame))
            return {total: selected.length, items: selected.slice(offset, offset + 40)}
          })
        : getJson<EventPage>(apiUrl(`${base}?limit=40&offset=${offset}${eventType ? `&event=${eventType}` : ''}${onlyFrame ? `&frame_id=${frame}` : ''}`), abort.signal)
      page
        .then(value => { if (!abort.signal.aborted) setEvents(value) })
        .catch(reason => { if (!abort.signal.aborted) setEventError(reason.message) })
    }
    return () => abort.abort()
  }, [active, tab, eventType, offset, onlyFrame, frame, playing])

  useEffect(() => {
    const target = focusTarget === 'comparison' && view === 'viewer' && tab === 'events' ? comparisonTab.current
      : focusTarget === 'viewer' && view === 'viewer' ? viewerHeading.current
      : focusTarget === 'heading' && !libraryOpen && !importing ? heading.current : null
    if (target) {
      target.focus()
      setFocusTarget(null)
    }
  }, [focusTarget, view, tab, libraryOpen, importing])

  function chooseTrack(track: Track) {
    setSelectedEvent(null)
    setSelected(track.track_id)
    if (frame < track.first_frame || frame > track.last_frame) chooseFrame(track.first_frame)
  }
  const selectedTrack = active?.tracks.find(t => t.track_id === selected)
  const visibleTracks = active?.tracks.filter(t => String(t.track_id).includes(search.trim())) ?? []
  const ready = playing ? videoReady : painted && painted.frame_id === frame && !loadingFrame && !frameError
  const observations = playing ? sequence?.frames[frame] : painted?.observations
  const present = observations?.some(o => o.track_id === selected)
  const frameCounts = playing ? active?.timeline?.[frame] : painted?.event_counts
  function inspect(target: 'viewer' | 'comparison' = 'viewer') { setView('viewer'); setFocusTarget(target) }
  const closeLibrary = useCallback(() => {
    setLibraryOpen(false)
    requestAnimationFrame(() => libraryTrigger.current?.focus())
  }, [])
  const openImport = useCallback(() => { setPlaying(false); setLibraryOpen(false); setImporting(true) }, [])
  function closeImport() {
    setImporting(false)
    requestAnimationFrame(() => importTrigger.current?.focus())
  }
  function selectVideo(id: string) {
    setSelectedVideo(id); setPlaying(false)
    if (libraryOpen) {setLibraryOpen(false); setFocusTarget('heading')}
  }
  function navigateSection(event: MouseEvent<HTMLAnchorElement>, lab: boolean) {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    if (lab === inLab) return
    window.history.pushState(null, '', event.currentTarget.href)
    setInLab(lab)
    setPlaying(false)
    setReview(null)
    setLibraryOpen(false)
    requestAnimationFrame(() => document.getElementById('main-content')?.focus())
  }
  function openSimulationResult(id: string) {
    setSelectedVideo(videoId); setRunId(id)
    if (catalogueReady && !runs.some(run => run.id === id)) { setCatalogueReady(false); refreshCatalogue() }
    changeView('results', true)
  }
  function imported(value: ImportedResult) {
    setSelectedVideo(value.run.video_id)
    setRuns(previous => [{...value.run, video_available: value.video_available}, ...previous.filter(run => run.id !== value.run.id)])
    if (runId === value.run.id) setReload(n => n+1)
    setRunId(value.run.id); refreshCatalogue(); setImporting(false)
    setView('viewer'); setFocusTarget('heading')
    setNotice(value.reused ? 'Este resultado já estava na biblioteca.' : value.video_available
      ? 'Resultado importado. Execução pronta para explorar.'
      : 'Resultado importado sem vídeo original. Trajetórias e métricas disponíveis.')
  }
  function changeView(next: View, focus = false) {
    if (next !== 'viewer') setPlaying(false)
    setView(next)
    if (focus) requestAnimationFrame(() => document.getElementById(`view-${next}`)?.focus())
  }
  function filterEvents(type: string) {
    setPlaying(false)
    setTab('events'); setEventType(type); setOffset(0); setSelectedEvent(null); setOnlyFrame(false); inspect('comparison')
  }
  function inspectReview(target: ReviewTarget) {
    setReturnPosition(window.scrollY); setReview(null)
    if ('type' in target) filterEvents(target.type)
    else {chooseFrame(target.frame); setSelected(null); setTab('events'); setEventType(''); setOffset(0); setOnlyFrame(true); inspect('comparison')}
  }
  function chooseFrame(next: number) { setPlaying(false); setSelectedEvent(null); setFrame(next); if (onlyFrame) setOffset(0) }
  function chooseEvent(event: EventRow) { setPlaying(false); setFrame(event.frame_id); setSelected(event.track_id); setSelectedEvent(event); setReference(true) }
  function playbackFailure(message: string) {setPlaying(false); setVideoReady(false); setPlaybackError(message)}

  const emptyRun = <div className="empty-main">
    {error ? <div role="alert" className="notice error">{error} <button className="text-button" onClick={() => setReload(n => n+1)}>Tentar novamente</button></div>
      : catalogueError && !runId ? <><p>{catalogueError}</p><button className="secondary-button" onClick={refreshCatalogue}>Atualizar biblioteca</button></>
      : <><h2>Nenhum resultado carregado</h2><p>{simulationInput && canWrite ? 'Execute o rastreamento para gerar as trajetórias deste vídeo.' : canWrite
        ? 'Importe um pacote de execução para consultar o resultado.' : 'Esta edição ainda não tem execuções do projeto disponíveis para consulta.'}</p>
        {simulationInput && canWrite && <button className="secondary-button" onClick={() => changeView('simulation')}>Abrir simulação</button>}
        {canWrite && <button className="text-button" onClick={openImport}>Selecionar pacote</button>}</>}
  </div>

  return <>
    <a className="skip-link" href="#main-content">Ir para o conteúdo</a>
    <header className="app-header"><div className="header-inner">
      <a className="brand" href="/" onClick={event => navigateSection(event, false)} aria-label="Sperm-Tracker · Universidade Federal de Uberlândia, início">
        <img src={ufuLogo} alt="" width="1079" height="250"/><span>Sperm-Tracker</span>
      </a>
      <span className="header-section">{inLab ? 'Análise de trajetórias' : 'Ciência da Computação'}</span>
      <div className="header-actions">{inLab ? <>
        <a className="project-nav project-nav-lab" href="/" onClick={event => navigateSection(event, false)}>Sobre o TCC</a>
        <button className="secondary-button library-trigger" type="button" ref={libraryTrigger}
          aria-haspopup="dialog" onClick={() => {setPlaying(false); setLibraryOpen(true)}}>
          <LibraryIcon name="library"/> Biblioteca
        </button>
        {canWrite && <button className="secondary-button header-import" type="button" ref={importTrigger}
          aria-label="Importar resultado" aria-haspopup="dialog" onClick={openImport}>
          <LibraryIcon name="plus"/> Importar
        </button>}
      </> : <a className="project-nav" href="/?area=laboratorio" onClick={event => navigateSection(event, true)}>Laboratório</a>}</div>
    </div></header>
    {inLab ? <><div className="portal-layout">
      <RunLibrary videos={videos} selected={videoId} loading={!catalogueReady} error={catalogueError}
        onSelect={selectVideo} onRefresh={refreshCatalogue}/>
    <main id="main-content" tabIndex={-1} data-selected-run={runId}>
      <section className="page-heading">
        <div><div className="title-line"><h1 ref={heading} tabIndex={-1}>{videoId ? `Vídeo ${videoId}` : 'Resultados'}</h1></div>
          {active ? <p className="muted">{videoTime(active.frame_count, active.fps)} s · {active.fps} imagens/s · {integer.format(active.frame_count)} imagens</p>
            : loadingRun && <span className="skeleton-fill skeleton-metadata" aria-hidden="true"/>}</div>
      </section>
      <div className="workspace-navigation"><div className="view-tabs" role="tablist" aria-label="Áreas do vídeo">
        {workspaceTabs.map(([key,label],index) => <button key={key} id={`view-${key}`} role="tab" aria-selected={view === key} aria-controls={`panel-${key}`} tabIndex={view === key ? 0 : -1} onClick={() => changeView(key)} onKeyDown={event => {
          const total = workspaceTabs.length
          const next = event.key === 'ArrowRight' ? workspaceTabs[(index+1)%total][0] : event.key === 'ArrowLeft' ? workspaceTabs[(index+total-1)%total][0] : event.key === 'Home' ? workspaceTabs[0][0] : event.key === 'End' ? workspaceTabs[total-1][0] : null
          if (next) {event.preventDefault(); changeView(next); document.getElementById(`view-${next}`)?.focus()}
        }}>{label}</button>)}
      </div></div>
      {notice && <div className="notice success" role="status"><span>{notice}</span><button aria-label="Dispensar mensagem" onClick={() => setNotice('')}>×</button></div>}
      {!published && <section role="tabpanel" id="panel-simulation" aria-labelledby="view-simulation" hidden={view !== 'simulation'}>
        {simulationInput && canWrite
          ? <Simulation key={videoId} input={simulationInput} visible={view === 'simulation'} onResult={openSimulationResult} onCompleted={refreshCatalogue}/>
          : <div className="lab-panel"><h2>Simulação indisponível</h2><p>{canWrite
            ? 'Para executar o rastreador, este vídeo precisa do original, das detecções e de uma configuração.'
            : 'Esta edição é para consulta. Execute novas simulações no laboratório local.'}</p></div>}
      </section>}
      {localView && loadingRun && (!selectedRun || selectingSimulation) && <div className="run-controls" aria-hidden="true"><span className="skeleton-fill skeleton-execution"/><span className="skeleton-fill skeleton-package"/></div>}
      {localView && selectedRun && !selectingSimulation && <div className="run-controls">
        {videoRuns.length > 1 ? <PortalSelect label="Execução em análise" value={runId} onChange={setRunId}
          options={videoRuns.map(run => ({value:run.id, label:runLabel(run)}))}/>
          : <p className="current-run"><strong>Execução em análise</strong><span>{runLabel(selectedRun)}</span></p>}
        {!published && loadingRun && <span className="skeleton-fill skeleton-package" aria-hidden="true"/>}
        {!published && active && (error ? <div className="run-update" role="alert">{error} <button className="text-button" type="button" onClick={() => setReload(n => n + 1)}>Tentar novamente</button></div>
          : <a className="package-download" href={apiUrl(`/api/runs/${encodeURIComponent(active.id)}/bundle`)} download>Baixar pacote <span aria-hidden="true">↓</span></a>)}
      </div>}
      <section className="results-panel" role="tabpanel" id="panel-results" aria-labelledby="view-results" hidden={view !== 'results'}>
        {view === 'results' && !active && (loadingRun ? <ExecutionSkeleton view="results" evaluated={expectEvaluation}/> : emptyRun)}
        {active && <ExecutionResults key={active.id} detail={active} videoRuns={videoRuns}
          visible={view === 'results'} frame={frame} onSelect={setRunId} onReview={setReview}/>}
      </section>
      {!active && (view === 'viewer' || view === 'method') && <div id={`panel-${view}`} role="tabpanel" aria-labelledby={`view-${view}`}>
        {loadingRun ? <ExecutionSkeleton view={view} evaluated={expectEvaluation}/> : emptyRun}
      </div>}
      {active && <>
        <section className="method-panel execution-content" key={`method-${active.id}`} role="tabpanel" id="panel-method" aria-labelledby="view-method" hidden={view !== 'method'}>
          <Pipeline key={`pipeline-${active.id}`} detail={active} inspect={() => inspect()}/>
          <MethodDiagrams detail={active}/>
          <div className="method-config"><h2>Configuração desta execução</h2><p>IoU {active.tracker.iou_threshold ?? '—'} · tolerância {active.tracker.max_age ?? '—'} imagens sem detecção.</p></div>
        </section>
        <div role="tabpanel" className="execution-content" key={`viewer-${active.id}`} id="panel-viewer" aria-labelledby="view-viewer" hidden={view !== 'viewer'}>
        {returnPosition !== null && <button type="button" className="text-button viewer-return" onClick={() => {
          const position = returnPosition
          setReturnPosition(null); changeView('results', true)
          requestAnimationFrame(() => window.scrollTo({top:position, behavior:'instant'}))
        }}>← Voltar aos resultados</button>}
        {view === 'viewer' && active.metrics && <section className="viewer-metrics" aria-labelledby="viewer-metrics-title">
          <header className="viewer-metrics-heading">
            <h2 id="viewer-metrics-title">Avaliação da execução · VISEM</h2>
            <button type="button" className="text-button" onClick={() => changeView('results', true)}>Ver métricas e fórmulas <Arrow direction="right"/></button>
          </header>
          <dl className="viewer-scores">{viewerScores.map(([metric, caption]) => <div key={metric}>
            <dt>{metric}</dt>
            <dd><strong>{percent(active.metrics?.scores[metric])}</strong><span>{metric === 'MOTA' && (active.metrics?.scores.MOTA ?? 0) < 0 ? 'Mais erros que marcações VISEM' : caption}</span></dd>
          </div>)}</dl>
        </section>}
        <section className="workspace" id="inspection">
          <div className="viewer">
            <div className="viewer-toolbar"><div><h2 tabIndex={-1} ref={viewerHeading}>Vídeo e trajetórias</h2><span className="muted">{active.width} × {active.height} px</span></div><div className="overlay-options"><label><input type="checkbox" checked={boxes} onChange={e => setBoxes(e.target.checked)}/>Caixas</label><label><input type="checkbox" checked={trails} onChange={e => setTrails(e.target.checked)}/>Trilhas</label>{focusedEvent?.gt_box && <label><input type="checkbox" checked={reference} onChange={e => setReference(e.target.checked)}/>Marcação VISEM</label>}</div></div>
            <div className="stage" aria-busy={!playing && active.video_available && !ready && !frameError}>
              {sequence && active.video_available && <VideoPlayback key={active.id} url={videoUrl(active)}
                data={sequence} playing={playing} frame={frame} speed={speed} boxes={boxes} trails={trails} trailLength={trailLength} selected={selected}
                onReady={() => setVideoReady(true)} onFrame={next => {setFrame(next); if (onlyFrame) setOffset(0)}}
                onStop={() => setPlaying(false)} onError={playbackFailure} onSelect={id => {setSelected(id); setSelectedEvent(null)}}/>}
              {!playing && ready && painted?.image && <svg className="frame-image" viewBox={`0 0 ${active.width} ${active.height}`} aria-label={`Imagem ${painted.frame_id} do vídeo original`}>
                <image href={painted.image} width={active.width} height={active.height} />
                {painted.observations.map(o => {
                  const highlighted = selected === o.track_id
                  const color = highlighted ? '#5fe2be' : '#a9ddce'
                  return <g key={o.track_id} opacity={selected === null || highlighted ? 1 : .25}>
                    {trails && (selected === null || highlighted) && o.segments.map((segment, i) => <polyline key={i} points={segment.map(p => p.join(',')).join(' ')} stroke={color} strokeWidth={highlighted ? 1.7 : .7} fill="none" />)}
                    {boxes && <rect x={o.box[0]} y={o.box[1]} width={o.box[2]} height={o.box[3]} fill="transparent" stroke={color} strokeWidth={highlighted ? 1.8 : .8} className="observation-box" aria-hidden="true" onClick={() => {setSelected(o.track_id); setSelectedEvent(null)}} />}
                    {highlighted && <text x={o.box[0]} y={Math.max(12, o.box[1]-4)} fill="#fff" fontSize="11" fontWeight="600" stroke="#152d25" strokeWidth="2.5" paintOrder="stroke">ID {o.track_id}</text>}
                  </g>
                })}
                {reference && focusedEvent?.gt_box && <g aria-label="Marcação VISEM deste caso" pointerEvents="none">
                  <rect x={focusedEvent.gt_box[0]} y={focusedEvent.gt_box[1]} width={focusedEvent.gt_box[2]} height={focusedEvent.gt_box[3]} fill="none" stroke="#ffcb75" strokeWidth="2" strokeDasharray="4 2"/>
                  <text x={focusedEvent.gt_box[0]} y={Math.min(active.height-3, focusedEvent.gt_box[1]+focusedEvent.gt_box[3]+12)} fill="#ffcb75" fontSize="10" stroke="#231e16" strokeWidth="2" paintOrder="stroke">VISEM</text>
                </g>}
              </svg>}
              {!playing && !ready && active.video_available && !frameError && <FrameSkeleton/>}
              {!playing && !loadingFrame && (frameError || !active.video_available) && <div className="stage-message" role="status">{frameError || active.video_error || 'Vídeo original indisponível. As métricas e trajetórias continuam disponíveis.'}<button onClick={() => setReload(n => n+1)}>Tentar novamente</button></div>}
              {selected !== null && ready && <div className="selection-chip">ID {selected}<button aria-label="Limpar seleção" onClick={() => {setSelected(null); setSelectedEvent(null)}}>×</button></div>}
            </div>
            <div className="playback-controls"><button className="play-button" aria-label={playing ? 'Pausar vídeo' : 'Reproduzir vídeo'} disabled={!videoReady || !ready || !!playbackError} onClick={() => {
              if (playing) setPlaying(false)
              else {if (frame === active.frame_count-1) setFrame(0); setSelectedEvent(null); setPainted(null); setPlaying(true)}
            }}><span aria-hidden="true">{playing ? 'Ⅱ' : '▶'}</span>{playing ? 'Pausar' : frame === active.frame_count-1 ? 'Reproduzir do início' : 'Reproduzir'}</button>
              <PortalSelect label="Velocidade" accessibleLabel="Velocidade de reprodução"
                options={playbackSpeeds} value={String(speed)} onChange={value => setSpeed(Number(value))}/>
              <PortalSelect label="Trilha" accessibleLabel="Histórico da trilha"
                options={trailLengths} value={trailLength} onChange={setTrailLength}/>
            </div>
            {playbackError && <p className="playback-notice" role="status">{playbackError}</p>}
            {!videoReady && !playbackError && active.video_available && <p className="playback-notice" role="status">Preparando reprodução… A navegação pelas imagens está disponível.</p>}
            <div className="frame-controls"><button className="icon-button" aria-label="Imagem anterior" disabled={frame === 0} onClick={() => chooseFrame(frame-1)}><Arrow direction="left"/></button><label className="frame-number">Imagem<input aria-label="Número da imagem" type="number" min="0" max={active.frame_count-1} value={frame} onChange={e => { const n = Number(e.target.value); if (Number.isInteger(n)) chooseFrame(Math.max(0, Math.min(active.frame_count-1,n))) }}/><span>/ {active.frame_count-1}</span></label><button className="icon-button" aria-label="Próxima imagem" disabled={frame >= active.frame_count-1} onClick={() => chooseFrame(frame+1)}><Arrow direction="right"/></button><span className="frame-time">{videoTime(frame,active.fps)} s</span></div>
            <label className="timeline-field" htmlFor="frame-timeline">Percorrer imagens do vídeo</label>
            <input id="frame-timeline" className="timeline" type="range" min="0" max={active.frame_count-1} value={frame} onChange={e => chooseFrame(Number(e.target.value))}/>
            <div className="viewer-caption"><span>{ready ? `${observations?.length ?? 0} posições nesta imagem` : 'Inspeção por imagem'}</span><span>{selected !== null && ready && !present ? `ID ${selected} sem posição nesta imagem` : trailLength === 'all' ? 'Caminho de cada ID até esta imagem; interrupções não são ligadas' : `Últimas 50 posições · ≈ ${(50/active.fps).toLocaleString('pt-BR', {maximumFractionDigits:2})} s sem interrupções`}</span></div>
            {ready && frameCounts && tab === 'events' && <div className="frame-counts"><span>Diferenças nesta imagem</span>{Object.entries(shortEventNames).map(([key,name]) => <span key={key} title={eventNames[key]}>{name} <b>{frameCounts[key as keyof typeof frameCounts]}</b></span>)}</div>}
          </div>
          <aside className="inspector" aria-label="Inspector de trajetórias e eventos">
            <div className="tabs" role="tablist" aria-label="Dados da execução" onKeyDown={event => {
              if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return
              event.preventDefault()
              const next = event.key === 'Home' ? 'tracks' : event.key === 'End' || tab === 'tracks' ? 'events' : 'tracks'
              if (next === 'tracks') setSelectedEvent(null)
              setTab(next)
              document.getElementById(`inspector-${next}`)?.focus()
            }}><button id="inspector-tracks" role="tab" aria-selected={tab === 'tracks'} tabIndex={tab === 'tracks' ? 0 : -1} aria-controls="inspector-content" onClick={() => {setTab('tracks'); setSelectedEvent(null)}}>Trajetórias <span>{active.track_count}</span></button><button id="inspector-events" ref={comparisonTab} role="tab" aria-selected={tab === 'events'} tabIndex={tab === 'events' ? 0 : -1} aria-controls="inspector-content" onClick={() => setTab('events')}>Comparação</button></div>
            <div role="tabpanel" id="inspector-content" aria-labelledby={`inspector-${tab === 'events' ? 'events' : 'tracks'}`}>
            {tab === 'tracks' ? <>
              <div className="inspector-filter"><label className="track-search-label" htmlFor="track-search">Buscar ID</label><input id="track-search" type="search" value={search} onChange={e => setSearch(e.target.value)}/></div>
              <div className="list-heading"><span>ID</span><span>Trecho (s)</span><span>Imagens</span></div>
              <div className="data-list">{visibleTracks.map(track => <button className={`track-row ${selected === track.track_id ? 'selected' : ''}`} key={track.track_id} aria-label={`Selecionar trajetória ${track.track_id}`} aria-pressed={selected === track.track_id} onClick={() => chooseTrack(track)}><strong><i className="track-dot" />{track.track_id}</strong><span>{videoTime(track.first_frame,active.fps)}–{videoTime(track.last_frame,active.fps)}</span><span>{integer.format(track.observations)}</span></button>)}{!visibleTracks.length && <p className="empty-list">Nenhuma trajetória encontrada.</p>}</div>
              <div className="inspector-foot">{selectedTrack ? <><strong>ID {selectedTrack.track_id}</strong><span>{selectedTrack.missing_frames} imagens sem posição registrada neste trecho</span><button className="text-button" onClick={() => chooseFrame(selectedTrack.first_frame)}>Ir ao início da trajetória →</button></> : <p>Uma trajetória liga posições pelo mesmo ID. A seleção destaca o caminho da trajetória.</p>}</div>
            </> : <>
              <div className="inspector-filter">
                <PortalSelect label="Tipo de diferença" options={eventOptions} value={eventType}
                  onChange={value => {setEventType(value); setOffset(0); setSelectedEvent(null)}}/>
                {active.metrics && <label className="frame-event-filter"><input type="checkbox" checked={onlyFrame} onChange={e => {setOnlyFrame(e.target.checked); setOffset(0); setSelectedEvent(null)}}/>Somente desta imagem <span>{frame}</span></label>}
              </div>
              {focusedEvent && <EventDetail event={focusedEvent} fps={active.fps}/>}
              {active.metrics && <details className="inspector-totals"><summary>Totais de todo o vídeo</summary><div className="event-totals">{['FP','FN','IDSW','Frag'].map(key => <span key={key} title={eventNames[key]}>{shortEventNames[key]}<strong>{integer.format(active.metrics!.counts[key])}</strong></span>)}</div></details>}
              <div className="data-list events-list">{playing ? <p className="empty-list">A inspeção das diferenças fica disponível com o vídeo pausado.</p> : eventError ? <p className="empty-list" role="alert">{eventError}</p> : !active.metrics ? <p className="empty-list">A comparação estará disponível após a avaliação.</p> : !events ? <p className="empty-list" role="status">Carregando diferenças…</p> : events.items.map((event,i) => <button className={`event-row ${focusedEvent === event ? 'selected' : ''}`} key={`${offset}-${i}`} aria-label={`Ver imagem ${event.frame_id}: ${eventNames[event.event]}`} onClick={() => chooseEvent(event)}><span><strong>{eventNames[event.event]}</strong><small>{videoTime(event.frame_id,active.fps)} s · imagem {event.frame_id}{event.track_id !== null ? ` · ID ${event.track_id}` : ''}</small></span><Arrow direction="right"/></button>)}{events && !events.items.length && <p className="empty-list">Nenhuma diferença neste filtro.</p>}</div>
              {events && <div className="event-pagination"><span>{events.total ? `${offset+1}–${Math.min(offset+40,events.total)}` : '0'} de {integer.format(events.total)}</span><button className="icon-button" aria-label="Página anterior de eventos" disabled={offset === 0} onClick={() => setOffset(n => Math.max(0,n-40))}><Arrow direction="left"/></button><button className="icon-button" aria-label="Próxima página de eventos" disabled={offset+40 >= events.total} onClick={() => setOffset(n => n+40)}><Arrow direction="right"/></button></div>}
            </>}</div>
          </aside>
        </section>
        <footer className="experiment-foot"><span>{published
          ? <a href="https://zenodo.org/records/7293726">Vídeo original do VISEM-Tracking · CC BY 4.0</a>
          : 'O mesmo espermatozoide pode gerar mais de uma trajetória quando seu ID é perdido.'}</span><details><summary>Configuração do rastreamento</summary><p>IoU {active.tracker.iou_threshold ?? '—'} · tolerância {active.tracker.max_age ?? '—'} imagens</p></details></footer>
        </div>
      </>}
    </main>
    </div>
    {libraryOpen && <RunLibrary videos={videos} selected={videoId} loading={!catalogueReady} error={catalogueError}
      onSelect={selectVideo} onRefresh={refreshCatalogue} onClose={closeLibrary}/>}
    {importing && <ImportDialog close={closeImport} imported={imported}/>}
    {review && active && <ReviewDialog detail={active} target={review} close={() => setReview(null)} inspect={() => inspectReview(review)}/>}
    </> : <Home openLab={event => navigateSection(event, true)}/>}
  </>
}
