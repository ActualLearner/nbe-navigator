# Backend changes required by the v3 UI design

Companion to `docs/design/screens.html`. Every item here is drawn in the mockup and flagged
`○ NEEDS API` or `◐ PARTIAL`. Ordered by how much the design suffers without it.

The design deliberately draws controls the backend cannot serve yet — checkbox multi-select, a real
date range, related documents, a PDF viewer with page anchors — because those are the right
affordances for the product. This document is the bill for them.

Paths are relative to `backend/src/`.

---

## Tier 1 — the design is misleading without these

### 1.1 Facet counts on `categories[]` and `file_types[]`

**Today:** `GET /api/documents/` returns `categories: string[]` and `file_types: string[]` — bare
names, no numbers (`documents/views.py:266-285`).

**Why it matters:** the filter rail is a guess without counts. Users cannot tell a filter that
narrows from one that empties. Empty states cannot say "removing this filter would show 6 more" —
which is the single most useful thing an empty state can say.

**Change:** replace the two `values_list(...).distinct()` calls with annotated aggregates computed
against the query set *before* the category filter is applied (so counts don't collapse to the
current selection).

```python
# documents/views.py — replace the bare distinct() lists
from django.db.models import Count

base = self._apply_filters(qs, exclude={"category"})       # everything except category
category_facets = (
    base.exclude(category="")
        .values("category")
        .annotate(count=Count("id"))
        .order_by("-count", "category")
)
# -> [{"category": "Directives", "count": 612}, ...]
```

File types are derived from the filename suffix at serialization time, not stored — so they cannot
be aggregated in SQL as-is. Two options:

- **Cheap:** annotate with a `Case/When` over `filename__iendswith` for the nine known extensions.
- **Better, and needed for 1.2 anyway:** add a stored `file_extension` column, populated at harvest
  and backfilled once. Makes file-type filtering an indexed equality check instead of a suffix scan.

**Response shape change** (breaking — version or dual-publish):

```json
"categories":  [{"value": "Directives", "count": 612}, ...],
"file_types":  [{"value": "pdf", "count": 1190}, ...]
```

---

### 1.2 Multi-select category and file type

**Today:** `category` is a single exact-match string (`documents/views.py:204`); `file_type` is a
single value matched by filename suffix.

**Why it matters:** the v1 design used checkboxes, the user wants them back, and they are the correct
affordance — "directives *and* regulations" is a normal request from a compliance user. Radio buttons
were a concession to the API, not a design choice. Shipping checkboxes against a single-value param
would silently drop every selection but one, which is worse than radios.

**Change:** accept repeated params and fall back to the single-value form.

```python
# documents/views.py
categories = request.query_params.getlist("category")      # ?category=Directives&category=Regulation
if categories:
    qs = qs.filter(category__in=categories)

exts = request.query_params.getlist("file_type")
if exts:
    qs = qs.filter(file_extension__in=exts)                # requires the stored column from 1.1
```

Keep the old single-value behaviour working — `getlist` returns a one-item list for `?category=X`, so
this is backward compatible for free.

**Validate against the live set** and 400 on unknown values, so a typo doesn't silently return
everything.

---

### 1.3 Publication date range with month precision

**Today:** `year_from` / `year_to` — whole years only (`documents/views.py:131-165`). `?recent=`
filters on `created_at`, which is **harvest** date, not publication (`documents/views.py:89`).

**Why it matters:** the PRD explicitly wants publication date for recency. The current mismatch
forces the UI to label the Recent view "Recently added" and explain the discrepancy in a banner —
honest, but a workaround for a backend gap. The v1 date-range control the user liked needs this.

**Change:** the model stores `upload_year` and `upload_month` as separate nullable smallints, so
range queries need a sortable composite. Add a generated/stored integer:

```python
# documents/models.py
publication_ym = models.IntegerField(null=True, blank=True, db_index=True)
# value = upload_year * 100 + (upload_month or 1)   ->  202403

# populate in pdf_harvester.py alongside upload_year/upload_month,
# then a one-off data migration to backfill existing rows.
```

Then:

```python
# ?published_from=2024-03&published_to=2026-07
if published_from:
    qs = qs.filter(publication_ym__gte=_to_ym(published_from))
if published_to:
    qs = qs.filter(publication_ym__lte=_to_ym(published_to))
```

Also add `recent_published=month|quarter|year` as the publication-date counterpart to the existing
harvest-date `recent=`. **Keep both** and name them distinctly — they answer different questions and
the UI surfaces both (see the grouped sort menu on the index screen).

