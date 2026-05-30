# ADR 0002 — ETL: Celery for background execution, parallel harvesting, staged scheduling

Status: Accepted

---

## Context

The original ETL design ran `run_harvest_and_process` synchronously inside a Django API view. This is problematic on Render because:

1. Render terminates requests after 15 minutes. A full harvest + embed run over 11 seed categories can easily exceed this, killing the ETL mid-flight with no recovery signal.
2. The caller (cron or manual trigger) receives no response until the ETL finishes — the connection hangs open for the entire duration.
3. There is no scheduling mechanism; external cron services (e.g., Render Cron Jobs) hit the endpoint but cannot separate the harvest stage from the embed stage.

The codebase already has a `tasks.py` module and a `SYNC_SECRET`-protected sync endpoint, indicating intent to background ETL work, but the actual tasks were synchronous functions, not true background workers.

---

## Decision

Adopt **Celery** with **Redis as the broker** for all ETL background work.

Specifically:

1. **Parallel harvesting via a Celery chord.** Each of the 11 `PDF_HARVEST_SEEDS` becomes a separate `harvest_seed` Celery task. All 11 run concurrently — they are purely I/O-bound (HTTP download + local PDF extraction) with no API rate limits. The chord fires a callback when all 11 complete.

2. **Single-worker embedding.** The free-tier embedding API key enforces RPM/TPM/RPD limits. `embed_pending_documents` runs sequentially on a single worker, reusing the existing `resume_after` / `processing_by` rate-limit semantics.

3. **Staged nightly schedule via Celery Beat.** Beat fires `harvest_and_extract_all` at 00:00 UTC and `embed_pending_documents` at 01:00 UTC. The 1-hour window separates harvesting from embedding and avoids the need for a chord-triggered embed (which would require reliable chord callbacks across potential worker restarts).

4. **Two new API endpoints return `202 Accepted` immediately.** `POST /api/etl/harvest/` and `POST /api/etl/embed/` each queue a Celery task and return a task ID. No ETL logic runs inside the HTTP request cycle.

5. **Celery worker deployed as a separate Render Background Worker service.** The web service (`gunicorn`) and the Celery worker run as independent Render services sharing the same Redis and Postgres.

---

## Rationale

### Why Celery over alternatives

| Option | Problem |
|--------|---------|
| Render Cron Job hitting endpoint | Same 15-min timeout problem; ETL still runs in request cycle |
| Django management command in a Render Cron Job | Works, but no parallelism, no broker, no retry semantics |
| APScheduler inside Django process | Shares memory/process with web server; restarts kill in-flight jobs |
| Celery + Redis | Standard Django background task solution; decoupled from request lifecycle; native chord for fan-out; Beat for scheduling; proven retry semantics |

### Why a chord for harvesting

Harvesting 11 seed categories sequentially would take 11× longer than in parallel. Each seed involves HTTP requests to `nbe.gov.et` and local CPU work for PDF-to-Markdown extraction — neither shares API rate limits. A Celery `chord` is the natural primitive: fan out N tasks, collect results, fire a callback.

### Why single-worker embedding

The free-tier embedding key has a daily limit of 1,000 requests (RPD). Running multiple embedding workers simultaneously would exhaust the daily quota faster, not help. Sequential processing with the existing `resume_after` / `processing_by` mechanism is simpler and safer.

### Why 1-hour staged schedule instead of chord-triggered embed

The chord callback approach (harvest chord → callback triggers embed) is cleaner in theory but fragile in practice: if the Celery worker restarts mid-chord, the callback may never fire. Two independent Beat schedules are simpler and more operationally transparent — if harvesting takes longer than an hour, `embed_pending_documents` still runs and processes whatever rows are ready, then picks up the rest on the next scheduled run or a manual `/api/etl/embed/` trigger.

---

## Consequences

- **New dependency: Redis.** A Render Redis add-on (or external Redis) is required. This is the only new infrastructure component.
- **New Render service: `celery-worker`.** Deployed as a Background Worker, separate from the web service. Uses `celery -A config.celery worker --concurrency=11`.
- **New Render service: `celery-beat`.** Deployed as a Background Worker, runs `celery -A config.celery beat`. Only one Beat instance should run at a time.
- **`documents/tasks.py` refactored** from plain functions to `@shared_task` decorated functions.
- **`config/celery.py` added** — Celery app definition and Beat schedule.
- **`settings.py` additions** — `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, serializer config.
- **`requirements.txt` additions** — `celery[redis]`, `redis`.
- **Two new URL patterns** — `/api/etl/harvest/` and `/api/etl/embed/`.

The existing `resume_after`, `processing_by`, `processing_started_at`, and `ETLConfig` semantics are **unchanged**. The Celery migration is an execution layer change, not a data model change.

---

## Alternatives considered

### Keep synchronous ETL, use Render Cron Job with a longer timeout

Render's maximum request timeout is 15 minutes for Web Services (non-configurable). A full harvest + embed run over 11 categories can take longer. Rejected: fragile, non-deterministic failures.

### Use Django-Q instead of Celery

Django-Q uses Postgres as a broker (no Redis required). Appealing given we already have Postgres. Rejected because: Django-Q's chord/fan-out primitive is less mature, its documentation is thinner, and the team already knows Celery's semantics from the existing `tasks.py` structure.

### Use `asyncio.gather` for parallel harvesting inside a single Celery task

Would avoid the chord complexity. Rejected because: mixing `asyncio` with Django's sync ORM inside a Celery task requires careful `sync_to_async` wrapping, and failures in one coroutine can be harder to isolate and retry independently. Separate Celery tasks give clearer logs, per-task retry policies, and Flower visibility.

---

## Related documents

- `docs/etl.md` — full ETL design
- `docs/adr/0001-etl-rate-limits.md` — rate-limit strategy (unchanged)
- `docs/architecture.md` — system overview