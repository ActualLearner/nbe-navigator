# ADR 0005: Compare every vector instead of using an HNSW index

Status: accepted (2026-12-22). Replaces the HNSW parts of ADR 0004.

## Context

HNSW is approximate. On production (20,852 chunks) the 48 questions of the
retrieval evaluation set gave, against an exact scan's ten best chunks:

| Search | Chunks found | Questions missing the best chunk |
|--------|--------------|----------------------------------|
| `ef_search = 40` (what we ran) | 379 of 480 | 10 of 48 |
| `ef_search = 400` | 436 of 480 | 4 of 48 |
| `ef_search = 1000` (the maximum) | 459 of 480 | 2 of 48 |
| Exact scan | 480 of 480 | 0 |

Quarterly reports repeat the same tables, so the graph is dense with near-equal
neighbours and a search can end before it reaches a short directive.

An exact scan takes about 0.17 s per question. An answer takes 2 s or more.

## Decision

- Search without a vector index. `ensure_table` drops one if it finds it.
- Give the model 10 chunks instead of 5: 42 of 48 questions get the passage that
  answers them, up from 37 with an exact scan and 5 chunks, and 27 with HNSW.
- Measure search changes with `manage.py run_retrieval_eval`.

General keyword search was measured too, fused with the vector results at three
weights. It lowered the passages found from 37 to 34 of 48 (8 chunks), so the
keyword arm stays limited to identifiers.

## Consequences

- Scan time grows with the library: expect about 0.7 s at 80,000 chunks. Revisit
  then. A scan over binary-quantized vectors, re-ranked exactly, is the next step.
- 79 MB of index is gone, and embedding a document no longer updates it.
