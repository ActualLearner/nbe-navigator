# v2 Decisions — Batch Grilling Record

Status: **active review**. D1–D30 and D34–D45 are settled. D31's extraction approach is settled but its resource limits remain open; D32's attachment lifecycle and D33's public-share snapshot semantics remain open. D44 (corpus coverage) is proposed and awaiting review. Approved items are authoritative and each implementation ticket references them by number (D1, D2, …).

Existing v1 decisions in [decisions.md](decisions.md) still hold unless explicitly superseded here.

---

## M1 — Multi-Source Ingestion Framework

### D1. Source connector shape

**Decision:** A `Source` is a **database row** whose `name` is the institution name (e.g. "National Bank of Ethiopia", "Ethiopian Securities Exchange", "Ministry of Revenue") and whose `slug` is the short identifier (`nbe`, `esx`, `mor`). A **connector** is **code** — a Python class per source implementing a small interface: `discover() -> Iterable[DiscoveredItem]`, plus shared `fetch/extract` helpers. A registry maps `Source.slug → connector class`. Seeds/config that differ per source (seed URLs, category taxonomy) live in the connector's config, mirroring today's `PDF_HARVEST_SEEDS` but namespaced per source. The `source` FK is **autofilled** before scraping — each connector knows its own slug, so every discovered document is tagged to its institution without any runtime lookup.

**Parallel execution:** `sync_docs --all` runs all active source connectors concurrently (e.g. `concurrent.futures.ThreadPoolExecutor` or async gather). `sync_docs --source nbe,esx` runs only the named sources. Different institutions = different domains = no shared rate limit, so parallelism is safe and desirable.

**Alternatives:**
- *Pure config-driven (all sources defined in DB/JSON, one generic scraper):* rejected — real government sites differ structurally (pagination, JS, layouts); a "generic" scraper grows conditionals until it's worse than per-source classes.
- *Pure code (no Source table):* rejected — alerts, index filters, and subscriptions need sources as queryable rows.

**Why:** Data that the app queries (sources, documents) belongs in the DB; behavior that differs per site (scraping) belongs in code. Adding a source = one connector class + one Source row + zero changes elsewhere — which is PRD §13's success metric.

### D2. Schema changes for sources

**Decision:** New `documents.Source` model: `slug` (unique), `name`, `institution`, `homepage_url`, `active` (bool), `created_at`. Add `Document.source = FK(Source, PROTECT)` and `Document.doc_kind` (`file` | `html_page`). **Data migration backfills** all existing documents to a `nbe` Source row. `Document.source_url` stays the global dedupe key. Category remains a CharField but is now interpreted *per source* (unique category sets per source, exposed via API grouped by source).

**Alternatives:** *Category as its own model with FK to Source* — cleaner relationally, but adds migration/complexity now for no current query need; revisit if categories need metadata.

