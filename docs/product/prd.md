# PRD: Birr-AI

> Planned v2 features (multi-source ingestion, alerts, eval harness, router evolution, multitenancy, uploads, model tiers) are specified separately in [prd-v2.md](prd-v2.md).

## 1. Overview

Birr-AI is a web product for exploring, searching, and understanding public documents from the National Bank of Ethiopia.

The product has two primary experiences:

- A conversational interface where users can ask questions about NBE documents, request summaries, compare documents, and navigate the document collection using natural language.
- A document index where users can browse, search, filter, sort, and open direct download links to files hosted on the NBE website.

The product should help users move between broad discovery and specific document lookup. A user might ask, "How many documents did NBE release last month?", then filter the document index to inspect those documents directly, then ask follow-up questions about one of them.

Birr-AI should make regulatory information easier to access and understand, while making it clear that it is not a substitute for legal, compliance, or official NBE advice.

## 2. Problem

NBE documents are valuable but hard to navigate. Users often need to search across many pages, categories, PDFs, notices, reports, and updates to answer practical questions.

Common user problems include:

- Finding the most recent NBE documents.
- Understanding which documents belong to a category such as directives, proclamations, regulations, public notices, forms, or reports.
- Getting a direct download link without hunting through the NBE website.
- Asking document-level questions in plain language.
- Asking collection-level questions such as how many documents were released in a time period or which categories changed recently.
- Asking about NBE organizational information that may later be added from web pages rather than downloadable files.
- Understanding dense regulatory language without losing access to the source material.

The current experience for users is fragmented. Search, browsing, reading, and sense-making happen in separate places. Birr-AI should bring those tasks into one focused product.

## 3. Goals

- Help users find NBE documents quickly.
- Help users understand NBE documents through natural-language chat.
- Let users browse a clear, searchable, filterable index of available documents.
- Let users discover recent documents and changes.
- Provide direct links back to official NBE source documents.
- Support both specific document questions and collection-level questions.
- Make answers transparent enough for users to verify them against source material.
- Serve technical and non-technical users with a simple, trustworthy interface.

### Non-goals

- Do not provide legal advice or definitive compliance decisions.
- Do not replace lawyers, compliance officers, accountants, or official NBE interpretation.
- Do not claim to be an official NBE product.
- Do not hide or replace the original source documents.
- Do not include private document uploads in the first version.
- Do not include documents from non-NBE institutions in the first version.

## 4. Target User

Primary users:

- Ethiopian FinTech founders who need to discover relevant NBE requirements.
- Compliance officers who need faster source lookup and document discovery.
- Software engineers building regulated financial products.

Secondary users:

- Product managers and operations teams at financial companies.
- Researchers, students, journalists, and analysts studying Ethiopia's financial sector.
- General users who want to understand NBE documents and economic policy materials.

Users may arrive with different levels of expertise. The product should support quick lookup for experts and guided explanation for newcomers.

## 5. Core Features

### 5.1 Conversational Document Navigator

Users can ask questions about NBE documents in a chat interface.

Examples:

- "What are the minimum capital requirements for payment instrument issuers?"
- "Summarize the latest directive about foreign exchange."
- "Which documents mention mobile money?"
- "Do you have the document about foreign exchange that was released in March 2024?"
- "How many documents did NBE release last month?"
- "Show me the most recent public notices."
- "Compare these two directives."

Expected behavior:

- Answer questions using the available document collection.
- Use relevant NBE web-page information in a future expansion when it helps answer organizational or informational questions.
- Support follow-up questions that refer to previous context.
- Handle both content questions and collection/navigation questions.
- Confirm whether matching documents exist in the collection.
- Say when no matching document is available.
- Link users to relevant documents when possible.
- Say when the product does not have enough information.
- Avoid presenting uncertain answers as facts.

### 5.2 Document Index

Users can browse downloadable NBE files on a dedicated page. The index should point users to official file download links on the NBE website. HTML pages are outside the current MVP and should never appear as document-index entries if added later. Only direct download links belong in the index.

Expected capabilities:

- Show a list of downloadable file documents with title, category, date when available, and source.
- Provide a direct link to the official NBE file or download URL.
- Let users search by title, category, source text, and keywords.
- Let users sort by newest, oldest, title, and category.
- Let users filter by category, publication date range, document type, and recent additions.
- Make it easy to find the most recent NBE documents.

### 5.3 Recent Documents

Users can quickly see what is new.

Expected capabilities:

- Show recently published documents by default.
- Allow filtering to documents from the last week, month, quarter, or custom date range.
- Support questions about recent activity through chat.
- Make recent documents available from both the index and chat experience.
- Use publication date as the user-facing date for recent filters and sorting.

### 5.4 Document Detail View

Users can inspect a single document before opening the source.

Expected capabilities:

- Show document title, category, date, source URL, and download link.
- Let users request a summary of the document.
- Show related documents when useful.
- Let users start a chat question scoped to that document.
- Make the official source link visually clear.

### 5.5 Source References

Users should be able to verify important answers.

Expected capabilities:

- Show source documents used in chat answers.
- Link to official NBE source pages or download URLs.
- Prefer specific source references over vague category names.
- Clearly separate the answer from the source list.

### 5.6 Search and Filtering

Users should be able to find documents without chat.

Expected capabilities:

- Keyword search.
- Category filters.
- Date filters.
- Document type filters.
- Sort by recent documents.
- Clear empty states when no results match.
- Easy reset of filters.

### 5.7 User Experience

The product should feel like a practical document navigation tool, not just a chatbot demo.

Expected capabilities:

- A focused chat page.
- A strong document index page.
- Clear movement between chat answers and document results.
- Responsive layout for desktop and mobile.
- Plain-language copy.
- Visible disclaimers where legal/compliance boundaries matter.

## 6. User Stories

- As a founder, I want to ask regulatory questions in plain language so that I can quickly understand which documents may matter to my business.
- As a compliance officer, I want a searchable document index so that I can find official source links faster.
- As an engineer, I want to search for documents by keyword so that I can discover rules related to a feature I am building.
- As a researcher, I want to filter by date and category so that I can study recent NBE activity.
- As a user, I want to ask how many documents were released in a recent period so that I can understand document activity without manually counting.
- As a user, I want to sort documents by newest first so that I can quickly inspect recent publications.
- As a user, I want chat answers to include source links so that I can verify important claims.
- As a returning user, I want follow-up questions to understand previous context so that I can explore a topic naturally.

## 7. Success Metrics

- Users can find a known NBE document from the index in under 60 seconds.
- Users can find recent documents with no more than two filter or sort actions.
- At least 90% of substantive chat answers include relevant source links when source material is available.
- At least 80% of tested document-navigation questions return useful results.
- At least 80% of tested document-content questions return useful, source-grounded answers.
- At least 70% of beta users understand that source links point back to official NBE materials.
- At least 30% of beta users return for a second session within 14 days.

## 8. Milestones (tentative)

- M1 - Product reset: finalize PRD, product scope, user journeys, and non-goals.
- M2 - Document index MVP: searchable list, category/date filters, recent sorting, and official source links.
- M3 - Chat navigation MVP: answer both document-content questions and collection-level questions.
- M4 - Source experience: improve document detail pages, source references, and answer-to-document navigation.
- M5 - Recent documents experience: support recent filters, recent prompts, and recent document summaries.
- M6 - Quality pass: evaluate common user questions, document discovery tasks, and source-link accuracy.
- M7 - Public beta: polish responsive UI, onboarding copy, disclaimers, and feedback collection.
