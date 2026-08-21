# PRD: Birr-AI v2 (Planned)

**Status:** Planned — requirements only, no design decisions. The shipped v1 product is specified in [prd.md](prd.md). Everything in this document is future work.

## 1. Overview

Birr-AI v1 is a single-source (NBE), single-user document navigator. v2 grows it along three axes:

1. **Coverage** — a multi-source ingestion framework so the product covers financial and business-regulatory documents from multiple Ethiopian government institutions, not just NBE PDFs.
2. **Trust** — a measurable retrieval/answer quality loop (eval harness) and a smarter, auditable chat router.
3. **Workspaces** — accounts, organization foundations, private user document uploads, chat attachments, and revocable public chat links.

Priority note: the multi-source ingestion framework comes first. Alerts, alert preferences, and the source-aware document index all depend on sources being first-class objects in the system.

## 2. Goals

- Cover documents from multiple Ethiopian government sources through one consistent pipeline.
- Notify users of new documents quickly enough that the product replaces manual site-checking.
- Make answer quality measurable and prevent silent regressions.
- Route each question to the right retrieval strategy without sacrificing the v1 guarantee that the LLM never invents counts, dates, or document existence.
- Support individual users and establish the membership foundation for organizations.
- Let users bring private documents into chat and publish a read-only chat transcript through a revocable link.
- Stay within a hobby-scale operating budget (see §12).

### Non-goals (v2)

- No document *change/diff* detection. Observed NBE practice is to publish amendments as new documents, so new-document detection covers amendments. Revisit only if a source is observed editing documents in place.
- No in-app notification center. Email is the only v2 alert channel.
- No free-form autonomous agent. The router may use an LLM to choose tools, but the pipeline stays constrained and auditable (see §7).
- No organization admin dashboard/page beyond what membership management minimally requires. A richer org page is future work.
- No organization or per-recipient sharing of chats or library documents. Permissioned sharing is a v3 feature.
- No billing or payments.
- No legal advice — all v1 disclaimers and non-goals still apply.

## 3. Multi-Source Ingestion Framework

Sources become first-class: every document belongs to exactly one source, and the pipeline treats sources as pluggable connectors rather than hard-coded NBE logic.

### Requirements

- A source is defined by: name, institution, base URLs, harvest method(s), schedule, and category taxonomy. Adding a source must not require changes to chat, index, or alerting code — they consume sources generically.
- Two harvest methods must be supported:
  - **File harvester** (exists today for NBE PDFs): discovers and downloads linked files.
  - **HTML page harvester** (new): extracts content from designated web pages on chosen sites (e.g. informational/organizational pages, announcements), converting them to the same internal document representation. HTML-sourced items must be distinguishable from downloadable files and must never appear as download entries in the document index (consistent with the v1 rule).
- Initial named source targets, in order:
  1. **NBE HTML pages** (informational/organizational content already anticipated by v1 §5.1).
  2. **Ethiopian Securities Exchange (ESX)** documents.
  3. **Ministry of Revenue** documents (tax directives and related publications).
- Criteria for adding any future source: publicly accessible, financially/business-regulatory relevant, has stable canonical URLs for citation, and legally scrapeable.
- Every document must record provenance: source, canonical URL, fetch timestamp, and harvest method.
- Scraper improvements to the existing NBE harvester (robustness, error reporting, retry behavior) are in scope as part of generalizing it into the framework.

### Language handling (English-only extraction)

- Some sources publish bilingual documents (e.g. Ministry of Revenue documents contain parallel Amharic and English sections).
- The pipeline must extract, store as processed text/markdown, and index **only the English content**. Amharic sections must be excluded from chunking, embedding, and retrieval.
- The official source file remains available through its canonical URL. Birr AI stores only the cleaned English extraction for public corpus documents.
- Documents with no English content must be flagged rather than silently indexed or silently dropped.

## 4. New-Document Alerts

Users can subscribe to be notified when new documents are detected.

### Requirements

