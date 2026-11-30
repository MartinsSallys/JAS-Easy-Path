# JAS - Easy Path 

Proposta de uma ferramenta simples para organizar rotas de entrega de pequenos e médios comércios.

## Problema

Lojas com poucas dezenas de entregas por dia costumam organizar as paradas manualmente, usando a memória ou um mapa. Isso pode aumentar a distância percorrida, atrasar entregas com horário combinado, aumentar custos e deixar clientes insatisfeitos. Ferramentas profissionais de roteirização podem ser caras ou complexas para essas operações.

## Solução

O JAS - Easy Path organiza as entregas do dia e sugere uma sequência de paradas. O lojista informa os endereços e, quando necessário, as janelas de entrega e os dados do veículo. A rota pode ser compartilhada com o entregador, que abre as paradas em seu aplicativo de navegação. Ao final, registra entregas concluídas e pendências.

**Exemplo:** uma pizzaria informa 15 pedidos e seus endereços. O JAS - Easy Path sugere a ordem das paradas; o entregador abre a rota no Google Maps ou no Waze e registra os pedidos entregues ou pendentes.

## Escopo inicial

- Cadastro manual ou importação de entregas por planilha.
- Organização das paradas, com suporte a horários e capacidade do veículo.
- Compartilhamento da rota por link e abertura em aplicativo de navegação.
- Registro de entregas e pendências, com resumo diário de distância e tempo.

## Estado atual

O MVP está funcional e em desenvolvimento ativo. O repositório é um monorepo com cinco partes:

- **`route_engine/`** — motor de otimização em Python com Google OR-Tools. Valida o problema (CVRP com janelas de entrega e capacidade) e devolve a sequência de paradas por veículo.
- **`backend/`** — API FastAPI (Python 3.11+). Cadastro, edição e exclusão de entregas, depósitos, veículos e rotas; geocodificação via Nominatim; otimização delegada ao `route_engine`. Persistência em PostgreSQL (asyncpg + Alembic); os testes rodam em SQLite.
- **`apps/frontend/`** — aplicação React + Vite. Telas de entregas (cadastro manual, edição, exclusão, importação CSV), rota no mapa (Leaflet), visão do entregador, histórico de entregas canceladas e dashboard de KPIs.
- **`scripts/`** — utilitários executados a partir da raiz: `seed_demo.py` (semeia dados de demonstração via API), `validacao_piloto.py` (simula operações piloto e registra métricas) e `comparar_rota_demo.py` (compara a ordem de cadastro do CSV de exemplo com a sequência do solver).
- **`docs/`** — `api.md` (contrato entre frontend e backend), `arquitetura-mvp.md` (decisões do MVP), `validacao-piloto.md` + `validacao-piloto-resultados.json` (validação da proposta junto a operações piloto) e `demo/` (CSV de exemplo e comparação de rota).

O fluxo de contribuição está descrito em `contributing.md`.

Os arquivos `index.html` e `app.html` na raiz são a apresentação interna do Hack Brasil, não a aplicação — basta abri-los no navegador para visualizá-los.

## Testar a demo publicada

Site: **https://jas-easy-path.pages.dev**. A API fica no plano gratuito do Render, que hiberna: o primeiro acesso pode levar cerca de 1 minuto.

