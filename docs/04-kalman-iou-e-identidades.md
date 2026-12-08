# Kalman, IoU e IDs persistentes

## O problema que estamos resolvendo

Leandro responde: **quais objetos aparecem neste quadro e onde estão?** O nosso rastreador precisa responder: **qual detecção deste quadro corresponde ao mesmo objeto observado antes?**

`detection_id=7` no quadro 10 e `detection_id=7` no quadro 11 não demonstram que seja o mesmo espermatozoide. Esse índice reinicia por quadro. O `track_id` será o identificador que o nosso algoritmo tenta manter ao longo do vídeo.

## 1. Kalman — estimar movimento e corrigir a estimativa

O filtro de Kalman mantém uma estimativa da posição, movimento e incerteza de uma trajetória. Ele alterna duas operações:

1. **Predição:** avançar o estado estimado para o próximo quadro.
2. **Correção:** quando uma detecção for associada, incorporar essa nova medida e atualizar a incerteza.

Exemplo ilustrativo: centros x observados em 100, 104 e 108 pixels sugerem deslocamento de aproximadamente quatro pixels por quadro. A previsão seguinte fica perto de 112. Uma medida de 111 permite corrigir o estado, combinando a previsão com a observação segundo as incertezas do modelo.

O estado usado aqui é:

```text
centro_x, centro_y, área, razão_largura_altura,
velocidade_x, velocidade_y, velocidade_da_área
```

As medidas vêm da caixa de Leandro: centro x/y, área e razão de aspecto. O modelo avança um quadro a cada chamada; assume velocidade aproximadamente constante entre quadros. A velocidade inicial é zero com incerteza alta, para aprender o deslocamento a partir das medidas seguintes.

