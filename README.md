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

### Área de cobertura

No momento, a aplicação atende apenas **Teresina-PI**. O depósito de partida da demonstração (`scripts/seed_demo.py`) fica no Centro de Teresina, e as rotas saem dele e voltam para ele. Os dados de exemplo (`docs/demo/pedidos-teresina.csv`) e a operação no fuso `America/Fortaleza` (UTC-3) seguem a mesma região.

A restrição é operacional, não técnica: a geocodificação aceita qualquer endereço do Brasil e o app não bloqueia entregas fora de Teresina. Cadastre apenas endereços da cidade. O modo demo do frontend (`VITE_USE_MOCK=true`) ainda usa coordenadas fictícias de Salvador-BA.

## Estado atual

O MVP está funcional e em desenvolvimento ativo. O repositório é um monorepo com cinco partes:

- **`route_engine/`** — motor de otimização em Python com Google OR-Tools. Valida o problema (CVRP com janelas de entrega e capacidade) e devolve a sequência de paradas por veículo.
- **`backend/`** — API FastAPI (Python 3.11+). Cadastro, edição e exclusão de entregas, depósitos, veículos e rotas; geocodificação via Nominatim; otimização delegada ao `route_engine`. Persistência em PostgreSQL (asyncpg + Alembic); os testes rodam em SQLite.
- **`apps/frontend/`** — aplicação React + Vite. Telas de entregas (cadastro manual, edição, exclusão, importação CSV), rota no mapa (Leaflet), visão do entregador, histórico de desfechos (entregas concluídas, com pendência ou canceladas) e dashboard de KPIs.
- **`scripts/`** — utilitários executados a partir da raiz: `seed_demo.py` (semeia dados de demonstração via API), `validacao_piloto.py` (simula operações piloto e registra métricas) e `comparar_rota_demo.py` (compara a ordem de cadastro do CSV de demonstração com a sequência do solver).
- **`docs/`** — `api.md` (contrato entre frontend e backend), `arquitetura-mvp.md` (decisões do MVP), `validacao-piloto.md` + `validacao-piloto-resultados.json` (validação da proposta junto a operações piloto) e `demo/` (CSV de pedidos de Teresina e `comparacao-rota.md`, a comparação ordem de cadastro × solver).

O fluxo de contribuição está descrito em `contributing.md`.

Os arquivos `index.html` e `app.html` na raiz são a apresentação interna do Hack Brasil, não a aplicação — basta abri-los no navegador para visualizá-los.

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
| `RESEND_API_KEY` | chave da conta Resend — envia o código de login por e-mail. Sem ela o código sai no log do serviço |
| `EMAIL_FROM` | remetente verificado no Resend, ex.: `JAS Easy Path <login@seudominio.com>` |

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
   # 1) peça o código de login (chega por e-mail)
   curl -X POST https://<api>.onrender.com/api/v1/auth/codigo \
     -H "Content-Type: application/json" -d '{"email":"voce@empresa.com"}'

   # 2) rode o seed com o código recebido — o script faz o login sozinho
   JAS_API_URL=https://<api>.onrender.com/api/v1 \
   JAS_AUTH_EMAIL=voce@empresa.com JAS_AUTH_CODIGO=123456 \
     python scripts/seed_demo.py --optimize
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

### Autenticação e segurança

O acesso é por **código temporário enviado por e-mail** (sem senha):

1. `POST /api/v1/auth/codigo` com `{"email": "..."}` → a API envia um código de 6 dígitos via Resend (expira em `AUTH_CODIGO_TTL_MINUTOS`, padrão 10 min; máx. `AUTH_MAX_TENTATIVAS_CODIGO` tentativas).
2. `POST /api/v1/auth/sessoes` com `{"email": "...", "codigo": "......"}` → devolve `token` + `expira_em`. Cada verificação **cria uma sessão nova** (válida por `AUTH_SESSAO_TTL_HORAS`, padrão 24h).
3. O frontend guarda o token e envia `Authorization: Bearer <token>` em todas as chamadas. `DELETE /api/v1/auth/sessoes/atual` encerra a sessão (logout).

Todos os endpoints exigem sessão, exceto `/auth/*` e `/health*`. No banco só ficam os **hashes** do código e do token. Qualquer e-mail consegue entrar — se for preciso restringir o piloto a e-mails cadastrados, é uma mudança pequena em `solicitar_codigo`.

- Sem `RESEND_API_KEY` a API roda em modo dev: o código é gravado no **log** do serviço em vez de enviado — útil em dev local, mas em produção configure a chave.
- Nunca commite `.env`, credenciais ou connection strings; as variáveis ficam nos dashboards das plataformas.

### Checklist manual (responsável pelas contas)

- [ ] Neon: criar projeto/database e copiar a connection string
- [ ] Resend: criar conta, verificar domínio e gerar API key
- [ ] Render: criar Blueprint (ou Web Service Docker) e preencher `DATABASE_URL`, `CORS_ORIGINS`, `RESEND_API_KEY`, `EMAIL_FROM` e `ORS_API_KEY` (opcional)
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
