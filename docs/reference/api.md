# API Reference

This document describes the HTTP surface implemented by the backend. The
project is NBE Navigator; the conversational assistant is Birr AI.

## Authentication

Most product endpoints require a Supabase JWT:

```http
Authorization: Bearer <token>
```

The ETL trigger endpoints use a separate operator secret:

```http
X-Sync-Secret: <SYNC_SECRET>
```

## Health

### `GET /api/health/`

Auth: none.

Returns:

```json
{ "status": "ok" }
```

## Account

### `GET /api/account/`

Returns the authenticated user profile stored by the app. Supabase remains the
source of truth for authentication identity; this endpoint returns local profile
settings such as `full_name`, `organization`, `role`, `preferred_home`, and
account stats.

Auth: Supabase bearer token.

### `PATCH /api/account/`

Updates local account profile fields. Supported writable fields are
`full_name`, `organization`, `role`, and `preferred_home`. `preferred_home` must
be `chat` or `documents`. Email and password changes are handled by Supabase
Auth on the frontend.

Auth: Supabase bearer token.

## Documents

### `GET /api/documents/`

Lists documents. This is the canonical document index endpoint used by the
frontend.

Auth: Supabase bearer token.

Query parameters:

| Parameter | Values |
|-----------|--------|
| `q` | Text search across title, filename, category, source URL, and summary. |
| `category` | Exact category value; comma-separated values multi-select. |
| `source` | Source slug (e.g. `nbe`); comma-separated slugs (`nbe,esx`) multi-select (#76). Unknown slugs match nothing. |
| `embedded` | `true` or `false`. |
| `has_summary` | `true` or `false`. |
| `saved` | `true` or `false`, scoped to the authenticated user. |
| `file_type` / `document_type` | `pdf`, `doc`, `docx`, `xls`, `xlsx`, `csv`, `zip`, `html`, or `other`. |
| `recent` | `week`, `month`, or `quarter`, based on discovery date. |
| `year_from` | Minimum upload year. |
| `year_to` | Maximum upload year. |
| `sort` | `-created_at`, `created_at`, `-upload_year`, `upload_year`, `title`, `-title`, `category`, `-category`, `filename`, `-filename`. |
| `page` | Page number. |
| `page_size` | Page size, capped by the paginator. |

Response includes pagination metadata, filtered results, available categories,
available file types, a `sources` facet (slug, name, and document count per
institution, computed excluding the source filter itself), the filtered
upload-year range, embedded counts, document stats, richer computed metadata,
and whether each row is saved by the current user. Each result row carries its
institution as `source_slug` / `source_name` (#76).

Legacy compatibility: `GET /api/` currently serves the same document index.

### `GET /api/documents/categories/`

Categories grouped by source for the filter UI (#76): one group per Source
that has indexable documents, each carrying that source's category counts
over the whole public index. HTML-page documents are never included.

Auth: public (anonymous-friendly).

### `GET /api/documents/<document_id>/`

Fetches one document metadata record.

Auth: Supabase bearer token.

Optional query parameters:

| Parameter | Values |
|-----------|--------|
| `include_markdown` | `true` to include `extracted_markdown`. |

Legacy compatibility: `GET /api/<document_id>/` currently serves the same
document detail record.

### `GET /api/documents/saved/`

Lists documents saved by the authenticated user. Response shape matches the
paginated document index response.

Auth: Supabase bearer token.

### `POST /api/documents/<document_id>/save/`

Saves a document for the authenticated user. The operation is idempotent.
Returns the document metadata with `saved_by_current_user: true`.

Auth: Supabase bearer token.

### `DELETE /api/documents/<document_id>/save/`

Removes a saved document for the authenticated user. The operation is
idempotent. Returns the document metadata with `saved_by_current_user: false`.

Auth: Supabase bearer token.

## Chat

Chat routes are also mounted under `/api/`.

### `GET /api/sessions/`

Lists chat sessions for the authenticated user.

### `POST /api/sessions/`

Creates a chat session for the authenticated user.

### `POST /api/sessions/transfer-token/`

Mints a one-time token that lets a guest carry their chats into a real
account (#144). Callable only by an authenticated **anonymous** session
(guests); permanent accounts get `403`. The raw token is returned once —
only its SHA-256 hash is stored — and it expires after 15 minutes.

### `POST /api/sessions/claim/`

Redeems a transfer token: reassigns the anonymous user's chat sessions and
saved documents to the authenticated (permanent) user. Callable only by a
non-anonymous authenticated user. Tokens are single-use; an unknown,
expired, or already-used token returns `400` with a generic error.

### `GET /api/sessions/<uuid:pk>/`

Retrieves a session and its messages. Sessions are scoped to `request.user`.

### `PATCH /api/sessions/<uuid:pk>/`

Updates session fields supported by the serializer, such as the session name.

### `DELETE /api/sessions/<uuid:pk>/`

Deletes a session owned by the authenticated user.

### `GET /api/sessions/<uuid:session_id>/messages/`

Lists messages in a session owned by the authenticated user.

### `DELETE /api/sessions/<uuid:session_id>/messages/<int:pk>/`

Deletes one message in a session owned by the authenticated user.

### `POST /api/sessions/<uuid:session_id>/messages/ask/`

Sends a user message to Birr AI.

Auth: Supabase bearer token.

Body:

```json
{ "content": "What is the minimum capital requirement?" }
```

Behavior:

1. Validate the message.
2. Ensure the session belongs to the authenticated user.
3. Persist the human message.
4. Run the RAG chain.
5. Stream server-sent events as the answer is generated.
6. Persist the AI message and return final source URLs when available.

Response content type: `text/event-stream`.

## ETL Operator Endpoints

These endpoints are synchronous manual triggers. The nightly production path is
the GitHub Actions workflow that runs `python src/manage.py sync_docs --all`.

### `POST /api/etl/harvest/`

Auth: `X-Sync-Secret`.

Runs harvest and extraction for all active source connectors. Returns a JSON
summary per source with pages visited, documents created, and errors.

### `POST /api/etl/embed/`

Auth: `X-Sync-Secret`.

Runs embedding for documents that have Markdown but are not embedded, then runs
summary generation for embedded documents with no summary.

Returns counts for embedded documents, embed errors, summaries created, and
summary errors.

## Management Commands

Important operator commands:

```bash
python src/manage.py sync_docs --all --trigger scheduler
python src/manage.py sync_docs --source nbe --stage harvest
python src/manage.py sync_docs --source nbe --stage embed
python src/manage.py init_vector_store
```

`sync_docs` is the canonical ETL entry point; `--stage harvest|embed|summarize|all`
selects pipeline stages and `--trigger scheduler|manual|cli` records how the run
was invoked. Every invocation writes one `HarvestRun` per source, inspectable in
the Django admin. `init_vector_store` creates the pgvector table when
provisioning a database.