O modelo ajuda a associar objetos em movimento e a atravessar ausências curtas. Mudanças bruscas, fusões de objetos e movimentos ambíguos podem ultrapassar suas hipóteses. A documentação do [FilterPy](https://filterpy.readthedocs.io/en/latest/kalman/KalmanFilter.html) descreve as operações de previsão/correção e suas matrizes.

## 2. IoU — comparar a caixa prevista com a caixa detectada

IoU significa *Intersection over Union*: área da interseção dividida pela área da união de duas caixas.

```text
IoU = área compartilhada / área total coberta pelas duas caixas
```

| Situação | IoU |
|---|---:|
| Caixas idênticas | 1 |
| Sem sobreposição | 0 |
| Caixas de área 100 cada, com interseção 50 | 50 / (100 + 100 − 50) = 0,333… |

Não é uma probabilidade de identidade nem a porcentagem de acerto do rastreador. É uma medida geométrica de sobreposição.

Calculamos uma matriz: linhas são trajetórias ativas previstas; colunas são detecções do quadro atual. Escolhemos uma associação **um para um**, maximizando a soma das IoUs com `scipy.optimize.linear_sum_assignment`. Assim, uma trajetória não recebe duas detecções, e uma detecção não recebe dois IDs. A API é documentada pelo [SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linear_sum_assignment.html).

Depois da atribuição, rejeitamos pares abaixo de `iou_threshold`. Classes diferentes são associadas em grupos separados. A política de atribuir primeiro e filtrar depois está registrada no manifesto; uma política diferente poderia produzir outras associações e exigiria outro experimento.

## 3. ID persistente — conectar as observações

Quando uma detecção não tem par aceito, criamos um novo ID inteiro. Quando tem par, ela recebe o ID da trajetória associada.

Exemplo ilustrativo:

| Quadro | Índice local de Leandro | Nosso ID | Centro x |
|---|---:|---:|---:|
| 0 | 7 | 1 | 100 |
| 1 | 3 | 1 | 104 |
| 2 | 9 | 1 | 108 |

Os índices locais podem mudar, enquanto o ID de trajetória tenta preservar a identidade. A sequência das observações desse ID constitui a trajetória.

O ID é uma **hipótese do algoritmo**. Em cruzamentos ou caixas semelhantes, a hipótese pode estar errada. A referência VISEM e as métricas de identidade permitirão medir esses erros na próxima etapa.

## 4. Como as peças trabalham juntas

```mermaid
flowchart TD
    A[Detecções do quadro atual] --> C[Comparar caixas por IoU]
    B[Kalman prevê trajetórias ativas] --> C
    C --> D[Atribuição um para um]
    D --> E{Par aceito?}
    E -->|Sim| F[Manter ID e corrigir Kalman]
    E -->|Detecção sem par| G[Criar novo ID]
    E -->|Trajetória sem par| H[Manter temporariamente ou encerrar]
    F --> I[Exportar observação original com ID]
    G --> I
```

Esse baseline é inspirado no [SORT](https://arxiv.org/abs/1602.00763), que combina Kalman e associação entre caixas. Nosso código usa o modelo matemático e registra adaptações de publicação, reset e organização dos resultados.

## 5. Parâmetros do primeiro experimento

| Parâmetro | Valor | Efeito |
|---|---:|---|
| `iou_threshold` | 0,3 | Só aceitar pares com sobreposição pelo menos 0,3 |
| `max_age` | 3 | Tolerar três quadros completos sem observação; encerrar no quarto quadro perdido |
| `min_hits` | 1 | Publicar a primeira observação imediatamente |

Com `max_age=3`, uma observação no quadro 0 pode manter o mesmo ID ao reaparecer no quadro 4, após ausência nos quadros 1, 2 e 3. Se o quadro 4 também estiver sem observação, a trajetória termina; uma observação no quadro 5 ganha um novo ID.

Um quadro vazio também avança o Kalman. Nenhuma caixa prevista é publicada nesses quadros: `tracks.csv` contém somente observações de Leandro. Não são interpolados pontos ausentes.

Para `min_hits>1`, são necessárias observações consecutivas para confirmar a trajetória; as observações anteriores à confirmação não são publicadas retroativamente. Após confirmação, uma lacuna tolerada não retira essa confirmação. O piloto usa `min_hits=1`.

IDs reiniciam em cada vídeo; a chave de trajetória é `(video_id, track_id)`. A entrada principal do experimento é classe 0. Os parâmetros são pontos de partida para desenvolvimento, ainda não valores escolhidos por avaliação final.

## 6. Código e execução

- `tracking/parameters.py`: opções e validação.
- `tracking/kalman.py`: estado de movimento e correção.
- `tracking/geometry.py`: IoU e atribuição.
- `tracking/sort_style.py`: ciclo de vida dos IDs, sequência e resumo.
- `schemas.py`: observação original acrescida de `track_id`.
- `artifacts.py`: CSVs, resumo, políticas e versões no manifesto.

Dentro de `Sperm-Tracker`:

```powershell
uv sync --locked
uv run sperm-tracker track --config configs/video13.json
uv run pytest -q
```

## 7. Saídas e interpretação

- `tracks.csv`: detecções originais com IDs atribuídos.
- `track-lifecycle.csv`: criação, início de lacuna, retorno e término.
- `tracking-summary.json`: contagens e extensão observada das trajetórias; tempo do processamento de tracking.
- `manifest.json`: parâmetros, modelo, unidades, versões e hashes das fontes.

Eventos de ciclo de vida não são falsos positivos, falsos negativos, trocas de ID ou fragmentações avaliadas. Esses erros exigem comparação com a referência. O número de trajetórias criadas não é o número de espermatozoides distintos: perdas e reassociações podem criar mais de um ID para um único objeto.

As matrizes de ruído e covariância usam os valores numéricos da [implementação de referência do SORT](https://github.com/abewley/sort/blob/master/sort.py), consultada em 2026-10-05. Nenhum arquivo desse repositório foi incorporado ao projeto.
