# AGENTS.md

Birr AI (repo: nbe-navigator) is an aggregator, navigator and cited-answer chat over the
public documents of Ethiopia's financial and tax regulators. Django/DRF backend in
`backend/src`, React/Vite frontend in `frontend/`. What we build and why:
`docs/product.md`. Vocabulary: `GLOSSARY.md` (use its terms exactly). Map of all docs:
`docs/README.md`.

## Verify (run before saying done; paste the output in the PR)

CI (`.github/workflows/ci.yml`) runs exactly these; the single required check is the `CI` job.

- Backend tests: `cd backend/src && python manage.py test` (one app: `python manage.py test documents`).
  Local Postgres + pgvector: `docker compose up -d postgres`.
- Migrations: `cd backend/src && python manage.py makemigrations --check --dry-run`
- Lint and format: `pre-commit run --all-files`
- Frontend: `cd frontend && npm test && npm run build`

## Rules

- One issue, one branch (`feat|fix|chore|docs/<issue>-<slug>`), one tracer-bullet PR with
  `Closes #N`. A bug fix starts with a failing test.
- Never loosen lint, type or CI config in a feature PR. Every `noqa`, `type: ignore`,
  `eslint-disable` or `@ts-expect-error` states its reason.
- If the same agent mistake needs correcting twice, add a lint rule, type or test, not a doc
  line.
- CI makes zero real LLM or embedding calls; providers are faked at the adapter seam.
- Update `docs/product.md` or `docs/reference/` in the same PR when behaviour changes.

Before changing code, migrations, CI, deployment, auth, retrieval or data handling, read
`docs/agents/engineering-standards.md`. Issue tracker and labels: `docs/agents/`.