- **Trigger:** a new document detected in any source during a harvest run. (No change/diff detection — see non-goals.)
- **Channel:** email first. Each alert email includes: document title, source, category, publication date when available, a link to the document detail page, the official source link, and a short generated summary of what the document is about.
- **Timeliness:** an alert should be sent within one polling interval of publication (see §12 — target: within ~1 hour of detection). Given observed publication rates (a few documents per month per source), per-document instant emails are acceptable; batching into digests is an optional refinement if volume grows.
- **Subscription preferences:** users choose which sources they receive alerts from — all sources, or any subset (e.g. only ESX, only NBE). Source-level preferences are required. Category-level filtering within a source is an optional refinement.
- Every alert email includes a way to manage preferences and to unsubscribe.
- Alerts must never be sent for re-fetched or re-processed existing documents — only genuinely new ones.
- In-app notifications are deferred to v3.

## 5. Source-Aware Document Index

The v1 document index (prd.md §5.2) becomes source-aware.

### Requirements

- The primary filter dimension becomes **Source**. Users select one or more sources; category filters then show only the categories belonging to the selected sources, grouped under a small muted header naming each source.
- With no source selected, the index shows all sources' documents, and categories are grouped by source.
- Each document row/detail shows its source.
- All v1 index capabilities (search, sort, date filters, recent documents, official links) apply unchanged across sources.

## 6. RAG Eval Harness

Answer and retrieval quality become measurable, versioned, and regression-gated.

### Requirements

- **Golden dataset:** a curated, versioned set of questions with expected source documents and reference answers, spanning the question types in docs/reference/likely-user-questions.md (counts, availability, lists, facts, summaries, comparisons, scoped questions) and all active sources.
- **Retrieval metrics:** for each golden question, measure whether the expected documents/chunks were retrieved (precision/recall-style scoring).
- **Answer metrics:** measure faithfulness/groundedness of generated answers against retrieved context (LLM-as-judge is acceptable), and correctness of structured answers (counts, availability) which can be checked exactly.
- **Regression gate:** the harness runs in CI; a change that degrades scores beyond a threshold fails the pipeline. Scores are tracked over time.
- **User feedback loop:** users can rate chat answers (at minimum thumbs up/down, optionally a comment). Negative feedback is reviewable and can be promoted into new golden dataset cases.
- The harness must be able to evaluate the router's decisions (§7) as well as end-to-end answers — i.e. "did the router pick the right retrieval strategy for this question?" is itself a measurable metric.

## 7. Chat Router Evolution

The current router uses deterministic regex signal extraction (question_signals.py) to decide which retrievers run. This is precise but brittle and does not scale to more sources, more intents, or looser phrasing.

### Requirements

- Replace regex-based intent classification with an **LLM tool-calling router**: a fast model receives the (rephrased, standalone) question and selects which deterministic retrieval tools to invoke, with structured arguments (intent, source filter, category filter, date window, document scope, topic text).
- The retrieval tools remain deterministic and remain the source of truth. The v1 guarantee is preserved: **the LLM never counts, never decides which documents exist, and never invents metadata** — it only chooses tools and writes prose. Available tools include at minimum:
  - structured metadata queries (counts, availability, listing — plain ORM),
  - semantic search over indexed chunks,
  - hybrid search (semantic + keyword) where it measurably improves retrieval,
  - document-scoped retrieval for pinned/selected documents.
- Tool selections must **compose** (a single question can require structured facts and semantic chunks together), matching current behavior.
- **Auditability:** every routing decision (chosen tools + arguments) is logged and inspectable, so failures can be diagnosed and eval'd.
- **Fallback:** if the router LLM fails, times out, or returns invalid output, the system degrades deterministically (e.g. default retrieval path) rather than erroring the chat.
- **Evaluability:** router decisions are scored by the eval harness (§6). The router must not ship without the harness — measurement precedes the rewrite.
- Latency and cost must stay acceptable for a chat product (routing adds one small-model call, not a multi-step loop).
- A free-form multi-step agent with subagents is explicitly out of scope for v2. If eval results later show classes of questions that need multi-step reasoning, that becomes a v3 proposal justified by data.

## 8. Accounts, Multitenancy, and Organizations

