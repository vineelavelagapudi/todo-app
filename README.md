# AI-Powered To-Do App

One small app that touches the whole stack: FastAPI + PostgreSQL + React, Google OIDC login, Swagger docs, Open-Meteo weather, Docker, Coolify and Cloud Run deploys, an LLM tool-calling agent, an MCP server, GitHub CI and pytest.

Live demo: https://todo-app-472799838346.asia-south1.run.app

## Architecture

```mermaid
flowchart LR
  UI[React UI] -->|session cookie| API[FastAPI /api]
  API --> DB[(PostgreSQL)]
  API --> OM[Open-Meteo]
  API --> G[Google OIDC]
  AG[Agent /api/agent/chat] -->|tool calls, Bearer| API
  AG --> LLM[LLM - Gemini or Anthropic]
  MCP[MCP server - stdio] -->|Bearer| API
```

Design choices:
- **One container**: FastAPI serves `/api/*` and the built React app (`/`). Same image runs on Compose, Coolify and Cloud Run.
- **Auth**: Google OIDC authorization-code flow (Authlib). The backend sets a signed session cookie for the browser and accepts short-lived Bearer JWTs for the agent, MCP and Postman.
- **Agent and MCP call the REST API**, not the DB, so they share auth and validation with the UI.

```
backend/app/        FastAPI app (main, db, models, schemas, auth, agent, routers/)
backend/tests/      pytest suite (SQLite in memory)
frontend/           Vite + React
mcp_server/         MCP server exposing the task tools
Dockerfile, docker-compose.yml, .github/workflows/
```

## 1. Run with Docker Compose (fastest)

```bash
cp .env.example .env        # optional for first run; defaults work with DEV_LOGIN=true
docker compose up --build
```
- App: http://localhost:8000 (click **Dev login**)
- Swagger: http://localhost:8000/api/docs, OpenAPI JSON: http://localhost:8000/api/openapi.json
- Add `GEMINI_API_KEY` (or set `AGENT_PROVIDER=anthropic` and `ANTHROPIC_API_KEY`) to `.env` to enable the agent, then `docker compose up -d --build`.

## 2. Run locally for development (VS Code)

```bash
docker compose up -d db                       # Postgres only, exposed on :5432

# backend (terminal 1)
cd backend && python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export $(grep -v '^#' ../.env | xargs)        # or use the VS Code launch config (F5), which loads .env
uvicorn app.main:app --reload --port 8000

# frontend (terminal 2)
cd frontend && npm install && npm run dev     # http://localhost:5173 (proxies /api to :8000)
```
Open the dev UI at **http://localhost:5173**. Tables are created on startup.

Practice SQL: `docker compose exec db psql -U todo -d todo`
```sql
SELECT * FROM tasks WHERE owner_id = 1 AND status = 'todo' ORDER BY id DESC;
INSERT INTO tasks (owner_id, title) VALUES (1, 'Learn Docker') RETURNING id;
UPDATE tasks SET status = 'done' WHERE id = 1 AND owner_id = 1;
DELETE FROM tasks WHERE id = 1 AND owner_id = 1;
SELECT status, count(*) FROM tasks GROUP BY status;
```

## 3. Google OIDC setup

1. Google Cloud Console, APIs & Services, Credentials, **Create OAuth client ID** (Web application).
2. Authorized redirect URIs: `http://localhost:8000/api/auth/callback` (add your Coolify and Cloud Run URLs later).
3. Put `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` in `.env`, and set `DEV_LOGIN=false` outside local dev.
4. When developing with the Vite server on :5173, the redirect still goes to `PUBLIC_URL` (:8000), so for Google login test via http://localhost:8000 (Docker) or use Dev login.

## 4. Tests and Swagger/Postman

```bash
cd backend && pytest -q
```
- Swagger: log in via the UI first (same browser session), then use **Try it out** at `/api/docs`.
- Postman: import `/api/openapi.json`; click **Get API token** in the UI (or `POST /api/auth/token`) and use it as a Bearer token.

## 5. AI agent

