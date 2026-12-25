# Architecture: Birr-AI

## 1. Purpose

This document describes how Birr-AI should be built to satisfy the product requirements in [`product.md`](../product.md).

The product has two main surfaces:

- A conversational document navigator for asking questions about NBE files and the document collection.
- A document index for browsing, searching, filtering, sorting, and opening direct download links to files hosted on the NBE website.

The architecture should support both experiences without treating the product as "just RAG." Chat must be able to answer content questions, document-availability questions, and collection-level questions such as document counts by date or category.

## 2. Architecture Principles

- Keep the official NBE source visible. The product should help users reach original documents, not replace them.
- Keep the document index scoped to downloadable files. HTML-page ingestion is out of scope for the current implementation.
- Prefer explicit metadata for navigation questions. Counts, date filters, categories, and availability checks should use structured data where possible.
- Use retrieval for document understanding, not for every question. Some chat questions should query structured document records instead of vector search.
- Keep the MVP operationally simple. Add infrastructure only when it clearly improves reliability or product quality.
- Make ingestion repeatable. The system should be able to refresh NBE sources without duplicating documents or losing source lineage.

## 3. High-Level System

```text
User
  |
  v
Frontend Web App
  |-- Chat UI
  |-- Document Index
  |-- Document Detail
  |
  v
Backend API
  |-- Chat Orchestrator
  |-- Document Search API
  |-- Document Detail API
  |-- ETL Management Command
  |-- Manual ETL Trigger Endpoints
  |
  v
PostgreSQL
  |-- Users and sessions
  |-- File document metadata and summaries
  |-- Optional extracted Markdown
  |-- LangChain/pgvector chunks and embeddings
```

External services:

- `nbe.gov.et` for source pages and downloadable files.
- LLM providers for answer generation: Groq first, with Gemini fallbacks (`core.llm.build_llm`).
- Embedding provider for semantic retrieval.
- GitHub Actions for the nightly ETL schedule.
- Optional hosting, logging, analytics, and error monitoring providers.

## 4. Frontend

Recommended MVP approach:

- React frontend.
- Dedicated chat page.
- Dedicated document index page.
- Optional document detail page once the index has enough metadata to justify it.

Frontend responsibilities:

- Render chat sessions and source references.
- Render document index results.
- Provide search, filters, sorting, and pagination.
- Open official NBE source/download links.
- Show empty, loading, and error states clearly.
- Keep legal/compliance disclaimers visible where appropriate.

The frontend should not contain business logic for document counts, category matching, or chat routing. Those belong in the backend.

Pages are code-split by route so each page loads only the JavaScript it needs. Stable vendor code shared across pages (React, React DOM, and React Router) is grouped into one long-cached chunk, while heavy page-specific libraries stay out of that shared chunk.

## 5. Backend

Recommended MVP approach:

- Django + Django REST Framework.
- PostgreSQL as the primary database.
- A synchronous management command for ingestion and refresh work.
- A chat orchestration service that can choose between structured document queries and retrieval-based answers.

Backend responsibilities:

- Expose chat APIs.
- Expose document index/search APIs.
- Expose document detail APIs.
- Store source metadata.
- Run ingestion from `manage.py sync_docs --all` and protected manual triggers.
- Extract and prepare document content for search/chat.
- Generate answers with source references.
- Log sync counts, failures, and operational events.
- Keep document-index data separate from vector retrieval data.

## 6. Data Sources

### 6.1 Downloadable File Sources

Downloadable NBE files are the source of truth for the document index.

Examples:

- Direct PDF links.
- Downloadable forms.
- Reports.
- Public notices.
- Directives, proclamations, regulations, guidelines, and other file-backed categories selected for v1.

User-facing index records should include only downloadable file entries, and each record should include:

- Title.
- Category.
- Publication date when available.
- File type.
- File size when available.
- Official source/download URL.
- Source page URL when useful.
- Short summary when available.

### 6.2 HTML Knowledge Sources

HTML-page ingestion is not implemented in the current MVP. If it is added later,
HTML pages should remain separate from the document index. Only direct
downloadable files belong in the index.

## 7. Database

Recommended MVP choice: PostgreSQL.

Reasons:

- Works well with Django.
- Handles relational metadata for users, documents, categories, chat sessions, and ingestion runs.
- Can support full-text search for the document index.
- Can support vector search through `pgvector`, avoiding a separate vector database for MVP.

Recommended database capabilities:

- Relational tables for document metadata.
- Full-text or trigram search for document index queries.
- LangChain/pgvector storage for semantic retrieval over extracted document/web-page content.
- Timestamps for publication date and internal discovery/creation date.
- Run/status tables for ingestion observability.

Current storage decisions:

- Use a first-class document metadata table for the document index, document detail, counts, filters, and source links.
- Include file size on the document metadata record when available.
- Store short document summaries on the document metadata record.
- Do not use the vector table as the source of truth for document index/count/filter features.
- Let LangChain/pgvector store chunk text, embeddings, and retrieval metadata for MVP.
- Do not create a custom chunk table for MVP unless LangChain storage becomes limiting.
- Do not permanently store original PDFs for MVP; keep official NBE download links as the source link.
- Store extracted Markdown permanently for each ingested document so summaries, reprocessing, and debugging do not depend on re-running extraction.

