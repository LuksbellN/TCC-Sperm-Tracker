# Tracking — implementado

Baseline inspirado em SORT: parâmetros em `parameters.py`, movimento em `kalman.py`, IoU/atribuição em `geometry.py` e ciclo de vida em `sort_style.py`.

Entrada: sequência ordenada de `FrameBatch`, inclusive quadros vazios, e parâmetros registrados. Não acessar `labels_ftid` ou pareamentos de avaliação.

Implementados Kalman com FilterPy, associação por classe com SciPy, criação/atualização/expiração/reset e exportação de observações reais. IDs positivos e únicos por quadro, reiniciados entre vídeos. Predições sem observação não são publicadas como detecções.

Testes em `tests/test_tracking.py` e `tests/test_tracking_cli.py`. Veja `docs/04-kalman-iou-e-identidades.md` e `docs/05-passo3-tracking.md` para políticas e evidências.