`POST /api/agent/chat {"message": "add buy milk and mark Learn Docker done"}`. The model returns `tool_use` blocks, `agent.py` executes them against the REST API with a short-lived token, returns `tool_result`s, and loops (max 6 steps) until the model answers. Two providers are supported, chosen by `AGENT_PROVIDER`:
- `gemini` (default in `.env.example` and Compose): needs `GEMINI_API_KEY`; model `GEMINI_MODEL=gemini-3.5-flash-lite`. Flash-Lite defaults to minimal thinking, which can cut multi-step tool use short, so the agent sets `GEMINI_THINKING_LEVEL=MEDIUM` (try `HIGH` if it misses steps). Get a key at Google AI Studio, or use Vertex AI by changing `genai.Client()` to `genai.Client(vertexai=True, project=..., location="global")`.
- `anthropic`: needs `ANTHROPIC_API_KEY`; model `AGENT_MODEL`. There is a naive per-process rate limit (10 requests/min/user); use a real limiter (Redis, API gateway) in production.

## 6. MCP server

```bash
cd mcp_server && pip install -r requirements.txt
export TODO_API_TOKEN=<token from the UI>      # TODO_API_URL defaults to http://localhost:8000/api
npx @modelcontextprotocol/inspector python server.py
```
Register with Claude Code: `claude mcp add todo -e TODO_API_TOKEN=<token> -- python /abs/path/mcp_server/server.py`

## 7. Deploy on Coolify

1. Push this repo to GitHub. In Coolify: **Project, New Resource, Public/Private Repository** (private needs the GitHub App or a deploy key).
2. Build pack **Dockerfile**, branch `main`, port **8000**.
3. Add a **PostgreSQL** resource in the same project. Copy its internal URL and convert it to `postgresql+psycopg://user:pass@host:5432/db`.
4. Environment variables: `DATABASE_URL`, `SECRET_KEY`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `AGENT_PROVIDER=gemini`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `PUBLIC_URL=https://todo.yourdomain.com`, `DEV_LOGIN=false`.
5. Set the domain to `https://todo.yourdomain.com` (Coolify's proxy issues TLS). Add `https://todo.yourdomain.com/api/auth/callback` to the Google OAuth client.
6. Health check path `/healthz`, then **Deploy**. Enable auto-deploy on push if you like.

## 8. Deploy on GCP Cloud Run

```bash
PROJECT=my-project; REGION=asia-south1; REPO=todo
IMG=$REGION-docker.pkg.dev/$PROJECT/$REPO/todo-app:v1

gcloud config set project $PROJECT
gcloud services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com
gcloud artifacts repositories create $REPO --repository-format=docker --location=$REGION
gcloud auth configure-docker $REGION-docker.pkg.dev

docker build --platform linux/amd64 -t $IMG .
docker push $IMG

# secrets (repeat for secret-key, gemini-key, db-url)
printf '%s' "$GOOGLE_CLIENT_SECRET" | gcloud secrets create google-client-secret --data-file=-

gcloud run deploy todo-app --image $IMG --region $REGION --allow-unauthenticated \
  --set-env-vars GOOGLE_CLIENT_ID=...,PUBLIC_URL=https://placeholder,DEV_LOGIN=false,AGENT_PROVIDER=gemini,GEMINI_MODEL=gemini-3.5-flash-lite \
  --set-secrets GOOGLE_CLIENT_SECRET=google-client-secret:latest,SECRET_KEY=secret-key:latest,GEMINI_API_KEY=gemini-key:latest,DATABASE_URL=db-url:latest
```
- You may need to grant the Cloud Run service account `Secret Manager Secret Accessor`.
- Database: easiest is an external managed Postgres (Neon/Supabase). For Cloud SQL, add `--add-cloudsql-instances PROJECT:REGION:INSTANCE` and use the unix-socket host in `DATABASE_URL`.
- After the first deploy: `gcloud run services update todo-app --region $REGION --update-env-vars PUBLIC_URL=https://<service-url>.run.app`, and add `/api/auth/callback` on that URL to the Google OAuth client.
- Cloud Run injects `$PORT` (8080); the Dockerfile and the agent honor it. Containers are stateless and can scale to zero (cold starts).

## 9. Git and CI/CD

```bash
git init && git add . && git commit -m "feat: initial todo app"
git branch -M main && git remote add origin git@github.com:<you>/todo-app.git && git push -u origin main
```
Workflow: protect `main`, work on `feat/*` branches with small commits (`feat: add task filter`), open a PR, merge when CI is green.
- `.github/workflows/ci.yml`: backend pytest, frontend build, Docker build on every PR.
- `.github/workflows/deploy-cloudrun.yml`: manual deploy to Cloud Run (needs Workload Identity Federation, see file header).

## Known simplifications

- `create_all` instead of Alembic migrations.
- Session cookies are signed but not revocable server-side.
- Rate limiting is in-memory and per process.
- The agent calls its own API over HTTP on purpose (to learn); production code would share a service layer.

Built while learning full-stack development
