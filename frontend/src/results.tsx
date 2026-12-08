import { useState } from 'react'

export type Run = { id: string; video_id: string; status: string; created_at?: string; video_available?: boolean;
  tracker?: { max_age?: number; iou_threshold?: number; min_hits?: number }; comparison_group?: string;
  detectors?: string[]; detector_comparison_group?: string }
const detectorNames: Record<string, string> = {
  blobs: 'Blobs', yolo: 'YOLO', faster_rcnn: 'Faster R-CNN', 'faster-rcnn': 'Faster R-CNN',
  watershed: 'Watershed', limiarizacao: 'Limiarização',
}
export function detectorLabel(run: Run) {
  return run.detectors?.map(name => detectorNames[name.toLowerCase()] ?? name).join(' + ') ?? ''
}
export function runLabel(run: Run) {
  const age = run.tracker?.max_age
  const iou = run.tracker?.iou_threshold
  const state = run.status === 'evaluated' ? 'Avaliada' : 'Sem avaliação'
  const detector = detectorLabel(run)
  const configuration = age === undefined || iou === undefined ? `${state} · ${run.id}`
    : `Memória ${age} · IoU ${iou.toLocaleString('pt-BR', {minimumFractionDigits:2, maximumFractionDigits:4})} · ${state}`
  return detector ? `${detector} · ${configuration}` : configuration
}
export type Track = { track_id: number; first_frame: number; last_frame: number; observations: number; missing_frames: number }
export type Metrics = { scores: Record<string, number>; counts: Record<string, number>;
  reference_observations: number; reference_identities: number; thresholds: { clear_iou_threshold: number; identity_iou_threshold: number } }
export type TimelineRow = { frame_id: number; FP: number; FN: number; IDSW: number; Frag: number }
export type Detail = Run & { width: number; height: number; fps: number; frame_count: number; observations: number;
  input_detections: number | null; timeline: TimelineRow[] | null;
  track_count: number; tracks: Track[]; metrics: Metrics | null; video_available: boolean; video_error?: string | null;
  downloads: string[]; tracker: { iou_threshold?: number; max_age?: number } }
export type EventRow = { event: string; frame_id: number; track_id: number | null; gt_id: string | null;
  previous_track_id: number | null; iou: number | null; gt_box: number[] | null; track_box: number[] | null }
export const integer = new Intl.NumberFormat('pt-BR')
export const percent = (value: number | undefined) => value === undefined ? '—' :
  `${(value * 100).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%`
export const eventNames: Record<string, string> = { FP: 'Sem marcação no VISEM', FN: 'Faltou uma detecção', IDSW: 'Mudou de ID', Frag: 'Voltou após interrupção' }
export const shortEventNames: Record<string, string> = {FP:'Sem referência',FN:'Faltantes',IDSW:'Trocas de ID',Frag:'Retomadas'}
export const videoTime = (frame: number, fps: number) => (frame/fps).toLocaleString('pt-BR', {minimumFractionDigits:2,maximumFractionDigits:2})
const eventHelp: Record<string, string> = {
  FP: 'A saída tem uma detecção sem marcação correspondente no VISEM, nesta imagem.',
  FN: 'O VISEM marcou uma posição; a saída não tem uma detecção correspondente nesta imagem.',
  IDSW: 'Uma trajetória do VISEM foi ligada a outro ID do rastreador.',
  Frag: 'Uma trajetória do VISEM ficou sem detecção correspondente e voltou a ser acompanhada.',
}

