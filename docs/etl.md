# ETL: Ingestion, Chunking, Embedding (at-least-once)

Status: updated design — introduces Celery for background execution and parallel harvesting.
Supersedes the previous single-function `run_harvest_and_process` design.

---

## Purpose

Define the production ETL behavior for harvesting NBE sources, extracting text, chunking, embedding, and marking documents as indexed. Describe the Celery task structure, parallel harvesting design, rate-limit handling, and operational controls for the Render + Redis deployment.

---

## Assumptions

- **Embedding worker: single.** The free-tier embedding API key enforces RPM/TPM/RPD limits. Only one worker processes embeddings at a time to stay safe.
- **Harvesting workers: one per seed category.** Downloading PDFs and converting to Markdown is purely I/O-bound with no API rate limits — parallel workers are safe and desirable.
- **Delivery semantics: at-least-once.** Repeated processing of a document must be safe. Use `source_url` as the stable dedup key, `embedded` boolean for indexing status.
- **Render 15-minute request timeout.** API endpoints that trigger ETL must return immediately and offload work to Celery. No ETL logic runs synchronously inside a request.
- **Broker: Redis** (Render Redis add-on or external Redis). Required for Celery. Supabase Postgres is reused for result metadata.

---

## Why Celery

The previous design ran `run_harvest_and_process` synchronously inside a Django view, which means any run longer than Render's 15-minute request timeout would be killed mid-flight. Celery decouples the trigger from the work:

- Endpoints return `202 Accepted` immediately after queuing a task.
- Celery workers (a separate Render service) run the ETL for as long as needed.
- Celery Beat (scheduler) handles the nightly cron instead of an external cron service.
- Redis holds the task queue; task results and ETL state stay in Postgres as before.

---

## Seed inventory

There are currently **11 PDF seed categories** (from `scraper_config.py`):

| # | Category | URL |
|---|----------|-----|
| 1 | Proclamation | `/mandates/proclamation/` |
| 2 | Regulation | `/mandates/regulation/` |
| 3 | Directives | `/mandates/directives/` |
| 4 | Guidelines | `/mandates/guidelines/` |
| 5 | Public Notice | `/public-notice-2/` |
| 6 | Forms | `/forms/` |
| 7 | Announcements | `/announcements/` |
| 8 | Quarterly Bulletin | `/statistics/quarterly-bulletin/` |
| 9 | Annual Report | `/statistics/annual-report/` |
| 10 | Birritu Magazine | `/publications/birritu-magazine/` |
| 11 | Financial Stability Report | `/fsr/` |

For the **parallel harvest**, each seed becomes one Celery task. They all run concurrently because PDF downloading and Markdown extraction hit no external API rate limits.

---

## High-level flow

```
                    ┌─────────────────────────────────┐
                    │  Trigger (nightly cron or API)  │
                    └───────────────┬─────────────────┘
                                    │
                    ┌───────────────▼─────────────────┐
                    │  Celery Beat / endpoint queues  │
                    │  run_nightly_etl  (chain)       │
                    └───────────────┬─────────────────┘
                                    │
          ┌─────── Stage 1 ─────────▼──────────────────────────────┐
          │  harvest_and_extract  (chord: one task per seed)        │
          │                                                         │
          │  Task A: harvest_seed("Proclamation")   ──┐            │
          │  Task B: harvest_seed("Regulation")     ──┤ parallel   │
          │  Task C: harvest_seed("Directives")     ──┤            │
          │  ...11 tasks total...                   ──┘            │
          │                                                         │
          │  Each task: scrape → download PDFs → extract Markdown   │
          │             → persist extracted_markdown in DB          │
          │             → mark document pending (embedded=False)    │
          └─────────────────────────────────────────────────────────┘
                                    │
                    (chord callback fires after all 11 complete)
                                    │
          ┌─────── Stage 2 ─────────▼──────────────────────────────┐
          │  embed_pending_documents  (single worker, sequential)  │
          │                                                         │
          │  Picks documents where embedded=False, one at a time.  │
          │  Chunks Markdown → calls embedding API → upserts        │
          │  pgvector → marks embedded=True.                        │
          │  Respects RPM/TPM/RPD rate limits.                      │
          └─────────────────────────────────────────────────────────┘
                                    │
          ┌─────── Stage 3 ─────────▼──────────────────────────────┐
          │  summarize_embedded_documents  (single worker)         │
          │                                                         │
          │  For each doc where embedded=True and summary IS NULL: │
          │  call LLM with retries → persist summary.              │
          └─────────────────────────────────────────────────────────┘
```