**CSV de exemplo:** [`docs/demo/pedidos-teresina.csv`](docs/demo/pedidos-teresina.csv). No GitHub, use o botão *Download raw file* ou o [link direto](https://raw.githubusercontent.com/MartinsSallys/JAS-Easy-Path/main/docs/demo/pedidos-teresina.csv). São 5 pedidos fictícios (nomes inventados, sem telefone) em locais públicos de Teresina-PI, com demanda 1 e janela em branco, que herda o expediente 08:00–18:00.

O ponto de partida já está pré-configurado no banco da demo, em Teresina: o depósito *CD Ficticio Neon*, no Centro, e uma van com capacidade para 15 pedidos. O site usa o primeiro depósito e o primeiro veículo ativos.

1. **Importar:** em **Entregas**, clique em **Importar CSV** e selecione o arquivo. Na pré-visualização, as 5 linhas devem aparecer como *Pronta para importar*, com janela *Expediente*. Clique em **Importar 5 entrega(s)**.
2. **Conferir os endereços:** a geocodificação acontece na importação. Se um endereço não for encontrado, nada é importado e a mensagem indica a linha. Depois da importação, a lista mostra TER-1001 a TER-1005 como *Aguardando saída*. O banco da demo é compartilhado e guarda pedidos de testes anteriores, então digite `TER-` na busca da lista para ver só os 5 pedidos do CSV. Ao gerar a rota, cada pedido vira um pino numerado no mapa; clique no pino ou em **Navegar ↗** para abrir o ponto no Google Maps. Os pinos devem cair em: TER-1001 Riverside Shopping (Jóquei), TER-1002 Teresina Shopping (Noivos), TER-1003 Palácio de Karnak (Centro), TER-1004 Parque Encontro dos Rios (zona Norte) e TER-1005 Estádio Albertão (zona Sul).
3. **Gerar a rota:** em **Rota**, clique em **Gerar primeira rota**. Se só os pedidos do CSV estiverem aguardando saída, a sequência sugerida é TER-1002 → TER-1001 → TER-1004 → TER-1003 → TER-1005, com **22,2 km · 86 min** e carga 5/15 (estimativas em linha reta). A comparação com a ordem de cadastro (24,840 km × 22,204 km) está em [`docs/demo/comparacao-rota.md`](docs/demo/comparacao-rota.md) e se refere apenas a esses cinco pedidos.
4. **Registrar entrega ou pendência:** abra **Visão do entregador** (`/entregador`). Na próxima parada, toque em **Entregue** → **Sim, entregue**. Para uma pendência, toque em **Pendência**, escolha o motivo, escreva uma observação opcional e toque em **Confirmar pendência**. O progresso no topo da tela do entregador mostra as baixas desta rota (ex.: 1/5).

Observações:

- **Outros endereços:** você pode cadastrar outros endereços em **Nova entrega** ou em outro CSV. A rota precisa respeitar a capacidade (até 15 pedidos, 1 pedido = 1 unidade), os horários (8 min de atendimento dentro da janela de cada pedido, saída e retorno entre 08:00 e 18:00) e os deslocamentos (estimados em linha reta a ~30 km/h). Endereços longe de Teresina ou janelas apertadas podem tornar a rota inviável; nesse caso o site mostra o erro e não gera a rota. Cadastre os pedidos antes de gerar a rota: enquanto a rota do dia tiver paradas em aberto, pedidos novos não entram nela.
- **Totais do painel:** os totais do **Resumo do dia** e os contadores de pedidos em **Entregas** e **Rota** somam todo o banco da demo, inclusive pedidos de testes anteriores. Não os apresente como resultado deste cenário. Os números do cenário são os da rota gerada e os da comparação.
- **Códigos únicos:** o código do pedido (coluna `pedido`) não se repete no banco. Reimportar o mesmo arquivo, ou qualquer CSV com um código já cadastrado, falha por duplicidade. Nenhuma linha é criada, e o site publicado mostra apenas *Failed to fetch* ([#49](https://github.com/MartinsSallys/JAS-Easy-Path/issues/49)). Para importar de novo, troque os códigos (ex.: `TER-2001`).
- **Horário:** a janela em branco termina às 18:00. Depois desse horário o painel marca esses pedidos como *Atrasada*, mas a rota continua sendo planejada a partir das 08:00.
- O banco da demo é compartilhado e não tem login: use apenas dados fictícios.

## Como rodar

### Opção 1 — Só o frontend (modo demo, sem backend)

```bash
cd apps/frontend
npm install
npm run dev   # http://localhost:5173
```

Com `VITE_USE_MOCK=true` (padrão do `.env.example`) o app usa dados fictícios — não precisa de backend, banco nem serviços externos.

### Opção 2 — Stack completa local

**Banco de dados** — suba o PostgreSQL via Docker:

```bash
docker compose up postgres
```

Ou use SQLite sem instalar nada, definindo a variável antes de subir a API:

```bash
# Linux/macOS
export DATABASE_URL="sqlite+aiosqlite:///./dev.db"
# Windows (PowerShell)
$env:DATABASE_URL = "sqlite+aiosqlite:///./dev.db"
```

As tabelas são criadas automaticamente na inicialização da API.

**Backend:**

```bash
cd backend
pip install -e ".[dev]"          # instala também o route_engine local
uvicorn app.main:app --reload    # http://localhost:8000 — docs em /docs
```

**Frontend** — com o backend de pé, aponte o app para a API real:

```bash
cd apps/frontend
npm install
# em .env.local: VITE_USE_MOCK=false e VITE_API_URL=http://localhost:8000/api/v1
npm run dev
```

Observações:

- `ORS_API_KEY` (OpenRouteService) é opcional: sem ela, a matriz de custos usa distância em linha reta (Haversine).
- O serviço `frontend` do `docker-compose.yml` ainda não possui Dockerfile — rode o app via `npm` como acima.

## Deploy (produção)

Arquitetura alvo: frontend no **Cloudflare Pages**, API no **Render** e banco no **Neon** (PostgreSQL). Nenhum serviço é publicado pelo repositório — a criação dos três é manual (checklist no fim da seção).

### 1. Neon (banco)

Crie o projeto e copie a connection string. A API usa o driver `asyncpg`:

```text
DATABASE_URL=postgresql+asyncpg://USER:SENHA@HOST/DB?ssl=require
```

`postgres://` e `postgresql://` também são aceitos — a API converte para `+asyncpg` e traduz `sslmode=require` → `ssl=require`, removendo `channel_binding` (que o asyncpg não aceita).

- **App (API):** use a URL **pooled** (host com `-pooler`) — é a `DATABASE_URL` do `neon deploy`.
- **Migrações manuais:** prefira a URL **direct** (`DATABASE_URL_UNPOOLED`). No container, o `alembic upgrade head` do boot usa a pooled e funciona normalmente.
- O `neon.ts` na raiz declara o serviço Postgres para o fluxo `neon init`/`neon deploy` (CLI do Neon); o link do projeto fica em `.neon` (ignorado pelo git).

### 2. Render (API)

Duas opções — em ambas o build usa o `backend/Dockerfile` com contexto na **raiz do repo** (necessário para instalar o `route_engine` local):

- **Blueprint:** Dashboard → *New → Blueprint* → este repo. O `render.yaml` cria o web service Docker; preencha as env vars marcadas `sync: false` no dashboard.
- **Manual:** *New → Web Service* → runtime **Docker**, `Dockerfile Path: backend/Dockerfile`, `Docker Build Context Directory: .` (raiz), health check `/api/v1/health`.

A imagem fixa Python 3.11 e o start roda `alembic upgrade head` antes do uvicorn, na porta `$PORT` fornecida pelo Render (sem `--reload`).

| Variável | Valor |
| --- | --- |
| `DATABASE_URL` | connection string do Neon (ver acima) |
| `CORS_ORIGINS` | URL **exata** do frontend, ex.: `https://jas-easy-path.pages.dev` |
| `AUTO_CREATE_TABLES` | `false` (já definido no `render.yaml`) |
| `ORS_API_KEY` | opcional |

### 3. Cloudflare Pages (frontend)

- *Root directory*: `apps/frontend` · *Build command*: `npm run build` · *Output*: `dist`
- Variável de build: `NODE_VERSION=22` (Vite 8 exige Node ≥ 20.19)
- Variáveis de ambiente:
  - `VITE_USE_MOCK=false`
  - `VITE_API_URL=https://<servico>.onrender.com/api/v1` — **incluindo `/api/v1`**; a variável é embutida no build, então mudá-la exige *retry deployment*

`apps/frontend/public/_redirects` já contém o fallback SPA (`/* → /index.html`), então abrir `/entregas`, `/rota` ou `/entregador` diretamente pela URL funciona.

### Migrações de banco em produção

O esquema é gerido pelo **Alembic** — `create_all` não altera tabelas existentes, por isso `AUTO_CREATE_TABLES=false` em produção e o boot roda `alembic upgrade head`.

- **Nova alteração de esquema** (ex.: migração do PR #36): gere a revisão com `cd backend && alembic revision --autogenerate -m "..."`, **revise o arquivo gerado** em `migrations/versions/` e commite. A migração `002_schema_sync` já alinhou o esquema aos modelos (havia desvios na `001_initial`), então o autogenerate deve conter **apenas** as alterações pretendidas — confirme com `alembic check` após um `upgrade head` local. No deploy seguinte ela é aplicada automaticamente.
- **Banco criado antes desta mudança** (tabelas do `create_all`, sem `alembic_version`): rode uma vez `cd backend && alembic stamp 001_initial` com `DATABASE_URL` do banco, e depois `alembic upgrade head`.
- Não deixe o `create_all` criar tabelas novas antes do `upgrade` na mesma base: a ordem errada faz o Alembic falhar com `table already exists`.

### Teste ponta a ponta (dados fictícios)

1. `curl https://<api>.onrender.com/api/v1/health/ready` → `{"status":"ready","database":"connected"}`.
2. Semeie depósito, veículo, entregas e rota de uma vez (idempotente — reexecutar não duplica):

   ```bash
   JAS_API_URL=https://<api>.onrender.com/api/v1 python scripts/seed_demo.py --optimize
   ```

   > **Data da rota:** `rota.data` é o **dia da operação no fuso do motorista** (`America/Fortaleza`, UTC-3), a mesma data que o frontend usa (data local do navegador). Nunca a data UTC do servidor — depois das 21h já virou o dia seguinte em UTC, mas ainda é o dia anterior aqui, e a rota fica invisível para o app até meia-noite local. Use `--date AAAA-MM-DD` para forçar outra data.
3. No site do Pages, cadastre 2–3 entregas fictícias, abra `/entregador` diretamente pela URL (valida o `_redirects`) e otimize a rota.
4. Confira os registros nas tabelas do Neon.

### Falhas comuns

- **404 ao abrir `/entregas` direto:** `_redirects` não chegou ao `dist` — confirme root `apps/frontend` e output `dist`.
- **Chamadas à API dão 404:** `VITE_API_URL` sem `/api/v1` no fim; corrija e refaça o deploy do Pages.
- **Erro de CORS no navegador:** `CORS_ORIGINS` diferente da URL exata do site (inclua `https://`, sem barra final; aceita lista por vírgula ou JSON).
- **`relation ... does not exist`:** migração não rodou — veja o log do deploy no Render; `alembic upgrade head` precisa executar antes do uvicorn.
- **`table already exists` no `alembic upgrade`:** o banco foi criado por `create_all` — rode `alembic stamp 001_initial` e repita o upgrade.
- **Falha/timeout ao conectar no Neon:** falta `?ssl=require`; o plano gratuito do Neon também hiberna — a primeira requisição pode demorar (`pool_pre_ping` já está ativo).
- **`The asyncio extension requires an async driver`:** `DATABASE_URL` sem `+asyncpg` — use `postgresql+asyncpg://...`.
- **Rota cadastrada via API/script não aparece no `/entregador`:** `rota.data` foi gravada com a data UTC do servidor, mas o app filtra pela data local do navegador — corrija com `PUT /api/v1/rotas/{id}` enviando `{"data":"<dia local>"}` (o `scripts/seed_demo.py` já usa `America/Fortaleza`).

### Segurança

- **A API ainda não tem autenticação nem autorização** — qualquer pessoa com a URL pode ler e alterar dados. Publique apenas para demonstração/piloto com dados fictícios até implementar auth.
- Nunca commite `.env`, credenciais ou connection strings; as variáveis ficam nos dashboards das plataformas.

### Checklist manual (responsável pelas contas)

- [ ] Neon: criar projeto/database e copiar a connection string
- [ ] Render: criar Blueprint (ou Web Service Docker) e preencher `DATABASE_URL`, `CORS_ORIGINS` e `ORS_API_KEY` (opcional)
- [ ] Render: anotar a URL pública `https://<servico>.onrender.com`
- [ ] Cloudflare Pages: criar o projeto (root `apps/frontend`, build `npm run build`, output `dist`, `NODE_VERSION=22`) com `VITE_USE_MOCK=false` e `VITE_API_URL=<url-do-render>/api/v1`
- [ ] Voltar ao Render e ajustar `CORS_ORIGINS` com a URL final do Pages
- [ ] Executar o teste ponta a ponta acima

## Testes e verificação

| Componente | Comando |
| --- | --- |
| Backend | `cd backend && pytest` |
| Route engine | `pytest` na raiz (Python ≥ 3.14, deps via Poetry) |
| Frontend | `cd apps/frontend && npm test` (Vitest) |
| Lint backend | `cd backend && ruff check app tests` |
| Lint frontend | `cd apps/frontend && npm run lint` (oxlint) |
| Typecheck | `cd apps/frontend && npx tsc -b` |