export function Pipeline({ detail, inspect }: { detail: Detail; inspect: () => void }) {
  const [step, setStep] = useState(detail.metrics ? 2 : 1)
  const stages = [
    { name: 'Entrada', owner: 'Detecção', status: 'Validada',
      process: 'O detector localiza os espermatozoides em cada imagem. A entrada é padronizada e validada.',
      output: `${detail.input_detections === null ? 'Contagem indisponível' : `${integer.format(detail.input_detections)} posições detectadas`} · ${integer.format(detail.frame_count)} imagens`,
      file: 'detections.csv + frames.csv' },
    { name: 'Rastreamento', owner: 'SORT', status: 'Concluído',
      process: 'O rastreador segue o SORT: Kalman prevê o movimento, IoU compara caixas e a atribuição um para um mantém ou cria IDs.',
      output: `${integer.format(detail.observations)} registros com ID · ${integer.format(detail.track_count)} trajetórias criadas`, file: 'tracks.csv' },
    { name: 'Avaliação', owner: 'Referência VISEM', status: detail.metrics ? 'Concluída' : 'Pendente',
      process: detail.metrics ? 'As trajetórias geradas são comparadas com as marcações de referência VISEM, imagem por imagem.' : 'A comparação com as marcações do VISEM ainda precisa ser calculada.',
      output: detail.metrics ? 'Posições e identidades comparadas · MOTA, IDF1 e HOTA' : 'Comparação ainda indisponível', file: 'metrics.json + events.csv' },
    { name: 'Inspeção', owner: 'Portal', status: detail.video_available ? 'Disponível' : 'Vídeo indisponível',
      process: 'O vídeo exibe as trajetórias e permite localizar as diferenças da avaliação.',
      output: 'Play/pause · histórico de trilhas · inspeção de trajetória e evento', file: 'Painel web' },
  ]
  const current = stages[step]
  return <section className="pipeline" aria-label="Etapas da execução">
    <div className="section-heading"><h2>Da detecção ao resultado</h2><span>Estado desta execução</span></div>
    <div className="pipeline-steps">{stages.map((stage, i) => <button key={stage.name} aria-label={`${i+1}. ${stage.name}: ${stage.status}`}
      aria-pressed={step === i} onClick={() => setStep(i)}>
      <span className="step-number">{i+1}</span><span className="step-title">{stage.name}<small>{stage.owner} · {stage.status}</small></span><span className="step-arrow" aria-hidden="true">→</span>
    </button>)}</div>
    <div className="step-explanation"><div><span className="step-owner">{current.owner}</span><p>{current.process}</p></div>
      <div className="step-output"><span>Resultado desta etapa</span><strong>{current.output}</strong><details className="stage-files"><summary>Arquivos e método</summary><small>{current.file}{step === 1 ? ' · Kalman, IoU e associação entre imagens' : step === 2 ? ' · TrackEval; VISEM usado somente na avaliação' : ''}</small></details>
        {step === 3 && <button type="button" className="text-button" onClick={inspect}>Abrir visualização →</button>}</div></div>
  </section>
}

