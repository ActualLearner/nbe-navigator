# NBE Navigator (Birr AI) — Project Overview

> A deep walkthrough of what this project does, how it is built, how faithfully it
> tracks its own design documents, and the places where it shows genuinely good
> architecture and genuinely good Django.

This document was written by reading the code and the `docs/` set side by side.
Where the implementation and the documentation diverge, that is called out
explicitly rather than smoothed over.

---

## 1. What the Project Is

**NBE Navigator** is a Retrieval-Augmented Generation (RAG) platform for the
public documents of the **National Bank of Ethiopia (NBE)**. The user-facing
assistant is branded **Birr AI**. The goal is to make dense, slow-to-search
regulatory PDFs (directives, proclamations, regulations, guidelines, notices,
reports) accessible through two surfaces:

1. **A conversational chat** that answers plain-English questions and cites the
   official NBE source documents it used.
2. **A document index** — a searchable, filterable, sortable catalogue of every
   downloadable file discovered on `nbe.gov.et`, each linking back to the
   official source.

The headline operational constraint is **"cost to run: $0"** — the entire AI
stack runs on free tiers (Groq for the LLM, Google Gemini for embeddings,
GitHub Actions for scheduled ingestion, Supabase for auth).

### Tech stack at a glance

| Layer            | Technology                                                        |
| ---------------- | ----------------------------------------------------------------- |
| Backend          | Python 3.12, **Django 6 / Django REST Framework**, `adrf` (async DRF) |
| Database         | PostgreSQL 16 + **`pgvector`**                                     |
| Vector / RAG     | LangChain (`langchain-postgres` `PGVectorStore`)                  |
| Embeddings       | Google Gemini (`gemini-embedding-001`, 3072-dim)                  |
| LLM              | Groq (Llama 3.3 70B)                                              |
| PDF extraction   | `pymupdf4llm` + custom Markdown cleanup                          |
| Auth             | Supabase JWT (JWKS verification), local mirrored `User`           |
| Frontend         | React 18 + Vite + React Router, Supabase JS client               |
| Ingestion        | Synchronous Django management command on a nightly GitHub Action  |
| Serving          | ASGI (Uvicorn) for streaming; WhiteNoise for static               |

---

## 2. Functionality

### 2.1 Conversational chat (Birr AI)

- **Sessions and messages** are first-class, user-scoped resources. A user
  creates a `ChatSession`, then posts messages to it.
- **Streaming answers.** The ask endpoint
  (`POST /api/sessions/<uuid>/messages/ask/`) returns a `text/event-stream` of
  Server-Sent Events: tokens stream as the LLM generates them, and a final
  `done` event carries the persisted message, the source URLs, and (for the
  first turn) an auto-generated session title.
- **History-aware retrieval.** Follow-up questions that rely on pronouns
  ("summarize *it*", "what about *that* directive") are rewritten into
  standalone questions before retrieval, using the chat history.
- **Source citations.** Every answer collects the unique `source_url`s of the
  chunks it retrieved, so the UI can show "where this came from."
- **Auto-titling.** On the first message of a session, the model is asked to
  emit a 4–7 word title inside `<n>…</n>` tags; the backend strips the tag out
  of the answer and saves the title to the session.

### 2.2 Document index

- **Rich filtering** over a single `GET /api/documents/` endpoint: full-text-ish
  search (`q`) across title/filename/category/summary/source, category filter,
  `embedded`/`has_summary`/`saved` booleans, file-type filter, `recent`
  (week/month/quarter), and an upload-year range.
- **Sorting** by created date, upload year, title, category, or filename — each
  with a stable secondary sort.
- **Pagination** (24/page, capped at 48) with full metadata in the envelope:
  total count, page links, the set of categories present, the file types
  present, the year range, and embedding/summary stats.
- **Faceting that respects the active filter set** — the available categories
  and file types are computed from the filtered queryset *before* the category
  facet itself is applied, which is the correct behaviour for faceted search.

### 2.3 Document detail, saved documents, account

- **Detail view** returns one document's metadata, optionally including the full
  extracted Markdown (`?include_markdown=true`).
- **Saved documents** — idempotent per-user bookmarks (`POST`/`DELETE
  /api/documents/<id>/save/`), a saved list endpoint, and a `saved_by_current_user`
  flag injected into every document payload.
- **Account** — a local profile (`full_name`, `organization`, `role`,
  `preferred_home`) layered on top of Supabase identity, plus lightweight stats.

### 2.4 Ingestion (ETL)

A nightly GitHub Action runs one command — `python src/manage.py sync_nbe_docs`
— which executes three ordered stages:

