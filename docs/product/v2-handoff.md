# v2 Planning Handoff

Purpose: if this session dies, a fresh agent (likely Gemini-class) + the user can continue exactly from here. Read `AGENTS.md`, `CONTEXT.md`, `docs/product/prd-v2.md`, and `docs/decisions/v2-decisions.md` before doing anything.

## State (2026-07-28)

**Done this session:**
- `docs/product/prd-v2.md` — v2 requirements, milestones reordered (M1 ingestion → M2 index+alerts → M3 router+deterministic evals → M4 orgs → M5 uploads → M6 model tiers + rate limiting → M7 full eval framework LAST). **BYOK was dropped** (user decision): users never handle API keys; answer-model power comes from subscription tiers (admin-assigned in v2, billing is v3), with per-tier rate limiting on LLM-costing endpoints — see D35/D36.
- `docs/decisions/v2-decisions.md` — D1–D42, all decisions with rationale. **User has reviewed and approved M1, M2, and the M3/M7 eval split (D15 hybrid Ragas, D18 tiered CI with ZERO API calls on PRs).** D10–D11 updated (one-click stop-all-alerts + email design consolidation with Supabase auth templates).
- `CONTEXT.md` — domain glossary. `AGENTS.md` + `docs/agents/*` — skills config (GitHub tracker, default triage labels). Labels created on repo.
- `docs/product/v3-ideas.md` — pricing ladder idea + v3 parking lot. Do not ticket.
- Site investigations: NBE=WordPress, ESX=WordPress, ECMA=WordPress, MoR=custom JSON API (`/api/domestic-proclamation-by-category/{id}`, plans endpoint; frontend pagination). All in D8.
- M1+M2 tickets: being published to GitHub Issues (see repo issues, labels `ready-for-agent`/`ready-for-human`, "Blocked by" lines in bodies). Status below.

**NOT yet done:**
- User review of remaining M4/M5 decisions: **D26** (single org per user), **D28** (two roles), **D29** (isolation testing), **D30–D34** (uploads incl. ⚠️ D31 limits: 10MB/file, 25 library docs, 5 attachments/msg). Reviewed and revised so far beyond M1/M2: D15/D18 (evals), D21 (router Q&A'd), **D23 (shadow mode DROPPED — eval-gated flip only)**, **D24 (RoutingDecision table DROPPED — nullable `routing` JSONField on ChatMessage)**, **D25 (clarified: retrieval mechanism is a separate router-output field, not an intent)**, **D27 (email invites DROPPED — org join code + /join/<code> link, admin can regenerate)**, **D35/D36 (BYOK DROPPED — model tiers + per-tier DB-backed rate limiting)**.
- Microservices: user asked; answer was modular monolith (Django apps as boundaries), microservices rejected — no durable free hosting, splits tenant isolation, reads as cosplay to interviewers. Optionally record as a D-entry.
- Tickets for M3–M7 (only after user finishes reviewing those decisions).
- **Nothing is committed to git.** All new/changed files are uncommitted: prd.md (pointer line), prd-v2.md, v2-decisions.md, v3-ideas.md, v2-handoff.md, CONTEXT.md, AGENTS.md, docs/agents/*. Suggest one "v2 planning" commit after user approves.

## Ticket publication status (M1+M2): ✅ PUBLISHED

All 14 tickets live on GitHub with `ready-for-agent` labels (except #75 `ready-for-human`) and **native blocking dependencies** (18 edges) plus "Blocked by" body lines:

| # | Ticket | Blocked by |
|---|---|---|
| #66 | M1: Source model, seed sources, sources API | — (frontier) |
| #67 | M1: Connector framework + sync_docs (NBE migration) | #66 |
| #68 | M1: Vector metadata + collection rename | #66 |
| #69 | M1: English-only extraction (Ethiopic filtering) | #67 |
| #70 | M1: NBE HTML pages connector | #67, #68 |
| #71 | M1: ESX connector | #67, #68 |
| #72 | M1: ECMA connector | #67, #68 |
| #73 | M1: MoR connector | #67, #68, #69 |
| #74 | M1: Harvest run observability | #67 |
| #75 | M2: Heroku deploy + scheduler [ready-for-human] | #67 |
| #76 | M2: Source-aware index (API+UI) | #66 |
| #77 | M2: Alert subscriptions + event capture | #67 |
| #78 | M2: Alert email delivery pipeline | #77 |
| #79 | M2: Unsubscribe + prefs + email design | #78 |

**Work the frontier:** any ticket whose blockers are all closed. Start: #66 alone; after it merges, #67/#68/#76 open up (disjoint areas — safe in parallel). Pre-work notes (browser investigation) are required inside #71, #72, #73 before their implementation.

## Execution workflow (agreed)

- Per issue, fresh session, cheap model: create branch `feat/<issue>-<slug>` → implement per issue brief + decisions doc (TDD, tests at the seam) → PR with `Closes #N` → user reviews/merges. Up to 3 parallel agents on tickets touching different Django apps only.
- Implementation agents MUST read: AGENTS.md, CONTEXT.md, the issue, and the D-numbers it cites. Hard rules in D42 (never re-embed corpus, never bypass tenant scoping, never let LLM count, no secrets in code, no scope-widening).
- PR-gate tests/evals: zero Groq/Gemini API calls, mock everything (D18).

## Key user constraints

- User loses Opus access after this session; future agents are Gemini 3.x Flash/Pro class. Ticket briefs are deliberately detailed; decisions are pre-made — implementers should not re-decide.
- DB stays on Supabase (pooler, D39); Heroku = compute only, $13/mo credit (D38). No Celery/Redis. Email = Resend free tier (D9).