---

## Nightly schedule

Celery Beat runs two tasks back-to-back via a chain:

| Time (UTC) | Task | Purpose |
|------------|------|---------|
| 00:00 | `harvest_and_extract_all` | Download PDFs, extract Markdown, persist to DB |
| 01:00 | `embed_pending_documents` + `summarize_embedded_documents` | Embed all pending docs, then summarize |

The 1-hour gap ensures harvesting completes before embedding starts. If harvesting takes longer than an hour on a heavy run, `embed_pending_documents` will still work correctly — it simply picks up whatever is `embedded=False` at the time it runs, regardless of when the chord finished.

The staged schedule also means:

- If the embedding API is rate-limited tonight, harvesting still ran. Documents are staged for embedding tomorrow without re-downloading PDFs.
- If NBE's site is slow tonight, embedding is unaffected — it operates only on already-extracted Markdown rows.

---

## Celery task design

### `harvest_seed(seed_category: str)`

- One task per `PdfSeed` entry in `PDF_HARVEST_SEEDS`.
- Fetches the seed URL, discovers PDF links, downloads each PDF, extracts Markdown with `pymupdf4llm`, persists `extracted_markdown` on the `Document` row.
- Does **not** embed. Sets `embedded=False`, clears `processing_by`.
- Idempotent: `register_document` uses `get_or_create(source_url=...)`. Already-embedded documents are skipped (no re-download, no overwrite of `extracted_markdown`).
- Retry policy: 3 retries with exponential backoff for network errors. A seed failure is logged but does not cancel sibling tasks.

### `harvest_and_extract_all()`

- Creates a Celery `chord`: `[harvest_seed(s) for s in PDF_HARVEST_SEEDS]` with a no-op callback.
- Returns immediately; results accumulate in Redis as each subtask finishes.
- This is the task queued by `POST /api/etl/harvest/` and by Celery Beat at 00:00.

### `embed_pending_documents()`

- Single worker, sequential loop over `Document.objects.filter(embedded=False, extracted_markdown__isnull=False)`.
- Claims each doc atomically (`processing_by`), embeds, marks `embedded=True`.
- Respects `resume_after` flag from `etl_config`. If `now() < resume_after`, exits immediately.
- On `DailyQuotaError`: sets `resume_after = tomorrow_midnight`, releases claim, exits cleanly.
- On RPM 429: honors `Retry-After` header + exponential backoff.
- On TPM error: re-chunks locally and retries without backoff.
- This is the task queued by `POST /api/etl/embed/` and by Celery Beat at 01:00.

### `summarize_embedded_documents()`

- Single worker. Loops over `Document.objects.filter(embedded=True, summary__isnull=True)`.
- If `len(extracted_markdown) < 200`: sets `summary = "Not enough content to generate summary"`.
- Otherwise: calls LLM with 3–5 retries and exponential backoff.
- Failures are non-blocking: logged, `summary` stays `NULL`, run continues.
- Chained after `embed_pending_documents` in the nightly Beat schedule.

---

## API endpoints

Both endpoints accept `POST` only and require the `SYNC_SECRET` header (existing auth pattern in `settings.py`).

### `POST /api/etl/harvest/`

Queues `harvest_and_extract_all` as a background Celery task.

Response:
```json
{ "status": "queued", "task": "harvest_and_extract_all", "task_id": "<uuid>" }
```

### `POST /api/etl/embed/`

Queues `embed_pending_documents` (which chains into `summarize_embedded_documents`) as a background Celery task.

Response:
```json
{ "status": "queued", "task": "embed_pending_documents", "task_id": "<uuid>" }
```

Both return `202 Accepted` immediately. The actual work runs in the Celery worker service on Render.

---

## Document state and idempotency

State lives on `documents.Document`:

| Field | Meaning |
|-------|---------|
| `embedded=False`, `extracted_markdown=NULL` | Not yet harvested |
| `embedded=False`, `extracted_markdown=<text>` | Harvested, pending embed |
| `embedded=True`, `summary=NULL` | Embedded, pending summary |
| `embedded=True`, `summary=<text>` | Fully processed |
| `processing_by=<worker_id>` | Currently being processed |

`resume_after` lives in `ETLConfig` (key/value table). The embedding task checks it on startup and on each `DailyQuotaError`.

The stages are decoupled: re-running `embed_pending_documents` after a failure is safe. Re-running `harvest_seed` for an already-embedded document is a no-op.

---

