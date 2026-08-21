# AGENTS.md

Guidance for AI agents working in this repository.

## Project

NBE Navigator (product name: Birr-AI) — an AI-powered document navigator and RAG chatbot for National Bank of Ethiopia documents. Django/DRF backend (`backend/`), React frontend (`frontend/`). See `docs/product/prd.md` (v1, shipped scope) and `docs/product/prd-v2.md` (planned v2 scope). `docs/README.md` maps the full documentation set.

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues (`ActualLearner/nbe-navigator`), operated via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary — the five canonical roles used verbatim (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context — one `CONTEXT.md` at the repo root (created lazily by `/domain-modeling`) and ADRs under `docs/adr/`. See `docs/agents/domain.md`.

### Implementation standards

Before changing code, migrations, tests, CI, deployment, authentication, retrieval, or private data handling, read and follow `docs/agents/engineering-standards.md`. It is the authoritative source for branch/PR discipline, verification, data safety, authorization, deterministic boundaries, and untrusted-file handling.
