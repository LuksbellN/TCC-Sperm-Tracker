# Contrato de dados — versão 1

## Fontes

O comando seleciona um `video_id` configurado em dois CSVs de Leandro. Linhas de outros vídeos não entram nessa sequência. Os arquivos originais são preservados.

| Fonte | Colunas usadas |
|---|---|
| `deteccoes.csv` | `video_id`, `quadro`, `tempo_segundos`, `algoritmo`, `indice_deteccao`, `classe`, dimensões da imagem e caixa em pixels |
| `por_quadro.csv` | `video_id`, `quadro`, `tempo_segundos`, dimensões da imagem e `quantidade_deteccoes` |
| Original MP4 | Contagem real de quadros decodificados, resolução e FPS informado pelo decodificador |

Se o CSV fornecer as quatro colunas `caixa_centro_x_norm`, `caixa_centro_y_norm`, `caixa_largura_norm` e `caixa_altura_norm`, elas precisam estar presentes em conjunto e ser coerentes com a caixa em pixels. Centroides opcionais não são necessários.

## `detections.csv`

| Campo | Regra / origem |
|---|---|
| `video_id` | Texto do vídeo selecionado |
| `frame_id` | `quadro`, inteiro não negativo, base zero |
| `detection_id` | `indice_deteccao`, inteiro não negativo e local ao quadro |
| `class_id` | `classe`; o piloto seleciona 0 |
| `bbox_x_px`, `bbox_y_px` | Canto superior esquerdo, em pixels |
| `width_px`, `height_px` | Tamanho positivo, em pixels |
| `x_center_px`, `y_center_px` | Canto + metade do tamanho da caixa |
| `timestamp_s` | Tempo em segundos validado contra `frame_id / fps` |
| `source` | `leandro:` seguido de `algoritmo` |

Chave única: `(video_id, frame_id, detection_id)`. Classes diferentes não autorizam repetir a chave. A ordenação é numérica por quadro e por índice local. O arquivo não contém `track_id` ou correspondências de referência.

Origem da imagem: canto superior esquerdo; x cresce para a direita e y para baixo. Nenhuma unidade física é inferida.

## `frames.csv` e `FrameBatch`

Uma linha por quadro decodificado, incluindo os quadros sem detecções:

```text
video_id,frame_id,timestamp_s,source_detection_count,selected_detection_count
```

`source_detection_count` inclui todas as classes da origem; `selected_detection_count` conta apenas as classes configuradas. O `FrameBatch` em memória também contém a tupla de `Detection` daquele quadro, que pode ser vazia.

Um quadro omitido em `por_quadro.csv` é erro. O leitor não presume que o quadro estava vazio. Uma quantidade declarada diferente do número de linhas de detecção também é erro.

## Regras de validação

- Inteiros: índices de quadro, de detecção e classe; não aceitar índices fracionários.
- Coordenadas e tempos finitos; caixas de tamanho positivo contidas na imagem.
- Tolerância de `1e-6` para tempo, correspondência das coordenadas normalizadas e limite superior da caixa. Valores negativos de x/y são rejeitados.
- Dimensões informadas nas linhas iguais às dimensões do original.
- Quadros únicos e cobertura exata de `0` até `decoded_frame_count - 1`.
- Índices locais de detecção únicos no quadro, mesmo entre classes.
- Classes da fonte no conjunto conhecido `0, 1, 2`; filtros configurados distintos e não vazios.
- Quantidade de detecções de cada quadro reconciliada antes do filtro de classe.
- Metadados decodificados iguais aos esperados; contagem informada pelo decodificador reconciliada com a contagem efetiva.

O timestamp adotado pressupõe esta sequência com taxa constante. Uma fonte com política temporal diferente exige adaptar o contrato antes do uso.

## JSONs e diagnóstico

| Arquivo | Conteúdo |
|---|---|
| `validation.json` | Estado, metadados, contagens, códigos e localização dos problemas |
| `resolved-config.json` | Configuração utilizada e raiz absoluta resolvida |
| `manifest.json` | Etapa, estado, início/fim UTC, unidades, hashes das fontes/configuração, versões e nomes de saída |

