# Decisions: Birr-AI

This document records product and architecture decisions that should not be rediscovered later.

## 1. Product Name

Decision: Use **Birr-AI** as the product name.

Reason: It has an Ethiopian financial ring and fits a product focused on navigating NBE financial documents.

## 2. Document Index Scope

Decision: The document index lists downloadable files from `nbe.gov.et`, not arbitrary HTML pages.

Reason: The PRD requires users to browse and open direct official file/download
links. HTML pages are outside the current MVP; if added later for chat answers,
they still should not belong in the document index.

## 3. Document Metadata Source of Truth

Decision: Use a first-class document metadata table for document index, counts, filters, source links, and document detail.

Reason: Document index questions are document-level, while vector rows are chunk-level. Using the vector table as the source of truth would require grouping and deduplicating chunks for ordinary index/count queries.

The document metadata record should include file size when available.

## 4. Vector Store Ownership

Decision: For MVP, let LangChain/pgvector store chunk text, embeddings, and retrieval metadata.

Reason: Birr-AI needs semantic search and RAG, but does not need a custom chunk table at the start. LangChain retrieval already expects chunk text plus metadata alongside embeddings.

Consequence: Vector rows must include enough metadata to map retrieved chunks back to the document metadata record.

## 5. Semantic Search and RAG

Decision: Birr-AI implements both semantic document discovery and RAG using the same vector retrieval layer.

Semantic search:

- Retrieve relevant chunks.
- Group by document.
- Return matching document links and metadata.

RAG:

- Retrieve relevant chunks.
- Pass chunk text to an LLM.
- Return an answer with source references.

## 6. Original PDF Storage

Decision: Do not permanently store original PDFs for MVP.

Reason: The official NBE download URL remains the user-facing source. Permanent PDF storage increases storage cost and source-of-truth complexity.

## 7. Extracted Markdown Storage

Decision: Store extracted Markdown permanently for ingested documents.

Reason: Extracted Markdown helps summary retries, reprocessing, and debugging. Keeping it as a durable document artifact avoids re-running extraction when summaries need to be retried or content needs to be audited.

Consequence: The ingestion pipeline should preserve Markdown alongside source metadata and chunk embeddings.

## 8. Short Summaries

Decision: Store a short summary on the document metadata record.

Reason: Short summaries improve document index/detail usability. Longer summaries should be generated on demand in chat.

Timing: Summary generation is Stage 3 of `sync_nbe_docs`, after harvest/extract
and embedding. The nightly job first embeds pending Markdown-backed documents,
then summarizes embedded documents that still have `summary=NULL`.

Fields: 
- `extracted_markdown = models.TextField(blank=True, null=True)` — extracted text from PDF, may be minimal or missing
- `summary = models.TextField(blank=True, null=True)` — generated summary, always NULL or meaningful (never empty string)

Content threshold: If `extracted_markdown` is less than 200 characters, set `summary = "Not enough content to generate summary"` without calling the LLM. This saves API calls for documents with minimal extractable text.

Empty-string prevention: The summarizer service never writes empty strings to `summary`. If the LLM response is too short, empty, or unhelpful, `summary` remains NULL. This ensures the frontend can distinguish "not yet attempted" (NULL) from "attempted but empty" (which never happens).

Query pattern: Use `Document.objects.filter(summary__isnull=True)` to find documents pending summary generation.

Retries: Summary generation retries are small in scope (3–5 attempts per
document, exponential backoff). Failures are logged but non-blocking; a document
is indexed if extraction and embedding succeed even if summary generation fails.
This ensures users can search and find content while summaries are retried by a
later scheduled run.

## 9. Question Routing

Decision: Use a constrained backend orchestrator built from **composable
capabilities** — not a single-path router, and not a free-form autonomous agent.

Reason: A single-path router (pick one of: metadata / semantic / scoped) is too
rigid, because real questions combine needs — "how many recent FX directives are
there, and what do they require?" is a count *and* a date filter *and* a content
question simultaneously. So the orchestrator extracts independent signals and
lets the corresponding deterministic retrievers *stack* into one context bundle,
then runs a single generation step over it.

Hard rule: **deterministic code owns the data; the LLM owns the language.**
Counts, availability, and document lists are answered by Django ORM queries
(`COUNT(*)`, `filter(...)`) — never by asking a model to count or decide which
documents exist. The LLM only synthesises prose and rephrases follow-ups. This
keeps the answers exact and the routing testable, and deliberately avoids the
"send every sub-problem to an LLM" anti-pattern.

Implementation: `chat/services/question_signals.py` (pure-Python signal
extraction), `chat/services/structured_retrieval.py` (ORM-backed facts), and
`chat/services/rag_chain.py` (the orchestrator). A constrained orchestrator
remains easier to test, safer around database access, and more transparent than
a general-purpose agent.

If an agent is introduced later, it should be limited to narrow tools such as
semantic retrieval and structured document lookup.

## 10. ETL Orchestration

Decision: Run production ETL as a synchronous Django management command from
GitHub Actions.

Reason: The MVP needs nightly refreshes, not a general background job platform.
GitHub Actions gives the project a free scheduled runner, a six-hour public-repo
budget, secret injection, logs, and manual dispatch without adding Redis,
Celery, or a worker service.

Consequence: `python manage.py sync_nbe_docs` is the canonical ETL entry point.
The HTTP ETL endpoints remain for manual one-off operations only.

## 11. Fixed Temp PDF Path

Decision: Download PDFs to `/tmp/nbe_pdf.pdf` and process one PDF at a time.

Reason: GitHub Actions runners have limited memory, and the app does not need to
retain original PDFs. A single fixed path makes accidental parallelism visible
and keeps cleanup simple.

Consequence: `harvest_pdf_seed` only discovers/registers PDF metadata.
`harvest_and_extract_seed` owns download, extraction, deletion, and Markdown
persistence in a tight per-document loop.
