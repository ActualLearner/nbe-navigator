# Fix #43 — Backend hygiene cluster

**Issue:** https://github.com/ActualLearner/nbe-navigator/issues/43
**Severity:** P2 — no single item blocks core flows, but each causes confusing
behaviour or hides risk.
**Branch:** `fix/backend-hygiene` (cut from `origin/main`).

Four independent sub-fixes.

## 6a — Duplicate `documents.urls` include

`backend/src/config/urls.py` mounted `documents.urls` twice:
```python
path("api/documents/", include("documents.urls")),
path("api/", include("documents.urls")),  # legacy
```
The second mount put the document index at bare `/api/`, `/api/saved/`,
`/api/<int>/`, etc. — overlapping `users.urls` (also mounted at `/api/`) and
producing ambiguous routing and reverse() targets.

**Verified safe to remove:** the frontend (`frontend/src/lib/api.js`) calls only
`/api/documents/...`; every route in `documents/urls.py`
(`""`, `saved/`, `<int:pk>/`, `<int:pk>/save/`) remains available under the
`/api/documents/` mount. Nothing depends on the legacy prefix.

**Fix:** removed the legacy `path("api/", include("documents.urls"))` line.

## 6b — Orphaned human message on stream failure

`backend/src/chat/views.py` persists the human turn *before* the LLM call. The
streaming error handler then did `await human_msg.adelete()`, contradicting the
comment ("orphaned message is harmless") and, worse, making the user's message
vanish on error so a retry lost context.

**Fix:** on streaming failure, the human message is now **retained** (removed the
`adelete()` in the stream error handler; kept `logger.exception` and the error
SSE payload). The comment above creation now states the message is intentionally
retained. The *setup*-failure path (bot never created, no turn happened) still
deletes, and its comment is accurate.

**Test:** `ChatEndpointTests.test_human_message_retained_when_stream_fails`
patches `RagChatBot.create` to return a bot whose `stream_answer` raises, drains
the async streaming body so the error handler runs, and asserts the human
`ChatMessage` still exists and the error payload was emitted.

## 6c — Required env vars documented in one place

Added `docs/environment.md`: a table of every required variable per surface
(frontend build, backend runtime, ETL) and where each is validated, plus
optional/defaulted vars. Linked from `README.md`.

## 6d — `EMBEDDINGS_MODEL` failed late

`core/embeddings.get_embeddings()` raised `ValueError` lazily on first use, so a
missing `EMBEDDINGS_MODEL` surfaced as a mid-request 503 during chat/ETL.

**Fix:** added `"EMBEDDINGS_MODEL"` to the production `required_vars` list in
`config/settings.py`, so it fails at startup like the other required keys.

## Verification

```bash
cd backend
DJANGO_SETTINGS_MODULE=config.settings DATABASE_URL="sqlite://:memory:" \
  SECRET_KEY=x DEBUG=True VECTOR_ADAPTER=dummy GROQ_API_KEY=x GOOGLE_API_KEY=x \
  SUPABASE_URL=x EMBEDDINGS_MODEL=x \
  venv/bin/python src/manage.py test chat documents users
```
All pass, including the new 6b test.

## Acceptance criteria

- [x] `documents.urls` included once; no frontend route lost.
- [x] Human message retained on stream failure, with a test; code/comment agree.
- [x] Required env vars documented in one place.
- [x] Missing `EMBEDDINGS_MODEL` fails at startup in production.
