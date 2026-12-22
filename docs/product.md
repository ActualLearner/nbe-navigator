# Birr AI — product

The one product document. It replaces the v1/v2/v3 PRDs (still in git history).
When behaviour changes, update this file in the same PR.

## Purpose

Birr AI collects the public documents of Ethiopia's financial and tax regulators into one
library and answers plain-language questions about them, with a link to the exact official
page.

> Find the official rule that applies to you, in plain language, with the source.

Sources: National Bank of Ethiopia (NBE), Ministry of Revenue (MoR), Ethiopian Capital
Market Authority (ECMA), Ethiopian Securities Exchange (ESX). Birr AI is independent and is
not legal advice.

## Who it is for

- Business owners: importers and exporters, small firms dealing with forex, tax, loans or
  mobile money.
- Finance and compliance staff at banks, microfinance institutions and fintechs.
- Anyone who has to deal with an Ethiopian banking or tax rule.

## Principles

1. **The official source comes first.** Every answer cites the document and page it came
   from. When the corpus doesn't support an answer, Birr AI says so and points to the
   closest documents.
2. **Code owns facts; the model owns language.** Counts, dates, existence, document status,
   quotas and permissions come from SQL. The LLM classifies and writes prose over supplied
   context, and nothing else.
3. **Freshness is truthful.** The UI shows when the corpus last synced and how much of it is
   searchable. Corpus numbers are never hard-coded.
4. **It works without an account.** Guests can browse and ask (daily limit). An account adds
   history, saved documents and alerts.
5. **It runs unattended on about $13 a month.** When a provider fails, the product degrades
   (keyword-only search, fallback model) instead of breaking.

## Surfaces

| Surface | Behaviour |
|---|---|
| Landing `/` | Positioning, one-click example questions, topic hubs, live freshness line |
| Library `/documents` | Filter by source, category and year; keyword + meaning search; typing a directive number (e.g. `SBB/91/2024`) jumps to it |
| Document `/documents/:id` | Plain-language summary card, status (in force / amended by / amends), official link that opens at the cited page, "ask about this document" |
| Topics `/topics/:slug` | Curated hubs (forex & trade, tax, banking & credit, payments & mobile money, capital markets) with key documents and starter questions |
| Chat `/chat` | Streamed answers with numbered citations that open the document at the cited page; document-scoped questions; history for signed-in users |
| What's new `/new`, `/feed.xml` | Newest documents across all sources, also as RSS |
| Alerts | Follow a source, topic or document; email instantly or as a weekly digest; in-app inbox |
| Account | Profile, saved documents, alert settings, account deletion |

## Limits

Guests get 10 answers a day per guest identity, plus a per-IP daily cap. Signed-in users get
50 a day. Both have burst limits. All limits are environment-configurable (`ANSWER_LIMITS` in
settings). A failed answer is refunded. Browsing is never rate-limited.

## System in one paragraph

Django/DRF API on a Heroku Basic dyno. React/Vite frontend on Vercel, with public pages
prerendered for SEO. Heroku Postgres holds the documents plus chunk embeddings
(`halfvec(1536)`, searched exactly) and full-text search vectors; retrieval is hybrid (vector +
keyword, fused by rank). Sign-in is the backend's own: emailed codes with optional passwords,
and backend-issued guest identities. Answers come from Groq, with Gemini as fallback; embeddings come from Gemini.
Email goes through Resend. Heroku Scheduler runs an hourly quick sync and a daily full sync.
Details: [`reference/architecture.md`](reference/architecture.md).

## Non-goals

Organizations and roles, billing and paid tiers, a public API or SDKs, audit ledgers,
private document uploads, and legal advice. Amharic answers depend on the quality check
recorded in [`research/`](research/); English is the supported answer language until then.

## Roadmap

The finalize program (December 2026) is tracked as GitHub issues labelled `finalize`. Each
issue is one tracer-bullet PR; this list is the order of work.

1. Guardrails: CI runs every existing check; Ruff; ESLint + Prettier; mypy allowlist;
   Postgres in CI; TypeScript; dead-code checks
2. Restore production: no full-text egress; cheap hourly sync; resumable embedding;
   provider fallback; guest identity and limits; remove organizations and tiers; database
   move; deploy from `main` after CI
3. Retrieval: contextual chunks with page numbers, hybrid search, numbered citations,
   eval set as a gate
4. Product: document status, summary cards, topic hubs, search, alerts that send, What's new
   + RSS, freshness line
5. Hand-off: reference docs and runbook match the running system
