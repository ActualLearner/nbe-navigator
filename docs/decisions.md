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

Summary generation should be a separate retryable step after a document is processed. A failed summary should not prevent the document from appearing in the index.

## 9. Question Routing

Decision: Use a constrained backend orchestrator for question routing instead of a free-form autonomous agent for MVP.

Reason: The product needs predictable routing between metadata queries, semantic retrieval, and scoped document follow-ups. A constrained router is easier to test, safer around database access, and more transparent than a general-purpose agent.

If an agent is introduced later, it should be limited to narrow tools such as semantic retrieval and structured document lookup.

## 10. Deployment

Decision: Deployment and hosting options are also undecided.

Reason: The architecture conversation is currently focused on product capability, data shape, semantic search, RAG, and ETL boundaries.