**Why:** Minimal delta from the current model; keeps the v1 invariants (unique `source_url`, first-class document metadata table — decisions.md #3).

### D3. HTML page harvester approach

**Decision:** HTML pages are harvested by connectors as `doc_kind="html_page"` documents. Extraction uses **`trafilatura`** — this is an HTML→clean-markdown converter that strips navigation, headers, footers, sidebars, and boilerplate, keeping only main content. This is not raw html2text; trafilatura is specifically designed for content extraction. Each harvested page stores a **content hash** (SHA-256 of extracted markdown); a page is re-embedded only when its hash changes. HTML documents never appear in the document index (v1 rule, prd.md §5.2) but are retrievable in chat with their page URL as the citation.

**Alternatives:**
- *readability-lxml:* fine but weaker on non-article layouts.
- *LLM-based extraction:* rejected — burns free-tier quota on a deterministic job.
- *Raw html2text (full-page dump):* rejected — nav/menu noise pollutes chunks and retrieval. trafilatura solves this.

**Why:** Deterministic, free, testable, and produces clean markdown with no boilerplate. The content-hash rule gives HTML pages (which *do* change in place, unlike PDFs) a clean update path without violating the "no diff detection" scope cut — hash change = re-index, not a user-facing "changed" alert.

### D4. Amharic/English separation method

**Decision:** **Unicode script detection, deterministic, block-level.** Amharic uses the Ethiopic Unicode block (U+1200–U+137F). Post-extraction, split markdown at natural section/paragraph boundaries (double-newline blocks); compute per-block the ratio of Ethiopic codepoints; **drop blocks with ratio > 0.5** from `extracted_markdown`. The block boundary is a double-newline, which in practice aligns with section breaks in bilingual government documents — sections are cleanly one language or the other, so a block will not straddle a language boundary. Documents whose *entire* text is >90% Ethiopic get `english_extracted=False` and are flagged (excluded from embedding, visible in ops output; still listed in the index since the file itself is real).

**On whether Amharic hurts RAG:** Yes, meaningfully. Amharic chunks will surface for Amharic-like queries and dilute English retrieval precision. More concretely, the answer LLM (Groq Llama) will sometimes respond in Amharic or mix languages when Amharic chunks land in context. Strip it.

**Alternatives:**
- *langdetect/fasttext language ID:* heavier deps, probabilistic, no benefit — script detection is exact for Amharic.
- *LLM-assisted separation:* rejected — nondeterministic, quota-hungry, unnecessary.
- *Line-level filtering:* too granular; block-level matches the actual document layout.

**Why:** Ethiopic script makes this the rare case where a trivial codepoint check is ~100% accurate. Zero API cost, fully unit-testable with fixture PDFs. Block boundaries align with section breaks so no language mixing within a block.

### D5. Raw text preservation

**Decision (revised per user feedback):** Do **not** store the raw bilingual text. `extracted_markdown` holds the **English-only** cleaned text — that is the only stored extraction. No `raw_extracted_text` field. Documents with >90% Ethiopic content get `english_extracted=False`, are excluded from embedding, and are flagged in ops output. The original file remains accessible via its `source_url`; nothing is lost that matters.

**Why Amharic hurts RAG (rationale for stripping):** Amharic chunks surface for Amharic-like queries and dilute English retrieval precision. The answer LLM (Groq Llama) will sometimes respond in Amharic or mix languages when Amharic chunks land in context. Stripping is the right call.

**Alternatives:**
- *Store raw bilingual text in a separate DB field:* rejected by user — extra storage for no retrieval value.
- *Store raw text in Supabase Storage:* same objection; the original file is already accessible via source_url.

### D6. Vector store metadata

**Decision:** Keep the single LangChain pgvector collection. **Rename the table** from `nbe_directives` to `corpus_chunks` via Supabase SQL editor (`ALTER TABLE nbe_directives RENAME TO corpus_chunks`) — this is a one-time SQL op, no re-embedding needed, and the name should reflect the multi-source reality before the corpus grows further. Update the `VECTOR_TABLE` setting and `VectorAdapter` config to match. Add `source` (institution slug, e.g. `nbe`, `esx`, `mor`) and `doc_kind` (`file`|`html_page`) to chunk metadata for all **new** embeddings; backfill existing chunk metadata with a one-off SQL update (`jsonb_set` on the installed adapter's `langchain_metadata` column) rather than re-embedding. **No re-embedding of the existing corpus.**

**Alternatives:** *Collection per source:* rejected — cross-source questions ("compare NBE and ESX rules on X") become N retrievals; metadata filtering does the same job in one.

**Why:** Retrieval-time source filtering becomes possible (router D24 needs it) at the cost of one SQL migration and one rename, zero embedding calls. `source` (not `source_slug`) — the slug nature is implied by the short identifier.

### D7. ETL orchestration: Heroku Scheduler (final)

**Decision (final, 2026-08-23 — executed):** Supersedes decisions.md #10 *partially*. The pipeline stays a synchronous management command, now parameterized: `sync_docs --source <slug>|--all --stage harvest|embed|summarize|all`. **Heroku Scheduler runs `--all` hourly** as the production path (one-off Basic dyno, ~$2–3/mo within the student credit; dashboard-configured). The GitHub Actions workflow **no longer carries a schedule** — it remains manual-dispatch-only as a free backstop button. An interim revision (GH Actions hourly, 2026-08-21) served during migration and is retired now that Heroku has run stably.

**Alternatives:**
- *GH Actions hourly (interim):* worked and stayed inside free minutes (~1,450 min/mo), but carries a 30-minute timeout ceiling and a 2,000 min/month budget that four new connectors will erode.
- *Heroku Scheduler every 10 min:* unnecessary — runs take ~20 min; the advisory lock would bounce overlaps anyway. Hourly matches reality at minimum cost.
- *Celery + Redis worker:* rejected (PRD §12) — resident worker doubles cost for zero throughput need.

**Why:** One platform for app + scheduler, no minute-budget ceiling or timeout kill, and HarvestRun records make every run inspectable. Alerts (D43) hook into Healthchecks.io pings.

### ### D8. Per-source rollout order, slugs, and site structures

**Decision:** Five tickets, strictly ordered:
1. Framework + NBE-PDF connector migration (behavior-preserving refactor). Slug: `nbe`.
2. NBE HTML pages connector. Slug: `nbe` (same institution, `doc_kind=html_page`).
3. ESX (Ethiopian Securities Exchange) connector. Slug: `esx`.
4. ECMA connector. Slug: `ecma`.
5. MoR (Ministry of Revenue) connector. Slug: `mor`. Exercises D4 bilingual separation.

Each new-source ticket includes: seed list/API endpoints, category taxonomy, fixture-based scraper tests, and a bounded first-harvest.

**Connector architecture — two base classes, one interface:**

All connectors implement the same interface (`discover() -> Iterable[DiscoveredItem]`). Two base classes cover all known site shapes:

- **`WordPressConnector`** (base class): fetches listing pages with `requests`, parses PDF links with `BeautifulSoup`, handles pagination. Subclasses override seed URLs and CSS selectors only. NBE, ESX, and ECMA all subclass this.
- **`RestApiConnector`** (base class): calls a JSON endpoint, paginates through results, extracts document URLs. MoR subclasses this.

The registry, pipeline, and alert system receive only `DiscoveredItem` objects — they never know which strategy ran. Adding a new source = pick the right base class, override ~5 lines.

**Confirmed site structures:**

| Source | Slug | CMS/Tech | Evidence |
|---|---|---|---|
| National Bank of Ethiopia | `nbe` | WordPress | `wp-content`, `wp-json` found via curl |
| Ethiopian Securities Exchange | `esx` | WordPress | PDF URL contains `/wp-content/uploads/` |
| ECMA | `ecma` | WordPress | Network initiator shows `/wp-content/plugins/` and `/wp-includes/js/jquery` |
| Ministry of Revenue | `mor` | Custom REST API + multi-page | JSON API at `/api/domestic-proclamation-by-category/{id}` + separate pages |

**Connector architecture — two base classes, one interface:**

All connectors implement the same interface (`discover() -> Iterable[DiscoveredItem]`). Two base classes cover all known site shapes:

- **`WordPressConnector`** (base class): fetches listing pages with `requests`, parses PDF links with `BeautifulSoup`, handles pagination. Subclasses override seed URLs and CSS selectors only. NBE, ESX, and ECMA all subclass this.
- **`RestApiConnector`** (base class): calls a JSON endpoint, paginates through results, extracts document URLs. MoR subclasses this.

The registry, pipeline, and alert system receive only `DiscoveredItem` objects — they never know which strategy ran. Adding a new source = pick the right base class, override ~5 lines.

**MoR site structure (confirmed via browser investigation):**

MoR is an SPA where **every documents page fetches its list from its own JSON endpoint**. Confirmed endpoints so far:

- `GET /api/domestic-proclamation-by-category/{id}` — law documents (Tax/Customs Proclamations, Regulations, Directives, etc.). Fields: `id`, `title` (Amharic), `pdfFile` (direct URL), `number`, `year`, `status` (`in force`|`repealed`), `ProclamationCategory.engName` (English category name). Category IDs are numeric (e.g. `10` = VAT Proclamations).
- A plans endpoint (serving the Plans/Reports pages) — fields: `id`, `title` (Amharic), `description`, `pdfFile` (URL under `/Plans/`). No category object; the page itself is the category. The `/reports` page toggles between plans and reports lists (separate endpoints or one endpoint with a type field — confirm in DevTools).

Endpoint shapes differ slightly, but **every endpoint returns a JSON array where each item has `pdfFile` + `title`** — that is the invariant the connector relies on.

**Pagination is frontend-side** (each endpoint returns the complete list in one call) — the connector needs no pagination handling for MoR. Verify per endpoint: if the network tab shows one request regardless of page clicks, it's frontend.

**MoR connector shape — endpoint config list with field mappings:**

```
endpoints:
  - url: /api/domestic-proclamation-by-category/10
    category: from engName field
    fields: {url: pdfFile, title: title, year: year, status: status}
  - url: <plans endpoint>
    category: "Plans"
    fields: {url: pdfFile, title: title, description: description}
  ...
```

`discover()` walks the endpoint list, normalizes each item to a `DiscoveredItem`. **Pre-work in the MoR ticket:** a manual DevTools pass over every MoR documents page (nav tree below) recording each page's endpoint and response shape. Known documents pages:

```
Tax and Custom Laws (nav hover menu)
├── Tax Laws: Proclamations, Regulations, Directives, Repealed Tax Laws, Other Tax Documents
└── Customs Laws: Proclamations, Regulations, Directives, Repealed Custom Laws, Other Customs Documents
Other Documents, Draft Laws (pressable nav links)
/forms, /news-paper, /reports (Plans & Reports toggle)
```

`status: "repealed"` documents are indexed but flagged in metadata. Amharic `title`/`description` fields pass through D4-style handling (store English category from `engName` where available; the extracted PDF text gets D4 separation).

**Why this order:** Framework refactor validated against trusted corpus first; MoR lands last because it needs the language work (D4) and uses a different base class.

---

## M2 — Alerts + Source-Aware Index

### D9. Email provider

**Decision:** **Resend** (free tier: 100 emails/day, 3,000/mo) via its plain HTTPS API (no SDK needed), sender on a subdomain of the product domain once one exists; until then Resend's shared onboarding domain for dev. Django's email abstraction is *not* used — a small `alerts/services/mailer.py` wraps the API so provider swap is one file.

**Alternatives:**
- *SendGrid free (100/day):* equivalent, clunkier API/console.
- *Amazon SES:* cheapest at scale, but requires domain + production-access review — overkill now.
- *SMTP via Gmail:* rejected — deliverability and ToS risk.

**Why:** Publication volume is a few docs/month × small user base; 3,000/mo is 10× headroom. Resend has the least setup friction.

### D10. Alert data model & delivery

**Decision:**
- `alerts.AlertSubscription`: `user` FK, `source` FK nullable (**NULL = all sources**), unique `(user, source)`. UI: "All sources" toggle or per-source checkboxes.
- `alerts.AlertEvent`: one row per (new document detected), created by the harvest stage in the same transaction as the Document insert.
- `alerts.AlertDelivery`: `(event, user, channel='email', status, sent_at)` — created by the send step; **status must be observable** (PRD §12).
- Send step runs at the end of each scheduler run: collect unsent events, group **per user per run** (all new docs in one run = one email), render, send, mark.

**Alternatives:** *Flag on Document + M2M "notified users":* rejected — no failure states, no re-send story, no per-channel extension for M7 in-app.

**Why:** Outbox-style separation makes delivery idempotent and retry-safe (re-running the send step can never double-email: deliveries are keyed on `(event, user)`), and "alerts must never fire for re-fetched documents" falls out of AlertEvent being created only on first insert. The DB tables are what make the pipeline *observable* (PRD §12: harvest/delivery failures must not be silent) and idempotent — without them, a crashed run couldn't know what it already sent.

### D11. Alert email content & design

**Decision:** Reuse the stored document `summary` (decisions.md #8 — already generated in stage 3). Email per run: subject `"{n} new document(s) from {source names}"`; per document: title, source, category, publication date, 2–3 sentence summary, **link to the app's document detail page, and the official source link** (both, always). If summary generation failed, show "Summary pending" rather than delaying the alert.

**Unsubscribe (required, not optional):** every alert email carries:
- A **"stop all email alerts"** link in the footer — **one click cancels all alert subscriptions** for that user and lands on a confirmation page ("You won't receive alert emails anymore" + a re-enable path). No login required — signed token (`django.core.signing`, 30-day expiry, scoped to alerts only).
- A manage-preferences link (login) for finer control (per-source changes).
- The `List-Unsubscribe` + `List-Unsubscribe-Post` headers pointing at the same one-click endpoint — required by Gmail/Yahoo bulk-sender rules; protects deliverability.

**Email design consolidation:** the project already has custom HTML templates configured in Supabase for auth emails (password reset, email confirmation, etc.), styled against the *old* frontend design. As part of this milestone: define **one shared email design** (layout, logo, colors) matching the redesigned frontend, apply it to the new alert templates, and **update the Supabase auth email templates** (via the Supabase dashboard) to the same design so all product email looks consistent.

**Changed in December 2026**, before the first email was ever sent:

- An event is recorded when a file is found, but it is sent only once the document has been read and summarized, or after 6 hours. Files issued more than 180 days earlier, and files already in the library under another address, are never announced (`alerts.services.events.news`).
- Following a law is also a request for email: followers hear when a later law replaces or amends it, worked out from the law references instead of the title.
- The footer link opens a page with a button. Mail scanners open links, so a GET must not unsubscribe anyone. The `List-Unsubscribe` header still works in one click, because mail programs send a POST. The link is signed, doesn't expire, and also ends the following of laws.

### D12. Subscription defaults

**Decision:** **Opt-in, not default-on.** Existing and new users get no alert emails until they subscribe. A one-time in-product banner ("New: get emailed when documents land — choose sources") drives signups.

**Alternatives:** *Auto-subscribe all users to all sources:* rejected — unsolicited email erodes trust and Resend quota; a compliance product especially must not spam.

### D13. Category-level alert filtering

**Decision:** **Not in v2.** Source-level only (PRD §4). The AlertSubscription model's shape (row per user-source) extends naturally later (`category` nullable column) without migration pain.

### D14. Source-aware index API

**Decision:** New `GET /api/sources/` (slug, name, institution, document_count). Extend the documents list endpoint with `?source=<slug>[,slug]` filtering. New `GET /api/sources/categories/` returning categories **grouped by source** for the filter UI (muted source headers per user's design). Frontend: source filter is primary; category options render grouped under source headings and narrow when sources are selected.

**Why:** Matches the agreed UX; grouped-categories endpoint saves the frontend from client-side joins.

---

## M3/M7 — Eval Harness (split across two milestones)

**Milestone split (user decision):** the eval harness ships in two parts. The **deterministic tier** (golden dataset D16, routing accuracy, retrieval hit rate, structured correctness — the Tier 1 of D18) ships **with the router milestone (M3)** as its acceptance harness: the router rewrite still cannot ship unmeasured. The **full framework** (Ragas judged metrics D15, nightly scheduled runs, two-phase CI gating D18, user feedback capture D19–D20) is deliberately the **last milestone (M7)** of v2. Decisions below are unchanged in content; only their delivery milestone moved.

### D15. Eval framework

**Decision (revised per user feedback):** **Hybrid — Ragas for LLM-judged metrics, plain pytest for deterministic ones.**

- **Ragas** (open-source, LangChain-integrated — LangChain is already in the stack) provides the LLM-judged metrics: **faithfulness**, **answer relevancy**, **context precision/recall**. Configured with Gemini Flash as the judge LLM and the existing Gemini embeddings via their LangChain wrappers. Industry-standard metric implementations, recognizable name, and weak implementation agents wire up documented APIs instead of hand-implementing metric math (which they could get subtly wrong).
- **Plain pytest** owns the deterministic metrics no framework has a concept for: **routing accuracy** (predicted QueryPlan/tool-set vs expected), **retrieval hit rate** against expected sources, and **exact-match correctness** of structured answers (counts/availability). These are exact comparisons — a framework adds nothing.
- Both run from one entry point (`pytest` / a `run_evals` management command) against the golden dataset (D16), producing one JSON scorecard (D17/D18 unchanged).

**Version pinning:** Ragas is pinned to an exact version in requirements; upgrades are deliberate (it has a history of API churn). If a Ragas upgrade breaks, the pin holds until a human decides.

**Alternatives:**
- *Fully custom (previous recommendation):* rejected after review — maximal control and interview-story value, but battle-tested metric implementations are safer than bespoke math for ticket-based implementation. The deterministic half of the harness is still custom, so the "can explain every metric" story survives.
- *DeepEval:* pytest-native which is nice, but less LangChain-integrated and equally churn-prone; Ragas's metrics are the ones cited in RAG literature (also the stronger resume keyword).
- *LangSmith:* hosted, quota-limited free tier, vendor lock-in — rejected.
- *promptfoo:* Node-based; splits the stack — rejected.

**Why:** The judged metrics get industry-standard implementations and the deterministic metrics stay exact and dependency-free. "Ragas + custom routing evals in CI" is both the safer build for weak agents and the stronger resume line.

### D16. Golden dataset format

**Decision:** YAML files in-repo: `backend/src/evals/golden/*.yaml`, one file per question category (counts, availability, lists, facts, summaries, comparisons, scoped). Each case: `id`, `question`, `expected_intent`, `expected_sources` (list of source_urls or document titles), `reference_answer` (optional, for judge), `min_faithfulness` (optional override), `tags`. Seed with ~40 cases derived from docs/reference/likely-user-questions.md; grow via feedback promotion (D19).

**Why:** YAML in git = versioned, reviewable, diffable; per-category files keep merge conflicts away when agents add cases in parallel.

### D17. Metrics

**Decision:** Three metric families:
1. **Routing accuracy** (deterministic): predicted intent/tool-set vs `expected_intent` — exact match rate.
2. **Retrieval hit rate** (deterministic): fraction of `expected_sources` present in retrieved context (recall@k), plus precision proxy (share of retrieved docs that are expected).
3. **Faithfulness** (LLM judge, 1–5): does the answer only assert things supported by the provided context? Judged with the context + answer, not the question alone.

Structured answers (counts/availability) additionally get **exact-match correctness** against the seeded corpus.

### D18. CI integration & gating — tiered to respect free-tier quotas

**Decision:** The eval suite is split into two tiers so PRs never burn meaningful LLM quota:

**Tier 1 — PR gate (cheap/free, runs on every relevant PR):**
- **Structured correctness** (counts/availability vs seeded corpus): pure ORM, zero API calls.
- **Retrieval hit rate**: golden questions are fixed, so their query embeddings are **computed once and cached** (committed artifact or DB table keyed on question hash — re-embed only when a question's text changes). After caching: zero API calls, pure vector search.
- **Routing accuracy**: evaluated against the **regex planner** on PRs — pure Python, zero API calls. Once the LLM router ships, *LLM-router* routing accuracy moves to Tier 2 (nightly) — the PR gate never calls Groq or Gemini.
- Total PR cost: **zero API calls** (hard requirement — user decision). Unit/integration tests likewise mock all LLM calls.

**Tier 2 — Full suite (expensive, scheduled):**
- Answer generation + Ragas judged metrics (faithfulness, answer relevancy, context precision/recall) over the full golden set.
- Runs **nightly on a schedule** (GitHub Actions cron — free) and **on demand** via a PR label (`run-full-evals`) or workflow dispatch for changes that specifically touch prompting/generation.
- Results tracked over time; a nightly regression opens/updates a tracking issue rather than blocking any PR retroactively.

**Gating rollout (two-phase, unchanged in spirit):** Phase 1 (first 2 weeks): Tier 1 posts scorecards on PRs, non-blocking; Tier 2 accumulates baselines nightly. Phase 2: Tier 1 thresholds pinned to baseline−tolerance and made **required**; Tier 2 stays advisory-but-tracked (its regressions become issues, not merge blocks).

**Path filter (unchanged):** evals run only on PRs touching `chat/`, `documents/services/`, or `evals/`.

**Alternatives:** *Full suite on every PR:* rejected — 40 questions × (generation + judge) ≈ 100+ LLM calls per PR exhausts free-tier quotas within a few PRs and makes CI latency terrible. *Judged metrics on a random sample per PR:* rejected — sampling noise makes a required gate flaky; scheduled full runs give stable numbers instead.

**Why:** The deterministic tier catches the regressions PRs actually cause (broken routing, broken retrieval, broken counts) at near-zero cost; the judged tier catches slow drift in answer quality where a nightly cadence is enough.

### D19. User feedback loop

**Decision:** `chat.MessageFeedback`: `message` FK (AI messages only), `user`, `rating` (+1/−1), `comment` (optional, ≤500 chars), unique `(message, user)`. Thumbs appear on every AI message. A management command `export_negative_feedback` dumps thumbs-down with question, routed plan, retrieved sources, and answer into a YAML stub for human review → curated cases get promoted into the golden set by hand (never auto-promoted — bad-faith/confused feedback must not poison the evals).

### D20. Judge model & quota

**Decision:** Gemini 2.x Flash (free tier) as judge; eval suite sized to stay inside free-tier daily quota (≤~200 judge calls per full run). If quota is hit mid-run, the runner marks judge metrics "incomplete" and fails-soft (deterministic metrics still gate).

---

## M3 — Router Evolution (was M4)

### D21. Router mechanism

**Decision:** Single **structured-output call** to a fast model (Groq Llama-3.x-8B-instant class): the model receives the standalone (rephrased) question + the list of active sources/categories and returns a JSON object validated against a schema — `{intents: [...], sources: [...], categories: [...], date_window: {...}|null, temporal_selection, scope: "conversation"|"corpus", topic_text}`. This replaces `analyze_question` / `analyze_question_plan`'s regexes as the *classifier*; everything downstream (structured retrieval, semantic retrieval, composition) stays deterministic and unchanged in ownership (decisions.md #9's hard rule stands: LLM owns language, deterministic code owns data).

**Alternatives:**
- *Native tool-calling loop (model calls retrievers as tools, possibly multi-step):* rejected for v2 — multi-round latency, harder audit, and decisions.md #9 explicitly deferred agents. Schema-constrained single call gets 90% of the flexibility at 10% of the risk.
- *Fine-tuned classifier / embeddings-based intent classifier:* interesting but needs training data the eval harness hasn't produced yet.

**Why:** One call, one JSON, fully loggable, trivially evaluable (D17 metric 1 compares JSON to expected), and the plan object it produces can be made *identical in shape* to today's `QueryPlan` — the orchestrator doesn't change.

### D22. Fallback

**Decision:** `question_signals.py` is **kept intact as the fallback**. Router call wrapped in a strict timeout (~3s) + schema validation; on timeout/invalid JSON/provider error, fall back to the regex plan and log the fallback. A settings flag `ROUTER_MODE = "llm" | "regex"` selects behavior.

### D23. Rollout — eval-gated, no shadow mode

**Decision (revised per user feedback):** No shadow mode. The router ships **eval-gated**: the deterministic eval tier (D18 Tier 1) must show the LLM router ≥ the regex baseline on the golden dataset before `ROUTER_MODE` flips to `llm`. `ROUTER_MODE = llm | regex` remains as the kill switch (regex path retained per D22).

**Alternatives:** *Shadow mode (previous decision — regex serves users while LLM runs invisibly, compared on live traffic):* rejected — with a small live-traffic base, shadow comparisons add little beyond golden-set evals; over-engineering at this stage.

### D24. Routing plan stored on the message

**Decision (revised per user feedback):** No separate table. The AI `ChatMessage` row gains a nullable `routing` JSONField: `{mode, plan, fallback_used, latency_ms}`. Zero new models, no retention/pruning job — the data lives and dies with the chat.

**Why store it at all:** the router is nondeterministic. When a user reports a wrong answer, the stored plan is the only way to tell *router misclassified* apart from *retrieval failed* — you cannot reproduce the LLM's plan after the fact. It's also how fallback frequency stays observable (a silent fallback storm would mean every answer quietly degraded to regex) and how real mis-routed questions become golden eval cases. Cost: one JSON column.

**Alternatives:** *Separate `RoutingDecision` table (previous decision):* over-normalized for the need. *Logs only:* Heroku free log retention ~1 week; undiagnosable after that.

### D25. Hybrid search

**Decision:** Add **Postgres full-text search** (`tsvector` over `extracted_markdown`, GIN index) as a retrieval tool alongside pgvector. The router selects one of three retrieval modes:

- `semantic`: vector similarity search only.
- `keyword`: Postgres full-text search only.
- `hybrid`: run vector and keyword search for the same question, then merge their ranked results with **Reciprocal Rank Fusion** (k=60) in Python.

The default for content questions is `hybrid`, so yes: most content questions use both vector search and keyword search. This adds a database query, not another answer-model call; the answer is still generated once from the merged context. Structured retrieval for counts, availability, and lists remains a separate deterministic capability that can compose with any of these modes. Hybrid is gated by the eval harness: if it does not beat semantic-only retrieval recall over the golden set, it ships dark (flag off) with results documented.

**Alternatives:** *pg_trgm similarity:* good for fuzzy titles, weaker for content; *external search (Meilisearch/Typesense):* new service, violates budget/simplicity.

**Why:** Regulatory text is exact-term-heavy (directive numbers, defined terms) — the classic case where keyword search catches what embeddings blur. FTS is free inside the Postgres we already have.

**Not a new intent (clarification per user question):** keyword/hybrid is a **retrieval mechanism** the router selects, not a question intent. Intents stay what-the-user-wants (count, list, fact, summary, comparison…); the router's plan separately carries *how to retrieve* (`retrieval: semantic | keyword | hybrid`). Two fields, orthogonal: "list FX directives from 2024" is intent=list regardless of which search runs underneath. Folding mechanisms into the intent list would multiply intents (fact-semantic, fact-keyword, …) and force the router to make one entangled choice instead of two clean ones.

---

## M4 — Accounts & Organizations (was M5)

### D26. Org schema

**Decision (revised after review):** `organizations.Organization` (`name`, `slug`, `created_by`, `created_at`) and `organizations.Membership` (`user`, `organization`, `role` in {`owner`,`admin`,`member`}, unique `(user, org)`). **A user may belong to at most one organization in v2** (enforced: unique on `user`). The existing free-text `User.organization` profile field is actively used, so it is renamed to **`affiliation`** with a data migration preserving current values.

Leaving an organization immediately removes that user's organization-scoped access and unshares any content that could otherwise remain associated with the old organization. The sole owner cannot leave until ownership is transferred or the organization is deleted.

**Alternatives:** *Multi-org membership:* rejected for v2 — it multiplies every scoping decision (which org's library? which org's shared chats surface?) for a user population that doesn't need it yet. The schema (membership table, not FK-on-user) already supports lifting the restriction later by dropping one constraint.

**Why:** Single-org keeps every retrieval-scoping rule (D30) unconditional: "the user's org" is well-defined.

### D27. Joining an org: code + link

**Decision (revised per user feedback):** Each org has a **short join code** (e.g. 8 chars, unambiguous alphabet) and an equivalent **join link** (`/join/<code>`). Two paths, one mechanism:
- **Enter the code** in-app ("Join an organization" field) → join immediately.
- **Open the link** → authenticated users land on a "Join {org name}?" confirm page; unauthenticated users go through Supabase signup/login first, then land back on the confirm page and join.

Admin controls: view the code, **regenerate** it (invalidates the old one — the leak recovery path), and optionally disable joining. v2 restriction applies: a user already in an org must leave it before joining another (D26).

**Alternatives:** *Email invites + expiring tokens (previous decision):* rejected — heavier flow, requires the mailer, and per-invite bookkeeping; a shareable code matches how small Ethiopian teams actually onboard (paste in a group chat). *Unrevocable codes:* rejected — regeneration is the control that makes open codes safe. *Approval queues:* v3 if ever needed.

### D28. Roles & permissions

**Decision (revised after review):** Three roles with a narrow governance boundary:

- **Owner:** all admin abilities plus transfer ownership and delete the organization.
- **Admin:** manage members and join-code controls, rename the organization, and manage ordinary organization settings.
- **Member:** ordinary organization participation.

There is exactly one owner. The owner cannot be removed or demoted until ownership is transferred. This is not a granular permission system; it is the minimum invariant that prevents an organization with no accountable administrator.

### D29. Isolation enforcement

**Decision (revised after review):** Application-layer isolation with one explicit, fail-closed authorization seam. A central `AccessScope` service derives the relational IDs a user may access and is used by API querysets, object downloads, sharing operations, and retrieval. Tenant-scoped managers may delegate to it (`.for_user(user)` / `.for_org(org)`), but scattered manager conventions are not the security boundary.

Relational ownership and membership records are the source of truth. Vector metadata is a retrieval optimization and never grants access by itself. If an authorized filter produces no chunks, retrieval returns no private context — it never falls back to unfiltered results.

A dedicated isolation suite covers two organizations, unrelated users, and a no-org user across every tenant endpoint, object download, public-share rendering, and vector retrieval path. Database uniqueness/check constraints enforce membership and ownership invariants where possible.

**Alternatives:** *Postgres RLS:* genuinely stronger, but Django and the separate vector engine connect as one database role through pooled connections. Correct per-request database context across both connection stacks adds substantial complexity. Not worth it at this scale; the central `AccessScope` plus negative tests is the v2 boundary.

---

## M5 — Uploads & Sharing (was M6)

### D30. Upload storage & processing

**Decision (revised after quota and isolation review):** Files go to **Supabase Storage** in a private `user-uploads` bucket. Supabase meters Postgres database size and object-storage bytes separately; using object storage does not consume the database byte allowance apart from small storage-metadata rows. Object keys are opaque and owner-scoped (`{owner_supabase_id}/{uuid}.{ext}`), never user filenames.

The backend issues a signed/resumable upload target, verifies the completed object's size, detected MIME type, and checksum, then starts local extraction. Downloads and deletion go through an application storage service so Cloudflare R2 remains a provider-level fallback rather than a product rewrite.

New `library.UserDocument` rows track owner, title, object key, detected MIME type, size, checksum, processing status (`uploaded → extracting → embedded | failed`), and extracted markdown. Upload embeddings do **not** enter `corpus_chunks`. They live in one dedicated, app-owned `library_upload_chunks` table for all users, with relational artifact/owner/session fields and the same embedding model and dimensions as the corpus. Retrieval searches at most two stores — public corpus and the caller's authorized upload chunks — then merges the results. There is no collection per tenant.

**Alternatives:** *Same LangChain corpus table with tenant JSON metadata:* rejected — a missed or stale metadata predicate would put public and private content behind the same weak boundary. *Separate collection per tenant:* rejected — collection proliferation and N-way retrieval. *Cloudflare R2 now:* rejected — a second vendor is unnecessary while Supabase's separate object-storage quota is sufficient; retain it as the storage-service fallback.

### D31. File types, OCR, limits

**Decision (partially settled):** v2 accepts **PDF, DOCX, TXT, MD, JPG, PNG, and WEBP**. Extraction is local and deterministic:

- PDFs reuse the existing `pymupdf4llm` extraction path.
- DOCX, TXT, and Markdown use local parsers.
- Images and image-only/scanned PDF pages use local Tesseract OCR with bounded preprocessing; no vision-model API is called.
- Amharic filtering (D4) applies after extraction.

Files are validated from their bytes/detected MIME type, not their extension. Archive expansion, decompression, page count, pixel count, extracted-character count, and processing time are bounded to protect the web dyno and database. The exact per-file, per-message, per-user byte, page, and chunk limits remain open.

**Alternatives:** *Gemini vision extraction:* rejected — extraction should remain locally owned and deterministic. *Reject images:* rejected — document photos remain an explicit use case.

### D32. Chat attachments

**Decision (direction settled; lifecycle open):** Attachments are `library.ChatAttachment` rows — **not** UserDocuments. They use the same extraction service and dedicated upload-chunk table, but remain scoped to one chat. Retrieval for that session includes its authorized attachment chunks automatically. Deleting the chat deletes attachment objects, rows, and chunks. No attachment-to-library promotion path exists in v2.

**Why:** Matches the agreed model (chat-scoped vs library kept deliberately separate); reuses the existing explicit-document-scope retrieval path rather than inventing a parallel one.

### D33. Shared chats

**Decision (revised; snapshot semantics still open):** v2 provides a **public chat share** button. It creates an unguessable, revocable link that anyone can open without signing in. The public page is read-only, marked `noindex`, and rate-limited. The owner can disable the link or rotate it.

The public view exposes only rendered transcript content and safe citation metadata. It never grants retrieval, object-storage, attachment-download, library-document, account, or organization access. Content from a private upload that already appears in an answer remains part of the shared transcript, so the UI must warn the owner before publishing.

Organization-only shared chats, per-recipient access grants, and viewer/editor permissions move to v3. Whether a v2 public link is a fixed snapshot or automatically includes future messages remains open.

### D34. Library sharing

**Decision (deferred):** Organization and recipient-specific library sharing are not in v2. The v2 library is personal only. A v3 permissioned-sharing system will support explicit grants for chats and library documents, inspired by document-sharing products but implemented within Birr AI rather than delegated to Google Drive.

---

## M6 — Model Tiers, Rate Limiting + Hardening (was M7)

### D35. Model tiers (replaces BYOK — user decision)

> **Superseded (2026-12-21, #142):** tiers were never sold and are removed (`User.tier`, `MODEL_TIERS`). Everyone gets the same `LLM_CHAIN`. BYOK stays dropped.

**Decision:** **BYOK is dropped from the product.** Users never handle API keys — the target users (compliance officers, founders) are non-developers, and sending them off to collect provider keys is hostile UX. Instead: **subscription tiers determine answer-model power**. `User.tier` (default `free`); a `MODEL_TIERS` settings mapping assigns each tier its answer LLM (free = current Groq Llama class; higher tiers = stronger models). In v2, tier assignment is admin-only and everyone is `free` — billing/payment (Chapa) and pricing are v3 (see v3-ideas.md pricing ladder). **Embeddings stay uniform across all tiers** — only the answer model varies; mixed embedding models would silently fragment retrieval.

**Alternatives:** *BYOK (previous decision):* rejected by user — wrong UX for the audience; tier upsell is the monetization path anyway. Could return in v3 as an enterprise/power-user option only.

### D36. Per-tier rate limiting (replaces key storage)

> **Revised (2026-12-21):** with tiers gone, limits are guest vs account (`ANSWER_LIMITS`): guests 10 answers a day plus a 100-a-day cap per client network, accounts 50 a day, both with burst caps. The guest lifetime quota (#133) is replaced by the daily one. Failed answers are refunded. The DB-counter design below is unchanged.

**Decision:** Server-side rate limiting on **LLM-costing endpoints only** (chat messages, on-demand summaries, upload processing) — browsing/index/search stay unlimited. Limits are per-tier constants in settings (e.g. free: N messages/day + burst/minute cap; higher tiers: higher N). Enforcement is **DB-backed counters** (no Redis exists in this stack — D38; a single web dyno makes DB counters plenty fast). Exceeding a limit returns 429 with a friendly message naming the reset time and the upgrade path. Counters are per-user; unauthenticated access has no LLM endpoints anyway.

**Alternatives:** *In-process cache counters:* reset on dyno restart and don't survive scheduler one-offs; rejected. *Redis:* not in budget, not needed at this scale (D38).

### D37. In-app notifications (deferred from M2)

**Decision (deferred):** No in-app notification surface in v2. Email alerts solve the current publication-awareness problem. If revisited in v3, notifications use a dedicated `alerts_seen_at` marker or explicit notification state — never the general account-activity timestamp.

---

## Cross-cutting

### D38. Heroku deployment shape

**Decision (revised after implementation review):** Deploy via **container registry** with `heroku.yml`. A release phase runs Django migrations exactly once; the runtime entrypoint no longer runs migrations or vector initialization on every process startup. One Basic web dyno runs the existing Gunicorn + Uvicorn-worker ASGI command. Heroku Scheduler runs D7 jobs as one-off dynos. `sync_docs` takes a Postgres advisory lock and has a bounded runtime so delayed/overlapping scheduler executions remain harmless. Secrets are config vars. Frontend stays on Vercel; CORS allows explicit Vercel origins.

### D39. Database connections

**Decision (revised after provider/runtime review):** Use the Supabase **session-mode pooler** on port 5432 for the persistent Heroku web process, release phase, scheduler jobs, and vector engine. Keep Django `CONN_MAX_AGE=0` because the application is ASGI, set `sslmode=require`, and bound the separate SQLAlchemy/vector pool. Transaction mode remains a fallback only if measured connection pressure justifies its prepared-statement and transaction-semantics constraints.

### D40. App/module layout for new work

**Decision (revised):** New Django apps: `organizations`, `alerts`, `evals`, and `library`. Identity/profile data stays in `users`; Source and corpus data stay in `documents`. `evals` remains in `INSTALLED_APPS` in every environment so its management commands are discoverable, but it exposes no production URLs or scheduled production work. Apps map to product seams and keep ticket write sets explicit.

### D41. Testing & PR conventions for implementation agents

**Decision (revised):** The authoritative implementation standard is [engineering-standards.md](../agents/engineering-standards.md). Every ticket has explicit acceptance criteria, tests at its changed seam, migration and security checks where relevant, and one focused PR. Branches use `feat/<issue-number>-<slug>` (or the matching `fix/`/`docs/` prefix); PR bodies contain `Closes #N`; required CI is green.

M3 introduces and configures pytest/pytest-django as part of the eval foundation. Earlier tickets use the repository's existing Django test runner. No feature ticket silently migrates unrelated tests. Enterprise-readiness is incremental: strict automated gates and module boundaries now, heavier compliance/process controls only when team or customer requirements justify them.

### D42. What implementation agents must never do

Implementation agents follow [engineering-standards.md](../agents/engineering-standards.md), reached through the mandatory pointer in the root `AGENTS.md`. The hard invariants are:

- Preserve the existing corpus embeddings. D6's one-time `nbe_directives → corpus_chunks` table rename is the only authorized corpus-store rename.
- Use `AccessScope` for private data and fail closed when authorization yields no records.
- Treat relational records, not vector metadata, as the authorization source of truth.
- Keep counts, lists, dates, and document existence deterministic.
- Validate untrusted uploads from their content and process them within resource bounds.
- Keep ticket scope explicit; unresolved product decisions return to the issue rather than being improvised.
- Keep secrets, bearer links, private document content, and credentials out of code, fixtures, analytics, and logs.

---

## Observability

### D43. Observability stack — $0 budget (settled via grilling 2026-08-21)

**Decision:** A four-piece free-tier stack; nothing paid. The budget constraint is hard: no paid plans, only free tiers and GitHub Student Developer Pack offers.

1. **Error tracking: Sentry education plan** (GitHub Student Developer Pack claim, free for 1 year, renewable). 50K errors/mo, 5M spans/mo, 500 session replays — versus the normal free tier's 5K errors and single user. Django SDK on the backend, React SDK on the frontend. The one-time pack claim is a human step.
2. **Job monitoring: Healthchecks.io free** (20 checks). The nightly GH Actions `sync_docs` run pings start/success/`/fail`; a missing ping alerts when the job *never ran* — which HarvestRun records cannot do. When Heroku Scheduler becomes the primary path (D7), the scheduler job wraps `sync_docs` with the same pings.
3. **Uptime monitoring: Better Stack free** (10 monitors @30s checks, commercial use OK). Monitors on the Heroku web dyno health endpoint and the Vercel frontend.
4. **Logs: ephemeral until #75 lands**, then the Better Stack log drain (`logtail:free`, 3 GB/mo ingest) from Heroku. Vercel Hobby keeps logs only 1 hour and its drains are Pro-only — accepted, not worked around.

**Alerting channel:** email only (all three tools' free tiers include it). No Slack/Discord webhooks — Sentry gates those behind paid plans and a solo dev does not need them.

**Held in reserve:** New Relic student plan (full APM, free while a student) — adopted only if Sentry spans or performance data shows a gap this stack can't see.

**Domain-level ETL observability stays HarvestRun** (#74): tool-level alerting says *something broke*; HarvestRun records say *what happened per source*.

**Alternatives:** *Rollbar free* (5K occurrences, but free Slack alerts) — rejected, lower limits than Sentry education; *GlitchTip self-hosted* (unlimited) — rejected, running a server contradicts the zero-ops constraint; *Cronitor* (5 monitors) — rejected, Healthchecks gives 20 checks free; *UptimeRobot* — fine, but Better Stack bundles the log drain we already want; *Papertrail* — no longer has a free tier.

### D44. Corpus coverage: measure before remediating (proposed — awaiting review)

**Problem:** Embedding and summary coverage is unmeasured since the quota backlog fix (#40 closed July). At audit time it was 44/313 embedded and 34/313 summarized; current state unknown. Semantic answers degrade silently as the corpus grows through new connectors (D8) faster than backfills run.

**Decision (proposed):** Two steps, strictly ordered:

1. **Measure:** a read-only coverage report (management command or admin stat block) showing per-source embedded/total and summarized/total counts. Cheap, no policy risk, unblocks everything else.
2. **Remediate by numbers:** batched backfill of unembedded/unsummarized documents respecting the Google daily embedding quota, ordered by D8 source priority. Existing valid chunks are never re-embedded (D6 invariant).

If measured coverage turns out to be near-complete, step 2 collapses to "keep the nightly pipeline green" and no dedicated ticket is needed.

---

## Infrastructure

### D45. Data residency: everything in EU, app + DB co-located in Frankfurt (executed 2026-08-21)

**Decision:** All production infrastructure runs in **EU (`eu-central-1`, Frankfurt)**: Supabase Postgres project `birr-navigator-eu` and the Heroku Basic web dyno (region `eu`). Vercel's frontend is edge-global by design and needs no region choice.

Rationale: lowest latency to Ethiopian users (~110–140ms from Addis vs ~200ms+ from US); GDPR-grade default protections for user/organization data; and — decisively — **app↔DB co-location**, since every request makes multiple DB round trips (the previous split — US dyno, Sydney DB — added ~300ms per query). Free/student tier pricing is identical across regions, so cost did not influence the choice.

**Consequences:** region is fixed at creation on both platforms, so this was a rebuild-and-migrate (pg_dump/restore incl. `auth.users` and the pgvector table; pgvector reinstalled into schema `public` to match the old project's layout). Existing Supabase auth sessions were invalidated at cutover — all users re-login once. If Ethiopian data-residency rules ever mandate onshore storage for bank/public-sector customers, revisit then.

**Alternatives:** *US East* — simpler (old Heroku app was there) but worse latency and weaker privacy posture; *status quo (US app + Sydney DB)* — worst of both, rejected outright; *Ethiopia/onshore hosting* — no viable free-tier provider today, noted as a future enterprise-customer question.

---

## Supersedes / updates

- decisions.md #10 (GH Actions ETL): superseded by D7 (Heroku Scheduler primary, GH Actions backstop → retire).
- decisions.md #9 (constrained orchestrator): shape preserved; classifier implementation replaced per D21–D23.
- prd-v2.md §15 open questions: D13 (category filtering: no), D7 (polling: 10 min), D33 (public link instead of organization sharing), D35+D36 (BYOK dropped in favor of model tiers and rate limiting), D30 (Supabase Storage with a dedicated upload-vector table), D4 (Amharic method), and D37 (deferred to v3) are resolved. D31 resource limits, D32 attachment lifecycle, and D33 snapshot semantics remain open.