1. **Harvest & extract** — scrape 11 configured NBE seed pages, **walking every
   result page** of the Search & Filter Pro infinite-scroll categories via
   `?sf_paged=N` (the initial HTML holds only ~9 of, e.g., ~207 directives),
   discover PDF links (following `/files/<slug>/` detail pages when needed),
   register `Document` rows keyed on `source_url`, then download **one PDF at a
   time** to a fixed temp path, extract Markdown with `pymupdf4llm`, and persist
   it. See ADR 0002.
2. **Embed** — chunk the persisted Markdown, embed via Gemini through LangChain,
   write vectors to pgvector, mark the document `embedded=True`.
3. **Summarize** — generate a short 1–2 sentence summary for each embedded
   document that lacks one.

---

## 3. Architecture

### 3.1 Repository shape

```
backend/
  src/
    config/      # settings, urls, asgi/wsgi, custom exception handler
    core/        # cross-app singletons: embeddings + vector store adapter
    users/       # Supabase JWT auth, local User mirror, account API
    documents/   # Document + SavedDocument models, index/detail API, the ETL
    chat/        # ChatSession/ChatMessage, RAG service, streaming endpoint
frontend/        # React + Vite SPA (chat, documents, detail, account, landing)
docs/            # PRD, architecture, ETL, data-model, API, decisions, ADRs
docker-compose*.yml, .github/workflows/   # local stack + CI + nightly ETL
```

The backend is cleanly split into **four Django apps with sharp
responsibilities** plus a `core` package for genuinely shared singletons. This
is textbook Django app modularity: `users` knows nothing about chat, `chat`
depends on `core` for retrieval, and `documents` owns both the index API and the
ingestion pipeline.

### 3.2 Request paths

**Sync product APIs** (documents, sessions CRUD, account, saved) are ordinary
DRF views/viewsets under `IsAuthenticated`.

**The one async path** is the chat ask endpoint. It uses `adrf` (async DRF) so
it can `await` the LangChain chain and stream tokens out over SSE while holding
the request open. This is a deliberate, surgical use of async — the rest of the
app stays synchronous and simple.

### 3.3 The ingestion state machine

The ETL's correctness rests on a **four-state machine encoded entirely in
`Document` columns** — there is no job queue, no broker, no status table:

| `extracted_markdown` | `embedded` | `summary` | Meaning                       |
| -------------------- | ---------- | --------- | ----------------------------- |
| NULL                 | False      | NULL      | discovered, not extracted yet |
| text                 | False      | NULL      | extracted, waiting to embed   |
| text                 | True       | NULL      | embedded, waiting to summarize |
| text                 | True       | text      | fully processed               |

Each stage selects exactly the rows in its input state and advances them. This
is what makes the pipeline **idempotent and resumable**: if the embedding
provider's daily quota is hit, a `DailyQuotaError` stops the embed stage
cleanly, the already-extracted Markdown stays in the database, and the next
night's run resumes from the embed stage **without re-downloading PDFs**.
`source_url` is `unique`, so re-discovery never creates duplicates. The whole
design is "at-least-once, made safe by idempotent stages" — documented in
`docs/adr/0001-etl-rate-limits.md` and implemented faithfully.

### 3.4 Memory discipline

PDFs are downloaded **one at a time** to a single fixed path
(`/tmp/nbe_pdf.pdf`), streamed to disk in 64 KB chunks, extracted, and deleted
in a `finally` block before the next download begins. The harvester even reads
`/proc/meminfo` to log live RAM usage per download. This is a direct response to
running on memory-constrained free CI runners — and the fixed path is a
deliberate choice so that accidental parallelism would be immediately visible.

### 3.5 Auth architecture

Supabase is the identity source of truth; Django keeps a **thin mirrored
`User`** keyed on the Supabase `sub` UUID. `SupabaseJWTAuthentication` verifies
tokens two ways:

1. **JWKS** (asymmetric ES256/RS256) — the modern Supabase path, with the JWKS
   client cached.
2. **Supabase Auth `/user` endpoint** — a fallback for older shared-secret
   projects, so the app never has to store the project's JWT secret.

On every authenticated request the user is **upserted from the verified
claims** (`get_or_create_from_claims`), so a local row always exists to hang
foreign keys off of. This is a clean "auth at the edge, local profile inside"
pattern.

---

## 4. How the Project Leverages Django's Full Capabilities

This is where the project is strongest. It is not a thin API-over-ORM CRUD app —
it reaches for a wide cross-section of Django's toolbox, and uses each piece for
the right reason.

### 4.1 Custom authentication backend (DRF)

