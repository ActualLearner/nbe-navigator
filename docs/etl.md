# ETL: Ingestion, Chunking, Embedding (at-least-once)

Status: working design — aligns with `docs/architecture.md` (at-least-once delivery, single worker).

Purpose
- Define the production ETL behavior for harvesting NBE sources, extracting text, chunking, embedding, and marking documents as indexed.
- Describe rate-limit handling strategies and operational controls for a single-worker deployment.

Assumptions
- Single ETL worker process in production (limited API keys). Design for one worker, but make operations idempotent so the system can tolerate restarts and retries.
- Delivery semantics: at-least-once. Repeated processing of a document must be safe.
- Persistent metadata lives in the `Document` model ([backend/src/documents/models.py]). The `embedded` boolean marks successful indexing.

High level flow

Crawler visits nbe.gov.et
        │
        ▼
Collect PDF URLs + filenames
        │
        ▼
[Dedup Check] — `Document.objects.get_or_create(source_url=...)`
        │  only net-new or non-`embedded` proceed
        ▼
Download PDF → Convert to Markdown (persist markdown artifact)
        │
        ▼
Store Markdown + mark row as `pending` (or leave `embedded=False`)
        │
        ▼
[Worker picks pending docs — single worker]
        │
        ├── Chunk Markdown + measure tokens
        ├── Batch embed → upsert to vector DB
        └── Mark `embedded=True`
        │
        ▼
[Worker Stage 2: Summarize newly-embedded docs]
        │
        └── For each doc with `embedded=True` and `summary IS NULL`:
            ├── If `len(extracted_markdown) < 200`: set summary = "Not enough content to generate summary"
            ├── Else: call LLM with retries (3–5 attempts, exponential backoff)
            │   ├── If success: set summary = result (stripped, non-empty)
            │   ├── If failure after retries: leave summary = NULL (log error, non-blocking)
            │   └── If LLM response is empty/too-short: leave summary = NULL
            └── Move to next doc

Document state and idempotency
- Use `Document.source_url` as unique key (already unique).
- Keep `embedded` boolean to indicate successful indexing. On finished embedding, set `embedded=True` and update timestamps.
- `summary` field: NULL = pending or failed, non-NULL = generated (including the "not enough content" fallback message).
- Add an optional `processing` marker if you want to make in-progress visibility explicit. Example small migration:

```py
# Add fields in a migration (suggested)
processing_by = models.CharField(max_length=64, blank=True, null=True)
processing_started_at = models.DateTimeField(null=True, blank=True)
```

- Worker startup: claim a doc by setting `processing_by` and `processing_started_at` (atomic update conditional on `processing_by IS NULL` and `embedded=False`). This is optional for single-worker setups but helps detect stale runs.

Where to store `resume_after` and rate-limit state
- Recommended: small DB config table `etl_config(key TEXT PRIMARY KEY, value JSONB)` for durable flags such as `resume_after` (timestamp) and other run-time controls. Example SQL:

```sql
CREATE TABLE etl_config (
  key TEXT PRIMARY KEY,
  value JSONB NOT NULL
);

-- set resume_after
INSERT INTO etl_config (key, value)
VALUES ('resume_after', jsonb_build_object('ts', (NOW() + INTERVAL '24 hours')::text))
ON CONFLICT (key) DO UPDATE SET value = excluded.value;
```

Rate-limit handling
Rate limit constants (production limits):

- RPM (requests per minute): 100
- TPM (input tokens per minute): 30000
- RPD (requests per day): 1000

These values should be used by the worker for sleeping, batching, and daily-quota checks.
Three classes of limits and responses:

- RPM (requests per minute): many small calls in a short window. Mitigation: rate-limit proactively using sleeps between embedding requests and honor `Retry-After` headers. Use short exponential backoff for repeated 429s.

- TPM (tokens per minute / token limits): chunk too large for model. Mitigation: prevent by measuring token counts before calling the API; re-chunk locally if a chunk exceeds the model input limit — do not treat this as a permanent failure.

- RPD (requests per day / daily quota): terminal for the day. Mitigation: mark current doc `pending`, set `resume_after` to next day, and exit worker cleanly.

Decision tree inside the worker (per-embedding request)

1. Call embeddings API for a batch.
2. If success → continue.
3. If 429 with `Retry-After` → sleep the given seconds and retry (RPM case).
4. If error indicates token limit → re-chunk the offending chunk(s) and retry (TPM case).
5. If error indicates daily quota exhausted → set `resume_after` (DB) and exit worker (RPD case); leave current doc `pending`.

Token measurement & re-chunking
- Use the same tokenizer/encoding as the embeddings model to measure token counts. If a model-specific tokenizer isn't available, approximate by characters (e.g., 3-5 chars/token) but prefer the real tokenizer for correctness.
- Chunking strategy (stable, hierarchical):
  - Split by top-level markdown headings (H1/H2/H3) into logical sections.
  - Within a section, split into paragraphs and then by approximate token length (e.g., 800-900 tokens per chunk depending on the model limit and overlap budget).
  - Maintain metadata per chunk: `source` (document filename or source_url), `source_title`, `page` or `section` when available.
- Re-chunking: when a chunk still exceeds token limit, split by character fallback (e.g., 2000 chars) and retry.

Batching and upsert
- Use batching for vector writes (see `CHUNKS_PER_BATCH` in `documents.services.embedder`).
- Each chunk must include stable metadata such as `source_url` or `filename` so repeated embeddings can be identified and replaced.
- Prefer vector-store upsert semantics; if unavailable, delete existing vectors for the `source` before writing the new batch.

Retries and backoff
- For RPM 429s: honor `Retry-After` header and apply short capped exponential backoff on repeated 429s.
- For transient network errors: exponential backoff with jitter.
- For token-limit errors: re-chunk immediately and retry without exponential backoff.

Worker lifecycle (pseudocode)

```py
def worker_main():
    if resume_after := get_config('resume_after') and now() < resume_after:
        logger.info('Rate limit active, exiting')
        return

    doc = claim_next_pending_doc()  # atomic: set processing_by, processing_started_at
    if not doc:
        sleep(poll_interval)
        continue

    try:
        markdown = load_markdown_for(doc)
        chunks = chunk_and_measure(markdown)
        for batch in chunk_batches(chunks):
            try_embed_with_backoff(batch)
        mark_document_embedded(doc)
    except DailyQuotaError:
        set_config('resume_after', tomorrow_midnight())
        mark_doc_pending_unclaimed(doc)
        exit(0)
    except Exception:
        mark_doc_pending_unclaimed(doc)
        raise
```

Observability and testing
- Log embedding API responses and 429 details (including headers and error body) for debugging.
- Record ingestion run summaries (counts, errors) in DB or as structured logs.
- Add unit tests for chunking logic and an integration test that simulates rate-limit responses.

Migration suggestions
- Add optional `processing_by` and `processing_started_at` fields to `Document` if you want visible in-progress state.
- Add a tiny `etl_config` table (simple key/value JSONB) via a Django migration or raw SQL migration so `resume_after` and other flags are durable.

Operational notes
- With one worker, simple optimistic claiming is sufficient (atomic update where `processing_by IS NULL`).
- Keep embedding metadata stable across runs so repeated runs are idempotent.
- Keep the extraction artifact (Markdown) stored to avoid repeated PDF parsing on retries.

If you'd like, I can:
- Add the suggested Django migrations for `processing_*` fields and `etl_config`.
- Implement the worker startup check and a minimal `etl_config` accessor in Python.
- Add tests for chunking and token-measurement.
