# Univ Copilot

An internal AI chatbot that lets users query a corpus of documents in plain Turkish and get sourced, citable answers.

## The client

**Universito** — client that internal chat application is created for.

## Stack

| Layer            | Choice                                              |
| ---------------- | --------------------------------------------------- |
| Backend          | Python + FastAPI                                    |
| Frontend         | Vite + React SPA + TypeScript                       |
| Database         | Supabase Postgres (users, chats, documents, chunks) |
| Migrations       | SQLAlchemy models + Alembic                         |
| Retrieval        | Supabase `pgvector` + Postgres full-text search     |
| Auth             | Supabase Auth (email only)                          |
| Hosting          | Railway                                             |
| LLM + embeddings | OpenAI                                              |

## Repo layout

```text
document-copilot/
├── AGENTS.md           # agent instructions (read first)
├── README.md           # this file
├── data/               # Turkish university markdown corpus for PoC
├── docs/
├── backend/            # FastAPI service
└── frontend/           # React SPA (Vite)
```

## Prerequisites

Install these before setting up `backend/` or `frontend/`:

| Tool                                                          | Version   | Used for                          | Install                                                      |
| ------------------------------------------------------------- | --------- | --------------------------------- | ------------------------------------------------------------ | --- |
| [Python](https://www.python.org/downloads/)                   | 3.11+     | Backend runtime                   | OS package manager or python.org                             |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | latest    | Backend deps                      | `curl -LsSf https://astral.sh/uv/install.sh                  | sh` |
| [Node.js](https://nodejs.org/)                                | 20+ (LTS) | Frontend toolchain                | nodejs.org or `nvm install --lts`                            |
| [pnpm](https://pnpm.io/installation)                          | latest    | Frontend package manager          | `corepack enable && corepack prepare pnpm@latest --activate` |

You also need accounts/keys for external services once the app is wired up. Start with [docs/guides/supabase-setup.md](docs/guides/supabase-setup.md) (account + project), then create an [OpenAI API key](https://platform.openai.com/api-keys) when the LLM layer is wired up.

## Running locally

Start with [docs/guides/supabase-setup.md](docs/guides/supabase-setup.md), then create env files for both services.

Backend env:

```bash
cd backend
cp .env.example .env
```

Fill these values in `backend/.env`:

- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`
- `DATABASE_URL` using the direct Supabase Postgres connection, not the transaction pooler
- `OPENAI_API_KEY`
- `ALLOWED_ORIGINS=http://localhost:5173`

Frontend env:

```bash
cd frontend
cp .env.example .env
```

Fill these values in `frontend/.env`:

- `VITE_API_BASE_URL=http://localhost:8000`
- `VITE_SUPABASE_URL`
- `VITE_SUPABASE_ANON_KEY`

Install dependencies and migrate the database:

```bash
cd backend
uv sync
uv run alembic upgrade head

cd ../frontend
pnpm install
```

Run the backend:

```bash
cd backend
uv run uvicorn app.main:app --reload
```

Run the frontend in another terminal:

```bash
cd frontend
pnpm dev
```

Open the Vite URL, usually `http://localhost:5173`.

Useful checks:

```bash
cd backend
uv run pytest -m "not integration"
uv run ruff check .
uv run python scripts/smoke_retrieval.py

cd ../frontend
pnpm lint
pnpm build
```

## Sample university documents

The PoC corpus lives in `data/` as Turkish university markdown files (academic calendar, tuition, curriculum, scholarships, housing, exams, Erasmus, graduation, library, clubs).

Load documents into Supabase, then chunk and embed:

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run python -m ingest.load_source_documents
uv run python -m ingest.chunk_and_embed --all
```

Update an existing corpus:

```bash
# Re-run metadata loading; existing rows are skipped by default.
cd backend
uv run python -m ingest.load_source_documents

# Ingest only new documents; existing chunks are skipped by default.
uv run python -m ingest.chunk_and_embed --all
```

Force-refresh chunks for one document after changing chunking logic:

```bash
cd backend
uv run python -m ingest.chunk_and_embed --slug 01-akademik-takvim-2025-2026 --force
```
