# Product Requirements Document (PRD)
**Project Name:** NBE Navigator
**Domain:** Regulatory Tech (RegTech) / FinTech in Ethiopia
**Goal:** A B2B Regulatory Copilot that helps Ethiopian FinTech startups navigate National Bank of Ethiopia (NBE) directives using an AI-powered RAG system.

## 1. Problem Statement
NBE directives are dense, constantly evolving, and difficult to search. Legal non-compliance can cost startups their licenses. Founders and developers need an instant, accurate way to query financial regulations (e.g., minimum capital requirements, FX limits) without manually reading hundreds of PDF pages.

## 2. Target Audience
- Normal users aiming to learn more about Ethiopias Economic Affairs.
- Ethiopian FinTech Founders (e.g., Payment Gateway providers, Chapa/Telebirr integrators).
- Bank Compliance Officers.
- Software Engineers building financial systems.

## 3. Phase 1 Scope (Minimum Viable Product)
- **Data Ingestion:** Manual ingestion of NBE PDFs converted to clean Markdown.
- **RAG Chatbot API:** A REST API endpoint where users can ask questions about the ingested NBE documents.
- **Memory:** The chatbot must remember the context of the current conversation (Session History).
- **Cost:** The system must run on a 100% free AI stack (No OpenAI credits).

## 4. Future Phases (Out of Scope for MVP)
- **Phase 2 (Automated Crawler):** Celery background tasks to automatically scrape the NBE website for new directives.
- **Phase 3 (Multi-tenancy & Uploads):** Allow startups to securely upload their own private business plans to cross-reference against NBE rules.
- **Phase 4 (Bring Your Own Key - BYOK):** Allow users to input their own Groq/OpenAI API keys to handle their own rate limits.