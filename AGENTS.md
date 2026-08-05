# AGENTS.md

Guidance for AI agents working in this repository.

## Project

NBE Navigator (product name: Birr-AI) — an AI-powered document navigator and RAG chatbot for National Bank of Ethiopia documents. Django/DRF backend (`backend/`), React frontend (`frontend/`). See `docs/prd.md` (v1, shipped scope) and `docs/prd-v2.md` (planned v2 scope).

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues (`ActualLearner/nbe-navigator`), operated via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary — the five canonical roles used verbatim (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context — one `CONTEXT.md` at the repo root (created lazily by `/domain-modeling`) and ADRs under `docs/adr/`. See `docs/agents/domain.md`.
