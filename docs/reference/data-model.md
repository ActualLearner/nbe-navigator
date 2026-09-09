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
| `title` | CharField, blank | Human-readable link text or fallback filename. |
| `source_url` | URLField, unique | Canonical NBE download URL and dedupe key. |
| `source_page` | URLField, blank | Page where the PDF link was discovered. |
| `category` | CharField, blank | Category from the configured seed. |
| `upload_year` | PositiveSmallIntegerField, nullable | Parsed from `/uploads/YYYY/MM/` when available. |
| `upload_month` | PositiveSmallIntegerField, nullable | Parsed from `/uploads/YYYY/MM/` when available. |
| `embedded` | BooleanField | True after vectors have been written to pgvector. |
| `english_extracted` | BooleanField | False when the extracted text is >90% Ethiopic (#69, D4/D5); those documents are excluded from embedding but remain listed in the index. |
| `extracted_markdown` | TextField, nullable | Durable, **English-only** Markdown extracted from the document. |
| `summary` | TextField, nullable | Short generated summary or fallback message. |
| `created_at` | DateTimeField | First discovery time. |
| `updated_at` | DateTimeField | Last metadata/content update time. |

Indexes:

- `source_url`
- `embedded`

Invariants:

- `source_url` remains unique.
- Original PDFs are temporary and are not stored in the database or repo.
- `extracted_markdown` is persisted so embedding and summary retries do not
  require another PDF download, and holds English-only text: Ethiopic-majority
  blocks are stripped at extraction time and the raw bilingual text is never
  stored (#69, decisions D4/D5).
- `embedded=False` plus non-empty `extracted_markdown` means the document is
  staged for embedding.
- `embedded=True` plus `summary=NULL` means the document is staged for summary.

## Vector Store

Source: `backend/src/core/vector_store.py`

Chunk text and embeddings are stored in a pgvector table named
`nbe_directives`. LangChain owns the vector row format for MVP.

The embedding metadata includes:

- `source`: document filename.
- `source_title`: document title or filename.
- `source_url`: official NBE source URL.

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
| `content` | TextField | Message text. |
| `created_at` | DateTimeField | Creation time. |

Messages are ordered by `created_at`.

## User Model

Source: `backend/src/users/models.py`

The app stores a local user row keyed by Supabase identity.

| Field | Type | Notes |
|-------|------|-------|
| `supabase_id` | UUIDField, unique | Supabase `sub` claim. |
| `email` | EmailField | Cached Supabase user email. |
| `full_name` | CharField, blank | Local app profile name. |
| `organization` | CharField, blank | Local app profile organization. |
| `role` | CharField, blank | Local app profile role. |
| `preferred_home` | CharField | `chat` or `documents`. |
| `created_at` | DateTimeField | First local creation time. |
| `last_seen_at` | DateTimeField | Last local authenticated request time. |

## Removed Models

The current synchronous ETL design does not use:

- `ETLConfig`
- `HtmlDocument`
- `processing_by` / `processing_started_at` fields on `Document`

Those belonged to earlier worker/claiming designs and are removed by the
documents app migrations.
