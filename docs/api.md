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
