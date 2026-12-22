# ADR 0004: Vector Store v2 — halfvec(1536), HNSW and Hybrid RRF

Status: accepted (2026-12-21). The HNSW index and its settings are replaced by
[ADR 0005](0005-exact-vector-search.md).

## Context

Production stored `corpus_chunks.embedding` as `vector(3072)`, the full output of
Gemini `gemini-embedding-001`. pgvector's HNSW index supports `vector` columns
up to 2000 dimensions (and `halfvec` up to 4000), so the 3072-dimension column
had no vector index. Every similarity search was a full scan, and each 3072-float
row is large; the resulting database reads overran our egress quota.

`gemini-embedding-001` is Matryoshka-trained: the first 1536 dimensions,
renormalised, are close to what the API returns with
`output_dimensionality=1536` (Gemini normalises that output too). A dry run
measured top-10 overlap of 0.98 against exact 3072-dimension search.

Vector search also handles document identifiers such as `SBB/89/2024` or
`1159/2019` badly: the embedding represents the surrounding prose, not the
exact code a user typed.

## Decision

- **Store `halfvec(1536)`.** Requests ask Gemini for
  `output_dimensionality=1536`, and the adapter L2-normalises every returned
  vector. The cutover conversion is
  `l2_normalize(subvector(embedding, 1, 1536))::halfvec(1536)`.
- **Index with HNSW.** `ensure_table` creates
  `USING hnsw (embedding halfvec_cosine_ops) WITH (m = 16, ef_construction = 64)`.
  It also creates a GIN index on the generated `content_tsv` column and a btree
  index on `(langchain_metadata ->> 'source_url')`. Existing equivalent indexes
  are reused by inspecting `pg_indexes.indexdef`, not only by name.
- **Use iterative scans.** Searches set `hnsw.iterative_scan = relaxed_order`
  and `hnsw.ef_search = min(max(4 * k, 40), 1000)`. Distances are computed in a
  `MATERIALIZED` CTE and the outer query re-sorts by distance, so the returned
  order is exact even when the scan order is relaxed.
- **Add an identifier-only keyword arm.** `exact_terms` extracts up to five
  tokens that contain both a digit and a letter or `/` (for example
  `SBB/89/2024` and `MFI-12`). The keyword arm ORs
  `plainto_tsquery('english', term)` against `content_tsv`; both arms apply the
  same metadata filters. Vector ranks and keyword ranks are fused with
  Reciprocal Rank Fusion (constant 60), ordering by fused score and then vector
  rank with missing ranks last.

The keyword arm deliberately looks only for identifiers. PostgreSQL's
`ts_rank_cd` has no inverse document frequency, so adding ordinary question
words would give common terms the same weight as rare ones and add noise to
the fusion.

## Alternatives Considered

- **`halfvec(3072)` with HNSW.** It is indexable (halfvec supports up to 4000
  dimensions), but stores twice as much per row and doubles egress compared
  with 1536 dimensions. The measured 0.98 top-10 overlap makes that cost hard
  to justify.
- **A full BM25 extension** (for example ParadeDB `pg_search`). It would rank
  prose keywords with IDF, but it is not available on Heroku Postgres
  essential. The identifier arm plus RRF covers the retrieval failure we
  actually observe.
- **Keep `vector(3072)` unindexed.** Rejected: full scans and the egress
  overrun are the reason for this change.

## Consequences

- The schema upgrade is idempotent and transactional: `ensure_table` converts
  an existing `vector(N)` (`N >= 1536`) in place, adds `content_tsv`, and
  creates any missing indexes. It runs at release through
  `init_vector_store`, or the cutover copy can prepare the table beforehand.
  A column with fewer than 1536 dimensions, or a `halfvec` of another size,
  raises instead of guessing; that corpus must be re-embedded.
- Measured top-10 overlap with exact 3072-dimension search is 0.98.
- Storage and egress are roughly one quarter per row: half the dimensions and
  half the precision (float32 to float16).
- Identifier queries gain an exact-token path without adding a BM25 extension;
  ordinary prose still relies on vector similarity, avoiding noisy common-word
  keyword matches.
