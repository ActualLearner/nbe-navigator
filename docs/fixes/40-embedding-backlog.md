# Fix: Embedding backlog drain (#40)

## Problem

Only 44 of 313 documents were embedded in the vector store. The remaining 269
had extracted markdown but were invisible to semantic search, starving roughly
30 of the 50 acceptance-catalogue questions that rely on retrieval.

## Root cause

`embed_pending_documents()` processes documents one by one, calling the Google
`gemini-embedding-001` API (free tier, ~1 500 requests/day cap). When the daily
quota is hit mid-run it `break`s — correctly saving whatever progress was made —
but the nightly ETL only ran **once per day at 21:15 UTC**. With ~10 API calls
per document and 269 pending, a single run could clear at most ~150 documents
before the daily cap reset, and in practice hit it after far fewer. The backlog
was not draining.

Secondary issues found while investigating:

1. `embed_pending_documents()` called `Document.objects.filter(pk=doc.pk).update(embedded=True)`
   *after* `asyncio.run(embed_document(...))`. But `embed_document()` already
   calls `document.asave(update_fields=["embedded"])` atomically before returning.
   The outer update was a redundant race-prone write.
2. The `DailyQuotaError` warning logged *"Daily quota exceeded, stopping embed run"*
   with no indication of how many documents remained — invisible in production.
3. `trigger_embed` (HTTP endpoint) had no concurrency guard — two overlapping
   HTTP calls would double-embed the same pending documents.

## Fixes

### 1. `embed_pending_documents()` — `backend/src/documents/services/etl.py`

- **Removed** the redundant `.update(embedded=True)` — `embed_document()` already
  persists it.
- **Added** `remaining` to log and return value so the backlog is observable:
  ```
  WARNING Daily quota exceeded after 12 embedded — 257 documents still pending.
  INFO    embed_pending_documents complete: ok=57 err=0 remaining=0
  ```
- **Return signature** changed from `(int, int)` to `(int, int, int)`:
  `(embed_ok, embed_err, remaining)`.

### 2. `trigger_embed` view — `backend/src/config/urls.py`

- Added a module-level `threading.Lock` (`_embed_lock`). An HTTP call while an
  embed run is already active returns `409 Busy` rather than starting a second
  parallel run.
- Response JSON now includes `embed_remaining` so callers can monitor backlog.

### 3. `sync_nbe_docs` management command

- Updated to unpack the new 3-tuple and print `remaining=N` in Stage 2 output.

### 4. New workflow — `.github/workflows/embed-backfill.yml`

The real throughput fix: run embed-only (`--skip-harvest`) **3× per day**:

| Cron (UTC) | EAT | Purpose |
|------------|-----|---------|
| `0 3 * * *` | 06:00 | Morning run |
| `0 9 * * *` | 12:00 | Midday run |
| `0 15 * * *` | 18:00 | Afternoon run |

Each run processes as many documents as the quota allows, then stops cleanly.
The existing nightly ETL at 21:15 UTC continues to handle harvest + embed + summarize.

**Concurrency guard:** the `concurrency: group: embed-backfill` key means a new
trigger while one is running is **cancelled** (not queued), preventing overlap
and double-embedding at the workflow level.

**When the backlog reaches 0** all runs become instant no-ops (`embed_ok=0,
remaining=0`) and have no cost.

## Quota math

```
gemini-embedding-001 free tier: ~1 500 RPD
Conservative: 10 API calls per document (CHUNKS_PER_BATCH=20, ~5-20 chunks)
→ ~150 documents/day across all runs
With 269 pending: cleared in ~2 days of 3× runs
```

## Verification

1. Trigger the backfill workflow manually from GitHub Actions → "Run workflow".
2. Watch the `remaining=N` output decrease across runs.
3. After backfill: `GET /api/documents/?page_size=1` should show
   `embedded_stats.pending` trending toward 0.
4. Topic questions ("Which documents mention mobile money?") return document
   cards grounded in real corpus chunks.

## Files changed

| File | Change |
|------|--------|
| `backend/src/documents/services/etl.py` | Remove redundant update, log remaining, return 3-tuple |
| `backend/src/config/urls.py` | Threading lock on trigger_embed, expose remaining in response |
| `backend/src/documents/management/commands/sync_nbe_docs.py` | Unpack 3-tuple, print remaining |
| `.github/workflows/embed-backfill.yml` | New: embed-only workflow running 3×/day |
| `docs/fixes/40-embedding-backlog.md` | This document |