`validation.json` e `manifest.json` usam `schema_version: 1`. O estado `validated` indica apenas sucesso da leitura e validação desta etapa. O manifesto registra `reference_labels_read: false`.

`resolved-config.json` é um registro de proveniência: conserva `workspace_root` relativo e acrescenta a raiz absoluta em outro campo. Para repetir o piloto, usar `configs/video13.json`; a cópia da pasta de execução não pode ser passada diretamente ao comando sem ajustar `workspace_root`.

Até 200 exemplos de erro são guardados; `issue_count` e `issue_counts_by_code` preservam os totais, e `issues_truncated` indica truncamento. `row_number` é o índice do registro importado acrescido do cabeçalho, não uma garantia de linha física em arquivos com quebras internas ou linhas vazias.

As contagens por classe descrevem observações que chegaram à validação da classe; num arquivo inválido, consulte também os erros e o total bruto `source_detections`. Nenhuma saída inválida deve alimentar o rastreador.

## Arquivos excluídos da entrada de tracking

`anotacoes.csv`, `pares.csv`, `pendentes.csv` e `labels_ftid` não são lidos nesta etapa. TP/FP/FN/F1 do detector não se tornam métricas de rastreamento. A confiança não é inventada quando ausente.

## `tracks.csv` — Passo 3

Todas as colunas de `detections.csv`, mais `track_id`, inteiro positivo. Caixa, centro e tempo são os da detecção observada. Chave única: `(video_id, frame_id, track_id)`. IDs reiniciam entre vídeos. Com `min_hits=1`, cada detecção válida selecionada tem exatamente uma observação de tracking.

As predições de Kalman não são publicadas em quadros sem detecção. Uma associação abaixo do limiar cria uma trajetória nova para a detecção sem par; a anterior tolera lacunas conforme `max_age` e depois termina. Classes diferentes não se associam.

`track-lifecycle.csv` usa `video_id,frame_id,track_id,class_id,event,missing_frames,reason`. Eventos: `created`, `gap_started`, `resumed` e `terminated`; causas de término incluem `max_age`, `invalid_prediction` e `end_of_sequence`. O fim da sequência é registrado no último quadro processado, sem inventar um quadro adicional.

`tracking-summary.json` registra quadros, observações, trajetórias criadas/publicadas, associações, eventos, tempo e resumo de cada trajetória observada. A duração é a diferença de timestamps entre primeira e última observações; uma trajetória de uma observação tem duração zero. Não há velocidade física ou diagnóstico biológico.

O manifesto usa `stage: tracking` e `status: tracked` quando o comando termina; inclui SciPy/FilterPy, parâmetros, estado, covariâncias e política de publicação. `input_invalid` impede qualquer exportação de tracking. A avaliação produz outro manifesto, descrito abaixo.

O consumidor deve exigir um manifesto concluído e `status: tracked` antes de ler trajetórias. Falhas de gravação são reportadas no terminal e podem deixar arquivos parciais sem manifesto final; essa pasta não pode ser usada como execução válida. Persistir estados de execução/falha é uma melhoria futura registrada na revisão.

## Avaliação e apresentação — Passo 4

`metrics.json`: `scores` decimais MOTA/IDF1/HOTA/DetA/AssA, `counts` TP/FP/FN/IDSW/Frag, limiares e resultados completos das três famílias. `events.csv` e `matches.csv`: vídeo, quadro base zero, tipo, ID textual GT, track_id original, ID anterior, IoU e caixas disponíveis. Detalhes e campos: [Passo 4](07-passo4-avaliacao.md).

`gt-id-map.json` associa identidades textuais aos inteiros positivos do formato MOT. Classe científica 0 → código técnico 1; base zero → um somente em MOT. O manifesto concluído usa `stage: evaluation`, `status: evaluated`, `trace_reconciled: true` e `source_tracking_run` absoluto. Inclui hashes das labels e dos artefatos utilizados, revisão oficial, adaptação de compatibilidade e versões.

O serviço web lê somente execuções concluídas; o antigo comando `show` foi removido. Em avaliações, consulta `tracks.csv` na origem indicada no manifesto. Os JSONs copiados mantêm a proveniência da execução de tracking; o snapshot não é reinterpretado como configuração relativa da pasta de avaliação.
