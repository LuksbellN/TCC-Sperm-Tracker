# Passo 4 — referência VISEM e avaliação

Implementado e executado em 2026-10-05, após o primeiro painel de terminal, posteriormente substituído pela [interface web](08-interface-web.md). A avaliação recebe uma execução de tracking concluída; não recalcula associação e não fornece ground truth ao tracker.

## Executar

```powershell
uv sync --locked
uv run --locked sperm-tracker evaluate --run-dir 'artifacts/runs/20261005T112819313405Z_track_video-13_06336c34'
```

Para escolher o destino, acrescentar `--output-dir CAMINHO_NOVO`. Saída existente é rejeitada. O comando utiliza `resolved_workspace_root` e `inputs.reference_dir` da configuração salva, evitando reinterpretar o caminho relativo do snapshot. `status: tracked`, metadados válidos, formato de coordenadas, unicidade e contagem de observações são exigidos.

## Módulos e conversões

| Módulo | Responsabilidade |
|---|---|
| `evaluation/reference.py` | Cobertura exata dos quadros FTID, campos, classes, identidades, caixas; normalizado → pixels |
| `evaluation/official.py` | Revisão instalada, compatibilidade NumPy e serialização dos resultados oficiais |
| `evaluation/runner.py` | Validar artefatos, exportar MOT, executar métricas e salvar proveniência |
| `evaluation/trace.py` | Localizar pareamentos/erros CLEAR e conferir totais |

Os arquivos `13_frame_K_with_ftid.txt` têm seis campos: ID textual, classe, centro x/y e largura/altura normalizados. É obrigatório ter um arquivo por quadro, inclusive vazio. IDs textuais permanecem em `events.csv` e recebem mapa inteiro reversível em `gt-id-map.json`.

Somente classe científica **0** entra na avaliação principal, tanto nas trajetórias quanto na referência. O arquivo MOT usa classe técnica **1** / `pedestrian`, necessária ao adaptador, sem mudar a classe biológica. Frame interno base zero torna-se base um apenas em MOT. Caixas permanecem em pixels, no formato x/y superior esquerdo + largura/altura.

`DO_PREPROC=False`: sem remoção de distratores segundo regras de pedestres. Confiança 1 no arquivo MOT é somente o marcador de inclusão exigido pelo formato, não confiança estimada do detector. Apenas observações publicadas são avaliadas; não se preenchem lacunas.

## Biblioteca oficial

[TrackEval, revisão 12c8791](https://github.com/JonathonLuiten/TrackEval/tree/12c8791b303e0a0b50f753af204249e622d0281a), pacote `1.0.dev1`, fixado em `pyproject.toml` e `uv.lock`. A revisão instalada é conferida antes da execução.

Essa revisão ainda usa os aliases removidos `np.float` e `np.int`. Um proxy aplicado apenas aos módulos HOTA, Identity e MOT do TrackEval devolve os tipos históricos `float` e `int`. O código oficial de cálculo permanece instalado intacto e o módulo NumPy global não é modificado. A adaptação é registrada no manifesto e verificada nas fixtures. A tentativa de importar o dataset opcional BURST não é necessária à avaliação MOT e sua mensagem é suprimida; outros diagnósticos seguem para stderr.

- CLEAR/MOTA: IoU **0,5**.
- Identity/IDF1: IoU **0,5**.
- HOTA: 19 limiares oficiais, **0,05 a 0,95** em passos de 0,05; score reportado é a média da matriz de resultados nesses limiares.
- DetA e AssA: respectivas médias nos limiares HOTA.

Valores decimais originais são salvos; o painel apresenta percentuais. MOTA negativo não é truncado. Nos casos de sequência completamente sem GT ou sem previsão, mantêm-se também os retornos especiais da biblioteca.

## Eventos

`matches.csv` lista TPs. `events.csv` lista FP, FN, IDSW e Frag, com vídeo, quadro base zero, ID textual GT, ID original do tracker, ID anterior em uma troca, IoU quando aplicável e caixas disponíveis.

O trace segue a política **CLEAR desta revisão**: prioriza a continuidade do pareamento anterior antes do IoU. Trocas consideram o último ID associado ao GT, mesmo após ausências. Fragmentação segue os segmentos definidos pelo avaliador; não é uma contagem de términos do tracker.

Uma particularidade da revisão: quadros sem qualquer GT ou sem qualquer previsão não reinicializam o estado de pareamento do quadro anterior. O trace replica esse comportamento e as fixtures cobrem seu efeito na fragmentação. Não interpretar `Frag` como toda lacuna possível. Não aplicar este trace como se fosse o pareamento global do IDF1 ou a varredura HOTA.

Antes de publicar o manifesto concluído, TP/FP/FN/IDSW/Frag do trace devem coincidir exatamente com o CLEAR oficial. Falha deixa uma pasta parcial, rejeitada pelo painel por falta de manifesto concluído.

## Resultado do piloto

Tracking de origem: `artifacts/runs/20261005T112819313405Z_track_video-13_06336c34/`.

Avaliação: `artifacts/runs/20261005T204203241555Z_eval_20261005T112819313405Z_track_video-13_06336c34/`.

| Medida | Vídeo 13 |
|---|---:|
| Referência classe 0: observações / IDs | 61.176 / 77 |
| Tracking classe 0: observações / IDs | 56.848 / 282 |
| MOTA | 0,7091506473 (70,92%) |
| IDF1 | 0,6320917779 (63,21%) |
| HOTA | 0,4868336986 (48,68%) |
| DetA / AssA | 0,5526110605 / 0,4406218607 |
| TP / FP / FN | 50.218 / 6.630 / 10.958 |
| IDSW / Frag | 205 / 1.416 |

Conferências: TP + FN = 61.176; TP + FP = 56.848; contagens do trace reconciliadas. Os 77 IDs pertencem às anotações desta sequência; 282 são trajetórias geradas, podendo incluir reinicializações e objetos espúrios.

A execução de avaliação começou às 20:42:03 UTC e terminou às 20:42:31 UTC, aproximadamente 27,87 s entre os registros do manifesto. Inclui leitura, conversão, métricas, trace e gravações antes do manifesto; não é tempo isolado da biblioteca nem benchmark de tempo real.

## Artefatos e evidência

**Reprodução verificada em 2026-10-05:** uma nova avaliação da mesma origem reproduziu métricas completas, eventos, pareamentos e arquivos MOT idênticos; 1.475 hashes conferidos. Dezesseis testes do avaliador passaram na execução atual. [Relatório, nova pasta e quadros para análise](09-passo4-reproducibilidade.md).

`metrics.json` inclui resultados completos CLEAR, Identity e HOTA por limiar. `events.csv`, `matches.csv`, mapa de GT e arquivos MOT permitem rastrear os resultados. O manifesto registra hashes de cada label, dos artefatos de tracking utilizados, opções do dataset, limiares, revisão, compatibilidade e versões.

Validação, resumo do tracking e configuração são copiados para apresentação; `tracks.csv` permanece na origem. Não modificar ou mover as pastas após registrar resultados; o painel da avaliação depende da origem.

Os testes do avaliador ficam em `tests/test_evaluation.py`. O piloto descreve o desempenho do vídeo 13 na configuração usada. O portal já permite conferir as caixas, as trilhas e os eventos nos quadros do original. [Inspeção no portal](08-interface-web.md).
