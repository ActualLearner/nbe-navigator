# Decisions: Birr-AI

This document records product and architecture decisions that should not be rediscovered later.

## 1. Product Name

Decision: Use **Birr-AI** as the product name.

Reason: It has an Ethiopian financial ring and fits a product focused on navigating NBE financial documents.

## 2. Document Index Scope

Decision: The document index lists downloadable files from `nbe.gov.et`, not arbitrary HTML pages.

Reason: The PRD requires users to browse and open direct official file/download links. HTML pages may still support chat answers when they contain useful NBE organizational information, but they do not belong in the document index.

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

Timing: Summary generation runs in the same scheduled worker process as document embedding, in a second stage after all documents have been marked embedded (Stage 1: embed pending docs; Stage 2: summarize newly-embedded docs). This amortizes worker startup and avoids idle waiting between stages.

Fields: 
- `extracted_markdown = models.TextField(blank=True, null=True)` — extracted text from PDF, may be minimal or missing
- `summary = models.TextField(blank=True, null=True)` — generated summary, always NULL or meaningful (never empty string)

Content threshold: If `extracted_markdown` is less than 200 characters, set `summary = "Not enough content to generate summary"` without calling the LLM. This saves API calls for documents with minimal extractable text.

Empty-string prevention: The summarizer service never writes empty strings to `summary`. If the LLM response is too short, empty, or unhelpful, `summary` remains NULL. This ensures the frontend can distinguish "not yet attempted" (NULL) from "attempted but empty" (which never happens).

Query pattern: Use `Document.objects.filter(summary__isnull=True)` to find documents pending summary generation.

Retries: Summary generation retries are small in scope (3–5 attempts per document, exponential backoff). Failures are logged but non-blocking; a document is indexed if extraction and embedding succeed even if summary generation fails. This ensures users can search and find content while summaries are being retried asynchronously across worker runs.

## 9. Question Routing

Decision: Use a constrained backend orchestrator for question routing instead of a free-form autonomous agent for MVP.

Reason: The product needs predictable routing between metadata queries, semantic retrieval, and scoped document follow-ups. A constrained router is easier to test, safer around database access, and more transparent than a general-purpose agent.

If an agent is introduced later, it should be limited to narrow tools such as semantic retrieval and structured document lookup.

## 10. Deployment

Decision: Deployment and hosting options are also undecided.

Reason: The architecture conversation is currently focused on product capability, data shape, semantic search, RAG, and ETL boundaries.
