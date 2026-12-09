import type { MouseEventHandler } from 'react'
import trajectories from './visem-trajetorias.webp'
import { published } from './api'

export default function Home({ openLab }: { openLab: MouseEventHandler<HTMLAnchorElement> }) {
  return <main className="project-home" id="main-content" tabIndex={-1}>
    <section className="project-hero" aria-labelledby="project-title">
      <div className="project-intro">
        <p className="project-kicker">Trabalho de Conclusão de Curso</p>
        <h1 id="project-title">Rastreamento e avaliação de trajetórias de espermatozoides</h1>
        <p className="project-lead">A partir de detecções em vídeos microscópicos, o Sperm-Tracker acompanha os espermatozoides entre os quadros e compara as trajetórias com as anotações do VISEM-Tracking.</p>
        <a className="primary-button project-cta" href="/?area=laboratorio" onClick={openLab}>
          Abrir laboratório <span aria-hidden="true">→</span>
        </a>
      </div>
      <figure className="project-figure">
        <img src={trajectories} alt="Imagem de microscopia com sete trajetórias destacadas em azul" width="960" height="720" fetchPriority="high"/>
        <figcaption><span>Vídeo 13 · quadro 720</span><a href="https://zenodo.org/records/7293726">VISEM-Tracking · CC BY 4.0 ↗</a></figcaption>
      </figure>
    </section>

    <dl className="project-credits" aria-label="Equipe e instituição">
      <div><dt>Autor</dt><dd>Lucas Panonko Assis Belchior</dd></div>
      <div><dt>Orientador</dt><dd>Prof. Dr. Bruno Augusto Nassif Travencolo</dd></div>
      <div><dt>Universidade Federal de Uberlândia</dt><dd>Bacharelado em Ciência da Computação</dd></div>
    </dl>

    <section className="project-method" aria-labelledby="project-method-title">
      <h2 id="project-method-title">Da detecção à avaliação</h2>
      <dl>
        <div><dt>Detecções por quadro</dt><dd>O sistema recebe as caixas produzidas pelo detector e confere se correspondem às imagens do vídeo.</dd></div>
        <div><dt>Associação de trajetórias</dt><dd>Um rastreador inspirado no SORT usa Kalman e IoU para associar caixas entre quadros e manter os IDs.</dd></div>
        <div><dt>Comparação com o VISEM</dt><dd>O TrackEval calcula MOTA, IDF1 e HOTA. {published
          ? 'Consulte as execuções publicadas e inspecione as diferenças no quadro original.'
          : 'O laboratório permite inspecionar as diferenças no quadro e simular novos parâmetros.'}</dd></div>
      </dl>
    </section>
  </main>
}
