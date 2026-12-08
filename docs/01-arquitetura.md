# Arquitetura

O projeto separa o pipeline científico do portal. A CLI executa o pipeline com as configurações em `configs/`. Na instalação local, o FastAPI também serve o frontend compilado. Em uma instalação hospedada, o React consulta a API por HTTPS e o backend lê os resultados de um volume persistente.

```mermaid
flowchart LR
  V[Vídeo e detecções por quadro] --> L[Leitura e validação]
  L --> S[Kalman e associação por IoU]
  S --> T[Trajetórias com IDs persistentes]
  T --> E[Avaliação TrackEval]
  G[Anotações VISEM] --> E
  E --> P[Portal FastAPI e React]
  T --> P
  P --> C[Consulta e inspeção no navegador]
```

| Módulo | Responsabilidade |
|---|---|
| `src/sperm_tracker/io/` e `config.py` | Ler a configuração, validar o original e padronizar os dados do detector. |
| `src/sperm_tracker/tracking/` | Prever posições com Kalman, associar caixas por IoU e gerenciar a vida dos IDs. |
| `src/sperm_tracker/evaluation/` | Ler a referência FTID, calcular métricas no TrackEval e localizar as diferenças por quadro. |
| `src/sperm_tracker/pipeline.py` e `cli.py` | Orquestrar os componentes e registrar saídas e proveniência. |
| `src/sperm_tracker/web/` | Servir catálogo, métricas, vídeo e quadros. Importar e exportar pacotes. Executar o pipeline quando uma simulação é solicitada. |
| `frontend/src/App.tsx` e `Home.tsx` | Coordenar a navegação e a inspeção e apresentar a pesquisa. |
| `frontend/src/useRunCatalogue.ts` e `ExecutionResults.tsx` | Carregar e atualizar o catálogo e organizar a comparação e os detalhes de uma execução. |
| `frontend/src/VideoPlayback.tsx`, `Simulation.tsx` e `ImportDialog.tsx` | Reproduzir o vídeo com trajetórias, configurar e acompanhar simulações e importar resultados. |

A identidade VISEM é usada na avaliação. Na associação temporal, o rastreador usa as detecções da classe selecionada e cria seus próprios IDs. As execuções de referência locais usam a classe 0. A comparação entre detectores mantém o vídeo, os parâmetros de rastreamento e a avaliação fixos. A comparação entre configurações do rastreador mantém a detecção de entrada fixa.

As saídas persistem em `artifacts/runs/`. Cada execução carrega uma configuração resolvida e um manifesto. Pacotes portáveis permitem transportar resultados e, quando incluído, o vídeo original. O catálogo agrupa resultados equivalentes e preserva a comparação entre execuções com os mesmos insumos e critérios.

[Contrato de dados](02-contrato-de-dados.md) · [Uso do portal](08-interface-web.md) · [Implantação](16-publicacao.md).