## Rate-limit handling (embedding stage only)

Rate limit constants (free-tier Gemini embedding):

- RPM: 100
- TPM: 30,000
- RPD: 1,000

Three response classes:

| Error type | Response |
|------------|---------|
| RPM 429 (per-minute) | Honor `Retry-After`, capped exponential backoff |
| TPM / token-limit | Re-chunk locally, retry immediately |
| RPD / daily quota | Set `resume_after = tomorrow_midnight`, release claim, exit worker cleanly |

The harvest stage makes no embedding API calls and has no rate-limit concerns.

---

## Token measurement and chunking

- Measure token counts before calling the embedding API using the model's tokenizer (or 3–5 chars/token approximation as fallback).
- Chunking strategy: split by H1/H2/H3 → paragraphs → ~800-900 token chunks with overlap budget.
- Chunk metadata: `source_url`, `source_title`, `category`, `section` (when available).
- Re-chunking: if a chunk still exceeds token limit, split by 2,000-character fallback.
- Batching: use `CHUNKS_PER_BATCH` from `documents.services.embedder`.

---

## Render deployment

### Services required

| Render service | Type | Command |
|----------------|------|---------|
| `backend` | Web Service | `gunicorn config.wsgi` (existing) |
| `celery-worker` | Background Worker | `celery -A config.celery worker --loglevel=info --concurrency=11` |
| `celery-beat` | Background Worker | `celery -A config.celery beat --loglevel=info` |
| Redis | Key-Value | Render Redis add-on |

`--concurrency=11` on the Celery worker allows all 11 harvest seed tasks to run in parallel. The embedding and summary tasks are single-process by design (see below) — no concurrency setting change needed there; Celery will just run one task at a time in the queue.

### Concurrency note

The harvest chord fires 11 tasks simultaneously — with `--concurrency=11`, each seed runs in its own worker process. If memory is a concern on the free tier, start with `--concurrency=4` and group seeds into batches of 3. The design is the same; only throughput changes.

The embedding task must **not** be run with multiple workers simultaneously. Use a dedicated queue (`etl_embed`) with a single-concurrency worker if you want to be strict, or rely on the `resume_after` / `processing_by` logic to make repeated runs safe.

---

## celery.py (new file: `backend/src/config/celery.py`)

```python
import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("nbe_navigator")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    # Stage 1: harvest + extract all seeds at midnight UTC
    "nightly-harvest": {
        "task": "documents.tasks.harvest_and_extract_all",
        "schedule": crontab(hour=0, minute=0),
    },
    # Stage 2: embed pending docs at 1am UTC
    "nightly-embed": {
        "task": "documents.tasks.embed_pending_documents",
        "schedule": crontab(hour=1, minute=0),
    },
}
app.conf.timezone = "UTC"
```

---

## settings.py additions

```python
# Celery
CELERY_BROKER_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"
```

---

## Updated tasks.py structure

```python
# documents/tasks.py

from celery import shared_task, chord

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def harvest_seed(self, seed_category: str):
    """Download PDFs and extract Markdown for one seed category."""
    ...

@shared_task
def harvest_and_extract_all():
    """Chord: run harvest_seed for all PDF_HARVEST_SEEDS in parallel."""
    tasks = [harvest_seed.s(seed.category) for seed in PDF_HARVEST_SEEDS]
    chord(tasks)(on_harvest_complete.s())

@shared_task
def on_harvest_complete(results):
    """No-op chord callback; logs aggregate result."""
    ...

@shared_task
def embed_pending_documents():
    """Single-worker sequential embed loop. Chains summarize on finish."""
    ...
    summarize_embedded_documents.delay()

@shared_task
def summarize_embedded_documents():
    """Single-worker sequential summarize loop."""
    ...
```

---

## Observability

- Each task logs start/finish with counts and errors.
- `harvest_seed` logs per-seed: pages visited, PDFs found, documents created, extraction failures.
- `embed_pending_documents` logs per-document: chunks embedded, retries, rate-limit events.
- `resume_after` changes are logged at `INFO` level with the target timestamp.
- Ingestion run summaries are stored in Postgres or emitted as structured logs for Render's log drain.

---

## Migration suggestions

If not already applied:
- `processing_by = CharField(max_length=64, null=True, blank=True)` on `Document`
- `processing_started_at = DateTimeField(null=True, blank=True)` on `Document`
- `ETLConfig` key/value table (already in `etl_config.py`)

No schema changes are needed for the Celery migration itself. Redis is a new external dependency.