`users/authentication.py` implements DRF's `BaseAuthentication` contract
(`authenticate` / `authenticate_header`) to bolt a *third-party* identity
provider onto Django's request lifecycle. Because it returns a real `User`
instance, the entire rest of the stack — `request.user`, `IsAuthenticated`,
queryset scoping — "just works" as if it were Django's native auth. That is the
power of programming to Django's interface instead of around it.

### 4.2 The ORM as a workflow engine

The ETL never reaches for Celery because it leans on ORM features that already
solve the problem:

- **`get_or_create` on a unique column** gives idempotent registration and
  deduplication for free (`register_document`).
- **Targeted `update_fields` saves** (`Document.objects.filter(pk=...).update(...)`)
  advance one column at a time without racing other fields or re-running
  `auto_now` side effects unintentionally.
- **State-selective querysets** (`.filter(embedded=False).exclude(extracted_markdown="")`)
  *are* the work queue.
- **Async ORM** (`aget`, `acreate`, `asave`, `async for`) is used in the chat
  endpoint so persistence happens inside the async request without thread
  offloading.

### 4.3 Management commands as the production entry point

`sync_nbe_docs` is a first-class `BaseCommand` with `--skip-harvest` /
`--skip-embed` flags. Making the canonical ingestion path a management command
(rather than a web endpoint or a Celery task) means it runs identically in
local dev, in `docker compose exec`, and in GitHub Actions — one code path,
three environments. `init_vector_store` is a second command used to provision
the pgvector table on a fresh database.

### 4.4 Streaming over ASGI

`StreamingHttpResponse(event_stream(), content_type="text/event-stream")` with
`X-Accel-Buffering: no` and `Cache-Control: no-cache` is Django's native answer
to SSE. Combined with `adrf`'s async views, the project streams LLM tokens
without WebSockets, Channels, or any extra infrastructure.

### 4.5 ViewSets, mixins, routers, and pagination

The chat app composes exactly the mixins it needs
(`ListModelMixin`, `CreateModelMixin`, `RetrieveModelMixin`, …) onto a
`GenericViewSet`, registers it with a DRF `DefaultRouter`, and subclasses
`PageNumberPagination` for the document index. This is idiomatic DRF — minimal
custom code, maximum framework leverage.

### 4.6 Centralized, humane error handling

A custom DRF `EXCEPTION_HANDLER` (`config/exceptions.py`) intercepts every API
error, logs it with method/path/view/status context, and rewrites the body into
`{ detail, user_message }` — a machine-readable detail plus a human-friendly
message mapped from the status code. The frontend's `api.js` reads
`user_message` directly, so error UX is consistent across the entire app from a
single backend chokepoint.

### 4.7 The rest of the framework, used where it fits

- **Migrations** carry real schema evolution — earlier worker-era fields
  (`processing_by`, `ETLConfig`, `HtmlDocument`) were *removed* via migrations,
  not left as dead columns.
- **Model `Meta`** declares named indexes and a `UniqueConstraint`
  (`(user, document)` for saved bookmarks) at the database level.
- **`TextChoices`** models the chat message role enum.
- **WhiteNoise + `CompressedManifestStaticFilesStorage`** serves static assets
  in production without a separate web server.
- **`django.contrib.admin`** is wired up for operational inspection.
- **Logging** is configured for 12-factor stdout streaming with a DEBUG/INFO
  switch driven by env.

---

## 5. Parts That Show Great Architecture / Important Concepts

These are the spots worth studying as examples of doing it right.

### 5.1 The vector-store adapter seam (`core/vector_store.py`)

The code defines a **`runtime_checkable` `Protocol`** (`VectorAdapter`) and two
implementations:

- `ProductionVectorAdapter` — wraps LangChain's `PGVectorStore`.
- `DummyVectorAdapter` — an in-memory, idempotent-upsert stand-in for tests,
  selected via `VECTOR_ADAPTER=dummy`.

