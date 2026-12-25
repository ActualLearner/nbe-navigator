# ETL: document sync

Heroku Scheduler runs one Django management command every hour:

```bash
python src/manage.py sync_docs --all --trigger scheduler
```

`--all` harvests every active source connector concurrently (one source failing
never blocks the others), then runs the remaining stages in order. Every
invocation writes one `HarvestRun` row per source (started/finished, mode,
per-stage counts, truncated errors, trigger), visible in the Django admin.

1. **Harvest**: discover, register, download and extract new documents.
2. **Read scans**: OCR for documents without a text layer.
3. **Titles**: English titles for documents named in Amharic.
4. **Embed**: chunk extracted Markdown and write vectors.
5. **Summarize**: plain-language summaries.
6. **Alerts**: send due alert deliveries (never fails the sync).

### Quick and full sync

`--mode auto` (the default for `--trigger scheduler`) runs a **full** sync for a
source that has had none in 24 hours, otherwise a **quick** one. CLI runs default
to `full`; force either with `--mode quick|full`.

| | Quick (hourly) | Full (daily) |
|---|---|---|
| Listing pages | stops at the first page whose links are all registered (listings are newest-first) | walks every page |
| `/files/<slug>/` detail pages | skipped when already registered | re-read |
| Informational HTML pages | skipped | hash-checked |

Both modes skip documents that are embedded or already extracted (`extracted_markdown`
not NULL; `""` means no text layer), and neither reads document text to decide:
metadata paths use `Document.objects.without_text()`.

### Files uploaded again

An institution sometimes uploads the same file at a second address. When a new file has
the source and law reference of an earlier entry and at least 95% of its words,
`documents.services.republished` moves the earlier entry to the new address with the new
text. Its id, dates, summary and vectors stay. The new row becomes a `duplicate` under the
old address. `manage.py merge_republished --dry-run` lists such files among those
registered before, and without the option merges them.

### Fetch backoff

A failed download or extraction increments `Document.fetch_failures` and sets
`next_fetch_at` to now + 1h, 2h, 4h, … capped at 7 days. Documents inside their
window are counted as `backed_off` and skipped. A success resets both.

A registered file without text is retried even when no listing shows it any more.

### Provider failures

