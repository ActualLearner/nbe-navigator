# AGENTS.md

Birr AI (repo: nbe-navigator) is an aggregator, navigator and cited-answer chat over the
public documents of Ethiopia's financial and tax regulators. Django/DRF backend in
`backend/src`, React/Vite frontend in `frontend/`. What we build and why:
`docs/product.md`. Vocabulary: `GLOSSARY.md` (use its terms exactly). Map of all docs:
`docs/README.md`.

## Start

Work in a worktree cut from `origin/main`; the main checkout may hold the user's own changes.

```bash
git worktree add -b <type>/<issue>-<slug> .claude/worktrees/<slug> origin/main
cd .claude/worktrees/<slug> && scripts/setup
```

## Verify

`scripts/check` runs exactly what CI runs, in about 30 seconds. Done means its last line is
`RESULT: PASS`; paste the output in the PR.

- While iterating: `scripts/check backend documents.tests.test_etl`, `scripts/check frontend Toast`,
  `scripts/check lint`, `scripts/check types`.
- Dependencies: `uv add <package> --project backend`; in `frontend/`,
  `npm install --package-lock-only <package>` then `scripts/setup` (worktrees share installs).

## Rules

- One issue, one branch (`feat|fix|chore|docs/<issue>-<slug>`), one tracer-bullet PR with
  `Closes #N`. A bug fix starts with a failing test.
- Never loosen lint, type or CI config in a feature PR. Every `noqa`, `type: ignore`,
  `eslint-disable` or `@ts-expect-error` states its reason.
- If the same agent mistake needs correcting twice, add a lint rule, type or test, not a doc
  line.
- CI makes zero real LLM or embedding calls; providers are faked at the adapter seam.
- Production data changes only through migrations and tested management commands.
- Update `docs/product.md` or `docs/reference/` in the same PR when behaviour changes.

Before changing code, migrations, CI, deployment, auth, retrieval or data handling, read
`docs/agents/engineering-standards.md`. Issue tracker and labels: `docs/agents/`.
