# System Architecture

## Tech Stack

| Layer             | Technology                             | Reason                               |
| ----------------- | -------------------------------------- | ------------------------------------ |
| Backend Framework | Python 3.12, Django 6, DRF             | Mature, batteries-included           |
| Database          | PostgreSQL 16 + `pgvector`             | One DB for both app data and vectors |
| Embeddings        | Google Gemini (`gemini-embedding-001`) | Free, no PyTorch dependency          |
| LLM               | Groq API — Llama 3.3 70B               | Free tier, very fast inference       |
| AI Orchestration  | LangChain, LangChain Classic           | History-aware retriever, RAG chain   |
| PDF Extraction    | `pdfplumber` (custom)                  | Preserves tables as Markdown         |

**Total infrastructure cost: $0** — both AI APIs are free at the usage levels this project targets.

---

## High-Level Architecture

See [`diagrams/system-overview.md`](diagrams/system-overview.md) for the C4 context diagram showing how NBE Navigator relates to its users and external services.

---

## ETL Pipeline

> Diagram: [`diagrams/etl-pipeline.md`](diagrams/etl-pipeline.md)

The ETL pipeline converts raw NBE PDFs into searchable vector embeddings stored in PostgreSQL.

1. **Extract** — `extractor.py` reads PDFs with `pdfplumber`. Tables are converted to Markdown; multi-column layouts are normalised. Standard PDF loaders like `PyPDF2` flatten tables into unreadable strings that cause LLM hallucinations — the custom extractor avoids this entirely.
2. **Transform** — LangChain's `RecursiveCharacterTextSplitter` chunks the Markdown. Each chunk is sent to the Google Gemini API to generate a 768-dimension embedding vector.
3. **Load** — chunk text and embedding are stored in the `VectorChunk` table via `pgvector`. Directive metadata goes into `Document`.

### Phase 2 ETL — Automated Sync {#phase-2-etl}

The current ETL is triggered manually. Phase 2 replaces this with:

```mermaid
flowchart LR
    A[Celery Beat\nnightly schedule] --> B[Crawl NBE\ndirectives page]
    B --> C{New PDF\nfound?}
    C -- No --> D([Done])
    C -- Yes --> E[Download PDF]
    E --> F[Hash check\nagainst Document table]
    F -- Already ingested --> D
    F -- New --> G[Extract → Embed → Load]
    G --> D

    H([manage.py sync_nbe_docs]) --> B
```

- **Celery + Redis** — Beat scheduler triggers the crawl. Redis is the only new infrastructure required (can be added as a Docker service).
- **`sync_nbe_docs` command** — runs the same pipeline on demand without waiting for the schedule.
- **Idempotent** — documents are keyed by `source_url + content_hash`. Re-runs on unchanged directives are a no-op.

---

## RAG Query Pipeline

> Diagram: [`diagrams/rag-query-pipeline.md`](diagrams/rag-query-pipeline.md)

1. User sends `POST /api/chat/` with `{ session_id, message }`.
2. Django fetches chat history from PostgreSQL via `PostgresChatMessageHistory`.
3. A fast LLM call rewrites the user's message into a standalone query (resolves pronouns — see [ADR 5](ADRS.md#adr-5)).
4. The standalone query is embedded via Gemini and used to similarity-search `pgvector` (top-5 chunks).
5. LangChain combines context chunks + chat history + user message and sends to Groq LLM.
6. The answer is saved to the DB and returned as JSON.

---

## Data Model

> Diagram: [`diagrams/data-model.md`](diagrams/data-model.md)

Four core models, all in the same PostgreSQL database:

- **`Document`** — metadata for each NBE directive (title, source URL, issue date, content hash).
- **`VectorChunk`** — text chunk + `pgvector` embedding, foreign-keyed to `Document`.
- **`ChatSession`** — tracks a conversation session.
- **`ChatMessage`** — individual human/AI message turns within a session.

---

## Deployment

The full stack runs via Docker Compose — a single `docker compose up --build` starts both services:

```
┌─────────────────────────────────────┐
│           Docker Compose            │
│                                     │
│  ┌─────────────┐  ┌──────────────┐  │
│  │  nbe_backend│  │  nbe_postgres│  │
│  │  Django:8000│  │  PG16+vector │  │
│  │             │──│  :5432       │  │
│  └─────────────┘  └──────────────┘  │
└─────────────────────────────────────┘
```

Environment is configured entirely through `.env` via a single `DATABASE_URL`. See `.env.example`.

---

## Further Reading

- [`ADRS.md`](ADRS.md) — detailed rationale behind every major technology choice
- [`requirements.md`](requirements.md) — full product requirements and future phases
- [`diagrams/`](diagrams/) — standalone Mermaid diagrams

