# Sperm-Tracker

Projeto de TCC para gerar e inspecionar trajetórias de espermatozoides em vídeos de microscopia. O núcleo em Python recebe as detecções por quadro, associa caixas consecutivas e avalia as trajetórias frente à referência VISEM. O portal permite visualizar, simular e comparar execuções.

## Executar localmente

Use Python 3.12 com `uv` e Node.js 22. No PowerShell, na raiz deste projeto:

```powershell
uv sync --locked
Set-Location frontend
npm ci
npm run build
Set-Location ..
uv run --locked sperm-tracker serve
```

[Abrir o portal local](http://127.0.0.1:8765/) · [Guia do portal e dos dados](docs/08-interface-web.md).

Em um checkout novo, a página do TCC está disponível assim que o portal inicia. Para popular a biblioteca, importe um ZIP exportado pelo Sperm-Tracker ou gere execuções com a CLI. Para simular, instale em `../Data` os originais, os CSVs e a referência VISEM previstos na configuração de cada vídeo.

## Resultados por vídeo

A biblioteca reúne execuções do rastreador do projeto. Em **Resultados → Comparar detectores**, o portal mostra o desempenho de cada fonte de detecção reprocessada para o mesmo vídeo, com parâmetros de rastreamento fixos e a mesma referência VISEM da classe 0. **Comparar execuções** permite analisar os parâmetros do rastreador mantendo fixas as detecções.

Na execução de referência do vídeo 13, com memória de 3 quadros e IoU de 0,30, foram geradas 282 trajetórias em 56.848 observações. A avaliação registrou MOTA de 70,92%, IDF1 de 63,21% e HOTA de 48,68%. [Método e reprodução do piloto](docs/09-passo4-reproducibilidade.md).

## Gerar uma execução

As configurações de piloto apontam para `../Data` na estrutura acadêmica. A pasta contém o vídeo original, os CSVs do detector e, para avaliação, a referência FTID correspondente. [Contrato dos arquivos de entrada](docs/02-contrato-de-dados.md).

```powershell
$tracking = uv run --locked sperm-tracker track --config configs/video13.json | ConvertFrom-Json
uv run --locked sperm-tracker evaluate --run-dir $tracking.output_dir
```

O rastreador inspirado no SORT usa Kalman para prever caixas e IoU para associá-las às detecções. A avaliação usa TrackEval e exporta MOTA, IDF1, HOTA, pareamentos e eventos por quadro. [Arquitetura](docs/01-arquitetura.md) · [Associação e identidades](docs/04-kalman-iou-e-identidades.md) · [Avaliação](docs/07-passo4-avaliacao.md).

## Estrutura e verificação

- `src/sperm_tracker/` contém a CLI, a leitura dos dados, o rastreador, a avaliação e a API. O pipeline pode ser executado pelo terminal.
- `frontend/` contém a página do TCC e o laboratório React. A API entrega as execuções ao portal.
- `configs/` descreve os insumos científicos e os parâmetros. `tests/` verifica a CLI, a avaliação e a API com dados de teste.

```powershell
uv run --locked pytest -q
npm --prefix frontend test
npm --prefix frontend run build:vercel -- --outDir ../.cache/vercel-dist
```

O Git inclui código, testes, configurações e guias. A edição de consulta no Vercel usa uma cópia estática das execuções avaliadas e dos vídeos VISEM correspondentes, preparada na máquina local. [Arquitetura](docs/01-arquitetura.md) · [Preparar e publicar no Vercel](docs/16-publicacao.md).
