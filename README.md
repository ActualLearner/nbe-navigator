# Birr AI

Find the official Ethiopian financial or tax rule that applies to you, in plain language, with
the source.

Birr AI collects the public documents of the National Bank of Ethiopia, the Ministry of Revenue,
the Ethiopian Capital Market Authority and the Ethiopian Securities Exchange into one searchable
library, and answers questions about them with citations that open the official document at the
cited page. Live at [birrai.tech](https://birrai.tech). Independent; not legal advice.

## Stack

| Layer | Technology |
|---|---|
| API | Python 3.12, Django 6, Django REST Framework (async views), on Heroku |
| Data | PostgreSQL with pgvector (chunk embeddings) and full-text search |
| Answers | Groq (`openai/gpt-oss-120b`), then Gemini and smaller Groq models |
| Embeddings | Gemini `gemini-embedding-001` |
| Auth | Backend-issued tokens: emailed codes, optional passwords, guest identities |
| Frontend | React 18, Vite, Tailwind, shadcn/ui, prerendered public pages, on Vercel |
| Ingestion | Per-source connectors, `pymupdf4llm`/`trafilatura` extraction, Heroku Scheduler |

## Local development

Requirements: Docker, Node 22 and [uv](https://docs.astral.sh/uv/) (which installs Python 3.12).

```bash
scripts/setup    # venv, node_modules, test database, git hooks; safe to re-run
scripts/check    # everything CI runs, ending in RESULT: PASS or RESULT: FAIL
```

To run the app itself:

```bash
cp backend/.env.example backend/.env      # fill in keys; see docs/reference/environment.md
cp frontend/.env.example frontend/.env
docker compose up --build                 # Postgres+pgvector, API on :8000, web on :3000
docker compose exec backend python src/manage.py sync_docs --all   # ingest documents
```

## Docs

Start at [`docs/README.md`](docs/README.md). The product is described in
[`docs/product.md`](docs/product.md), the vocabulary in [`GLOSSARY.md`](GLOSSARY.md), and how the
system works today in [`docs/reference/`](docs/reference/).

## License

MIT
