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

## Documents

### `GET /api/`

Lists documents. The documents app is mounted at `/api/`, so the document index
currently lives at the API root.

Auth: Supabase bearer token.

Query parameters:

| Parameter | Values |
|-----------|--------|
| `q` | Text search across title, filename, category, source URL, and summary. |
| `category` | Exact category value. |
| `embedded` | `true` or `false`. |
| `has_summary` | `true` or `false`. |
| `year` | Upload year. |
| `month` | Upload month. |
| `sort` | `newest`, `oldest`, `title`, `category`. |
| `page` | Page number. |
| `page_size` | Page size, capped by the paginator. |

Response includes pagination metadata, filtered results, available categories,
years, months, and embedded counts.

### `GET /api/<document_id>/`

Fetches one document metadata record.

Auth: Supabase bearer token.

Optional query parameters:

| Parameter | Values |
|-----------|--------|
| `include_markdown` | `true` to include `extracted_markdown`. |

## Chat

Chat routes are also mounted under `/api/`.

### `GET /api/sessions/`

Lists chat sessions for the authenticated user.

### `POST /api/sessions/`

Creates a chat session for the authenticated user.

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
the GitHub Actions workflow that runs `python src/manage.py sync_nbe_docs`.

### `POST /api/etl/harvest/`

Auth: `X-Sync-Secret`.

Runs harvest and extraction for all configured PDF seeds. Returns a JSON summary
per seed with pages visited, documents created, and errors.

### `POST /api/etl/embed/`

Auth: `X-Sync-Secret`.

Runs embedding for documents that have Markdown but are not embedded, then runs
summary generation for embedded documents with no summary.

Returns counts for embedded documents, embed errors, summaries created, and
summary errors.

## Management Commands

Important operator commands:

```bash
python src/manage.py sync_nbe_docs
python src/manage.py sync_nbe_docs --skip-harvest
python src/manage.py sync_nbe_docs --skip-embed
python src/manage.py init_vector_store
```

`sync_nbe_docs` is the canonical ETL entry point. `init_vector_store` creates the
pgvector table when provisioning a database.