A `get_vector_store()` async factory returns the right one. This is a clean
**Ports-and-Adapters (hexagonal) seam**: the embedder and RAG chain program
against a tiny stable interface, the heavyweight LangChain/pgvector dependency
is swappable, and the test suite runs the real ETL logic without a database or
network. The docstring even names the intent ("a small seam so callers can
program against a stable Interface").

### 5.2 The async factory pattern (`RagChatBot`)

`RagChatBot.__init__` is synchronous, but constructing the bot requires an
`await get_vector_store()`. The code solves the "no async `__init__`" problem
with a documented **async classmethod factory** — `await RagChatBot.create()` —
and the docstring explicitly states it is the only correct way to instantiate
the class. This is the canonical Python idiom for async construction, applied
deliberately.

### 5.3 Defensive RAG plumbing

Two small touches show production maturity:

- A `RunnableLambda` normalizer (`x.content if hasattr(x, "content") else
  str(x)`) sits in front of the retriever so the history-aware rephrase step
  can't hand a message object where a string is expected.
- `_collect_source_urls` defensively handles documents whose metadata is an
  attribute *or* a dict, dedupes while **preserving retrieval order**, and never
  throws on malformed context.

### 5.4 Faceted search done correctly (`documents/views.py`)

The index view keeps a separate `category_options_queryset` snapshot taken
*before* the category filter is applied, so the category facet always offers all
categories compatible with the *other* active filters — not just the one already
selected. Sorting always appends a stable secondary key (`-created_at`). File
types are probed with `.exists()` per candidate so the UI only shows facets that
would return results. These are the details that separate a real search UI from
a naive one.

### 5.5 Security-conscious view design

- **Ownership is enforced by queryset**, not by post-hoc checks: every chat
  queryset is `filter(user=self.request.user)`, and the message viewset returns
  a uniform `404` whether a session doesn't exist *or* belongs to someone else —
  it refuses to leak existence.
- **The human message is persisted before the LLM call**, with a comment
  explaining the failure semantics (an orphaned question is harmless and
  self-corrects on retry).
- **ETL trigger endpoints use `hmac.compare_digest`** for constant-time secret
  comparison and return `503` when no secret is configured, so they fail closed.
- **Chat input is sanitized** of C0/C1 control characters before it touches the
  DB or the model.

---

## 6. Parts That Show Good Django Usage (and Why Django Helped)

| Where | What Django gave them | Why it mattered |
| ----- | --------------------- | --------------- |
| `register_document` | `get_or_create` on a `unique` field | Idempotent ingestion + dedup with zero custom locking |
| ETL stages | State-selective querysets + `update(...)` | A durable, resumable work queue with no Celery/Redis |
| `sync_nbe_docs` | `BaseCommand` + args | One ingestion code path across dev, Docker, and CI |
| Chat ask | `adrf` + async ORM + `StreamingHttpResponse` | Token streaming with no WebSocket stack |
| `SupabaseJWTAuthentication` | `BaseAuthentication` contract | Third-party identity that behaves like native auth |
| `SavedDocument` | `Meta.UniqueConstraint` + indexes | DB-enforced "save once," fast per-user lookups |
| Document index | `Q` objects, `aggregate`, `PageNumberPagination` | Complex search/facets/pagination in readable ORM |
| Error UX | DRF `EXCEPTION_HANDLER` | One place turns every exception into friendly JSON |
| Schema history | Migrations | Worker-era fields cleanly *deleted*, not orphaned |

The throughline: **Django's "batteries included" let the team avoid an entire
category of infrastructure.** The single most consequential architectural
decision — *no Celery, no Redis, no broker* — is only viable because the ORM,
management commands, and a unique constraint already provide idempotent,
resumable batch processing. The project spends its complexity budget on the AI
pipeline, not on plumbing Django would have made them reinvent.

---

## 7. Is the Project Heading Where the Docs Indicate?

**Largely yes, with one significant area where the implementation trails the
documented design, plus a few small inconsistencies.** The docs are unusually
thorough (PRD, architecture, ETL spec, data model, API reference, a decision
log, and an ADR), and the README is honest that the project is a work in
progress.

### 7.1 Faithfully implemented as documented ✅

- **The ETL pipeline** matches `docs/etl.md` and ADR-0001 almost line for line:
  three synchronous stages, the four-state machine on `Document`, the fixed temp
  path, `DailyQuotaError` quota handling, dedup on `source_url`, durable
  Markdown, nightly GitHub Action, protected manual triggers.
- **The data model** matches `docs/data-model.md` exactly, including the
  "removed models" note (`ETLConfig`, `HtmlDocument`, `processing_*` fields are
  indeed gone from the migrations).
- **The document index API** implements every parameter listed in `docs/api.md`.
- **Vector-store ownership** follows decision #4: LangChain owns the chunk rows,
  metadata carries `source` / `source_title` / `source_url`, no custom chunk
  table.
- **Auth, sessions, saved documents, account** all match the API doc.
- **HTML ingestion, multi-tenancy, and BYOK** are correctly *absent* — the docs
  scope them out of the MVP, and the code respects that.

### 7.2 The chat orchestrator: now implemented as composable capabilities ✅

`docs/architecture.md` §9 and decision #9 describe chat as a **constrained
orchestrator** that handles multiple question types — content RAG (§9.1),
document availability (§9.2), semantic discovery (§9.3), collection/count
questions (§9.4), and scoped single-document questions (§9.5).

This was previously a single-path RAG chain (only §9.1). It has been rebuilt as
a **composable-capability orchestrator** in `chat/services/`:

- `question_signals.py` — deterministic, no-LLM signal extraction. Sets
  *independent* flags (count, availability, list, recency window, category,
  content-question) so one question can engage several capabilities at once.
- `structured_retrieval.py` — ORM-only answers for the collection/availability
  questions the PRD highlights as core: *"How many documents did NBE release
  last month?"* is now a `COUNT(*)` over `Document` filtered by publication
  date, not a vector lookup. Returns exact counts and a document list.
- `rag_chain.py` — stacks structured facts + retrieved chunks into one context
  bundle and runs a single generation step. The SSE `done` event now also
  carries a `documents` list for the navigation UI.

The governing principle is **deterministic code owns the data; the LLM owns the
language** — the model never counts documents or decides which exist; it only
writes prose and rephrases follow-ups. Pure-count questions skip semantic
retrieval entirely. (§9.5 scoped-to-one-document chat is the remaining slice; it
needs a small API/UI change to pass a selected document id, and is the natural
next step.)

### 7.3 Smaller inconsistencies 🔧

- **`file_size`** is called for by architecture §6.1/§7 and decision #3 ("include
  file size when available") but **the `Document` model has no `file_size`
  field** and the harvester never captures it. The file-type/size facets in the
  UI work off the URL extension instead.
- **Leftover Redis.** `docker-compose.yml` still defines a `redis` service and
  `backend/requirements.txt` still pins `redis>=5.0`, even though the ETL docs
  and ADR-0001 explicitly state there is no Redis/Celery in the MVP. This is
  harmless cruft from the abandoned worker design, but it contradicts the
  "no broker" decision and is worth removing.
- **An "Ingestion Run" status table** is described conceptually (architecture
  §7/§13, "Ingestion Run" core concept) but observability is currently
  logs-only. The docs frame this as *recommended* rather than committed, so it's
  a soft gap, not a broken promise.
- **README quick-start example** shows `POST /api/chat/ { "session_id": 1, … }`,
  which is the *old* shape; the real endpoint is
  `POST /api/sessions/<uuid>/messages/ask/ { "content": … }` (correctly
  documented in `docs/api.md`). The README's top-of-file snippet is stale.

### 7.4 Verdict

The **ingestion, data, index, and auth halves of the system are built exactly as
designed** — and built well, with care that exceeds what the docs demand. The
**chat half is a solid but single-dimensional RAG** that has not yet grown into
the documented multi-path router; that router is the clearest piece of "designed
but not yet built." Nothing in the code contradicts the *direction* of the docs —
the project is heading where they point — but a reader should know that the chat
experience today is "ask questions about document content," not yet "navigate
the whole collection by talking to it." The minor cruft (`file_size`, the stray
Redis, the stale README snippet) is easy cleanup.

