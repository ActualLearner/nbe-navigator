# CONTEXT.md — Domain Glossary

The shared language for this repo. Agents: use these terms exactly in code, issues, tests, and docs — don't drift to synonyms. Terms marked *(v2)* refer to planned work specified in [docs/product/prd-v2.md](docs/product/prd-v2.md) and decided in [docs/decisions/v2-decisions.md](docs/decisions/v2-decisions.md).

## Product

- **Birr AI** — the product/assistant name users see. The repo/codebase name is **NBE Navigator**; use "Birr AI" in user-facing copy, "nbe-navigator" for the repo.
- **Corpus** — the public, app-managed document collection harvested from official sources. Distinct from user uploads, which are never part of the corpus.

## Documents & ingestion

- **Source** *(v2)* — an institution whose publications we ingest (NBE, ESX, Ministry of Revenue). A DB row; slug-identified (e.g. `nbe`). Every Document belongs to exactly one Source.
- **Connector** *(v2)* — the per-source Python class that knows how to discover and fetch that source's publications. Code, not data. Registry maps Source.slug → connector.
- **Seed** — a configured listing page a connector starts discovery from (today: `PDF_HARVEST_SEEDS`).
- **Harvest** — stage 1 of ingestion: discover and register new documents from seeds, download and extract their content. "Harvest run" = one scheduled execution.
- **Document** — one corpus item: a downloadable file (`doc_kind=file`) or *(v2)* an ingested web page (`doc_kind=html_page`). Deduped globally by `source_url`.
- **Extracted markdown** — the durable, **English-only** *(v2)* text extracted from a document; the input to chunking/embedding. Stored on the Document row.
- **Language separation** *(v2)* — deterministic Ethiopic-script filtering that keeps English blocks for indexing (decision D4).
- **Embed** — stage 2: chunk extracted markdown and write public-corpus vectors to `corpus_chunks`.
- **Summarize** — stage 3: generate the short stored summary shown in the index and *(v2)* alert emails.
- **Sync** — the full pipeline (harvest → embed → summarize), run by the `sync_nbe_docs` management command (*(v2)* becomes `sync_docs --source ... --stage ...`).

## Index & discovery

- **Document index** — the browsable/searchable list of corpus documents. Contains only downloadable files, never HTML pages.
- **Publication date** — the user-facing date for recency (from `/uploads/YYYY/MM/` or source metadata). Distinct from `created_at` (discovery time).
- **Saved document** — a per-user bookmark of a corpus document.

## Chat & retrieval

- **Session** — one user-owned conversation (`ChatSession`).
- **Standalone question** — a follow-up rewritten with history so it's answerable without context.
- **Signals / plan** — the classification of a question (intents, date window, categories, scope) that decides which retrievers run. Today: regex (`question_signals.py`); *(v2)* an LLM **router** produces the plan (D21) with regex as **fallback** (D22).
- **Router** *(v2)* — the single structured-output LLM call that emits the plan. It never answers; it only classifies.
- **Structured retrieval** — deterministic ORM answers for counts/availability/lists. The hard rule: **deterministic code owns the data; the LLM owns the language.** The LLM never counts or decides document existence.
- **Semantic retrieval** — pgvector similarity search over chunks.
- **Hybrid search** *(v2)* — semantic + Postgres full-text search merged with Reciprocal Rank Fusion (D25).
- **Pinned / scoped documents** — explicit documents a question is restricted to; retrieval filters to their chunks.
- **Sources (of an answer)** — the source_urls cited under a chat answer. (Disambiguate from Source-the-institution by context; prefer "citations" in new v2 code when ambiguity bites.)

## Alerts *(v2)*

- **Alert subscription** — a user's opt-in to email alerts, per Source or all-sources (NULL source).
- **Alert event** — one "new document detected" occurrence, created at first insert during harvest. Never created for re-fetches.
- **Alert delivery** — one send attempt of an event to a user; carries status. Outbox pattern: deliveries are idempotent on (event, user).

## Evals *(v2)*

- **Golden dataset** — versioned YAML cases (question, expected intent, expected sources, reference answer) under `backend/src/evals/golden/`.
- **Scorecard** — one eval run's metric output (routing accuracy, retrieval hit rate, faithfulness), posted on PRs.
- **Faithfulness** — LLM-judged: does the answer assert only what the retrieved context supports?
- **Regression gate** — CI failing when scorecard drops beyond tolerance from baseline (two-phase rollout, D18).
- **Feedback** — per-message thumbs up/down; negative feedback is hand-promoted into golden cases, never auto-promoted.

## Workspaces and sharing *(v2)*

- **Affiliation** — a user's free-text workplace or institution label. It is profile information, not an Organization membership.
- **Organization / org** — a team membership boundary. A user belongs to at most one org in v2. Roles: `owner`, `admin`, `member`.
- **Personal workspace** — the default scope of a user's chats, uploads, preferences; exists whether or not they join an org.
- **Access scope** — the fail-closed authorization result that identifies which relational records a user may read, retrieve, download, or mutate.
- **Private-content isolation** — the hard rule that APIs and retrieval expose only the public corpus plus the user's own authorized content. Relational ownership grants access; vector metadata never does.
- **Library** — a user's private uploaded documents, referenceable in any of their chats (`UserDocument`).
- **Chat attachment** — a file attached to one chat message, scoped to that session only; not a library item.
- **Public chat share** — a revocable bearer link exposing a read-only chat transcript to anyone with the link. It grants no access to private files or retrieval.
- **Permissioned sharing** *(v3)* — explicit access grants for selected users or organizations, with resource-specific permissions. Distinct from a public chat share.
- **Tier** — a user's subscription level (`free` by default); determines answer-model power and rate limits (D35). Embeddings are identical across tiers. Users never handle API keys (BYOK was dropped).
- **Rate limiting** — per-tier server-side quotas on LLM-costing endpoints only (chat, summaries, upload processing); browsing is never limited (D36).

## Operational

- **One-off dyno** — Heroku's ephemeral process; how scheduled harvest runs execute (D7).
- **Pooler** — Supabase's session-mode database pooler (port 5432); the shared DB path for web, release, scheduler, and vector processes (D39).
- **Quota-aware** — pipeline behavior of stopping cleanly at free-tier API limits and resuming next run.
