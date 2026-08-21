# Documentation Map

What lives where, and what to read for what. Product name: **Birr AI**; repo: **NBE Navigator**.

| Section | Contents | Read when |
|---|---|---|
| [`product/`](product/) | [`prd.md`](product/prd.md) (v1, shipped) · [`prd-v2.md`](product/prd-v2.md) (planned) · [`v3-ideas.md`](product/v3-ideas.md) (parking lot — do not ticket) | You need to know *what* we're building and why |
| [`decisions/`](decisions/) | [`decisions.md`](decisions/decisions.md) (v1 log, №1–11) · [`v2-decisions.md`](decisions/v2-decisions.md) (D1–D44, cited by tickets) | A ticket cites a D-number, or you're about to re-decide something — don't |
| [`adr/`](adr/) | Focused Architecture Decision Records | Working in an area an ADR touches (skills read this path) |
| [`reference/`](reference/) | [`architecture.md`](reference/architecture.md) · [`api.md`](reference/api.md) · [`data-model.md`](reference/data-model.md) · [`etl.md`](reference/etl.md) · [`deployment.md`](reference/deployment.md) · [`environment.md`](reference/environment.md) · [`likely-user-questions.md`](reference/likely-user-questions.md) (50-question acceptance catalogue) | You need to know how the system works *today* |
| [`design/`](design/) | `screens.html` (+ v1/v2 backups) · [`mockups/`](design/) · [`backend-changes-for-ui.md`](design/backend-changes-for-ui.md) | UI design artifacts from the editorial redesign |
| [`agents/`](agents/) | Agent guidance: [`engineering-standards.md`](agents/engineering-standards.md) · [`domain.md`](agents/domain.md) · [`issue-tracker.md`](agents/issue-tracker.md) · [`triage-labels.md`](agents/triage-labels.md) | Referenced from root `AGENTS.md` |
| [`archive/`](archive/) | Historical docs — kept for the record, links inside may be stale. [`fixes/`](archive/) (post-mortems for closed issues #38/#39/#42/#43) · `project-overview.md` (point-in-time audit) · `operational_gate.md` (superseded; URLs were aspirational) | Digging into history only — nothing here is authoritative |

Root-level (by convention, don't move): [`../README.md`](../README.md) (public), [`../AGENTS.md`](../AGENTS.md) (agent entry point), [`../CONTEXT.md`](../CONTEXT.md) (domain glossary — use its terms exactly).

## Reading order for implementation agents

1. [`../AGENTS.md`](../AGENTS.md) and [`../CONTEXT.md`](../CONTEXT.md)
2. Your GitHub issue, then every D-number it cites in [`decisions/v2-decisions.md`](decisions/v2-decisions.md)
3. [`product/prd-v2.md`](product/prd-v2.md) for milestone context; [`reference/`](reference/) as needed
