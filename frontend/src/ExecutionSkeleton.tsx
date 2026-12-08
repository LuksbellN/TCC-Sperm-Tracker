const metricNames = ['MOTA', 'IDF1', 'HOTA']

export function FrameSkeleton({ label = 'Carregando imagem…' }: { label?: string }) {
  return <div className="frame-skeleton" role="status">
    <span className="frame-skeleton-indicator" aria-hidden="true"/>{label}
  </div>
}

export function MetricSkeleton({ count = 3 }: { count?: number }) {
  return <div className="skeleton-metrics" aria-hidden="true">
    {Array.from({length:count}, (_, index) => <div key={index}>
      <span className="skeleton-fill skeleton-short"/>
      <span className="skeleton-fill skeleton-value"/>
    </div>)}
  </div>
}

export default function ExecutionSkeleton({ view, evaluated }: { view: 'viewer' | 'results' | 'method'; evaluated: boolean }) {
  if (view === 'viewer') return <div className="execution-skeleton">
    {evaluated && <div className="viewer-metrics" aria-hidden="true">
      <div className="viewer-metrics-heading skeleton-metric-heading"><span className="skeleton-fill skeleton-heading"/></div>
      <div className="viewer-scores">{metricNames.map(name => <div key={name}>
        <span className="skeleton-caption">{name}</span>
        <span className="skeleton-fill skeleton-value"/>
        <span className="skeleton-fill skeleton-description"/>
      </div>)}</div>
    </div>}
    <div className="workspace">
      <div className="viewer">
        <div className="viewer-toolbar" aria-hidden="true"><span className="skeleton-fill skeleton-heading"/><span className="skeleton-fill skeleton-short"/></div>
        <div className="stage"><FrameSkeleton label="Carregando execução…"/></div>
        <div className="playback-controls skeleton-controls" aria-hidden="true">
          <span className="skeleton-fill skeleton-control"/><span className="skeleton-fill skeleton-control"/><span className="skeleton-fill skeleton-control"/>
        </div>
        <span className="skeleton-fill skeleton-timeline" aria-hidden="true"/>
      </div>
      <div className="inspector" aria-hidden="true">
        <div className="tabs skeleton-inspector-tabs"><span className="skeleton-fill skeleton-short"/><span className="skeleton-fill skeleton-short"/></div>
        <div className="inspector-filter"><span className="skeleton-fill skeleton-search"/></div>
        <div className="data-list skeleton-list">{Array.from({length:6}, (_, row) => <div key={row}>
          <span className="skeleton-fill"/><span className="skeleton-fill"/><span className="skeleton-fill"/>
        </div>)}</div>
      </div>
    </div>
  </div>

  return <div className="execution-skeleton">
    <span className="sr-only" role="status">Carregando {view === 'results' ? 'resultado' : 'método'} da execução…</span>
    {view === 'results' && evaluated && <div className="execution-skeleton-panels" aria-hidden="true">
      {[0,1].map(panel => <div className="lab-panel skeleton-summary" key={panel}>
        <span className="skeleton-fill skeleton-heading"/><span className="skeleton-fill skeleton-paragraph"/>
      </div>)}
    </div>}
    {view === 'results' ? <MetricSkeleton count={evaluated ? 3 : 2}/> : <div className="lab-panel skeleton-summary" aria-hidden="true">
      <span className="skeleton-fill skeleton-heading"/><span className="skeleton-fill skeleton-paragraph"/>
      <MetricSkeleton count={4}/>
    </div>}
  </div>
}
