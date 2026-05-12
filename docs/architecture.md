# Architecture: Birr-AI

## 1. Purpose

This document describes how Birr-AI should be built to satisfy the product requirements in [`prd.md`](prd.md).

The product has two main surfaces:

- A conversational document navigator for asking questions about NBE files, NBE web-page information, and the document collection.
- A document index for browsing, searching, filtering, sorting, and opening direct download links to files hosted on the NBE website.

The architecture should support both experiences without treating the product as "just RAG." Chat must be able to answer content questions, document-availability questions, and collection-level questions such as document counts by date or category.

## 2. Architecture Principles

- Keep the official NBE source visible. The product should help users reach original documents, not replace them.
- Separate file index data from web-page knowledge. Only downloadable files appear in the document index; HTML pages may support chat answers but should never appear as document-index entries.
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
  |-- Source/Ingestion Jobs
  |
  v
PostgreSQL
  |-- Users and sessions
  |-- File document metadata and summaries
  |-- HTML knowledge metadata
  |-- Optional extracted Markdown
  |-- LangChain/pgvector chunks and embeddings
  |-- Ingestion run records
```

External services:

- `nbe.gov.et` for source pages and downloadable files.
- LLM provider for answer generation.
- Embedding provider for semantic retrieval.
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

## 5. Backend

Recommended MVP approach:

- Django + Django REST Framework.
- PostgreSQL as the primary database.
- Background jobs for ingestion and refresh work.
- A chat orchestration service that can choose between structured document queries and retrieval-based answers.

Backend responsibilities:

- Expose chat APIs.
- Expose document index/search APIs.
- Expose document detail APIs.
- Store source metadata.
- Run ingestion jobs.
- Extract and prepare document content for search/chat.
- Generate answers with source references.
- Track sync status, failures, and operational events.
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

HTML pages should be used for chat answers when they contain useful NBE information, such as:

- Branch locations.
- Board members.
- Organizational information.
- Informational pages that do not map to downloadable files.

HTML pages should never appear as document-index entries. Only direct downloadable files belong in the index.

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
- **HTML Knowledge Page**: An NBE web page used for chat answers but not shown as a document-index row.
- **Category**: A manually selected grouping based on the NBE website structure.
- **Source Page**: The page where a file link or information was discovered.
- **Publication Date**: The user-facing date used for recent filters and sorting.
- **Discovery Date**: Internal date when Birr-AI first found a source.
- **Short Summary**: A brief generated summary stored for index/detail display. Longer summaries are generated on demand in chat.
- **Chunk**: A piece of extracted text used for retrieval. For MVP, chunk text and embeddings are stored by LangChain/pgvector rather than in a custom app-owned chunk table.
- **Ingestion Run**: A refresh attempt with counts, status, timestamps, and errors.

## 9. Chat Architecture

The chat system should support multiple question types.

Question routing should be handled by a constrained backend orchestrator rather than a free-form autonomous agent for MVP. The router should classify the question, then dispatch to structured metadata queries, semantic retrieval, or scoped document answers.

If an agent is introduced later, it should use only narrowly scoped tools such as:

- Semantic retrieval over chunks.
- Structured document metadata lookup.
- Scoped document filtering for follow-up questions.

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

The ETL design is documented in `docs/etl.md` and follows an at-least-once delivery model (see that document for full details). This section defines the architectural boundary.

Ingestion responsibilities:

- Discover selected NBE categories and source pages.
- Identify downloadable files for the document index.
- Capture publication date when available.
- Capture file size when available.
- Capture source/download URLs.
- Extract text from downloadable files for chat.
- Convert extracted text to Markdown and store the Markdown as a durable document artifact.
- Extract selected HTML pages for chat knowledge.
- Avoid duplicate file records.
- Detect changed sources when possible.
- Create/update vector chunks through LangChain/pgvector.
- Generate a short summary as a separate retryable step after one document has been processed.
- Record failures for retry and debugging.

The ingestion process should be safe to run repeatedly.

Processing should be document-oriented: finish the download, extraction, vector indexing, and summary attempt for one file before moving to the next file. Summary generation should not block the document from appearing in the index if the source metadata and download link are available.

## 12. Background Jobs

The MVP needs a reliable way to run ingestion outside normal web requests.

Options:

- Management command only: simplest for local development and manual production refresh.
- Scheduled job from hosting provider: simple hosted refresh without operating a queue.
- Celery + Redis: more robust for retries, progress, and background processing, but adds infrastructure.
- Lightweight Django-compatible job runner: possible middle ground.

Initial recommendation:

- Use management commands for development.
- Use a hosted scheduled job or a lightweight worker process for MVP production.
- Run a single dedicated ETL worker process in production (API key limits): design for one worker and at-least-once semantics; add simple `processing` markers or a small config lock to avoid accidental concurrent runs.
- Move to Celery or a richer job system only if ingestion duration, retries, or concurrency become painful.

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

- `docs/prd.md`: product requirements.
- `docs/architecture.md`: system architecture and major technical choices.
- `docs/data-model.md`: entities, relationships, and important fields.
- `docs/etl.md`: source discovery, extraction, refresh, retries, and indexing.
- `docs/api.md`: backend API contracts.
- `docs/decisions.md`: lightweight architecture/product decision log.
- `docs/roadmap.md`: delivery phases and sequencing.

## 16. Open Architecture Decisions

- Exact NBE categories to ingest for v1.
- Background job mechanism.
- Search implementation for the document index.
- Analytics/error-monitoring tooling.
- Whether document detail is included in the first build or follows the index MVP.
- Whether the chat router should stay a deterministic orchestrator or evolve into a narrower agent later.
- Deployment and hosting options are also undecided.
