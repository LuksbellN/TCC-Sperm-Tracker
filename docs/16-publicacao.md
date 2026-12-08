# Publicação do Sperm-Tracker

| Componente | Onde executar | Responsabilidade |
|---|---|---|
| `frontend/` | Vercel, projeto Vite | Biblioteca, visualização, comparação e interface de simulação |
| `src/sperm_tracker/` | Python 3.12, CLI local ou serviço FastAPI em contêiner | Validação, rastreamento, avaliação e acesso às execuções |
| Dados e vídeos | Volume do backend | Insumos científicos, resultados e vídeo original |

## Preparar a publicação

1. Versionar código, testes, configurações de exemplo e arquivos de dependências. Usar `Sperm-Tracker` como raiz do repositório.
2. Subir a API Python em HTTPS com um volume persistente. Importar pacotes portáveis ou reproduzir os resultados no ambiente que vai hospedá-los.
3. Conectar a pasta `frontend` ao Vercel e configurar a URL da API de resultados do projeto.
4. Validar a biblioteca, o vídeo, a avaliação e as opções de simulação com os dados aprovados para o ambiente.

## GitHub

Use `Sperm-Tracker` como raiz do Git. O projeto acadêmico, o vault e os dados originais ficam no diretório pai. O `.gitignore` exclui os ambientes locais, `.env`, vídeos, pacotes ZIP, resultados gerados e capturas de pesquisa. A imagem da página inicial é uma figura derivada de um quadro do VISEM-Tracking, com crédito no portal.

Para conferir os arquivos que serão enviados antes do primeiro commit, rode na raiz do projeto:

```powershell
git status --short --untracked-files=all
```

## API Python

A API separada usa `sperm_tracker.web.hosted:app_from_env`. Ela monta o catálogo a partir dos arquivos disponíveis no volume. A rota `/api/health` serve como verificação do processo pelo provedor. Use uma instância com um processo Uvicorn se o ambiente também executar simulações, pois o estado de um trabalho em andamento fica em memória. Os resultados concluídos são persistidos no volume.

| Variável | Valor de exemplo | Uso |
|---|---|---|
| `SPERM_TRACKER_RUNS_DIR` | `/data/runs` | Pasta persistente dos resultados |
| `SPERM_TRACKER_CONFIG_DIR` | `/data/configs` | Configurações de simulação locais ao backend |
| `SPERM_TRACKER_FRONTEND_ORIGINS` | `https://seu-projeto.vercel.app` | Origens exatas do frontend. Separe múltiplas origens por vírgula. |
| `SPERM_TRACKER_ALLOW_WRITES` | `0` | Modo de consulta por padrão. Use `1` numa instalação com acesso restrito para permitir importação e simulação. |

A configuração de origens CORS regula acesso pelo navegador. Em um ambiente com gravação, aplique autenticação no ingress ou mantenha o serviço em rede privada. O servidor local iniciado com `sperm-tracker serve` conserva o fluxo completo, com frontend e API no mesmo endereço.

### Executar e carregar dados

Na raiz, construa a imagem e crie o volume:

```powershell
docker build -t sperm-tracker-api .
docker volume create sperm-tracker-data
docker run --rm -p 127.0.0.1:8000:8000 --mount type=volume,source=sperm-tracker-data,target=/data sperm-tracker-api
```

No provedor de contêiner, exponha a porta `8000` por HTTPS, monte um volume em `/data` e configure a origem real do Vercel. O contêiner roda como UID `10001`, que precisa de acesso ao volume de resultados. Para habilitar simulações, prepare os configs e os respectivos CSVs, originais e anotações no volume. Os caminhos em `inputs` são resolvidos a partir de `workspace_root`, relativo ao arquivo de configuração.

Para carregar uma execução existente, exporte **Baixar pacote** no portal local. Importe esse ZIP no ambiente de destino antes de iniciar a API:

```powershell
$packages = (Resolve-Path .\pacotes).Path
docker run --rm --mount type=volume,source=sperm-tracker-data,target=/data --mount "type=bind,source=$packages,target=/pacotes,readonly" sperm-tracker-api sperm-tracker import --bundle /pacotes/video13.zip --runs-dir /data/runs
```

Em uma instalação sem contêiner, use `uv run --locked sperm-tracker import --bundle <arquivo.zip> --runs-dir <pasta>`. A importação verifica a proveniência, registra os caminhos do novo ambiente e preserva os hashes dos insumos registrados para a comparação entre execuções. Para resultados maiores que o limite de 128 MiB por pacote, execute o rastreamento e a avaliação diretamente no backend com seus insumos montados.

## Vercel

1. Importe o repositório pelo painel do Vercel e selecione **Root Directory → `frontend`**.
2. O arquivo `frontend/vercel.json` configura Vite, `npm run build:vercel` e saída `dist`. Selecione Node.js 22.x.
3. Configure `VITE_API_BASE_URL` com a origem HTTPS do backend, sem o sufixo `/api`. Cadastre a URL final do frontend em `SPERM_TRACKER_FRONTEND_ORIGINS` na API.
4. Faça o deploy e confira **Visualização** e **Resultados** com um vídeo de demonstração.

Os valores `VITE_*` ficam visíveis no navegador. Use-os para endereços e mantenha credenciais no ambiente do servidor.

## Vídeos e arquivos de avaliação

Use o volume da API para o vídeo original vinculado a uma execução. A API verifica o hash do arquivo antes de exibi-lo e serve vídeo com solicitações por intervalo, essenciais para avançar na reprodução. Os insumos usados por OpenCV, pelo rastreador e pela avaliação precisam estar acessíveis ao backend.

Vercel suporta FastAPI em Functions. A instalação atual do rastreador usa arquivos persistentes e estado de simulação em processo. Uma migração dessa execução para Functions exigiria mover o estado e a fila para serviços persistentes e verificar os limites de duração e pacote. [Python no Vercel](https://vercel.com/docs/functions/runtimes/python) · [Vite no Vercel](https://vercel.com/docs/frameworks/frontend/vite) · [Armazenamento de vídeos no Vercel Blob](https://vercel.com/docs/vercel-blob/public-storage).
