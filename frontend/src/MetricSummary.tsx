import type { ReactNode } from 'react'
import type { Detail } from './results'
import { integer, percent } from './results'

function Fraction({ numerator, denominator }: { numerator: string; denominator: string }) {
  return <span className="metric-fraction"><span>{numerator}</span><span>{denominator}</span></span>
}

function Formula({ label, children }: { label: string; children: ReactNode }) {
  return <div className="metric-formula" role="math" aria-label={label}><div aria-hidden="true">{children}</div></div>
}

export default function MetricSummary({ detail }: { detail: Detail }) {
  const metrics = detail.metrics
  const negativeMota = metrics && metrics.scores.MOTA < 0
  const trackingErrors = metrics ? metrics.counts.FN + metrics.counts.FP + metrics.counts.IDSW : 0
  return <section className="metrics metric-summary" aria-label="Resumo da execução">
    <div className="metric-grid">
      <div className="metric metric-explained" role="group" aria-label="MOTA">
        <h3>MOTA</h3>
        <strong>{percent(detail.metrics?.scores.MOTA)}</strong>
        <small className="metric-caption">{negativeMota ? 'Mais erros que marcações VISEM' : 'Detecções e trocas de ID'}</small>
        <details className="metric-explanation"><summary>Fórmula</summary><div className="metric-explanation-body">
        <Formula label="MOTA = (1 − (FN + FP + IDSW) / GT) × 100%">
          <span>MOTA = (1 − </span><Fraction numerator="FN + FP + IDSW" denominator="GT"/><span>) × 100%</span>
        </Formula>
        <p className="metric-purpose">Resume posições faltantes, detecções sem correspondência e trocas de ID na comparação com VISEM.</p>
        <dl className="metric-terms">
          <div><dt>FN</dt><dd>Posições do VISEM sem detecção correspondente.</dd></div>
          <div><dt>FP</dt><dd>Detecções sem marcação correspondente no VISEM.</dd></div>
          <div><dt>IDSW</dt><dd>Trocas de ID durante o acompanhamento.</dd></div>
          <div><dt>GT</dt><dd>Total de posições da referência, somadas nas imagens.</dd></div>
        </dl>
        {negativeMota && <p>Nesta execução, foram {integer.format(trackingErrors)} erros somados e {integer.format(metrics.reference_observations)} marcações VISEM.</p>}
        <p className="metric-range">100% indica ausência desses erros. Quando a soma ultrapassa o número de marcações, o MOTA fica abaixo de zero.</p>
        </div></details>
      </div>
      <div className="metric metric-explained" role="group" aria-label="IDF1">
        <h3>IDF1</h3>
        <strong>{percent(detail.metrics?.scores.IDF1)}</strong>
        <small className="metric-caption">Continuidade dos IDs</small>
        <details className="metric-explanation"><summary>Fórmula</summary><div className="metric-explanation-body">
        <Formula label="IDF1 = (2 × IDTP) / (2 × IDTP + IDFP + IDFN) × 100%">
          <span>IDF1 = </span><Fraction numerator="2 × IDTP" denominator="2 × IDTP + IDFP + IDFN"/><span> × 100%</span>
        </Formula>
        <p className="metric-purpose">Avalia se as posições do mesmo indivíduo permanecem ligadas ao mesmo ID ao longo do vídeo.</p>
        <dl className="metric-terms">
          <div><dt>IDTP</dt><dd>Registros com identidade correspondente.</dd></div>
          <div><dt>IDFP</dt><dd>Registros da saída sem correspondência de identidade.</dd></div>
          <div><dt>IDFN</dt><dd>Registros do VISEM sem correspondência de identidade.</dd></div>
        </dl>
        <p className="metric-range">De 0 a 100%. Usa associação global entre trajetórias; essas contagens são próprias da métrica.</p>
        </div></details>
      </div>
      <div className="metric metric-explained accent" role="group" aria-label="HOTA">
        <h3>HOTA</h3>
        <strong>{percent(detail.metrics?.scores.HOTA)}</strong>
        <small className="metric-caption">Detecção e associação</small>
        <details className="metric-explanation"><summary>Fórmula</summary><div className="metric-explanation-body">
        <Formula label="HOTA = média, entre os limiares α, de √(DetAα × AssAα) × 100%">
          <span>HOTA = média<sub>α</sub> </span><span>√(DetA<sub>α</sub> × AssA<sub>α</sub>)</span><span> × 100%</span>
        </Formula>
        <p className="metric-purpose">Equilibra a correspondência das posições e a continuidade das identidades. Um resultado alto exige bom desempenho nas duas partes.</p>
        <dl className="metric-terms">
          <div><dt>DetA</dt><dd>Qualidade da correspondência das detecções.</dd></div>
          <div><dt>AssA</dt><dd>Qualidade das associações de identidade ao longo do vídeo.</dd></div>
          <div><dt>α</dt><dd>Limiar de IoU: de 0,05 a 0,95, em passos de 0,05.</dd></div>
        </dl>
        <p className="metric-range">De 0 a 100%. Calcula a raiz em cada um dos 19 limiares e depois tira a média.</p>
        </div></details>
      </div>
    </div>
    <p className="metric-reading">Percentuais medidos em relação à referência VISEM. Valores maiores indicam melhor desempenho na métrica.</p>
    <div className="metric-counts">
      <div><span>Registros com ID</span><strong>{integer.format(detail.observations)}</strong><small>Posições somadas em todas as imagens.</small></div>
      <div><span>Trajetórias criadas</span><strong>{integer.format(detail.track_count)}</strong><small>Sequências de posições ligadas pelo mesmo ID.</small></div>
    </div>
  </section>
}
