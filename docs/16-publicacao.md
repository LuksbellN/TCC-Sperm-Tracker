# Publicação do Sperm-Tracker no Vercel

A edição de consulta contém o frontend, os resultados avaliados e os vídeos originais correspondentes. O navegador reproduz os vídeos, desenha as trajetórias e permite abrir os quadros dos eventos. A publicação usa somente arquivos estáticos. Importação de ZIPs e simulações são funções do laboratório local.

## Preparar a edição de consulta

Na raiz do repositório, com Python 3.12, uv, Node.js 22 e as entradas do projeto disponíveis:

```powershell
uv sync --locked
npm --prefix frontend ci
npm --prefix frontend run build:vercel -- --outDir ../.cache/publication-frontend
uv run --locked sperm-tracker export-public --visem-root ../Data/tracked/VISEM_Tracking_Train_v4/Train --frontend .cache/publication-frontend --output-dir .cache/vercel-public/.vercel/output
```

`--visem-root` aponta para a pasta que contém `<vídeo>/<vídeo>.mp4` da distribuição pública do VISEM-Tracking. O comando seleciona as execuções avaliadas com vídeo no catálogo local, confere o original pelo hash registrado e preserva somente os campos de consulta. Os identificadores da referência são renumerados dentro de cada execução.

A saída vai para `.cache/vercel-public/.vercel/output`, ignorada pelo Git. Para preparar outra versão, indique um diretório de saída novo com a mesma estrutura `.vercel/output`. A exportação verifica o limite de 100 MB usado nesta entrega.

## Enviar ao Vercel

Use um projeto Vercel de publicação por CLI. O commit versiona o código, e o deploy usa a pasta preparada na etapa anterior.

```powershell
vercel login
vercel link --cwd .cache/vercel-public
vercel deploy --prebuilt --cwd .cache/vercel-public
```

Selecione o projeto de destino no `vercel link`. Confira na URL de preview o catálogo, as métricas, o vídeo, o avanço de quadros e a inspeção dos eventos. Para publicar no domínio de produção, execute:

```powershell
vercel deploy --prebuilt --prod --cwd .cache/vercel-public
```

A configuração em `frontend/vercel.json` desativa o deploy automático para projetos Git com raiz `frontend`, pois o checkout inclui somente o código. O deploy prebuilt envia os arquivos preparados e os cabeçalhos de segurança do pacote. [Vercel Build Output API](https://vercel.com/docs/build-output-api) · [Deploy prebuilt](https://vercel.com/docs/cli/deploy#prebuilt).

## Dados publicados

Os vídeos originais do VISEM-Tracking (CC BY 4.0), as imagens de abertura, as trajetórias, as métricas e os eventos de consulta ficam acessíveis aos visitantes da edição publicada. O exportador gera somente esse acervo, sem ZIPs de execução, CSVs do detector, manifestos locais, caminhos de origem ou credenciais.

O laboratório local continua disponível com `uv run --locked sperm-tracker serve`, após compilar a edição local com `npm --prefix frontend run build`. [Guia do laboratório](08-interface-web.md).