export function Results({ detail, filter }: { detail: Detail; filter: (event: string) => void }) {
  const metrics = detail.metrics
  if (!metrics) return <div className="evaluation-pending"><strong>A comparação com VISEM está pendente nesta execução.</strong><p>O vídeo e as trajetórias estão disponíveis para inspeção. As métricas aparecem após calcular a comparação.</p></div>
  const counts = metrics.counts
  const scale = Math.max(metrics.reference_observations, detail.observations, 1)
  return <section className="results-analysis" aria-label="Interpretação dos resultados">
    <div className="reading-guide"><h2>O que os totais representam?</h2><p>Uma imagem do vídeo é um <b>quadro</b>. Cada caixa registra uma posição nessa imagem. Uma <b>trajetória</b> liga essas posições pelo mesmo ID.</p><p className="counting-example">Exemplo: <b>Mesmo espermatozoide em 10 imagens = 10 registros</b>. Com o ID mantido, esses registros formam uma trajetória.</p></div>
    <div className="comparison">
      <div className="section-heading"><h2>VISEM e resultado do rastreamento</h2><span>Posições somadas em todas as imagens</span></div>
      <p className="comparison-intro">A comparação usa a saída do rastreador e as marcações de referência VISEM para as mesmas imagens.</p>
      <div className="comparison-row"><div><span>VISEM · marcações de referência</span><strong>{integer.format(metrics.reference_observations)} <small>registros</small></strong></div>
        <div className="comparison-bar" role="img" aria-label={`VISEM: ${counts.TP} posições coincidiram; ${counts.FN} ficou sem detecção`}>
          <i style={{width: `${counts.TP/scale*100}%`}}/><i className="unpaired" style={{width: `${counts.FN/scale*100}%`}}/>
        </div><p><b>{integer.format(counts.TP)}</b> coincidiram · <button className="comparison-case" onClick={() => filter('FN')} aria-label="Ver detecções que faltaram"><b>{integer.format(counts.FN)}</b> faltaram →</button></p></div>
      <div className="comparison-row"><div><span>Saída do rastreador</span><strong>{integer.format(detail.observations)} <small>registros</small></strong></div>
        <div className="comparison-bar" role="img" aria-label={`Rastreamento: ${counts.TP} posições coincidiram; ${counts.FP} ficou sem marcação no VISEM`}>
          <i style={{width: `${counts.TP/scale*100}%`}}/><i className="unpaired" style={{width: `${counts.FP/scale*100}%`}}/>
        </div><p><b>{integer.format(counts.TP)}</b> coincidiram · <button className="comparison-case" onClick={() => filter('FP')} aria-label="Ver detecções sem marcação no VISEM"><b>{integer.format(counts.FP)}</b> sem marcação no VISEM →</button></p></div>
      <p className="comparison-note">Em azul, posições que coincidiram. Em hachurado, posições sem correspondência. Selecione um total para revisar os casos.</p>
      {detail.input_detections !== null && detail.input_detections !== detail.observations && <p className="comparison-note">O detector registrou {integer.format(detail.input_detections)} posições. O rastreador publicou {integer.format(detail.observations)}.</p>}
    </div>
    <div className="error-summary"><div className="section-heading"><h2>Acompanhamento durante o vídeo</h2></div>
      <p className="comparison-intro">A avaliação também verifica se a trajetória mantém o mesmo ID ao longo das imagens.</p>
      <div className="continuity-cases">{['IDSW','Frag'].map(key => <button key={key} onClick={() => filter(key)} aria-label={key === 'IDSW' ? 'Ver trocas de identidade' : 'Ver retomadas após interrupção'}>
        <span>{eventNames[key]}</span><strong>{integer.format(counts[key])}</strong><p>{eventHelp[key]}</p>
      </button>)}</div><p className="comparison-note">São ocorrências ao longo do vídeo. O mesmo espermatozoide pode aparecer em vários registros e gerar mais de uma trajetória.</p>
    </div>
    <details className="metric-help"><summary>Termos e critérios da comparação</summary><div>
      <p><strong>Observação:</strong> um registro de posição em uma imagem. Os totais somam todas as imagens; um indivíduo pode contribuir várias vezes.</p>
      <p><strong>Falso negativo (FN):</strong> posição marcada no VISEM sem detecção correspondente na saída.</p>
      <p><strong>Falso positivo (FP):</strong> detecção da saída sem marcação correspondente no VISEM. A comparação usa as marcações existentes, sem concluir que todo caso é um objeto inexistente.</p>
      <p><strong>Troca de ID (IDSW) e fragmentação (Frag):</strong> mudança da associação e retomada após interrupção. Podem acontecer em posições correspondentes; não são registros adicionais.</p>
      <p>As barras e diferenças usam CLEAR, com sobreposição IoU ≥ {metrics.thresholds.clear_iou_threshold.toLocaleString('pt-BR')}. VISEM tem {metrics.reference_identities} IDs; o rastreamento criou {detail.track_count} trajetórias. Esses totais não contam indivíduos distintos.</p>
    </div></details>
    <details className="metric-help"><summary>Como ler as métricas</summary><div>
      <p><strong>MOTA</strong> resume detecções que faltaram, detecções sem referência e trocas de ID. MOTA pode ser negativa; não representa a porcentagem de indivíduos encontrados.</p>
      <p><strong>IDF1</strong> mede quanto o sistema preserva a identidade ao longo do vídeo. Usa uma associação global entre trajetórias e IoU ≥ {metrics.thresholds.identity_iou_threshold.toLocaleString('pt-BR')} nesta avaliação.</p>
      <p><strong>HOTA</strong> combina encontrar posições e associá-las corretamente ao longo do vídeo, em 19 limiares de IoU. Componentes médios: DetA {percent(metrics.scores.DetA)} · AssA {percent(metrics.scores.AssA)}.</p>
      <p>Os eventos e barras usam o pareamento CLEAR. IDF1 e HOTA têm seus próprios pareamentos. Estes números descrevem a execução selecionada.</p>
    </div></details>
  </section>
}

