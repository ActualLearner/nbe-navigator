# API Reference — NBE Navigator

This document lists the HTTP API endpoints exposed by this project. The conversational assistant provided by the platform is named **Birr AI**; the platform/project name is **NBE Navigator**.

Notes on status:
- **Completed**: endpoint implemented and available in code.
- **Needs config**: implemented but requires environment or external services (e.g., `SYNC_SECRET`, Supabase, LLM/embeddings) to function end-to-end.
- **Not implemented**: placeholder or planned, no implementation found.

## Authentication
- Most API endpoints require authentication using Supabase JWTs. Provide an `Authorization: Bearer <token>` header. See `users.authentication.SupabaseJWTAuthentication` for details.

## Endpoints

### Health
- URL: `GET /api/health/`
- Auth: No
- Description: Basic health check for the API. Returns `{ "status": "ok" }`.
- Status: Completed

### Admin UI
- URL: `/admin/`
- Auth: Django admin auth
- Description: Django admin interface (not a JSON API).
- Status: Completed

### ETL / Sync endpoints
These endpoints are protected by a pre-shared secret passed in the `X-Sync-Secret` header. The secret must be set in the runtime settings as `SYNC_SECRET`.

- URL: `POST /api/etl/harvest/`
  - Auth: X-Sync-Secret header required
  - Description: Queue the parallel harvest chord. Each PDF seed runs as its own Celery task and the callback queues embedding/summarization.
  - Status: Needs config (implemented; requires `SYNC_SECRET` and Redis)

- URL: `POST /api/etl/embed/`
  - Auth: X-Sync-Secret header required
  - Description: Queue the embedding worker. It processes harvested documents with extracted markdown and then triggers summarization.
  - Status: Needs config (implemented; requires `SYNC_SECRET` and Redis)

- URL: `POST /api/sync/`
  - Auth: X-Sync-Secret header required
  - Description: Compatibility alias for the older full ETL flow. Queues the full sync task.
  - Status: Needs config (implemented; requires `SYNC_SECRET` and Redis)

- URL: `POST /api/sync/extract/`
  - Auth: X-Sync-Secret header required
  - Description: Compatibility alias for extract-only harvesting. Queues the parallel harvest/extract group without embedding.
  - Status: Needs config (implemented; requires `SYNC_SECRET` and Redis)

- URL: `POST /api/sync/reembed/`
  - Auth: X-Sync-Secret header required
  - Description: Compatibility alias for the embedding worker. Queues pending-document embedding and summarization.
  - Status: Needs config (implemented; requires `SYNC_SECRET` and Redis)

### Chat API (sessions & messages)
Base path: `/api/` (the chat app is included under this path). All chat endpoints require authentication via Supabase JWT.

- URL: `GET /api/sessions/`
  - Auth: Bearer token (Supabase JWT)
  - Description: List chat sessions for the authenticated user.
  - Status: Completed

- URL: `POST /api/sessions/`
  - Auth: Bearer token
  - Description: Create a new chat session for the authenticated user.
  - Status: Completed

- URL: `GET /api/sessions/<uuid:pk>/`
  - Auth: Bearer token
  - Description: Retrieve session details (including messages) for a session owned by the authenticated user.
  - Status: Completed

- URL: `DELETE /api/sessions/<uuid:pk>/`
  - Auth: Bearer token
  - Description: Delete a session owned by the authenticated user.
  - Status: Completed

- URL: `POST /api/sessions/<uuid:session_id>/messages/ask/`
  - Auth: Bearer token
  - Description: Send a user message to Birr AI for the given session. Validates input, persists the human message, runs the RAG chain (LLM + retriever), persists the AI reply, and returns the AI message. Response includes `source_urls` when available.
  - Status: Needs config (implemented; depends on embedding/LLM backends and their credentials to function fully)

- URL: `GET /api/sessions/<uuid:session_id>/messages/`
  - Auth: Bearer token
  - Description: List messages in the session (owned by the authenticated user).
  - Status: Completed

- URL: `DELETE /api/sessions/<uuid:session_id>/messages/<int:pk>/`
  - Auth: Bearer token
  - Description: Delete a specific message in a session.
  - Status: Completed

## Notes and Dependencies
- Authentication: The project uses Supabase JWTs. Ensure `SUPABASE_URL` (and related secrets) are configured in settings for auth to work.
- ETL endpoints: Require `SYNC_SECRET` in `config.settings` (or environment) and Redis/Celery to be available; without it, they return `503 Sync not configured.`.
- RAG / Chat endpoint: While the endpoint is implemented, it depends on working embedding and LLM services (Google Gemini embeddings or other configured embeddings, and Groq LLM). If these credentials are not configured, calls will fail with 503 / internal errors.
- Management commands: several document ingestion and vector-store initialization tasks are available as Django management commands (e.g., `ingest_docs`, `init_vector_store`, `refresh_html_documents`) — these are CLI utilities rather than HTTP endpoints. See `src/documents/management/commands/`.

If you'd like, I can:
- mark specific endpoints as fully tested (I can run smoke tests against local/dev environment),
- or create a short Postman/HTTP collection (JSON) listing all endpoints with example requests.
# API: surface endpoints and contracts

This document provides a concise reference for the backend API surface used by the frontend and by operators.

Auth
- Standard bearer token or session-based auth (Django auth). Admin/ingest endpoints must be protected.

Sessions
- `GET /api/sessions/` — list sessions for the authenticated user. Returns `id`, `name`, `message_count`, `created_at`.
- `POST /api/sessions/` — create a session. Body: `{}` or `{ "name": "Optional" }`. Binds to `request.user`.
- `GET /api/sessions/{session_id}/` — retrieve session + messages.
- `DELETE /api/sessions/{session_id}/` — delete a session and its messages.

Messages
- `GET /api/sessions/{session_id}/messages/` — list messages for session (paginated by created_at).
- `DELETE /api/sessions/{session_id}/messages/{message_id}/` — remove a message.

Chat: ask endpoint
- `POST /api/sessions/{session_id}/messages/ask/`
  - Body: `{ "content": "user question text" }`
  - Behavior: validates ownership of session, persists human message, calls RAG service (`RagChatBot`), persists AI reply, optionally updates session `name` on first answer.
  - Response: `201 Created` with the saved AI message object.

Documents / Index
- `GET /api/documents/` — document index with filters and pagination.
  - Query parameters: `q` (text), `category`, `start_date`, `end_date`, `sort`, `page`, `page_size`.
  - Returns: list of document metadata (title, category, publication date when available, file type, file size if available, source_url, source_page, short_summary).
- `GET /api/documents/{id}/` — document detail record. Optionally return `extracted_markdown` when `?include_markdown=true` (protected or rate-limited if large).

Semantic Search / Discovery
- `GET /api/search/` or `POST /api/search/` — semantic query against the vector store.
  - Query: `{ "q": "search text", "filters": { ... } }` or `?q=`
  - Returns: list of matching documents (grouped by `source_url`) and relevance metadata.

Ingestion / Admin
- Management commands and scheduled jobs are the primary operators for ingestion (`python manage.py sync_nbe_docs`, `ingest_docs`, `init_vector_store`).
- Optionally expose protected admin endpoints for triggering a manual sync or reindex, e.g. `POST /api/admin/ingest/sync/` (must be admin-only).

Notes
- API contracts should avoid returning long LLM-generated content unless explicitly requested.
- The frontend must use structured document queries for document-availability and collection questions; semantic search is a secondary tool.