Add `publication_ym` / `-publication_ym` to the allowed `sort` values; it is a strictly better sort
key than the current `upload_year` + `upload_month` tiebreak pair.

**Note the null problem:** documents whose source URL lacked a `/uploads/YYYY/MM/` path have no
publication date at all. Any publication-date filter silently excludes them. The UI needs a count of
undated documents to be honest about this — worth including in the facet payload.

---

### 1.4 Document identity in chat sources

**Today:** the terminal SSE frame carries `source_urls: string[]` — bare URL strings, deduped and
ordered, with no ids, titles, or page references (`chat/serializers.py:49-53`). The system prompt
explicitly instructs the model not to emit links (`chat/services/rag_chain.py:48-49`).

**Why it matters:** this is the biggest single blocker to the PRD's "specific source references" goal.
The answer footer cannot show a real document title or link into the reader — it can only show a
filename scraped from the URL path. Meanwhile the *structured* branch already returns rich
`documents[]` with `{id, title, category, publication_date, source_url}`
(`chat/services/rag_chain.py:338-350`), so the semantic branch is the odd one out.

**Change:** the retriever already has `source_url` in chunk metadata, and `source_url` is the unique
natural key on `Document`. Resolve to ids before emitting the terminal frame.

```python
# chat/services/rag_chain.py — where source_urls is assembled
urls = list(dict.fromkeys(chunk.metadata["source_url"] for chunk in chunks))
docs = Document.objects.filter(source_url__in=urls).values(
    "id", "title", "filename", "category", "upload_year", "upload_month", "source_url"
)
by_url = {d["source_url"]: d for d in docs}
sources = [_serialize_source(by_url[u]) for u in urls if u in by_url]
```

Emit as `sources[]` alongside the existing `source_urls[]` (keep the old key until the client
migrates). Then the semantic and structured branches produce the same shape, and the UI has one
source component instead of two.

---

## Tier 2 — cheap changes with visible payoff

### 2.1 Expose `documents_context` and `answer_document_ids` on `MessageSerializer`

Both columns are already persisted (`chat/models.py:40-42`) and simply omitted from the serializer
(`chat/serializers.py:52`). Consequence: reloading a session downgrades the rich document cards from
the structured branch to bare URLs. **One line**, and it makes chat history match live chat.

### 2.2 Expose `SavedDocument.note`

