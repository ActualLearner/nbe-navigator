# ADR 0002: Paginated Harvest of Search & Filter Pro Categories

Status: accepted.

## Context

Most NBE category pages (directives, regulation, proclamation, guidelines,
quarterly bulletin, annual report, financial stability report, …) render their
document lists through the **Search & Filter Pro** WordPress plugin with
*infinite-scroll* pagination (`data-ajax-pagination-type='infinite'`). The page
ships only the **first ~9 results** in its initial HTML; the visible "load more"
behaviour is an AJAX request for the next page.

The original `harvest_pdf_seed` fetched each seed URL exactly once, so it only
ever saw page 1. Every document past the first nine in a paginated category was
**silently never discovered**. A live check of `/mandates/directives/` found the
harvester seeing 9 of **207** actual directives.

A few seed pages (forms, public notice, announcements) instead expose direct
`.pdf` links with no plugin and no pagination.

## Decision

Walk every result page of a seed by appending `?sf_paged=N` to the seed URL and
fetching pages `1, 2, 3, …` until a stop condition fires. Discovery stops when:

1. the page contains the plugin's end-of-results marker `"Nothing Found"`, **or**
2. a page surfaces no links that were not already seen on an earlier page — this
   also terminates non-paginated pages, which ignore `sf_paged` and simply
   re-serve page 1, **or**
3. a safety cap (`MAX_PAGES_PER_SEED = 50`) is reached (logged as an error).

`?sf_paged=N` is a plain server-rendered GET — verified to return distinct
documents per page — so **no headless browser is needed**. This was a deliberate
choice over Playwright/Selenium: a real browser would add a heavy dependency and
significant RAM/CPU, conflicting with the free-runner memory discipline in
[ADR 0001](0001-etl-rate-limits.md). The "buttons" are just AJAX GETs, so plain
`requests` is the right tool.

## Consequences

- Harvest coverage on paginated categories goes from ~9 documents to the full
  set (≈207 for directives alone), across all 11 seeds.
- **Memory profile is unchanged.** Pagination only adds cheap HTML GETs during
  the discovery phase; PDFs are still downloaded one at a time to
  `/tmp/nbe_pdf.pdf` and deleted before the next (ADR 0001). The extra cost is a
  handful of extra page fetches per seed, paced by `INTER_REQUEST_DELAY`.
- More pages means more detail-page (`/files/<slug>/`) fetches and more PDF
  downloads per nightly run. The pipeline's idempotency (dedupe on `source_url`,
  skip already-extracted documents) means the first full run is the expensive
  one; subsequent runs only process genuinely new documents.
- Discovery is bounded and self-terminating; the page cap guarantees a seed can
  never spin forever even if the site misbehaves.
