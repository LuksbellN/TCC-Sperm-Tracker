import type { ReactNode } from 'react'
import type { Detail } from './results'

function Node({ owner, title, children }: { owner?: string; title: string; children: ReactNode }) {
  return <div className="method-node">{owner && <span className="method-owner">{owner}</span>}<strong>{title}</strong><div>{children}</div></div>
}

function Arrow() { return <span className="method-arrow" aria-hidden="true">↓</span> }

const decimal = (value: number | undefined) => value === undefined ? '—' : value.toLocaleString('pt-BR')

export default function MethodDiagrams({ detail }: { detail: Detail }) {
  const clear = detail.metrics?.thresholds.clear_iou_threshold
  const identity = detail.metrics?.thresholds.identity_iou_threshold
  return <details className="method-overview">
    <summary>Diagramas do método e responsabilidades</summary>
    <p className="method-scope">O fluxo valida detecções por imagem, gera trajetórias, avalia o resultado contra a referência VISEM e permite inspecionar os quadros.</p>
    <div className="method-diagrams">
      <figure aria-label="Fluxo geral da implementação">
        <figcaption>Fluxo geral da implementação</figcaption>
        <Node owner="Detecção" title="Detecção e localização"><p>Vídeo original → detecções e informações por imagem.</p></Node>
        <Arrow/>
        <Node owner="Entrada" title="Leitura e validação"><p>Padronização das caixas, classes, imagens e tempo; conferência com o vídeo original.</p></Node>
        <Arrow/>
        <Node owner="Rastreamento" title="Baseline inspirado no SORT"><p>Kalman → IoU → atribuição um para um → gerenciamento dos IDs.</p></Node>
        <Arrow/>
        <Node title="Trajetórias observadas"><p>tracks.csv · posições detectadas com ID e tempo.</p></Node>
        <Arrow/>
        <Node owner="Avaliação" title="Comparação com VISEM">
          <p className="method-reference">VISEM → caixas e identidades de referência</p>
          <p>VISEM fornece as marcações somente à avaliação; não participa da geração dos IDs.</p>
          <p>TrackEval: MOTA (CLEAR), IDF1 (Identity) e HOTA.</p>
          {detail.metrics ? <p>CLEAR e Identity: {clear === identity ? `IoU ≥ ${decimal(clear)}` : `IoU ≥ ${decimal(clear)} e ${decimal(identity)}, respectivamente`}. HOTA: 19 limiares.</p> : <p>Avaliação pendente nesta execução; valores disponíveis após o cálculo.</p>}
          <p>metrics.json · events.csv · matches.csv</p>
        </Node>
        <Arrow/>
        <Node owner="Visualização" title="Portal de resultados"><p>FastAPI + React: leitura das execuções salvas, métricas, vídeo e inspeção de trajetórias.</p></Node>
      </figure>
      <figure aria-label="Ciclo de geração das trajetórias">
        <figcaption>Ciclo de geração das trajetórias</figcaption>
        <div className="method-inputs">
          <Node owner="Entrada do detector" title="Detecções atuais"><p>Caixas observadas na imagem atual.</p></Node>
          <Node owner="Previsão de movimento" title="Predição de Kalman"><p>Caixas previstas para os IDs ativos.</p></Node>
        </div>
        <Arrow/>
        <Node title="Comparação por IoU"><p>Sobreposição entre cada caixa prevista e cada detecção da mesma classe.</p></Node>
        <Arrow/>
        <Node title="Atribuição um para um"><p>Maior soma de IoUs, seguida da rejeição de pares abaixo do limiar.</p><p>Pares com IoU ≥ {decimal(detail.tracker.iou_threshold)} são aceitos nesta execução.</p></Node>
        <Arrow/>
        <div className="method-branches">
          <Node title="Par aceito"><p>Manter ID e corrigir Kalman com a nova detecção.</p></Node>
          <Node title="Detecção sem par"><p>Criar novo ID e iniciar uma trajetória.</p></Node>
          <Node title="Trajetória sem par"><p>Manter temporariamente; encerrar quando a ausência ultrapassa a tolerância.</p></Node>
        </div>
        <p className="method-note">Tolerância desta execução: {detail.tracker.max_age ?? '—'} imagens sem detecção. A associação ocorre antes da atualização das ausências.</p>
        <Arrow/>
        <Node title="Registro das posições"><p>Somente posições observadas entram em tracks.csv, após a confirmação da trajetória. Ausências não são preenchidas com previsões.</p></Node>
        <Arrow/>
        <Node title="Próxima imagem"><p>O ciclo se repete. Os registros de cada ID, ordenados no tempo, formam a trajetória.</p></Node>
      </figure>
    </div>
  </details>
}