The column exists — 240 chars (`documents/models.py:39`) — and **no endpoint reads or writes it**.
Add it to the save payload and the saved-list serializer. A note on a bookmark ("relevant to Q3
filing") is the obvious next thing a compliance user wants, and the storage is already paid for.

```python
# PATCH /api/documents/<pk>/save/  { "note": "..." }
```

### 2.3 Special-case the empty-summary sentinel

`summarizer.py:20` writes the literal string `"Not enough content to generate summary"` into
`summary`, while `has_summary` stays `true`. Every client must special-case that string or render it
as if it were a real summary. Either set `has_summary = false` for it, or add a distinct
`summary_status` field. Backend fix is cleaner than making each client remember.

### 2.4 Filters and sort on `/api/documents/saved/`

Currently fixed ordering with no filters and no aggregates (`documents/views.py:317`). Reuse the
index filter/sort pipeline — it is the same queryset with one extra join. Fine at ten saves,
unusable at two hundred.

---

## Tier 3 — needed for the new document detail page

### 3.1 Related documents

**Today:** no endpoint, no relation in the model. The v1 design showed related documents, the
reference screenshot shows them, and the user wants them — so they need a real implementation rather
than removal.

**Why it matters:** it is the primary navigation affordance on the detail page. Without it the page
is a dead end.

**Change:** three options, in ascending cost and quality.

| Approach | Cost | Quality |
|---|---|---|
| Same category, nearest publication date | trivial ORM query | weak but never empty |
| Title/reference-number overlap (e.g. all `FXD/**` directives) | regex + index | good for numbered series |
| Vector similarity over existing chunk embeddings | moderate | best; reuses the pgvector table |

Recommended: **vector similarity**, because the embeddings already exist in `nbe_directives`. Average
a document's chunk vectors into a document-level centroid, then nearest-neighbour against other
centroids.

```python
# GET /api/documents/<pk>/related/?limit=5
# -> [{id, title, category, publication_date, source_url, similarity}]
```

Cache the centroid per document (a column or a small side table) so this is one index lookup at
request time, not an aggregation.

**Fallback chain matters:** vector → same-category-nearest-date → empty. A document that isn't
embedded still needs *something*, and the UI should show why the list is weak rather than showing an
empty box.

### 3.2 PDF proxy — required for a text-layer viewer, and for mobile

**Measured, 2026-07-25:** `nbe.gov.et` sends **no `X-Frame-Options` and no CSP `frame-ancestors`**,
so `<iframe src="{source_url}">` renders in desktop Chrome/Firefox/Edge with **zero backend work**.
That is what the v3 detail page uses today.

**But it sends no `Access-Control-Allow-Origin` either.** Consequences:

- **PDF.js cannot be used.** It fetches the bytes with `fetch`/`XHR`, which CORS blocks. So: no text
  selection layer, no in-document search, no deep-linking to a page, no highlight-the-cited-passage.
- **Mobile is unreliable.** iOS Safari does not render PDFs in an iframe; Android Chrome tends to
  download instead of display. The mockup therefore falls back to the extracted-text reader on
  mobile.
- **Availability is NBE's to decide.** If they add `X-Frame-Options: SAMEORIGIN` tomorrow, every
  viewer in the product breaks at once, with no deploy on our side.

**Change:** a streaming proxy, which fixes all three at once.

```python
# GET /api/documents/<pk>/file/
#   - fetch source_url server-side, stream bytes through
#   - Content-Type: application/pdf, Content-Disposition: inline
#   - Access-Control-Allow-Origin: <our origin>
#   - cache aggressively (files are immutable; source_url is the natural key)
```

Then PDF.js works, mobile works, and NBE's headers stop being a single point of failure. Cost:
bandwidth, plus a cache. Worth it — this endpoint is also the precondition for 3.3.

**Do not** re-host or rewrite the files. Proxy and cache only; the PRD's non-goal about not
replacing source documents still holds, and the download button must keep pointing at
`source_url` directly.

### 3.3 Page numbers in chunk metadata

Chunks carry only `{source, source_title, source_url}` (`documents/services/embedder.py:16-20`),
while the extractor already writes `## Page N` headings into the markdown
(`documents/services/extractor.py:91-96`). The page number is *present at extraction time and thrown
away at embedding time*.

Capture it during chunking and a chat answer can deep-link to the page it came from — "see p. 14",
scrolling the viewer to that page and highlighting the passage. Combined with 1.4 and 3.2 this is the
strongest possible version of the PRD's verification goal.

Requires re-embedding the corpus. Best done alongside any other embedding change.

---

## Tier 4 — later

- **Honour `document_ids` in retrieval.** Accepted, validated, and persisted today, but
  `rag_chain.py:244-246` states it does not affect retrieval; `question_signals.py:231-232` hardcodes
  `explicit_document_ids = ()`. Until it works, **no scope picker should ship** — a control that
  silently does nothing is worse than no control.
- **Relevance ranking.** Search is SQL `icontains` with no scoring (`documents/views.py:170-177`), so
  a broad query returns newest-first, not best-first, and there is no sort-by-relevance option. Needs
  Postgres FTS (`SearchVector` + `SearchRank`) or trigram similarity. Would also enable result
  snippets and honest highlighting.
- **Feedback endpoint.** No rating, no report-a-problem, nothing. The PRD's public-beta milestone
  needs one; the About page uses `mailto:` until then.
- **Session list search.** `GET /api/sessions/` takes no `q`; filtering is client-side only.
- **`categories` naming consistency.** The eleven seed values mix plural and singular ("Directives",
  "Proclamation") — `scraper_config.py:10-31`. Since `category` is matched by exact string, the UI
  must render them verbatim, inconsistencies included. Normalising is a data migration plus a harvest
  change, and worth doing once rather than papering over in every client.

---

## Suggested sequencing

**Sprint 1 — make the index honest.** 1.1 facet counts, 1.2 multi-select, plus the stored
`file_extension` column both depend on. Unblocks the checkbox rail as drawn.

**Sprint 2 — make dates mean something.** 1.3 `publication_ym` + backfill + range filters. Unblocks
the date-range control and lets the Recent view stop apologising.

**Sprint 3 — make citations real.** 1.4 source identity, then 2.1 and 2.3 alongside it. Biggest
credibility win in the product.

**Sprint 4 — make the detail page whole.** 3.1 related documents and 3.2 the PDF proxy. Then 2.2
notes and 2.4 saved filters as filler.

**Later.** 3.3 page anchors when the corpus is next re-embedded, and Tier 4 as the beta demands.
