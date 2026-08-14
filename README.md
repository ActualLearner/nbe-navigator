# NBE Navigator

![Django](https://img.shields.io/badge/Django-6.0-092E20?style=flat&logo=django&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat&logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat&logo=postgresql&logoColor=white)
![pgvector](https://img.shields.io/badge/pgvector-0.3-4169E1?style=flat&logo=postgresql&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-1.2-1C3C3C?style=flat&logo=langchain&logoColor=white)
![Groq](https://img.shields.io/badge/Groq-Llama%203.3%2070B-F55036?style=flat&logo=groq&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-gemini--embedding--001-8E75B2?style=flat&logo=googlegemini&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat&logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=flat)
![Status](https://img.shields.io/badge/Status-Work%20in%20Progress-yellow?style=flat)

> **AI-powered regulatory copilot for Ethiopian FinTech — built on a 100% free AI stack.**

NBE Navigator is a RAG (Retrieval-Augmented Generation) chatbot platform that lets you ask plain-English questions about [National Bank of Ethiopia](https://www.nbe.gov.et/) directives. The conversational assistant exposed by the project is called Birr AI. Instead of digging through dense PDF documents, founders, compliance officers, and engineers can query the system like a knowledgeable colleague.

```
POST /api/sessions/<uuid>/messages/ask/
{ "content": "What is the minimum capital requirement for a payment institution?" }
```

**Status:** Work in progress — core RAG pipeline, document index, and nightly synchronous ETL are implemented. Multi-tenancy is planned.

---

## Why This Exists

NBE directives are dense, constantly evolving, and notoriously hard to search. A single compliance mistake can cost a startup its operating license. This tool aims to make Ethiopian financial regulation accessible to everyone — from first-time founders to seasoned compliance teams.

---

## Tech Stack

| Layer            | Technology                                   |
| ---------------- | -------------------------------------------- |
| Backend          | Python 3.12, Django 6, Django REST Framework |
| Database         | PostgreSQL 16 + `pgvector` extension         |
| Embeddings       | Google Gemini API (`gemini-embedding-001`)   |
| LLM              | Groq API (Llama 3.3 70B)                     |
| AI Orchestration | LangChain                                    |
| PDF Extraction   | `pymupdf4llm` (custom ETL + cleanup)         |

**Cost to run: $0.** Both the Groq and Google Gemini APIs are free at the usage levels this project targets.

---

## Getting Started

### Prerequisites

- [Docker](https://www.docker.com/get-started) and Docker Compose
- A free [Groq API key](https://console.groq.com)
- A free [Google AI Studio key](https://aistudio.google.com)

### 1. Clone and configure

```bash
git clone https://github.com/your-username/nbe-navigator.git
cd nbe-navigator

cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env

# Edit backend/.env — add SECRET_KEY, SUPABASE_URL, GROQ_API_KEY, and GOOGLE_API_KEY.
# Edit frontend/.env — add your Supabase public URL and anon key.
```

### 2. Start the stack

```bash
docker compose up --build
```

The root Compose stack starts PostgreSQL with pgvector, the Django API, and the React/Vite frontend together. Migrations run automatically on first backend boot.

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`

### 3. Ingest documents

Run the same synchronous ETL command used by the nightly GitHub Actions workflow:

```bash
docker compose exec backend python src/manage.py sync_docs --all
```

The command harvests the configured NBE seed pages, registers new documents,
downloads and extracts one PDF at a time using `/tmp/nbe_pdf.pdf`, embeds
documents that already have Markdown, and generates summaries for embedded
documents.

### 4. Query the API

```bash
# Streams a Server-Sent Events response. Requires a Supabase bearer token and an
# existing session UUID (create one via POST /api/sessions/).
curl -N -X POST http://localhost:8000/api/sessions/<uuid>/messages/ask/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <supabase-access-token>" \
  -d '{"content": "What is the FX limit for payment institutions?"}'
```

---

## Project Structure

```
backend/
├── src/
│   ├── chat/                        # Chat session & message models, RAG view
│   │   └── services/rag_chain.py    # Core RAG chain (history-aware retriever)
│   ├── documents/                   # Document model, ETL services, API views
│   │   ├── connectors/               # Per-source connector classes + registry
│   │   ├── services/pdf_harvester.py # registration and PDF download helpers
│   │   ├── services/extractor.py     # pymupdf4llm → Markdown extraction
│   │   ├── services/embedder.py      # Markdown chunks → Gemini → pgvector
│   │   └── management/commands/sync_docs.py
│   ├── core/                        # Shared singletons (vector store, DB pool)
│   └── config/                      # Django settings, URLs, WSGI
├── Dockerfile
└── .env.example
frontend/
├── src/                             # React app
├── Dockerfile                       # Production static frontend image
└── .env.example
docker-compose.yml                   # Local full-stack dev
docs/
├── README.md                        # Map of all documentation
├── product/                         # PRDs (v1 shipped, v2 planned), handoff, ideas
├── decisions/                       # Decision logs (v1 + v2 D1–D42)
├── adr/                             # Architecture Decision Records
├── reference/                       # architecture, api, data-model, etl, environment
├── design/                          # UI design artifacts (screens, mockups)
├── agents/                          # Agent/skill configuration
└── archive/                         # Historical docs and fix write-ups
```

---

## Roadmap

### ✅ Phase 1 — MVP (current)

- Custom PDF → Markdown extractor preserving tables and multi-column layouts
- pgvector-backed RAG with session memory
- History-aware retriever (resolves pronouns in follow-up questions)
- Free AI stack: Groq LLM + Google Gemini embeddings
- Searchable document index and document detail API

### ✅ Phase 2 — Automated ETL / Document Sync

GitHub Actions runs nightly and calls `manage.py sync_docs --all`. The sync path
is single-process and synchronous: harvest, embed, then summarize. Manual
one-off triggers remain at `/api/etl/harvest/` and `/api/etl/embed/`. See
[`docs/reference/architecture.md`](docs/reference/architecture.md#11-ingestion-and-refresh) and
[`docs/reference/etl.md`](docs/reference/etl.md).

### ✅ Phase 3 — Frontend

A React/Vite web UI provides chat and document browsing experiences.

### 🔜 Phase 4 — v2

Multi-source ingestion, alerts, eval harness, multitenancy, private uploads, and
model tiers — specified in [`docs/product/prd-v2.md`](docs/product/prd-v2.md)
with decisions in [`docs/decisions/v2-decisions.md`](docs/decisions/v2-decisions.md).
(BYOK was considered and dropped — see D35/D36.)

---

## Docs

Start at [`docs/README.md`](docs/README.md) — the map of all documentation. Highlights:

- [`docs/reference/architecture.md`](docs/reference/architecture.md) — system architecture and ingestion boundaries
- [`docs/decisions/`](docs/decisions/) — product and architecture decision logs (v1 + v2)
- [`docs/adr/`](docs/adr/) — focused architecture decision records
- [`docs/product/prd.md`](docs/product/prd.md) — product requirements (v1, shipped)
- [`docs/product/prd-v2.md`](docs/product/prd-v2.md) — v2 requirements (planned)

---

## Contributing

Install local quality hooks before committing:

```bash
pip install pre-commit
pre-commit install
```

The repo config installs both `pre-commit` and `pre-push` hook types by
default. Black, isort, and flake8 must pass locally before a push succeeds.
GitHub Actions also runs the same checks and fails the backend CI job when they
fail.

---

## Environment variables

See [docs/reference/environment.md](docs/reference/environment.md) for the authoritative list of
required variables per surface (frontend build, backend runtime, ETL) and where
each is validated.

---

## License

MIT
