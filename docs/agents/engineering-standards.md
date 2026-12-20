# Engineering Standards

Authoritative implementation rules for code-changing agents and pull requests.

## Before changing code

1. Read the issue, its acceptance criteria, and every cited D-number in `docs/decisions/v2-decisions.md`.
2. Read `GLOSSARY.md` and the current reference document for the affected module.
3. Identify the changed seam, its authorization boundary, migration impact, and required tests before editing.

Completion criterion: the issue's scope and every affected data/security boundary are explicit.

## Change discipline

- Keep one issue per branch and one focused concern per pull request.
- Branch with `feat/<issue-number>-<slug>`, `fix/<issue-number>-<slug>`, or `docs/<issue-number>-<slug>`.
- Put `Closes #N` in the PR body.
- Preserve unrelated user changes and avoid opportunistic refactors.
- Return unresolved product choices to the issue; implementation does not invent product policy.
- Record hard-to-reverse, surprising trade-offs as ADRs when the decision log is not the right scope.

Completion criterion: the diff is traceable to acceptance criteria and contains no unrelated behavior change.

## Verification

- Add tests at every changed seam: service, API, retrieval, authorization, migration, or UI state as applicable.
- Every bug fix includes a regression test that fails before the fix.
- M1–M2 use the current Django test runner. M3 introduces pytest/pytest-django; later work uses the configured suite without silently migrating unrelated tests.
- CI makes zero external LLM or embedding calls. Provider clients are mocked or replaced by deterministic adapters.
- Required checks include formatting/lint, backend tests, frontend build/tests, migration consistency, and the applicable eval tier.
- Run the smallest relevant checks while iterating and the full required suite before handoff.

Completion criterion: required CI is green and each acceptance criterion has direct test or verification evidence.

## Data and migrations

- Preserve existing corpus embeddings and their embedding dimensions.
- D6's one-time `nbe_directives → corpus_chunks` rename is the only authorized corpus-store rename.
- Add constraints and indexes for invariants enforced by the domain model.
- Keep migrations forward-safe for the release phase; separate destructive data cleanup into an explicit, reviewed operation.
- Bound database growth from uploads by bytes, pages, extracted text, and chunks—not file count alone.

Completion criterion: migrations apply from the current main branch state and data invariants are enforced after migration.

## Authorization and privacy

- Use the central `AccessScope` service for tenant and owner-scoped access.
- Relational ownership and membership records grant access; vector metadata only narrows retrieval.
- Authorization filters fail closed. Empty authorized results remain empty.
- Public chat-share URLs are bearer access: keep them out of logs and analytics, make them revocable, and expose only the public-share serializer.
- Object-storage buckets stay private. Downloads use short-lived authorization after an application permission check.
- Logs and analytics exclude secrets, credentials, bearer links, private uploads, full chat content, and unnecessary personal data.

Completion criterion: negative tests prove an unrelated user cannot read, retrieve, download, mutate, or infer protected content.

## Deterministic boundaries

- Django/SQL code owns counts, lists, dates, document existence, permissions, quotas, and state transitions.
- LLMs classify language and generate prose from supplied context; they do not become a data authority.
- Router, embedding, OCR, and answer-provider failures have explicit bounded failure behavior.
- Processing is idempotent where retries or overlapping scheduler runs are possible.

Completion criterion: provider failure cannot corrupt authoritative data or broaden access.

## Untrusted files

- Detect actual content/MIME type; filenames and extensions are display metadata only.
- Enforce compressed size, expanded size, page/pixel count, extracted-character count, chunk count, and processing-time limits.
- Process files in isolated temporary paths with generated names.
- Delete object-storage data and vector chunks idempotently when their owning artifact is deleted.
- Return safe user-facing failures without parser internals or private paths.

Completion criterion: malformed, oversized, unsupported, and cross-tenant file cases are covered by tests.

## Enterprise-readiness roadmap

Establish now:

- Protected `main` branch with required CI and reviewable PRs.
- Pinned production dependencies and automated dependency/security updates.
- Secret scanning and dependency vulnerability checks.
- Structured logs with request/job correlation IDs and redaction.
- Documented ownership boundaries and stable service interfaces.
- Backup/restore and migration procedures tested before production data becomes business-critical.

Add when team or customer requirements justify them:

- `CODEOWNERS` and mandatory human approvals.
- Staging environments and promotion-based releases.
- SLOs, alerting, incident response, and runbooks.
- Formal threat models, penetration tests, audit logs, retention policies, and compliance controls.

Enterprise-grade means automated invariants and observable operations, not adopting heavyweight process before it has a user or team need.
