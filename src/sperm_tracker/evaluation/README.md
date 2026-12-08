# Avaliação — implementada

Adaptador FTID, conversão MOTChallenge, integração oficial TrackEval e trace CLEAR implementados. Comando `evaluate --run-dir`, avaliação classe 0 executada no vídeo 13. Documentação: `docs/07-passo4-avaliacao.md`.

Receber trajetórias geradas e `labels_ftid`. Preservar IDs textuais da referência, criar mapa reversível para o formato do avaliador e converter caixas normalizadas para pixels do original.

Revisão oficial fixada: `12c8791b303e0a0b50f753af204249e622d0281a`. Métricas verificadas com correspondência perfeita e erros conhecidos; eventos reconciliados com CLEAR. O rastreador não recebe dados desta pasta.
