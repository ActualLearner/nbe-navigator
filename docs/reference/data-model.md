# Data Model

This document summarizes the backend data model implemented in Django.

## `documents.Document`

Source: `backend/src/documents/models.py`

Represents one downloadable NBE file, currently PDFs discovered from configured
NBE seed pages.

| Field | Type | Notes |
|-------|------|-------|
| `id` | BigAutoField | Primary key. |
| `filename` | CharField | Filename from the source URL path. |
| `title` | CharField, blank | In English: the link text on the official site, or its translation. A link that only says "Read Here" or "View Fees", or a bare file name, becomes the words of the file name (`documents.services.titles`). |
| `original_title` | CharField, blank | The institution's own title when it is Amharic and `title` is a translation of it. |
| `source_url` | URLField, unique | Canonical NBE download URL and dedupe key. |
| `source_page` | URLField, blank | Page where the PDF link was discovered. |
| `category` | CharField, blank | Category from the configured seed. |
| `upload_year` | PositiveSmallIntegerField, nullable | Parsed from `/uploads/YYYY/MM/` when available. |
| `upload_month` | PositiveSmallIntegerField, nullable | Parsed from `/uploads/YYYY/MM/` when available. |
| `doc_kind` | CharField | `file`, `html_page` (read only to answer questions) or `duplicate` (the same file at a second address). People see and count only `file`: start such queries from `Document.objects.publications()`. |
| `embedded` | BooleanField | True after vectors have been written to pgvector. |
| `rough_vectors` | BooleanField | Four neighbouring passages share one vector, until no document waits ([ADR 0006](../adr/0006-shared-vectors-while-documents-wait.md)). |
| `english_extracted` | BooleanField | False when the extracted text is >90% Ethiopic (#69, D4/D5); those documents are excluded from embedding but remain listed in the index. |
| `extracted_markdown` | TextField, nullable | Durable, **English-only** Markdown extracted from the document. |
| `ocr_at` | DateTimeField, nullable | When a scan was read by OCR. NULL for documents with a text layer and scans not read yet. |
| `summary` | TextField, nullable | Short generated summary or fallback message. |
| `reference` | CharField, blank | The law's own reference, written one way: `SBB/97/2025`, `PROCLAMATION/1360`. |
| `repeals`, `amends` | JSONField lists | References this law repeals whole, or changes in part, read from its own text by rule (`documents.services.law_references`). `FXD/*/2024` means every FXD directive issued before that one. |
| `created_at` | DateTimeField | First discovery time. |
| `updated_at` | DateTimeField | Last metadata/content update time. |

Indexes:

- `source_url`
- `embedded`
- `search_vector` (GIN), a column Postgres generates from the title, filename, category,
  summary and the first 300,000 characters of the text. It is not a model field, because
  Django would then send it with every row. Only `documents.services.library_search`
  reads it.

Invariants:

- `source_url` remains unique.
- Original PDFs are temporary and are not stored in the database or repo.
- `extracted_markdown` is persisted so embedding and summary retries do not
  require another PDF download, and holds English-only text: Ethiopic-majority
  blocks are stripped at extraction time and the raw bilingual text is never
  stored (#69, decisions D4/D5).
- Whether a law was replaced or amended is never stored. `documents.services.law_status`
  works it out from `repeals` and `amends` of the other laws. After changing the reading
  rules, run `manage.py read_law_references` (`--dry-run` shows the changes).
- `embedded=False` plus non-empty `extracted_markdown` means the document is
  staged for embedding.
- `embedded=True` plus `summary=NULL` means the document is staged for summary.

## Vector Store

Source: `backend/src/core/pgvector_store.py` (raw SQL; created and upgraded by
`ensure_table`). Design: [ADR 0004](../adr/0004-vector-store-v2.md).

Chunk text and embeddings are stored in a pgvector table named
`corpus_chunks`.

| Column | Type | Notes |
|--------|------|-------|
| `langchain_id` | `uuid` | Primary key. |
| `content` | `text` | Chunk text, not null. |
| `langchain_metadata` | `jsonb` | Chunk metadata, not null, default `{}`. |
| `embedding` | `halfvec(1536)` | L2-normalised Gemini embedding, not null. |
| `content_tsv` | `tsvector` | Generated from `to_tsvector('english', content)` and stored for keyword search. |

Indexes:

- `corpus_chunks_pkey` — btree on `langchain_id`.
- `corpus_chunks_content_tsv` — gin on `content_tsv`.
- `corpus_chunks_source_url` — btree on
  `((langchain_metadata ->> 'source_url'))`.

`embedding` has no index on purpose: every search compares all vectors (ADR 0005).

`ensure_table` is idempotent. It converts an existing `vector(N)` column with
`N >= 1536` in place by truncating, renormalising and casting to
`halfvec(1536)`; it adds the generated `content_tsv` column and any missing
indexes. Incompatible embedding dimensions raise `RuntimeError` because the
corpus must be re-embedded.

Search runs vector-only when the query has no identifiers, or blends a vector
arm with an identifier keyword arm using Reciprocal Rank Fusion when
`exact_terms` finds identifiers. Metadata filters (`source_url`, `source`,
`doc_kind`) apply to both arms. If the query embedding fails, search falls back
to keyword-only ranking over `content_tsv` using
`replace(plainto_tsquery('english', query)::text, ' & ', ' | ')::tsquery`,
matching any term (OR), ranked by `ts_rank_cd` (tie-broken by
`langchain_id`), with the same metadata filters; a stop-words-only query
returns no chunks.

The embedding metadata includes:

- `source`: document filename.
- `source_title`: document title or filename.
- `source_url`: official NBE source URL.
- `doc_kind`: `file` or `html_page`.

The application does not maintain a custom `VectorChunk` Django model.

## Chat Models

Source: `backend/src/chat/models.py`

### `chat.ChatSession`

Represents one user-owned conversation.

| Field | Type | Notes |
|-------|------|-------|
| `id` | UUIDField | Primary key. |
| `user` | ForeignKey | Owner. |
| `name` | CharField | User-visible session name. |
| `created_at` | DateTimeField | Creation time. |

## `documents.SavedDocument`

Source: `backend/src/documents/models.py`

Stores a per-user saved-document bookmark for fast return visits to useful NBE
sources.

| Field | Type | Notes |
|-------|------|-------|
| `user` | ForeignKey | Owning local user. |
| `document` | ForeignKey | Saved downloadable document. |
| `note` | CharField, blank | Reserved for lightweight user notes. |
| `created_at` | DateTimeField | Save timestamp. |

Invariants:

- `(user, document)` is unique.
- Saved documents never affect ETL or document ingestion state.

### `chat.ChatMessage`

Represents one human or AI turn.

| Field | Type | Notes |
|-------|------|-------|
| `session` | ForeignKey | Parent session. |
| `role` | CharField | `human` or `ai`. |
| `content` | TextField | Message text. AI answers keep their canonical `[n]` citation markers. |
| `citations` | JSONField, default `[]` (also a DB default) | AI answer citations, one per marker: `{n, document_id, title, source_url, page, page_end}` (see `api.md`). `[]` for human turns and older answers. |
| `created_at` | DateTimeField | Creation time. |

Messages are ordered by `created_at`.

## Rate-limit counters

Source: `chat.models.RateLimitCounter`, spent by `chat.services.rate_limits`.

One row per owner, action (`chat_message`), window kind (`per_day`,
`per_minute`) and fixed UTC window start, holding `count`. The owner is
either a `user`, or a `client_key` for the guest network cap. A
`client_key` is a 32-character HMAC of the client's IP (IPv6 by /64); the
address itself is never stored. A check constraint requires exactly one
owner per row.

## User Model

Source: `backend/src/users/models.py`. Sign-in design: [ADR 0003](../adr/0003-own-auth.md).

| Field | Type | Notes |
|-------|------|-------|
| `public_id` | UUIDField, unique | Stable external id. Held the Supabase UUID before Dec 2026; existing rows kept theirs. |
| `email` | EmailField, blank | Lowercased. Unique among accounts (`users_unique_account_email`). Empty for guests. |
| `is_guest` | BooleanField | Backend-issued guest identity, no email. |
| `email_verified_at` | DateTimeField, null | Set when an emailed code is entered. |
| `password` | CharField, blank | Django password hash. Empty for guests and code-only accounts. |
| `full_name` / `organization` / `role` | CharField, blank | Profile. |
| `preferred_home` | CharField | `chat` or `documents`. |
| `created_at` / `last_seen_at` | DateTimeField | `last_seen_at` refreshes at most hourly. |

`RefreshToken`: SHA-256 hash of a rotating refresh token, its `family`, and
`used_at` / `revoked_at`. Reusing a rotated token revokes the family.

`EmailCode`: HMAC of a 6-digit code, its `purpose` (`sign_in`, `reset`,
`change_email`), expiry (10 minutes), and `attempts` (5 allowed). Codes per
address are capped at 5 per hour.

## Removed Models

The current synchronous ETL design does not use:

- `ETLConfig`
- `HtmlDocument`
- `processing_by` / `processing_started_at` fields on `Document`

Those belonged to earlier worker/claiming designs and are removed by the
documents app migrations.