Summaries use the same models as chat (see
[environment.md](environment.md#llm-providers)), but Gemini's first: Groq's requests of the
day are for the chat, which starts there. If every provider in the chain
is unavailable (every key rejected, or every model rate limited or down), the
summary pass stops after the first document instead of retrying every one. A
rejected-key stop logs `Renew GROQ_API_KEY / GOOGLE_API_KEY`. The next run
picks up where the pass stopped.

There is no Celery, Redis, broker, async orchestration layer, or background
worker service in the MVP.

## Goals

- Keep the free-tier operating model simple and observable.
- Avoid holding more than one downloaded PDF at a time.
- Persist durable handoff state between stages in Postgres.
- Make retries safe by deduplicating on official NBE source URLs.
- Stop embedding cleanly when the daily embedding quota is reached.
- Keep manual HTTP triggers available without making them the primary
  production mechanism.

## Seed Inventory

The harvest stage reads the 11 configured seeds from
`backend/src/documents/scraper_config.py`:

| # | Category | URL |
|---|----------|-----|
| 1 | Proclamation | `https://nbe.gov.et/mandates/proclamation/` |
| 2 | Regulation | `https://nbe.gov.et/mandates/regulation/` |
| 3 | Directives | `https://nbe.gov.et/mandates/directives/` |
| 4 | Guidelines | `https://nbe.gov.et/mandates/guidelines/` |
| 5 | Public Notice | `https://nbe.gov.et/public-notice-2/` |
| 6 | Forms | `https://nbe.gov.et/forms/` |
| 7 | Announcements | `https://nbe.gov.et/announcements/` |
| 8 | Quarterly Bulletin | `https://nbe.gov.et/publications-statistics/statistics/quarterly-bulletin/` |
| 9 | Annual Report | `https://nbe.gov.et/publications-statistics/statistics/annual-report/` |
| 10 | Birritu Magazine | `https://nbe.gov.et/publications-statistics/publications/birritu-magazine/` |
| 11 | Financial Stability Report | `https://nbe.gov.et/fsr/` |

## Stage 1: Harvest And Extract

`documents.services.pdf_harvester.harvest_pdf_seed` is discovery-only:

1. Walk every result page of the seed (see *Pagination* below).
2. Discover direct PDF links.
3. Follow NBE `/files/<slug>/` detail pages when needed to find embedded PDF
   links.
4. Register or update `Document` rows using `source_url` as the unique key.
5. Return pending PDF metadata for documents that still need Markdown.

### English-only extraction (#69, D4/D5)

Extracted markdown is filtered to English before it is stored, in
`documents.services.language_filter`. The markdown is split at
double-newline block boundaries; a block whose Ethiopic-codepoint ratio
(U+1200–U+137F) exceeds 0.5 is dropped. The raw bilingual text is never
stored — `extracted_markdown` holds only the filtered English text, for
both PDF and HTML-page pipelines. English-only documents pass through
byte-identical. Documents whose overall text is more than 90% Ethiopic get
`english_extracted=False`: they are excluded from the embed stage, counted
as `non_english` in the harvest output, and remain listed in the index
(the original file is still reachable via its `source_url`).

### Pagination

Most category pages render their lists through the **Search & Filter Pro**
WordPress plugin with infinite-scroll pagination: only the first ~9 results are
in the initial HTML, and "load more" is an AJAX request for the next page.
`harvest_pdf_seed` walks all pages by appending `?sf_paged=N` to the seed URL,
fetching `1, 2, 3, …` until one of these stops it:

- the page contains the `"Nothing Found"` end-of-results marker,
- a page surfaces no links unseen on an earlier page (this also handles
  non-paginated seeds, which ignore the param and re-serve page 1), or
- the `MAX_PAGES_PER_SEED` safety cap is reached.

This is plain server-rendered pagination over `requests` — no headless browser —
so it preserves the free-runner memory profile (see
[ADR 0002](../adr/0002-paginated-harvest.md)). Discovery now sees the full category
(e.g. ~207 directives) instead of only the first page.

It does not download PDFs. Downloading belongs to
`documents.services.etl.harvest_and_extract_seed`, which processes one pending
document at a time:

1. Download the PDF to a unique temp file (`/tmp/nbe_pdf_<random>.pdf`) so concurrent harvests never clobber each other.
   What isn't a PDF or Word file by its first bytes, or can't be opened, raises
   `NotADocumentError`: a warning, and a later try like a failed download. The
   library lists a file only once it has been read (`Document.published`).
2. Extract Markdown with `pymupdf4llm`.
3. Delete the temp file in a `finally` block.
4. Save Markdown to `Document.extracted_markdown`. Each PDF page starts with a
   `## Page N` heading, numbered as a PDF viewer numbers it. Chunks take their
   `page` and `page_end` metadata from these headings, and citations open the
   file there. A scan without a text layer is saved as `""`.
5. Move to the next PDF only after deletion has completed.

Documents that already have `extracted_markdown` are skipped by harvest even if
they are not embedded yet. This prevents quota-deferred documents from being
downloaded and extracted again on the next nightly run.

## Stage 2: Read scans

`documents.services.etl.read_scanned_documents` reads PDFs that have no text layer
(`extracted_markdown = ""`) with Tesseract. A PDF with under 40 readable characters a page
counts as one too: the 72 scanned pages of SBB/94/2025 have a page number as their only
text, and some of the ministry's files use fonts from before Unicode. A page whose English reading is uncertain
is read again with Amharic, so that Amharic pages are recognized and dropped instead of
becoming gibberish. Lines that Tesseract is unsure of (stamps, letterheads, dotted
lines) are left out.

- Each scan is downloaded again and read once; `ocr_at` records when, also if no page
  had text. Failed downloads wait like failed harvest downloads.
- Rules (directives, regulations, proclamations, guidelines) come first, newest first.
- A run starts no new document after `OCR_PASS_SECONDS` (default 600). A page takes
  1 to 4 seconds. To clear a backlog, run the stage alone with a larger budget:
  `heroku run:detached -e OCR_PASS_SECONDS=20000 -- python src/manage.py sync_docs --source nbe --stage ocr`
- The API marks such text with `text_from_scan`, and the document page says it may
  contain mistakes.

## Titles in English

`documents.services.english_titles.translate_titles` (`--stage titles`) gives every
document with an Amharic title an English one. `title` is the English one, for the
library, search, chat sources and emails; the institution's own moves to
`original_title`, which the document page shows and the library search also finds.

- Only Gemini models from `LLM_CHAIN` translate. Groq's returned the same wrong title for
  unrelated laws. A title that no model translated keeps its Amharic one until the next run.
- A translation is refused if its numbers differ from the original's, or if a fiscal year
  is not marked "E.C.". "(No. 1341)" at the
  end is never sent, so issues of a newspaper share one translation.
- Harvest compares with `original_title`. When the institution renames a document, the new
  title is translated again.
- To correct a translation, change `title` in the admin. No later run overwrites it.

## Stage 3: Embed

`documents.services.etl.embed_pending_documents` queries:

```python
Document.objects.filter(embedded=False)
    .exclude(extracted_markdown__isnull=True)
    .exclude(extracted_markdown="")
```

Rules that no later law replaced come first, then whatever was registered in the last
seven days, then the shortest, with a proclamation counted at a tenth of its length because it is the main
law. A directive harvested today does not wait behind the backlog, and the daily
budget covers as many documents as it can. To make one law searchable now, whatever
its place in the queue:
`python src/manage.py sync_docs --all --stage embed --document <id>`. For each document:

1. Split the persisted Markdown into chunks. Chunks with almost no English (Amharic
   text, rows of bare figures) are left out. A document with none left gets
   `english_extracted=False`. `manage.py drop_passages_without_english --dry-run`
   counts such chunks among those embedded before 2026-12-22, and without `--dry-run`
   it deletes them.
2. Call the Gemini embedding provider through google-genai.
3. Write vectors to the pgvector table, then delete the document's older chunks.
4. Mark `Document.embedded = True`.

While more documents wait than one day's budget covers, four neighbouring chunks share
one vector and the document gets `rough_vectors=True`. Once no document waits, in any
source, those are embedded again with one vector per chunk
([ADR 0006](../adr/0006-shared-vectors-while-documents-wait.md)).

Batches are paced by `EMBED_CHUNKS_PER_MINUTE`, in chunks. Vectors are counted per Los
Angeles day in `EmbeddingUsage` against `EMBED_DAILY_CHUNK_BUDGET`. Per-minute 429s wait
out the provider's retry hint (capped at 90 s) and retry the same batch; a
daily quota signal raises `DailyQuotaError` and stops the stage cleanly. A
document that does not fit today's remaining budget is deferred and tried again in
the next run. A document larger than the whole daily budget is an error, unless it
already has shared vectors, which it then keeps. The stage stops
starting new documents after `EMBED_PASS_SECONDS`, and `sync_docs` caps the
deadline so the stage finishes before the next hourly scheduler run. The
document remains `embedded=False` with Markdown already saved, so the next run
resumes from the embed stage without re-downloading the PDF.

The embedder is implemented with async provider APIs internally, but the
orchestration layer remains synchronous by wrapping each document with
`asyncio.run`.

Manual and scheduled calls share a nonblocking lock around the entire embed
stage. PostgreSQL uses a dedicated session advisory lock (D38/D39); local
SQLite uses an OS file lock. An overlapping pass logs that it was skipped and
returns zero processed documents. The lock is released after success, quota
exhaustion, or failure, so the next scheduled run can retry safely without two
passes interleaving a document's delete-and-replace vector writes.

## Stage 4: Summarize

`documents.services.etl.summarize_pending_documents` queries extracted
documents with no summary, independently of embedding status:

```python
Document.objects.filter(summary__isnull=True)
    .exclude(extracted_markdown__isnull=True)
    .exclude(extracted_markdown="")
```

For each document with extracted Markdown:

1. Take the readable lines, English or Amharic, each once. Under 600 characters the
   document gets `summary=""` for good: from a letterhead, models make up a summary out of
   the title.
2. Otherwise ask the LLM for one or two English sentences. It answers `NONE` when the text
   gives no idea of the subject, which is stored as `""` too.

Summary failures are logged and counted. They do not unset `embedded`, and they
do not block other documents from being summarized.

## Scheduling

Heroku Scheduler runs `python src/manage.py sync_docs --all --trigger scheduler`
hourly on a one-off dyno (see [deployment](deployment.md)). Each run picks quick
or full mode per source, then runs harvest, scans, embed, summarize, alerts and
housekeeping. Two runs never embed at once: the later one skips that stage. Each run
checks in with Sentry, which emails when two in a row fail or never start.

## Manual Triggers

Two protected HTTP endpoints remain for one-off operator actions. They are not
the primary production scheduler.

| Endpoint | Behavior |
|----------|----------|
| `POST /api/etl/harvest/` | Runs Stage 1 synchronously for all active sources. |
| `POST /api/etl/embed/` | Runs Stage 3, then Stage 4, synchronously. |

Both require `X-Sync-Secret` matching `SYNC_SECRET`. Without `SYNC_SECRET`,
they return `503`.

## Idempotency

State lives on `documents.Document`:

| State | Meaning |
|-------|---------|
| `extracted_markdown=NULL`, `embedded=False` | Discovered or undiscovered, not extracted yet. |
| `extracted_markdown=<text>`, `embedded=False` | Extracted and waiting for embedding. |
| `embedded=True`, `summary=NULL` | Embedded and waiting for summary. |
| `embedded=True`, `summary=<text>` | Fully processed. |

Important invariants:

- `source_url` is unique and is the dedupe key.
- Original PDFs are not stored permanently.
- Extracted Markdown is stored permanently for retry, summary, and debugging.
- The per-download temp file is deleted after every extraction attempt.
- Re-running the command is safe: already-extracted and already-embedded
  documents are skipped by the appropriate stages.

## Rate Limits

Rate limiting applies to embedding and summarization, not to PDF discovery.

Embedding behavior:

- Process documents one at a time: rules, then new ones, then the shortest.
- Batch chunks using `CHUNKS_PER_BATCH`.
- Pace batches with `EMBED_CHUNKS_PER_MINUTE` (default 60) to leave per-minute
  headroom for chat question embeddings.
- Track vectors requested each Los Angeles day in `EmbeddingUsage` and stop at
  `EMBED_DAILY_CHUNK_BUDGET` (default 800), preserving per-day headroom for
  chat.
- Defer a document that does not fit today's remaining budget, so it stays first in
  line tomorrow.
- Stop starting new documents after `EMBED_PASS_SECONDS` (default 1200);
  `sync_docs` caps the stage deadline at 45 minutes after the command starts.
- Wait and retry per-minute 429/resource-exhaustion errors; raise
  `DailyQuotaError` and stop the stage on daily quota exhaustion.

Summarization behavior:

- Retry LLM calls inside the summarizer service.
- Leave `summary=NULL` when the models failed, so that the next run tries again.
- Continue processing later documents after non-quota failures.

## Operational Notes

- `backend/scripts/entrypoint.sh` removes any stale `/tmp/nbe_pdf_*.pdf` on
  container startup.
- The GitHub Actions runner starts from a clean machine each run, but the ETL
  code still deletes the temp file defensively.
- Logs include per-seed harvest counts, per-document download/extraction
  progress, embedding counts, quota stops, and summary counts.
- The vector table is initialized by `python src/manage.py init_vector_store`
  in container startup and can be run manually when provisioning a new DB.
