# Portal web

Na raiz do projeto, `uv sync --locked` instala as dependências Python. Dentro de `frontend/`, `npm ci` e `npm run build` compilam a interface. Volte à raiz e execute `uv run --locked sperm-tracker serve`. O servidor usa a porta 8765 e registra os logs no terminal. Use `--no-browser` para iniciar o servidor sem abrir uma aba. [Portal local](http://127.0.0.1:8765/).

A página inicial apresenta o TCC, a autoria e a orientação. O botão **Abrir laboratório** leva à biblioteca e aos resultados. O laboratório também pode ser acessado diretamente. [Laboratório local](http://127.0.0.1:8765/?area=laboratorio)

A figura da página inicial usa o quadro 720 do vídeo 13 de Thambawita et al. (VISEM-Tracking, CC BY 4.0), com sete trilhas e caixas destacadas a partir da execução piloto do projeto. [Base VISEM-Tracking](https://zenodo.org/records/7293726)

## Biblioteca e resultados

Selecione um vídeo na barra lateral. Em telas estreitas, use **Biblioteca**. A lista inclui os vídeos com uma execução avaliada e reproduzível ou com os arquivos necessários para simular e avaliar contra o VISEM.

Em **Resultados → Comparar detectores**, o portal coloca lado a lado HOTA, IDF1, MOTA e trocas de ID quando existem execuções avaliadas de detectores diferentes com o mesmo vídeo, parâmetros do rastreador e protocolo de avaliação. A opção **Analisar** seleciona a execução dentro da aba. **Comparar execuções** mantém fixos os CSVs de entrada para testar parâmetros do rastreador.

| Área | Uso |
|---|---|
| Visualização | Reproduzir o original com caixas e trilhas da execução. |
| Resultados | Ver métricas, comparar execuções e abrir prévias das diferenças. |
| Simulação | Ajustar memória de quadros e IoU e acompanhar a execução com as entradas disponíveis. |
| Método | Acompanhar o fluxo, os arquivos e a configuração escolhida. |

No player de uma execução, escolha entre as últimas 50 observações ou a trilha até o quadro atual. O desenho usa caixas observadas e preserva as lacunas. Em Resultados, uma diferença abre uma prévia. **Abrir na visualização** vai ao quadro, e **Voltar aos resultados** mantém o contexto.

O visualizador carrega a primeira imagem antes de preparar as trajetórias da reprodução. Durante uma sessão do servidor, a simulação pode reaproveitar as detecções validadas ao mudar os parâmetros e o resultado completo ao repetir a mesma configuração com as mesmas entradas e referência.

## Carregar os dados

- **Execuções.** Use **Importar** para carregar um pacote resultante de **Baixar pacote**. Pelo terminal, use `uv run --locked sperm-tracker import --bundle <arquivo.zip> --runs-dir artifacts/runs`. O limite compactado é de 128 MiB.
- **Detecção alternativa.** Prepare uma configuração com o mesmo `video_id`, original, referência e parâmetros. Aponte `detections_csv` e `frames_csv` para a nova exportação e identifique o detector na coluna `algoritmo`. Execute `sperm-tracker track --config <config>` e depois `sperm-tracker evaluate --run-dir <execução>`. A API usa as entradas e o protocolo registrados para determinar quais resultados podem ser comparados.

As configurações em `configs/videoNN.json` apontam para os originais, detecções por quadro e anotações FTID em `Data/`, ao lado do projeto. Os arquivos de mídia e as saídas das execuções são dados locais.

O ZIP exportado usa caminhos relativos e preserva os hashes usados para conferir os resultados. O pacote contém trajetórias, métricas quando disponíveis e o vídeo original, se disponível. Compartilhe apenas pacotes cujos dados possam ser distribuídos.

Os vídeos 13, 14, 24, 29, 38, 52, 54 e 82 usam as detecções do lote Blobs `s052`. Os CSVs YOLO ficam em `Data/videos/yolo/drive/<vídeo>/` junto dos arquivos padronizados. Na conversão, `participante` vira `video_id` e `indice_objeto` vira `indice_deteccao`. O tempo é calculado pelo número do quadro e pelo FPS do original. A tabela `por_quadro.csv` conta as detecções em cada quadro após conferir a cobertura completa do CSV.

Os dois conjuntos usam o mesmo rastreador e a mesma avaliação VISEM da classe 0. Comparações entre vídeos com detectores diferentes incluem o efeito das detecções de entrada. Para medir o efeito de memória ou IoU, compare simulações do mesmo vídeo que usam as mesmas detecções.
