# ADR 0001 — ETL Rate Limits And Delivery Semantics

Status: Accepted

## Context

The ETL pipeline harvests downloadable PDFs from `nbe.gov.et`, extracts Markdown
with `pymupdf4llm`, embeds chunks through Gemini, and writes vectors to the
Postgres pgvector store through LangChain.

The embedding provider enforces request, token, and daily quotas. The MVP runs
on GitHub Actions free tier and should avoid extra infrastructure.

## Decision

- Use at-least-once delivery semantics.
- Run ETL as one synchronous Django management command:
  `python manage.py sync_nbe_docs`.
- Run the command nightly from GitHub Actions.
- Do not use Celery, Redis, a broker, or persistent worker services for MVP.
- Persist stage handoff state on `Document`:
  - `extracted_markdown` means harvest/extraction completed.
  - `embedded=True` means vector indexing completed.
  - `summary IS NOT NULL` means summary generation completed.
- Stop the embedding stage cleanly on `DailyQuotaError`; let the next scheduled
  run resume from the same persisted Markdown rows.

## Rationale

Exactly-once semantics would require coordination across database writes,
downloaded files, vector-store writes, and external API calls. That complexity
is not justified for a single nightly process.

At-least-once processing is enough because:

- `source_url` is unique and deduplicates NBE documents.
- PDFs are temporary and deleted after extraction.
- Extracted Markdown is durable, so embed retries do not require another
  download.
- Embedding only selects documents with Markdown and `embedded=False`.
- Summary generation only selects embedded documents with `summary=NULL`.

## Consequences

- A document may be retried after failures, but retries are safe.
- Daily quota exhaustion may leave some documents with Markdown but
  `embedded=False`; those are picked up by the next run.
- The system gives up fine-grained job progress and distributed retries in
  exchange for a smaller operational surface.
- If ETL duration, retry control, or observability become painful, the project
  can revisit a queue-backed design later.

## Operational Notes

- Stage 1 downloads one PDF at a time to `/tmp/nbe_pdf.pdf`.
- The temp PDF is deleted in a `finally` block after extraction.
- Stage 2 runs sequentially and backs off on transient embedding rate limits.
- Stage 3 retries LLM summary calls locally and leaves `summary=NULL` on
  failure.

## Alternatives Considered

- Exactly-once via locks and two-phase coordination: rejected as too complex for
  external API calls.
- Celery + Redis: rejected for MVP because GitHub Actions covers the scheduling
  need without a broker or worker.
- Parallel harvest workers: rejected for MVP because the fixed temp PDF and
  free-tier memory goals favor one-file-at-a-time extraction.

## Related Documents

- `docs/reference/etl.md`
- `docs/reference/architecture.md`