---

## 8. Quick Reference — Key Files

| Concern | File |
| ------- | ---- |
| Settings, DRF/auth config, logging | `backend/src/config/settings.py` |
| URL map + ETL trigger endpoints | `backend/src/config/urls.py` |
| Friendly error envelope | `backend/src/config/exceptions.py` |
| Supabase JWT auth + user upsert | `backend/src/users/authentication.py`, `backend/src/users/models.py` |
| Vector-store adapter seam | `backend/src/core/vector_store.py` |
| Embeddings singleton | `backend/src/core/embeddings.py` |
| RAG chain (history-aware) | `backend/src/chat/services/rag_chain.py` |
| Streaming chat endpoint | `backend/src/chat/views.py` |
| Document model + saved bookmarks | `backend/src/documents/models.py` |
| Faceted document index API | `backend/src/documents/views.py` |
| ETL orchestrator (3 stages) | `backend/src/documents/services/etl.py` |
| PDF discovery + memory-aware download | `backend/src/documents/services/pdf_harvester.py` |
| PDF → Markdown extraction | `backend/src/documents/services/extractor.py` |
| Chunk + embed with backoff | `backend/src/documents/services/embedder.py` |
| Summarizer with retries | `backend/src/documents/services/summarizer.py` |
| Canonical ingestion command | `backend/src/documents/management/commands/sync_nbe_docs.py` |
| Nightly schedule | `.github/workflows/etl.yml` |
| Frontend routes | `frontend/src/App.jsx` |
| Frontend API + SSE client | `frontend/src/lib/api.js` |
