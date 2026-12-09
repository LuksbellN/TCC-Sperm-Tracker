import DetectorComparison from './DetectorComparison'
import MetricSummary from './MetricSummary'
import RunComparison from './RunComparison'
import { ErrorTimeline, Results } from './results'
import type { Detail, Run } from './results'
import type { ReviewTarget } from './ReviewDialog'
import { apiUrl } from './api'

const downloadLabels: Record<string, string> = {
  'tracks.csv': 'Trajetórias CSV', 'metrics.json': 'Métricas JSON',
  'events.csv': 'Eventos CSV', 'matches.csv': 'Pareamentos CSV',
}

export default function ExecutionResults({ detail, videoRuns, visible, frame, onSelect, onReview }: {
  detail: Detail; videoRuns: Run[]; visible: boolean; frame: number;
  onSelect: (id: string) => void; onReview: (target: ReviewTarget) => void;
}) {
  return <div className="execution-content">
    {visible && <DetectorComparison active={detail} runs={videoRuns} onSelect={onSelect}/>}
    <RunComparison active={detail} runs={videoRuns} visible={visible}/>
    {visible && <MetricSummary detail={detail}/>}
    <Results detail={detail} filter={type => onReview({type})}/>
    {visible && <ErrorTimeline rows={detail.timeline} frame={frame} fps={detail.fps} navigate={next => onReview({frame:next})}/>}
    {detail.downloads.length > 0 && <details className="export-details">
      <summary>Arquivos e identificação da execução</summary>
      <p className="execution-id">ID da execução <code>{detail.id}</code></p>
      <div className="downloads">{detail.downloads.map(name => <a key={name}
        href={apiUrl(`/api/runs/${encodeURIComponent(detail.id)}/downloads/${name}`)} download>
        {downloadLabels[name] ?? name}<span aria-hidden="true"> ↓</span>
      </a>)}</div>
    </details>}
  </div>
}
