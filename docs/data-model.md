# Data Model (summary)

This document lists the primary entities and important fields used by the backend. Field types reflect Django model fields.

- `Document` (backend/src/documents/models.py)
  - `filename` (str)
  - `title` (str, optional)
  - `source_url` (str, unique): canonical NBE download URL — primary dedupe key.
  - `source_page` (str, optional): page where the link was discovered.
  - `category` (str, optional)
  - `upload_year`, `upload_month` (ints, optional)
  - `embedded` (bool): whether chunks/embeddings have been written to the vector store.
  - `created_at`, `updated_at` (timestamps)
  - Notes: `source_url` must remain unique. `embedded` is the canonical signal that the document is indexed for retrieval. Store extracted Markdown permanently as an artifact associated with the `Document` (not required in the model shown here but recommended).

- `HtmlDocument` (backend/src/documents/models.py)
  - `title`, `source_url` (unique), `category`
  - `content_markdown` (text) — extracted HTML converted to Markdown for chat use
  - `content_hash` (str) — to detect content changes
  - `embedded` boolean — if the HTML page has been embedded into the vector store
  - `last_synced_at`, `created_at`

- `ChatSession` (backend/src/chat/models.py)
  - `id` (UUID primary key)
  - `user` (FK to `users.User`, nullable for unauthenticated or system sessions)
  - `name` (optional): user-visible title created on first AI response
  - `created_at`

- `ChatMessage` (backend/src/chat/models.py)
  - `session` (FK)
  - `role` (enum: `human` / `ai`)
  - `content` (text)
  - `created_at`

- Optional ETL helpers (recommended additions)
  - `processing_by` (str, nullable) — worker id claiming this `Document` while processing
  - `processing_started_at` (timestamp, nullable)
  - `etl_config` table (key TEXT PRIMARY KEY, value JSONB) — store durable flags like `resume_after` (timestamp) and run-level options

Idempotency and invariants
- `source_url` uniqueness prevents accidental duplicate `Document` rows.
- Embeddings must include stable metadata (for example `source_url` and `filename`) so repeated writes are idempotent.
- Keep extracted Markdown persisted alongside the `Document` so re-extraction is unnecessary on retries.

Indexes and queries
- Index `embedded` for quick queries of pending documents.
- Index `source_url` and `category` for search and filters.