The product supports individual workspaces and establishes an organization membership foundation. Organization-scoped content sharing is deferred to v3.

### Requirements

- Every user has a personal workspace by default; individual (non-org) use remains fully supported.
- A user can create an organization and others can join through its revocable join code/link.
- A user belongs to at most one organization in v2.
- Roles are **owner**, **admin**, and **member**. Ownership is transferable and exactly one member owns the organization.
- A user can belong to an organization and still keep personal (non-shared) chats, uploads, and preferences. Alert preferences (§4) remain personal.
- Organization scoping in v2 applies to membership and organization settings only.
- **Isolation is a hard requirement:** personal content is visible only to its owner unless the owner explicitly creates a public chat share (§10). Private retrieval for a user's chat may draw only from the public corpus, that user's library documents, and attachments belonging to that chat.

## 9. User Document Uploads

Two distinct upload surfaces, deliberately separate:

### 9.1 Chat attachments

- Users can attach files to a chat message — PDFs, images/photos (of documents), and other common document file types.
- Attached content is processed so the assistant can answer questions about it in that chat, with the same grounding/citation behavior as corpus documents.
- Chat attachments are **scoped to that chat only**. They do not enter the user's library, the org's shared pool, or the public corpus.

### 9.2 Library

- Users can upload documents to a personal **library**, independent of any chat.
- Library documents can be **referenced from any chat** the user starts (e.g. selectable as pinned/scoped documents, the way corpus documents can be scoped today).
- Library items show basic metadata (title, upload date, owner) and can be deleted by their owner.
- Uploaded documents are never mixed into the public corpus, never appear in the public document index, and never influence other tenants' retrieval (§8 isolation).
- Upload limits (file size, count, allowed types) must exist; exact numbers are a design decision.

## 10. Public Chat Sharing

- A user can create an unguessable public link for one of their chats.
- Anyone with the link can read the shared transcript without signing in.
- The public view is read-only, excluded from search-engine indexing, and rate-limited.
- The owner can revoke or rotate the link.
- Sharing a chat never grants retrieval or download access to attachments or library documents. Only content already rendered into the published transcript is visible.
- The UI warns the owner when a transcript contains answers derived from private uploads.
- Whether the link is a fixed snapshot or automatically includes later messages is a design decision.
- Organization-only links, per-recipient grants, and viewer/editor permissions are deferred to v3.

## 11. Model Tiers and Rate Limiting

- Users never handle API keys. BYOK is dropped: the target users (compliance officers, founders) are non-developers, and collecting provider keys is hostile UX.
- The answer-model's power is determined by the user's **subscription tier**. Free tier uses the hosted free-tier model; higher tiers get stronger models. In v2 all users are on the free tier and tier assignment is admin-only — billing/pricing is v3 scope.
- Embedding models remain uniform across all tiers (mixed embeddings would fragment retrieval).
- LLM-costing endpoints (chat, on-demand summaries, upload processing) are **rate-limited per tier**; browsing/search/index are not. Exceeding a limit returns a friendly message with the reset time and upgrade path.

## 12. Deployment and Operations

- **Database stays on Supabase (free tier).** The corpus — downloaded documents, chunks, and embeddings — already lives there, and re-embedding the corpus is expensive and pointless. Heroku Postgres is explicitly rejected for this reason, even though it was verified to support pgvector on its cheapest tier.
- **Backend compute moves to Heroku**, funded by the available **$13/month credit** (verified pricing, mid-2026):
  - One always-on **Basic web dyno ($7/mo)** serves the API. Eco dynos ($5 flat for a shared 1000-hour pool) are rejected: they sleep after 30 minutes idle, which breaks chat/SSE UX for the $2 saved.
  - **Heroku Scheduler (free add-on)** runs harvesting as one-off dynos on a schedule — every 10 minutes, hourly, or daily. One-off dyno time is billed by the minute; short harvest checks every 10 minutes cost on the order of $1–2/mo. This replaces the earlier idea of a 24/7 fetch worker: a resident worker dyno would double the bill and add nothing, since 10-minute polling already makes alerts effectively instant at observed publication rates (a few documents per month per source).
  - Estimated total: ~$8–9/mo, comfortably inside the credit.