## 8. Core Data Concepts

This section is intentionally conceptual. Exact fields belong in the data model document once created.

- **File Document**: A downloadable file hosted by NBE and shown in the document index. It stores metadata such as title, category, publication date, file type, file size, source links, and short summary.
- **HTML Knowledge Page**: Future concept for an NBE web page used for chat answers but not shown as a document-index row.
- **Category**: A manually selected grouping based on the NBE website structure.
- **Source Page**: The page where a file link or information was discovered.
- **Publication Date**: The user-facing date used for recent filters and sorting.
- **Discovery Date**: Internal date when Birr-AI first found a source.
- **Short Summary**: A brief generated summary stored for index/detail display. Longer summaries are generated on demand in chat.
- **Chunk**: A piece of extracted text used for retrieval. For MVP, chunk text and embeddings are stored by LangChain/pgvector rather than in a custom app-owned chunk table.
- **Ingestion Run**: A refresh attempt with counts, status, timestamps, and errors.

## 9. Chat Architecture

The chat system should support multiple question types.

Chat is handled by a **constrained backend orchestrator**, not a free-form
autonomous agent (decision #9). Crucially, the orchestrator does **not** pick a
single path per question. Real questions combine needs — *"How many recent
directives on foreign exchange are there, and what do they require?"* is at once
a count, a category filter, a date window, and a content question. So the
orchestrator works in **composable capabilities** rather than mutually-exclusive
routes:

1. **Deterministic signal extraction** (no LLM) inspects the question and sets
   independent flags: count, availability, list, recency window, category, and
   whether content explanation is wanted.
2. **Each flagged capability runs its own deterministic retriever and the
   results stack into one context bundle:**
   - *Structured metadata* (counts, availability, document lists, date/category
     filters) is answered by plain Django ORM queries against `Document` —
     never by asking a model to count or guess.
   - *Semantic retrieval* over pgvector chunks supplies document text for
     content questions.
3. **A single generation step** synthesises the answer over the stacked context.
   The LLM only writes prose and rephrases follow-ups; it never computes counts
   or decides which documents exist. Sources are collected from whichever
   retrievers actually contributed.
4. **A check of the answer**: a rate or Birr amount that stands in none of the excerpts,
   facts or earlier messages (`chat.services.figures`) sends the question back once, and
   a second one ends the answer with a warning. An answer in Amharic that nobody asked
   for is sent back once too.

Semantic retrieval takes the 10 nearest passages and the 3 that match the question's
words best, because a table of rates says little to a vector. Many laws are printed in
Amharic and English side by side; the Amharic lines reach the model only when the
question is in Amharic or asks for it. They cost several tokens a letter, and a prompt
over the first model's limit goes to a weaker one. For the same reason the last passages
are left out above `CONTEXT_TOKENS`.

When a retrieved law was replaced or amended (`documents.services.law_status`), a second
search adds the best passages of those later laws, because an amendment is short and ranks
below the text it changes. Each excerpt from such a law is headed "No longer in force" or
"Amended by". Questions pinned to one document get the heading but no extra passages.

Semantic retrieval is skipped only when a question is purely structural (e.g. a
bare "how many documents do you have?"), so a count never drags in irrelevant
excerpts or wastes an embedding call.

This division — **deterministic code owns the data, the LLM owns the language** —
keeps the system testable and predictable, and avoids the trap of routing every
sub-problem through a model. Implemented in `chat/services/`:
`question_signals.py` (analysis), `structured_retrieval.py` (ORM facts), and
`rag_chain.py` (the orchestrator).

If an agent is introduced later, it should use only narrowly scoped tools such as:

- Semantic retrieval over chunks.
- Structured document metadata lookup.
- Scoped document filtering for follow-up questions.

The question types below describe the *capabilities* the orchestrator composes,
not five separate code paths.

### 9.1 Content Questions / RAG

Examples:

- "What are the minimum capital requirements for payment instrument issuers?"
- "Summarize the latest directive about foreign exchange."

Expected path:

1. Understand the user's question.
2. Retrieve relevant source content.
3. Generate an answer.
4. Return source references.

This is RAG: retrieval finds relevant chunk text, then the LLM generates an answer from that text.

### 9.2 Document Availability Questions

Examples:

- "Do you have the document about foreign exchange that was released in March 2024?"
- "Do you have any directives about mobile money?"

Expected path:

1. Query structured document metadata first.
2. Return matching documents when available.
3. Say clearly when no matching document is available.
4. Use semantic retrieval only as a supporting step when title/category/date matching is not enough.

### 9.3 Semantic Document Discovery

Examples:

- "Which documents are about foreign exchange?"
- "Find documents related to mobile money interoperability."
- "Show documents that discuss bank capital requirements."

Expected path:

1. Retrieve relevant chunks using semantic search.
2. Group retrieved chunks by document.
3. Return a list of matching documents with titles, categories, publication dates, and official links.
4. Avoid generating a long explanatory answer unless the user asks for one.

Semantic document discovery uses the same vector retrieval layer as RAG, but it returns matching documents instead of generating a content answer.

### 9.4 Collection Questions

Examples:

- "How many documents did NBE release last month?"
- "Show me the most recent public notices."
- "Which categories had new documents this quarter?"

Expected path:

1. Query structured document metadata.
2. Return counts, lists, or summaries.
3. Link to relevant index results or documents.

### 9.5 Scoped Document Questions

Examples:

- "Answer using only this document."
- "Does this directive mention reporting obligations?"

Expected path:

1. Restrict retrieval to the selected document.
2. Answer only from that document.
3. Say when the selected document does not contain enough information.

## 10. Document Index Architecture

The document index should be powered by structured file-document records, not by generated chat responses.

Each index row should represent a downloadable file only, with title, category, publication date when available, and the official source/download link.

Required capabilities:

- Search by title and keywords.
- Filter by category.
- Filter by publication date range.
- Filter by file/document type.
- Show file size when available.
- Show short summary when available.
- Sort by newest, oldest, title, and category.
- Return direct official NBE file/download links.
- Paginate results.

Potential search approach:

- Start with PostgreSQL full-text search and simple metadata filters.
- Add trigram/fuzzy search if title matching feels weak.
- Keep semantic search separate from ordinary index search unless product testing shows users need it.

## 11. Ingestion and Refresh

The ETL design is documented in `docs/reference/etl.md`. This section defines the
architectural boundary.

Ingestion responsibilities:

- Discover selected NBE categories and source pages.
- Identify downloadable files for the document index.
- Capture publication date when available.
- Capture file size when available.
- Capture source/download URLs.
- Extract text from downloadable files for chat.
- Convert extracted text to Markdown and store the Markdown as a durable document artifact.
- Avoid duplicate file records.
- Create/update vector chunks through LangChain/pgvector.
- Generate short summaries after embedding succeeds.
- Record failures for retry and debugging.

The ingestion process should be safe to run repeatedly.

Processing is stage-oriented and synchronous:

1. Harvest all configured NBE seed pages and extract Markdown from PDFs.
2. Embed all documents that have Markdown but are not embedded.
3. Summarize all embedded documents that do not yet have summaries.

The harvest/extract stage is document-oriented inside the stage: download one
PDF to `/tmp/nbe_pdf.pdf`, extract Markdown, delete the temp PDF, then move to
the next PDF. Embedding and summarization operate from persisted database state,
so daily quota stops do not require re-downloading already-extracted documents.

## 12. Background Jobs

The MVP needs a reliable way to run ingestion outside normal web requests.

Implemented MVP approach:

- Use `python manage.py sync_docs --all` as the canonical ingestion entry point.
- Run it nightly from GitHub Actions on the free public-repo runner.
- Keep `/api/etl/harvest/` and `/api/etl/embed/` as protected manual one-off
  triggers.
- Do not run Celery, Redis, a broker, or a persistent worker for MVP.
- Move to a richer job system only if GitHub Actions duration, retry needs, or
  observability become painful.

## 13. Observability and Analytics

Observability belongs in architecture because it affects system reliability and operations.

Recommended MVP observability:

- Application logs for API requests, chat failures, ingestion runs, and provider errors.
- Ingestion run records in the database.
- Error tracking for backend exceptions.
- Basic usage analytics for product learning.

User statistics collection should be limited to what helps evaluate the PRD success metrics:

- Chat sessions started.
- Document searches performed.
- Document download/source-link clicks.
- Recent-filter usage.
- Return usage.

Analytics must avoid storing sensitive user-entered content unless explicitly needed and disclosed.

## 14. Security and Trust

Security requirements:

- Protect any admin or ingestion-trigger endpoints.
- Store API keys in environment variables or a secret manager.
- Clearly label NBE source links as official external links.
- Do not present generated answers as legal advice.
- Keep user authentication boundaries clear.
- Avoid exposing internal ingestion errors to ordinary users.

## 15. Documentation Plan

Recommended docs:

- `docs/product.md`: product requirements.
- `docs/reference/architecture.md`: system architecture and major technical choices.
- `docs/reference/data-model.md`: entities, relationships, and important fields.
- `docs/reference/etl.md`: source discovery, extraction, refresh, retries, and indexing.
- `docs/reference/api.md`: backend API contracts.
- `docs/decisions/decisions.md`: lightweight architecture/product decision log.
- `docs/adr/`: focused architecture decision records.

## 16. Open Architecture Decisions

- Exact NBE categories to ingest for v1.
- Search implementation for the document index.
- Analytics/error-monitoring tooling.
- Whether document detail is included in the first build or follows the index MVP.
- Whether the chat router should stay a deterministic orchestrator or evolve into a narrower agent later.
- Deployment and hosting options are also undecided.