export function ErrorTimeline({ rows, frame, fps, navigate }: { rows: TimelineRow[] | null; frame: number; fps: number; navigate: (frame: number) => void }) {
  const [hover, setHover] = useState<number | null>(null)
  if (!rows?.length) return null
  const size = Math.ceil(rows.length/60)
  const bins = []
  for (let i = 0; i < rows.length; i += size) {
    const slice = rows.slice(i, i+size)
    const peak = slice.reduce((best, r) => r.FP+r.FN > best.FP+best.FN ? r : best)
    bins.push({first: slice[0].frame_id, last: slice[slice.length-1].frame_id, peak: peak.frame_id,
      FP: slice.reduce((sum,r) => sum+r.FP,0), FN: slice.reduce((sum,r) => sum+r.FN,0)})
  }
  const max = Math.max(1, ...bins.map(b => b.FP+b.FN))
  const activeBin = bins.findIndex(b => frame >= b.first && frame <= b.last)
  const shown = bins[hover ?? activeBin] ?? bins[0]
  const hotspots = [...bins].filter(bin => bin.FP + bin.FN > 0)
    .sort((a, b) => (b.FP+b.FN) - (a.FP+a.FN) || a.first - b.first).slice(0, 3)
  return <section className="error-timeline" aria-label="Diferenças ao longo do vídeo">
    <div className="section-heading"><h2>Momentos para revisar</h2><span><i className="legend-fp"/> Sem referência <i className="legend-fn"/> Faltantes</span></div>
    <div className="error-plot" onMouseLeave={() => setHover(null)}>{bins.map((bin,i) => <button key={bin.first}
      aria-label={`Imagens ${bin.first}–${bin.last}: ${bin.FP} sem referência, ${bin.FN} faltantes. Ver imagem ${bin.peak}`}
      title={`${videoTime(bin.first,fps)}–${videoTime(bin.last,fps)} s · ${bin.FP} sem referência · ${bin.FN} faltantes · imagem ${bin.peak}`}
      aria-pressed={i === activeBin} onMouseEnter={() => setHover(i)} onFocus={() => setHover(i)} onBlur={() => setHover(null)} onClick={() => navigate(bin.peak)}>
      <span className="plot-stack" style={{height: `${(bin.FP+bin.FN)/max*100}%`}}>
        <i className="plot-fn" style={{flex: bin.FN}}/><i className="plot-fp" style={{flex: bin.FP}}/>
      </span>
    </button>)}</div>
    <div className="plot-axis"><span>0 s</span><span>{shown ? `${videoTime(shown.first,fps)}–${videoTime(shown.last,fps)} s: ${integer.format(shown.FP+shown.FN)} diferenças · ver imagem ${shown.peak}` : ''}</span><span>{videoTime(rows.length-1,fps)} s</span></div>
    {hotspots.length > 0 && <div className="timeline-shortcuts">
      <h3>Trechos com mais diferenças</h3>
      <ul>{hotspots.map(bin => <li key={bin.first}>
        <button type="button" onClick={() => navigate(bin.peak)}>
          <span><strong>{videoTime(bin.first, fps)}–{videoTime(bin.last, fps)} s</strong><small>{integer.format(bin.FP + bin.FN)} diferenças</small></span>
          <span>Ver imagem {integer.format(bin.peak)} <span aria-hidden="true">→</span></span>
        </button>
      </li>)}</ul>
    </div>}
    <p className="comparison-note">Selecione um trecho para ver a prévia da imagem com mais diferenças.</p>
  </section>
}

export function EventDetail({ event, fps }: { event: EventRow; fps: number }) {
  const explanation = event.event === 'IDSW' ? `A mesma trajetória VISEM passou do ID ${event.previous_track_id} para o ID ${event.track_id}.` :
    event.event === 'Frag' ? `A trajetória VISEM voltou a ser acompanhada pelo ID ${event.track_id}.` : eventHelp[event.event]
  return <div className="event-detail" aria-label="Detalhes do evento selecionado">
    <span>{videoTime(event.frame_id,fps)} s · imagem {event.frame_id} · {eventNames[event.event]}</span><strong>{explanation}</strong>
    <div className="overlay-legend"><span><i/> Detecção com ID</span>{event.gt_box && <span><i className="reference-key"/> Marcação VISEM</span>}</div>
    <details className="event-technical"><summary>Dados técnicos deste caso</summary><p>Referência VISEM: {event.gt_id ?? '—'} · ID do rastreador: {event.track_id ?? '—'}</p>{event.iou !== null && <p>Sobreposição IoU: {event.iou.toLocaleString('pt-BR', {maximumFractionDigits:3})}</p>}<p>Tipo no relatório: {event.event}</p></details>
  </div>
}
