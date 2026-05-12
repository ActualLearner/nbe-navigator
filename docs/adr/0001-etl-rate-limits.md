# ADR 0001 — ETL: Rate limits and delivery semantics

Status: Accepted

Context
- The ETL pipeline harvests downloadable files (PDFs) from `nbe.gov.et`, extracts text to Markdown, chunks, and writes embeddings to a Postgres-backed vector store via LangChain/pgvector.
- The embedding provider enforces rate limits (requests/minute, tokens/minute, daily quotas). We intend to run a single ETL worker in production due to limited API keys.

Decision
- Adopt at-least-once delivery semantics for ETL processing.
- Run a single dedicated ETL worker process in production.
- Persist a small config flag `resume_after` in a durable `etl_config` key/value table to record daily-quota pauses; worker checks `resume_after` on startup and exits if the ramp-down is active.

Rationale
- Exactly-once semantics require distributed transactional coordination across database writes and external API calls. Embedding calls cannot be included in a DB transaction, and achieving true exactly-once would add complexity disproportionate to our single-worker constraints.
- At-least-once with idempotent writes is simpler, easier to reason about, and fits the current codebase (unique `source_url`, `embedded` flag, LangChain upsert patterns).
- A single worker reduces concurrent write concerns; pairing that with optional `processing_by`/`processing_started_at` fields makes claim visibility and crash recovery straightforward.

Consequences
- The system may process a document multiple times (retries or worker restarts). To make this safe we must:
  - Use `source_url` as the stable dedupe key.
  - Include stable `source` metadata on chunks so repeated upserts replace previous vectors.
  - Persist extracted Markdown so extraction is not repeated unnecessarily.
  - Implement `resume_after` semantics for daily-quota (RPD) handling.

Operational notes
- On encountering a `daily-quota` 429 from the embedding provider, the worker should:
  1. Mark the current document back to `pending` (clear `processing_by`).
  2. Set `etl_config['resume_after'] = tomorrow_midnight` and exit cleanly.
- For RPM 429s, honor `Retry-After` headers and use short capped exponential backoff.
- For TPM/token-limit errors, re-chunk locally and retry — do not treat these as terminal failures.

Alternatives considered
- Exactly-once via distributed locks and two-phase commit: rejected for complexity and fragility given external API calls.
- Stateless worker with no `processing` visibility: acceptable for single-worker but harder to detect stuck processing after crashes; we keep `processing_*` fields optional.

Related documents
- `docs/etl.md`
- `docs/architecture.md`
