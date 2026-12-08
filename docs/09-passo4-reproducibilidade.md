# Passo 4 — comparação VISEM e reprodução do piloto

Verificação executada em 2026-10-05. O avaliador já estava implementado; nesta etapa foi repetida a avaliação do mesmo tracking do vídeo 13 e auditada a reprodução dos resultados. Não foi executado um novo rastreamento ou ajuste de parâmetros.

## Entradas e método

- Tracking: `20261005T112819313405Z_track_video-13_06336c34`.
- Referência: `Data/tracked/VISEM_Tracking_Train_v4/Train/13/labels_ftid`, 1.470 arquivos FTID, todos os quadros em base zero.
- Classe científica 0; origem 640 × 480 px e 49 FPS.
- Referência: 61.176 observações e 77 IDs; tracking: 56.848 observações e 282 trajetórias.
- Kalman/IoU do tracking: limiar 0,3, max_age 3 e min_hits 1; nenhuma identidade GT entrou no rastreador.
- CLEAR/MOTA e Identity/IDF1: IoU 0,5. HOTA: média dos 19 limiares oficiais 0,05–0,95. `DO_PREPROC=False`.
- TrackEval oficial: revisão `12c8791b303e0a0b50f753af204249e622d0281a`; Python/NumPy/SciPy/TrackEval mantiveram as versões científicas da execução anterior. Pacote do projeto atual 0.4.0; execução anterior 0.3.0.

## Resultados reproduzidos

| Métrica | Nova execução | Execução anterior | Comparação |
|---|---:|---:|---|
| MOTA | 70,92% | 70,92% | Igual |
| IDF1 | 63,21% | 63,21% | Igual |
| HOTA | 48,68% | 48,68% | Igual |
| DetA | 55,26% | 55,26% | Igual |
| AssA | 44,06% | 44,06% | Igual |

A igualdade foi conferida nos valores completos de `metrics.json`, incluindo os resultados de todas as famílias e de cada limiar HOTA; não somente nos percentuais arredondados.

| Evento CLEAR | Quantidade |
|---|---:|
| TP | 50.218 |
| FP | 6.630 |
| FN | 10.958 |
| IDSW | 205 |
| Frag | 1.416 |

## Auditoria independente

- 1.475 hashes de entradas conferidos: cinco artefatos do tracking e 1.470 labels de referência. Arquivos de origem e labels são os mesmos nas duas avaliações.
- `metrics.json`, `events.csv`, `matches.csv`, mapa de IDs e os dois arquivos MOT são idênticos byte a byte.
- 50.218 pareamentos TP; todos os eventos reconciliados com as contagens oficiais. TP + FN = 61.176; TP + FP = 56.848.
- MOTA reconstruído a partir de FP/FN/IDSW e quantidade GT; HOTA conferido pela média dos limiares salvos.
- Eventos/pareamentos apontam para o vídeo 13, quadros 0–1469 e IDs textuais válidos no mapa da referência.
- Manifesto da nova avaliação concluído somente depois da reconciliação. Entradas, tracking e avaliação anterior preservados.

## O que analisar visualmente

Primeira troca de identidade: quadro **2**, GT `cl4weyyvn000h356hhekp3hcm`, ID gerado **14 → 44**, IoU 0.8571. É um evento segundo a política CLEAR fixada, que precisa ser interpretado junto ao quadro e ao contexto temporal.

Quadros com mais FP + FN para priorizar a inspeção, ordenados por essa soma e depois por quadro:

| Quadro | FP | FN | IDSW | Frag |
|---:|---:|---:|---:|---:|
| 827 | 9 | 17 | 0 | 1 |
| 828 | 9 | 17 | 0 | 2 |
| 843 | 10 | 16 | 0 | 1 |
| 849 | 8 | 18 | 0 | 1 |
| 851 | 9 | 17 | 1 | 2 |
| 1397 | 10 | 16 | 0 | 0 |
| 832 | 8 | 17 | 0 | 1 |
| 834 | 8 | 17 | 0 | 1 |
| 833 | 8 | 16 | 1 | 2 |
| 840 | 8 | 16 | 0 | 2 |

Essa lista localiza exemplos; não soma IDSW/Frag como se fossem detecções independentes. Inspecionar também início/fim, cruzamentos e perdas temporárias.

## Artefatos e uso

Na instalação que gerou a avaliação, `metrics.json`, `events.csv`, `matches.csv` e `manifest.json` estão em `artifacts/runs/20261005T223549022937Z_eval_20261005T112819313405Z_track_video-13_06336c34/`. É possível gerar novos artefatos com os comandos do README ou importar um pacote concluído. No portal, abra **Resultados → Rastreador do projeto** e selecione a configuração com memória de 3 quadros. [Método e conversões](07-passo4-avaliacao.md) · [Interface web](08-interface-web.md).

## Limites e próximo marco

Na inspeção do piloto, o filtro exibiu 205 trocas de ID e localizou o primeiro evento no quadro 2, com o ID 44.

Resultados do piloto de desenvolvimento para detector + tracker, com parâmetros iniciais. Reproduzir o mesmo resultado confirma consistência desta execução; não demonstra desempenho em outros vídeos. Os percentuais não são proporções de indivíduos corretamente identificados, e 282 trajetórias não representam 282 indivíduos distintos.

Passo 4/M3 confirmado para o piloto. Próximo marco: exportar e inspecionar `preview.mp4` com IDs, FPS original e trilhas interrompidas nas lacunas. Depois, desenvolver nos vídeos 13/29/52/54 e congelar parâmetros antes da avaliação final local.
