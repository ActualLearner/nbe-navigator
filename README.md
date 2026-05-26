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
POST /api/chat/
{ "session_id": 1, "message": "What is the minimum capital requirement for a payment institution?" }
```

**Status:** Work in progress — core RAG pipeline is functional. Automated document crawling and multi-tenancy are planned.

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

Place NBE PDF files in `backend/data/pdfs/`, then run:

```bash
# Extract PDFs → Markdown
docker compose exec backend python src/manage.py shell -c "
from documents.services.extractor import extract_all
extract_all()
"

# Embed and load into pgvector
docker compose exec backend python src/manage.py ingest_docs
```

### 4. Query the API

```bash
curl -X POST http://localhost:8000/api/chat/ \
  -H "Content-Type: application/json" \
  -d '{"session_id": 1, "message": "What is the FX limit for payment institutions?"}'
```

---

## Project Structure

```
backend/
├── src/
│   ├── chat/                        # Chat session & message models, RAG view
│   │   └── services/rag_chain.py    # Core RAG chain (history-aware retriever)
│   ├── documents/                   # Document & VectorChunk models
│   │   ├── services/extractor.py    # pymupdf4llm → Markdown ETL + cleanup
│   │   ├── services/embedder.py     # Chunk → Gemini embedding → pgvector
│   │   └── management/commands/ingest_docs.py
│   ├── core/                        # Shared singletons (vector store, DB pool)
│   └── config/                      # Django settings, URLs, WSGI
├── data/
│   ├── pdfs/                        # Raw NBE directive PDFs go here
│   └── extracted/                   # Auto-generated Markdown files
├── Dockerfile
└── .env.example
frontend/
├── src/                             # React app
├── Dockerfile                       # Production static frontend image
└── .env.example
docker-compose.yml                   # Local full-stack dev
docker-compose.prod.yml              # Production-style backend + frontend
docs/
├── prd.md                           # Product Requirements Document (PRD)
├── architecture.md                  # Architecture overview + diagrams
├── ADRS.md                          # Architecture Decision Records
└── diagrams/
    ├── system-overview.md           # C4 context diagram
    ├── etl-pipeline.md              # ETL flow diagram
    ├── rag-query-pipeline.md        # RAG sequence diagram
    └── data-model.md                # ER diagram
```

---

## Roadmap

### ✅ Phase 1 — MVP (current)

- Custom PDF → Markdown extractor preserving tables and multi-column layouts
- pgvector-backed RAG with session memory
- History-aware retriever (resolves pronouns in follow-up questions)
- Free AI stack: Groq LLM + Google Gemini embeddings

### 🔜 Phase 2 — Automated ETL / Document Sync

Scheduled Django worker/hosted job that scrapes the NBE directives page nightly, diffs against the existing `Document` table, and ingests only new PDFs. The sync path now runs in a single worker process with idempotent retries, and `manage.py sync_nbe_docs` remains available for on-demand syncs. See [`docs/architecture.md`](docs/architecture.md#11-ingestion-and-refresh) and [`docs/etl.md`](docs/etl.md).

### 🔜 Phase 3 — Frontend

A web UI so non-technical users (compliance officers, founders) can query directives without touching the API directly. Likely a lightweight React app that wraps the existing `/api/chat/` endpoint.

### 🔜 Phase 4 — Multi-tenancy & Private Uploads

Allow startups to securely upload their own business plans and internal policies to cross-reference against NBE rules. Each tenant gets isolated vector namespaces within pgvector.

### 🔜 Phase 5 — Bring Your Own Key (BYOK)

Let users supply their own Groq or OpenAI API keys to manage their own rate limits and keep API costs off the platform.

---

## Docs

For architecture diagrams, design decisions, and the full product spec:

- [`docs/architecture.md`](docs/architecture.md) — system architecture with ETL and RAG pipeline diagrams
- [`docs/ADRS.md`](docs/ADRS.md) — why specific technology choices were made
- [`docs/prd.md`](docs/prd.md) — product requirements document
- [`docs/diagrams/`](docs/diagrams/) — standalone Mermaid diagrams

---

## Contributing

---

## License

MIT