- Frontend stays on Vercel.
- **Storage discipline:** public corpus chunks, embeddings, metadata, and cleaned English extraction live in Postgres; official public files remain at their canonical URLs. Private user-upload bytes live in Supabase Storage, while their embeddings live in a dedicated relationally scoped upload-chunk table. Nothing durable lives on Heroku's ephemeral filesystem.
- Connection pooling is required: Supabase free tier limits direct connections, and ASGI plus scheduler one-off jobs multiply them (use Supabase's pooled connection string / PgBouncer port).
- Basic operational visibility is required: harvest run history (per source: when it ran, what it found, failures), and alert delivery failures must be observable rather than silent.
- Alert emails are sent as part of (or immediately after) each harvest run that detects new documents.
- Basic operational visibility is required: harvest run history (per source: when it ran, what it found, failures), and alert delivery failures must be observable rather than silent.

## 13. Success Metrics

- A new document published on a covered source triggers a correct alert email within ~1 hour, with a usable summary, ≥95% of the time.
- Adding a new document source requires only a new connector + configuration — zero changes to chat, index, or alerting code.
- Eval harness runs in CI on every change to retrieval/routing/prompting code; at least one real regression is caught by the gate (proof it works).
- Router picks the correct retrieval strategy on ≥90% of the golden dataset's routed questions, at equal-or-better end-to-end answer quality vs. the regex baseline.
- Zero private-content leaks: negative tests proving owner, chat-attachment, object-download, public-share, and retrieval isolation are part of the standard test suite.
- Users can subscribe to a source and manage preferences without documentation.
- Monthly infrastructure cost stays within the $13 Heroku credit.

## 14. Milestones (ordered by dependency)

- **M1 — Multi-source ingestion framework:** generalize the NBE harvester into pluggable source connectors; add the HTML page harvester; English-only extraction; provenance. New sources: NBE HTML pages, ESX, ECMA, Ministry of Revenue.
- **M2 — Source-aware index + alerts:** source-grouped index filtering; email alerts with source-level subscription preferences and one-click unsubscribe; consolidated email design; Heroku deployment with scheduled harvesting (§12).
- **M3 — Router evolution + deterministic evals:** LLM structured-output router with logging and fallback, gated by the *deterministic* eval tier (golden dataset, routing accuracy, retrieval hit rate, structured correctness), which ships in this milestone as the router's acceptance harness.
- **M4 — Accounts and organizations:** personal workspaces, organization create/join/roles, ownership transfer, and isolation foundations.
- **M5 — Private uploads and public chat sharing:** chat attachments; personal library; local extraction/OCR; private upload retrieval; revocable public chat links.
- **M6 — Model tiers, rate limiting + hardening:** tier field + per-tier model mapping (all users free in v2); per-tier rate limiting on LLM-costing endpoints; operational and security hardening.
- **M7 — Full eval framework (last):** Ragas judged metrics (faithfulness, answer relevancy, context precision/recall), nightly scheduled runs, two-phase CI gating, user feedback capture (thumbs up/down → curated golden cases).

## 15. Decisions

[docs/decisions/v2-decisions.md](../decisions/v2-decisions.md) is the authoritative record of v2 architectural and product decisions, with rationale and rejected alternatives. Its status line names the remaining open decisions. Implementation agents must read the issue and every cited D-number before starting a ticket.

### Watch items (not decisions — monitor over time)

- **Supabase free-tier limits:** database size, storage, and connection caps will eventually pressure a growing multi-source corpus plus user uploads. If embedding storage becomes the bottleneck, options include reducing embedding dimensions (Gemini supports Matryoshka truncation, e.g. 3072→1536/768 — requires re-embedding, so batch it with a corpus-wide reprocess) or moving to a paid tier.
- **Heroku credit dependency:** the $13/mo credit is externally provided; §12's architecture should remain portable (Docker images already exist) in case it goes away.
- **ESX and MoR site structure:** both sites block automated requests; their CMS/framework must be confirmed manually before writing their connectors (see D8 in v2-decisions.md).
