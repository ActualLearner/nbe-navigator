# Documentation map

Product name: **Birr AI**. Repo: **nbe-navigator**.

| Path | What it is | Read when |
|---|---|---|
| [`product.md`](product.md) | What we build, for whom, limits, non-goals, roadmap | You need to know *what* and *why* |
| [`../GLOSSARY.md`](../GLOSSARY.md) | Domain vocabulary | Always; use its terms exactly |
| [`reference/`](reference/) | How the system works today: [`architecture`](reference/architecture.md) · [`api`](reference/api.md) · [`data-model`](reference/data-model.md) · [`etl`](reference/etl.md) · [`deployment`](reference/deployment.md) · [`environment`](reference/environment.md) · [`likely-user-questions`](reference/likely-user-questions.md) | Changing or debugging a module |
| [`adr/`](adr/) | Architecture decision records, one decision per file | Touching an area an ADR covers, or about to make a hard-to-reverse decision |
| [`decisions/`](decisions/) | Historical decision logs (v1 №1–11, v2 D1–D45). Old issues cite D-numbers; `product.md` and the ADRs win where they disagree | Reading an old issue that cites a D-number |
| [`agents/`](agents/) | Agent working rules: [`engineering-standards`](agents/engineering-standards.md) · [`issue-tracker`](agents/issue-tracker.md) · [`triage-labels`](agents/triage-labels.md) · [`domain`](agents/domain.md) | Linked from root `AGENTS.md` |
| [`research/`](research/) | Dated research notes with sources | Background for a decision |

Root files: [`../README.md`](../README.md) (public overview), [`../AGENTS.md`](../AGENTS.md) (agent entry point;
`CLAUDE.md` imports it), [`../GLOSSARY.md`](../GLOSSARY.md).

New decisions go in `adr/` (next number, short, with status). Don't add new PRD versions; edit
`product.md` instead. Docs describe the present; history lives in git.
