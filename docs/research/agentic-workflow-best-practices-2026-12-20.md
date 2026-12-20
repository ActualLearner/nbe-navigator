# Agentic workflow and guardrails: what the high-throughput builders do, and what this repo should adopt

**Date:** 2026-12-20
**Scope:** How Matt Pocock and the "11k PRs" engineer run AI-agent development, what first-party guidance
(Anthropic Claude Code, the agents.md spec, OpenAI Codex) agrees on, and an incremental guardrail stack for
this repo (Django 6/DRF backend, React/Vite JSX frontend, Heroku/Vercel/Supabase). Out of scope: product
direction, retrieval quality, deployment changes.

This note separates observed facts from recommendations. External claims were checked against the person's
own repo, talk or post, or against official tool documentation, on the date above. Repo observations come
from the working tree (branch `feat/152-calm-document-library`) and the GitHub rulesets API. PyPI was
unreachable from the research environment, so **no lint or type-error counts were measured**; Phase 0 below
starts by measuring them.

## 1. Recommendation in one paragraph

Don't copy the throughput. Copy the feedback loops that made it safe. Both named sources say the same thing
in different words: agent output can be trusted only as far as deterministic checks and verification can see
it, and a correction you repeat should become a check, not a sentence in a doc
([Tan talk page](https://ai.engineer/talks/O_zcc6Xl12g-all-code-is-slop-except-mine),
[Pocock on feedback loops](https://www.aihero.dev/essential-ai-coding-feedback-loops-for-type-script-projects),
[Anthropic best practices](https://code.claude.com/docs/en/best-practices)). For this repo, the order is:
first, enforce the checks that already exist but don't run (frontend tests, migration drift, the
`organizations` tests, a supported Node). Next, replace black/isort/flake8 with Ruff and add ESLint and Prettier
to the frontend. Only then add type checking (mypy with django-stubs, and TypeScript `strict` one file at a
time), behind a baseline that can only shrink. Keep `AGENTS.md` short, and add the one thing it lacks: the exact
commands that tell an agent whether its work is done.

## 2. Who / what: verified claims

### The "11k PRs" person is Lauren Tan (poteto)

Observed:

- **Identity.** Lauren Tan, handle `poteto`. Her GitHub bio reads "Software Engineer @xai-org & @react compiler core team" ([GitHub](https://github.com/poteto)). The talk title gives her team as Grok Bot at "SpaceXSI" ([YouTube](https://www.youtube.com/watch?v=O_zcc6Xl12g)).
- **The exact claim:** "11,000 pull requests in one month, with a revert rate around 0.5%." That is **per month, not per day, and for her team, not for her alone**. It comes from the description of her talk "All Code Is Slop (Except Mine)", uploaded by the AI Engineer channel on 2026-11-14 ([YouTube](https://www.youtube.com/watch?v=O_zcc6Xl12g)).
- **Detail from the conference's talk page.** Its article and chapter summaries say the Grok Bot team merged 10,926 PRs in October (809 in June). People contributing at least one PR went from 15 to 227 over the same period. The revert share settled at about 0.5%, a figure that counts reverts only, so a bug fixed in a later PR escapes it. Her own count was 3,127 PRs to production in October, up from 68 in March ([talk page](https://ai.engineer/talks/O_zcc6Xl12g-all-code-is-slop-except-mine); the full transcript did not load for me).
- **Unverified:** secondary coverage gives her 2,000 or 2,500 PRs a month ([The New Stack](https://thenewstack.io/agentic-verification-distributed-systems/), [Stork.AI](https://www.stork.ai/blog/spacex-engineer-says-ai-agents-shipped-3000-prs)). I found no primary source for those figures.
- **Other candidates checked.** PostHog's "10,000 PRs a month is easy" is by Paul D'Ambra and is a company target, not one person ([PostHog](https://posthog.com/blog/10k-prs-a-month)). Nothing else matched.

How she structures the work, and what she says makes it safe (from the talk page unless another source is linked):

- **The trust pyramid.** Codebase design and static analysis form the wide base. Runtime and formal verification sit in the middle. Prose (rules, skills) is the smallest layer, kept for judgment calls. Human review is the costly tip.
- **Corrections become checks.** When you correct an agent, turn the correction into "a deterministic check you can run again": a lint rule, or an API change that makes the mistake impossible. Her team's tracked corrections went from 7 in July to 167 by November 1. Examples:
  - `useEffect` is banned in product code.
  - Lint rules block imports between Electron's main and renderer directories.
  - About 99% of comments are banned (65,824 on July 31, 1,227 at the time of the talk), because "even a well-written warning had no way to stop the next change."
- **Verification is "the most important step".** Runtime-verification skills drive the running app through the Chrome DevTools Protocol and a "feature map" of user-facing features, and save screenshots as proof. Review looks at evidence such as videos and screenshots. TLA+ and Lean cover a few specific properties. She spends most of her tokens on verification; the talk cites Cindy Sridharan at 70%.
- **Automation comes last.** A release starts an agent that fuzzes the new build, opens a fix PR for each bug it finds, and merges it automatically. That came after "most product changes already required little deep human review." One slide reads "Don't automate a bad loop". Add triggers only "once the agent can write good code, verify it and act on the issues it finds."
- **Parallelism comes after trust.** From her pstack skill set: "throughput without quality is not a goal i aspire to. if you want to go fast, go deep first", and "when you can go deep on one agent and trust it to write good, verifiable code, you can truly parallelize". pstack ships `/arena` and `/swarm` for parallel agents, autopilot playbooks where a swarm verifies each PR head before it merges, and a worktree-cleanup playbook ([pstack README](https://github.com/cursor/plugins/tree/main/pstack)).
- **Not stated in the sources I read:** her CI configuration or how she sets up worktrees.

### Matt Pocock

Observed:

- **Pipeline.** Grill first (`/grill-me`, `/grill-with-docs`), then `/to-spec`, then `/to-tickets`, then `/implement` or `/implement-spec`, ending with `/code-review` ([skills README](https://github.com/mattpocock/skills)). The README never says "PRD"; the spec plays that role.
- **Tracer-bullet tickets.** Each ticket "cuts a narrow but COMPLETE path through every layer", is "demoable or verifiable on its own", and "is sized to fit in a single fresh context window". Wide refactors use expand–contract instead ([to-tickets](https://github.com/mattpocock/skills/tree/main/skills/engineering/to-tickets)). The reason: agents "outrun their headlights", building "in the dark, without feedback loops to validate assumptions early" ([Tracer Bullets](https://www.aihero.dev/tracer-bullets)).
- **TDD is the loop.**
  - The cycle is one test at one agreed seam, then the minimal code to pass it, then repeat. "Tests written in bulk verify imagined behaviour", and mocks belong only at system boundaries.
  - The skill dropped its refactor phase in June 2026 "because agents almost never performed it"; refactoring moved to code review ([/tdd](https://www.aihero.dev/skills-tdd)).
  - `/implement` says: "Run typechecking regularly, single test files regularly, and the full test suite once at the end" ([implement](https://github.com/mattpocock/skills/tree/main/skills/engineering/implement)).
- **Types, lint and hooks as feedback.**
  - "When code fails type checking or tests, the agent simply tries again." His starting setup is a `typecheck` script plus a pre-commit hook that runs lint-staged, typecheck and tests ([feedback loops](https://www.aihero.dev/essential-ai-coding-feedback-loops-for-type-script-projects)).
  - His current repo, `cookout`, goes further. A lefthook pre-commit hook runs a lint *ratchet* against a committed `lint-baseline.json`, then Biome formatting, `tsc --noEmit --incremental`, and dependency-cruiser "seams" checks. It prints only what's left to fix ([lefthook.yml](https://github.com/mattpocock/cookout/blob/main/lefthook.yml)).
  - The TypeScript config is `strict` plus `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes` ([tsconfig.json](https://github.com/mattpocock/cookout/blob/main/tsconfig.json)).
  - `pnpm check` rejects any change that loosens the lint config unless the commit carries Matt's approval trailer, and each command ends with a single `RESULT: PASS|FAIL` line ([AGENTS.md](https://github.com/mattpocock/cookout/blob/main/AGENTS.md)).
- **Agents and hooks: what he learned.**
  - He decided agents should leave formatting and lint fixes to the hook, after one agent ran `pnpm fix` 26 times ([ADR 0026](https://github.com/mattpocock/cookout-decisions/issues/13)).
  - A retro found an agent spent about 40 of 161 tool calls fixing lint it first saw at commit time. That led to a `lint:changed` command it can run before committing ([cookout#272](https://github.com/mattpocock/cookout/issues/272)).
  - In `sandcastle` he moved the full typecheck to pre-push "so commits stay fast" (about 3 s per push) ([sandcastle#1680](https://github.com/mattpocock/sandcastle/pull/1680)).
- **Small PRs that land themselves.** In cookout, agents merge their own PRs with no human review. They may do so only after `pnpm check` passes locally, `origin/v1` is merged in, and the PR's Check run is green: "never merge while a job is red or running" ([AGENTS.md](https://github.com/mattpocock/cookout/blob/main/AGENTS.md)). His `pr` skill asks for before/after evidence and a "Merge Danger" section (one-way or two-way door, blast radius) ([pr](https://github.com/mattpocock/skills/tree/main/skills/engineering/pr)).
- **AGENTS.md.** "the ideal `AGENTS.md` file should be as small as possible". "Never use initialization scripts to auto-generate your `AGENTS.md`." Describe capabilities rather than file paths, because "stale information actively _poisons_ the context". Use progressive disclosure ([guide](https://www.aihero.dev/a-complete-guide-to-agents-md)). His own cookout `AGENTS.md` is long, but nearly every line is a command, a verdict format or a pointer, and its `CLAUDE.md` is just `@AGENTS.md`.
- **Deep modules.** "a lot of behaviour behind a small interface, placed at a clean seam" ([codebase-design](https://github.com/mattpocock/skills/tree/main/skills/engineering/codebase-design)).

**Drift observed in this repo.** The installed Pocock skills now read `GLOSSARY.md` (for example `/tdd` and `/domain-modeling`). This repo's `AGENTS.md` and `docs/agents/domain.md` point at `CONTEXT.md`. Because `/domain-modeling` creates a `GLOSSARY.md` when none exists, a second glossary could appear.

## 3. Principles that recur across sources

1. **Give the agent a check to run. "Done" means a passing check plus evidence.** Anthropic: without a check, "that makes you the test suite"; ask for the command and its output ([best practices](https://code.claude.com/docs/en/best-practices)). Tan: verification is the most important step. Pocock: the agent "simply tries again". The agents.md spec: agents "will attempt to execute relevant programmatic checks and fix failures" ([agents.md](https://agents.md/)).
2. **Use deterministic checks for anything with no exceptions.** Anthropic separates prose (CLAUDE.md, skills) from enforcement (hooks, deny rules, CI): "If you keep adding emphasis to a `CLAUDE.md` line and Claude still misses it, that's a sign the line belongs in a hook" ([best practices](https://code.claude.com/docs/en/best-practices)). Tan turns corrections into lint rules. Pocock enforces through the hook and the ratchet.
3. **Ratchet; don't switch everything on at once.** Tan adds a lint rule to stop new occurrences, then cleans up the old examples. Pocock keeps a lint baseline that can only shrink. The tools support this: Ruff's `--add-noqa` ([linter](https://docs.astral.sh/ruff/linter/)), basedpyright baselines that shrink on their own ([baseline](https://docs.basedpyright.com/latest/benefits-over-pyright/baseline/)), and mypy's per-module `ignore_errors` with gradual tightening ([existing code](https://mypy.readthedocs.io/en/stable/existing_code.html)).
4. **Keep the local loop fast and run the full gate in CI.** Pocock budgets 2 s for pre-commit and moved typecheck to pre-push. pre-commit's docs suggest `pre-commit run --all-files` in CI, and hooks can be skipped ([pre-commit](https://pre-commit.com/)). Codex's guidance on code-review rules leaves formatting and lint to CI ([Codex AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)).
5. **Ship small vertical slices that fit one context window.** Pocock's tickets do this. So does pstack's "sequence-verifiable-units" principle ([pstack](https://github.com/cursor/plugins/tree/main/pstack)). PostHog tracks PR size because larger PRs get less careful review ([PostHog](https://posthog.com/blog/10k-prs-a-month)). This repo's standards already require one concern per PR.
6. **Keep always-loaded context short and point to the rest.** Anthropic: aim for under 200 lines per CLAUDE.md ([memory](https://code.claude.com/docs/en/memory)), holding only what Claude can't work out from the code. "the single most useful line in your `CLAUDE.md` is the command that runs" your checks ([best practices](https://code.claude.com/docs/en/best-practices)). Codex stops reading combined AGENTS.md content at 32 KiB by default ([Codex](https://learn.chatgpt.com/docs/agent-configuration/agents-md)).
7. **The codebase is part of the prompt.** Tan's team cleans up "the old examples the next agent might copy" and removed comments that had gone stale. Dead code and stale docs aren't cosmetic: agents follow them.
8. **Run agents in parallel only once one agent is trustworthy, and isolate them.** Tan and pstack, as above. Anthropic gives each parallel session its own worktree (`claude -w`) ([best practices](https://code.claude.com/docs/en/best-practices)).
9. **Write tool output for agents.** Pocock's hooks stay quiet and end on one verdict line. Anthropic's `Stop` hook sends stderr back to the agent as the reason it can't finish ([best practices](https://code.claude.com/docs/en/best-practices)).

## 4. Guardrail stack for this repo

### Observed current state

- **Pre-commit.** `.pre-commit-config.yaml` runs black 24.1.0, isort 5.13.0 and flake8 6.1.0. It installs the `pre-push` hook type but defines no pre-push hooks. Lint settings live in the root `setup.cfg`; there is no `pyproject.toml`. When a fixer (isort today) rewrites a file, the commit fails and the fix stays unstaged.
- **Backend CI.** `ci.yml` installs black 24.1.0 with *unpinned* isort and flake8, so their versions can drift from pre-commit's. It runs `manage.py test chat documents users core alerts` on SQLite. That label list never runs `organizations/tests.py` (`OrganizationFlowTests`). Production uses Postgres with pgvector.
- **Frontend CI.** It runs only `npm ci && npm run build`, on Node 20. There is no lint and no type check, and **vitest never runs**, although `frontend/src/test/` exists and `npm test` is defined. Node 20 reached end of life on 2026-04-30 ([Node release schedule](https://github.com/nodejs/Release#release-schedule)).
- **Frontend config.** There is no ESLint, Prettier or TypeScript config. `frontend/jsconfig.json` only maps the `@/` alias. `@types/react` is already a dev dependency.
- **Missing checks.** CI has no migration-drift check and runs no frontend tests, although `docs/agents/engineering-standards.md` lists "migration consistency" and "frontend build/tests" as required checks.
- **Ruleset.** The `protect` ruleset on `main` requires a PR with 0 approvals. Its only required checks are "Backend — lint & tests" and "Frontend — build", and the up-to-date (strict) policy is off.
- **Agent context.** `AGENTS.md` is 25 lines and has no verification commands. There is no `CLAUDE.md`. Claude Code reads `AGENTS.md` directly only from v2.1.277 and only when no `CLAUDE.md` exists, and "in some sessions" it can't read it at all ([memory docs](https://code.claude.com/docs/en/memory)).
- **Size.** Backend: 189 `.py` files (about 22.8k lines). Frontend: 64 `.js`/`.jsx` files (about 7.6k lines), with 41 `useEffect` call sites.

### Recommended stack

| Tool | Replaces | Strictness to start at | Why |
|---|---|---|---|
| Ruff formatter | black | `line-length = 88`, one reformat commit | Over 99.9% of lines come out identical to Black on Django's own code ([formatter](https://docs.astral.sh/ruff/formatter/)). Ends the drift between black versions |
| Ruff linter | flake8, isort | `select = ["E","F","W","I","B","UP","DJ","C90"]` with `max-complexity = 15`; existing violations suppressed once with `--add-noqa`; `RUF100` on | One pinned tool with Django rules (DJ) and a complexity cap ([linter](https://docs.astral.sh/ruff/linter/), [rules](https://docs.astral.sh/ruff/rules/), [C901](https://docs.astral.sh/ruff/rules/complex-structure/)) |
| mypy + django-stubs + djangorestframework-stubs | nothing | Global `ignore_errors = True`. An allowlist of modules gets `ignore_errors = False` plus `strict = True`, starting with service code. Exclude migrations | django-stubs gives mypy "full and complete support" through its plugin; pyright gets "basic support". Stubs 6.0.x cover Django 6.0 with mypy 1.13–2.3 ([django-stubs](https://github.com/typeddjango/django-stubs)) |
| `makemigrations --check --dry-run` | nothing | Blocking from day one | Exits non-zero when models changed without a migration ([django-admin](https://docs.djangoproject.com/en/6.0/ref/django-admin/)). The standards already require it |
| pytest + pytest-django | the runner only | Existing `TestCase`s run unchanged | "Existing unittest-style tests will still work without any modifications" ([pytest-django](https://pytest-django.readthedocs.io/en/latest/)). The standards already plan it for M3 |
| vulture | nothing | `--min-confidence 80`, report-only, then a whitelist file | Finds unused Python code. Dynamic code needs whitelisting ([vulture](https://github.com/jendrikseipp/vulture)) |
| import-linter | nothing | One or two `forbidden` contracts, such as letting only the adapter modules import provider SDKs (`google.genai`, `groq`) | The Python counterpart of Tan's import-boundary lint and Pocock's dependency-cruiser seams ([import-linter](https://import-linter.readthedocs.io/en/stable/)) |
| ESLint 10 (flat config) | nothing | `@eslint/js` recommended + `eslint-plugin-react-hooks` `recommended`; [`complexity`](https://eslint.org/docs/latest/rules/complexity) and [`max-lines`](https://eslint.org/docs/latest/rules/max-lines) as warnings | ESLint 10 drops the old eslintrc format and needs Node 20.19 or later ([migrate](https://eslint.org/docs/latest/use/migrate-to-10.0.0)). The hooks plugin also ships React Compiler rules such as `set-state-in-effect` ([react-hooks](https://github.com/facebook/react/tree/main/packages/eslint-plugin-react-hooks)) |
| Prettier | nothing | Defaults, one format commit, `.git-blame-ignore-revs` | Settles formatting debates by design ([option philosophy](https://prettier.io/docs/option-philosophy)) |
| vitest in CI | nothing | Blocking now | The tests exist, but no check runs them |
| TypeScript | `jsconfig.json` | `tsconfig.json` with `strict: true`, `allowJs: true`, `checkJs: false`, `isolatedModules: true`. Convert files to `.tsx` one slice at a time; run `tsc --noEmit` in CI | Strict applies only to converted files, so day one has zero errors. Vite doesn't type-check ([Vite](https://vite.dev/guide/features.html)). The TS migration guide converts one file at a time ([migrating](https://www.typescriptlang.org/docs/handbook/migrating-from-javascript.html)) |
| typescript-eslint | nothing | `recommendedTypeChecked` during the migration, `strictTypeChecked` after it; pin the version | The `strict*` configs are "not considered 'stable' under Semantic Versioning" ([configs](https://typescript-eslint.io/users/configs/)) |
| knip | nothing | `--files`, then `--dependencies`, then `--exports` | Finds unused files, exports and dependencies. Work "top-down" because findings come in chains ([handling issues](https://knip.dev/guides/handling-issues)) |
| pre-commit (keep it) | the black/isort/flake8 hooks | `ruff-check --fix` and `ruff-format` ([ruff-pre-commit](https://github.com/astral-sh/ruff-pre-commit)); ESLint and Prettier as `repo: local` hooks; mypy and `tsc` at `pre-push` | Already installed and multi-language ([pre-commit](https://pre-commit.com/)). Keeps slow checks off the commit path, as in sandcastle |
| Claude Code hooks | nothing | A `PostToolUse` formatter on edited files, one `Stop` hook for the fast checks, and a deny rule for `.env` | The harness enforces these. Keep the set small ([best practices](https://code.claude.com/docs/en/best-practices)) |
| GitHub ruleset | nothing | Add each new CI job as a required check; turn on "Require branches to be up to date" | Required checks block a merge until CI passes ([rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)) |

**What "strict" can mean for Django.** Running `mypy --strict` over views, serializers, admin and settings is not a realistic first target. DRF serializers need a type argument such as `ModelSerializer[MyModel]`, or the instance is typed `Any` ([drf-stubs](https://github.com/typeddjango/djangorestframework-stubs)). django-stubs also has escape hatches such as `strict_settings = false` for dynamic settings ([django-stubs](https://github.com/typeddjango/django-stubs)). A realistic version is `strict = true` on service and retrieval modules, where this repo keeps its deterministic logic. Everywhere else, turn on `check_untyped_defs`, which mypy's guide says to enable "as soon as you can" ([existing code](https://mypy.readthedocs.io/en/stable/existing_code.html)).

### Phased adoption (each item is one small PR)

**Phase 0: enforce what already exists (no new errors)**

1. **CI fixes.** Run vitest in CI. Add `makemigrations --check --dry-run`. Replace the app label list with a bare `manage.py test`, which discovers `organizations` too ([test discovery](https://docs.djangoproject.com/en/6.0/topics/testing/overview/#running-tests)). Move Node to 22 or 24 LTS.
2. **Agent context.** Add the verify block from Section 5 to `AGENTS.md`, plus a one-line `CLAUDE.md` containing `@AGENTS.md`.
3. **Glossary.** Settle `CONTEXT.md` versus `GLOSSARY.md`: rename the file, or re-run `/setup-matt-pocock-skills`.
4. **Baseline.** Run Ruff with the target rule set, mypy with the plugin, knip and vulture locally, and put the counts in the PR body. Those counts are the baseline.

**Phase 1: swap the formatters and linters (mechanical)**

5. **Ruff.** Ruff replaces black, isort and flake8 in both pre-commit and CI, pinned to the same version in each. Move the config to `backend/pyproject.toml`. Do one reformat commit and list it in `.git-blame-ignore-revs`.
6. **Frontend lint.** Add an ESLint flat config and Prettier, and run `npm run lint` in CI. Fix the first findings, or disable each one with a reason.
7. **Required checks.** Add the new jobs to the ruleset's required checks.

**Phase 2: baseline and ratchet**

8. **Wider Ruff rules.** Widen Ruff's `select`, suppress existing hits with `ruff check --add-noqa`, and keep `RUF100` on so stale suppressions get flagged and removed.
9. **mypy allowlist.** Start mypy with 2–3 service modules in strict mode. Any later PR may add a module to the allowlist it touches; no PR may remove one.
10. **Dead code.** Run knip (files first) and vulture as report-only and delete what they find in small PRs. Then make `knip --files` blocking.
11. **Suppression guard (optional).** Add a CI step that fails when the count of `noqa`, `type: ignore`, `eslint-disable` or `@ts-nocheck` goes up. It is a cheap version of Pocock's lint-loosening guard.

**Phase 3: TypeScript**

12. **Start converting.** Add `typescript` and the `tsconfig.json` above, and run `npm run typecheck` in CI. Convert leaf modules first (API client, contexts, hooks), then `components/ui/`, then pages, one slice per PR. Turn on `recommendedTypeChecked`.
13. **Finish.** Once no `.jsx` remains, set `allowJs: false`, add `noUncheckedIndexedAccess`, and move to `strictTypeChecked`.

**Phase 4: closer to production**

14. **Postgres in CI.** Run the backend suite against a Postgres + pgvector service container ([GitHub](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers)), so Postgres-only SQL fails in CI instead of in production.
15. **Tighten.** Lower `max-complexity`, add import-linter contracts, and move the React Compiler lint rules from warn to error.

## 5. Workflow rules to put in AGENTS.md

Keep `AGENTS.md` small. This adds commands and three rules and nothing else. The commands assume Phases 0–1:

```markdown
## Verify (run before saying done; paste the output in the PR)
- Backend: `cd backend/src && python manage.py test` (one app: `python manage.py test documents`)
- Local Postgres: override `DATABASE_URL` to localhost; CI runs SQLite, so keep ORM code portable
- Lint/format: `pre-commit run --all-files`
- Frontend: `cd frontend && npm test -- <file>` · `npm run lint` · `npm run typecheck`

## Rules
- One issue, one branch, one tracer-bullet PR; a bug fix starts with a failing test.
- Never loosen lint/type config in a feature PR; every `noqa`, `type: ignore`, `eslint-disable` states its reason.
- If the same agent mistake needs correcting twice, propose a lint rule, type or test instead of a doc line.
```

What stays out:

- File paths and architecture prose, which go stale (Pocock).
- Anything a check already enforces. Anthropic says CLAUDE.md should hold only what Claude can't work out from the code, and rules with no exceptions belong in hooks.
- The engineering standards, which already sit behind a pointer.

## 6. What not to adopt, and why

- **PR volume as a goal, or automerge.** The 11k figure comes from a team with 227 contributors in its biggest month, with verification already in place. Tan's own slide says "Don't automate a bad loop" ([talk page](https://ai.engineer/talks/O_zcc6Xl12g-all-code-is-slop-except-mine)). A solo developer can keep 0 required approvals; the required checks are the gate.
- **`mypy --strict` or TS `strict` across everything on day one.** It produces a wall of errors that agents will "fix" with `Any` and ignore comments. Use allowlists and convert one file at a time.
- **pyright, basedpyright, ty or pyrefly as the Django gate.** None of them runs the django-stubs plugin ([django-stubs](https://github.com/typeddjango/django-stubs)). basedpyright's baseline is appealing, but ORM-heavy code needs the plugin. They are fine as editor language servers.
- **Ruff `select = ["ALL"]`.** Ruff warns that it turns on new rules with every upgrade ([linter](https://docs.astral.sh/ruff/linter/)).
- **Unpinned typescript-eslint `strict*` configs.** They aren't semver-stable ([configs](https://typescript-eslint.io/users/configs/)).
- **Switching hook managers now.** Husky installs through npm's `prepare` script ([husky](https://typicode.github.io/husky/)), so it would cover only the frontend. Lefthook, Pocock's choice, re-stages fixed files with `stage_fixed` ([ADR 0026](https://github.com/mattpocock/cookout-decisions/issues/13)). Revisit it only if fixers that fail commits keep tripping agents after the Claude `PostToolUse` formatter is in place.
- **Copying Tan's team rules word for word.** The `useEffect` ban and the 99% comment ban fit their framework. Adopt the method (turn repeated corrections into checks), not the specific rules.
- **TLA+ or Lean now.** Tan's team uses them for a few specific properties and still relies on the running app for UI behaviour ([talk page](https://ai.engineer/talks/O_zcc6Xl12g-all-code-is-slop-except-mine)).
- **A long or generated AGENTS.md.** Pocock says never auto-generate it, and Anthropic says to keep it under 200 lines. Don't copy cookout's `AGENTS.md` wholesale. Borrow its habit of exact commands that end in a one-line verdict.
- **Many Claude Code hooks.** "If you ever find yourself at forty of them, most are probably preferences that Claude could have weighed on its own" ([best practices](https://code.claude.com/docs/en/best-practices)).
- **An LLM reviewer as a required gate.** A reviewer asked to find problems "will always find *something*" ([best practices](https://code.claude.com/docs/en/best-practices)). Keep CodeRabbit-style review advisory.
- **A merge queue.** At solo volume, "Require branches to be up to date" is enough. PostHog added merge queues at thousands of PRs a month ([PostHog](https://posthog.com/blog/10k-prs-a-month)).

## 7. Source register

**Lauren Tan**
- [All Code Is Slop (Except Mine), YouTube](https://www.youtube.com/watch?v=O_zcc6Xl12g): AI Engineer channel, uploaded 2026-11-14. The description holds the 11,000 PRs / 0.5% claim.
- [AI Engineer talk page](https://ai.engineer/talks/O_zcc6Xl12g-all-code-is-slop-except-mine): chapters, monthly figures, trust pyramid, verification and automation.
- [pstack README](https://github.com/cursor/plugins/tree/main/pstack) and [GitHub profile](https://github.com/poteto).
- Secondary, for the unverified 2,000/2,500 figures only: [The New Stack](https://thenewstack.io/agentic-verification-distributed-systems/) and [Stork.AI](https://www.stork.ai/blog/spacex-engineer-says-ai-agents-shipped-3000-prs).

**Matt Pocock**
- Skills: [mattpocock/skills](https://github.com/mattpocock/skills), including [to-tickets](https://github.com/mattpocock/skills/tree/main/skills/engineering/to-tickets), [implement](https://github.com/mattpocock/skills/tree/main/skills/engineering/implement), [pr](https://github.com/mattpocock/skills/tree/main/skills/engineering/pr) and [codebase-design](https://github.com/mattpocock/skills/tree/main/skills/engineering/codebase-design).
- AI Hero: [Tracer Bullets](https://www.aihero.dev/tracer-bullets), [/tdd](https://www.aihero.dev/skills-tdd), [A Complete Guide To AGENTS.md](https://www.aihero.dev/a-complete-guide-to-agents-md) and [Essential feedback loops](https://www.aihero.dev/essential-ai-coding-feedback-loops-for-type-script-projects).
- cookout: [AGENTS.md](https://github.com/mattpocock/cookout/blob/main/AGENTS.md), [lefthook.yml](https://github.com/mattpocock/cookout/blob/main/lefthook.yml), [tsconfig.json](https://github.com/mattpocock/cookout/blob/main/tsconfig.json), [lint opt-outs](https://github.com/mattpocock/cookout/blob/main/docs/lint-opt-outs.md), [ADR 0026](https://github.com/mattpocock/cookout-decisions/issues/13) and [cookout#272](https://github.com/mattpocock/cookout/issues/272).
- sandcastle: [sandcastle#1680](https://github.com/mattpocock/sandcastle/pull/1680).

**First-party agent guidance**
- [Claude Code best practices](https://code.claude.com/docs/en/best-practices) and [Claude Code memory (CLAUDE.md / AGENTS.md)](https://code.claude.com/docs/en/memory).
- [agents.md](https://agents.md/), stewarded by the Agentic AI Foundation under the Linux Foundation.
- [Codex: Custom instructions with AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md), redirected from `developers.openai.com/codex/guides/agents-md`.

**Python tooling**
- Ruff: [formatter](https://docs.astral.sh/ruff/formatter/), [linter](https://docs.astral.sh/ruff/linter/), [rules](https://docs.astral.sh/ruff/rules/), [C901](https://docs.astral.sh/ruff/rules/complex-structure/) and [ruff-pre-commit](https://github.com/astral-sh/ruff-pre-commit).
- Types: [django-stubs](https://github.com/typeddjango/django-stubs), [djangorestframework-stubs](https://github.com/typeddjango/djangorestframework-stubs), [mypy: existing code](https://mypy.readthedocs.io/en/stable/existing_code.html) and [basedpyright baseline](https://docs.basedpyright.com/latest/benefits-over-pyright/baseline/).
- Tests and code health: [pytest-django](https://pytest-django.readthedocs.io/en/latest/), [django-admin](https://docs.djangoproject.com/en/6.0/ref/django-admin/), [Django test discovery](https://docs.djangoproject.com/en/6.0/topics/testing/overview/#running-tests), [vulture](https://github.com/jendrikseipp/vulture) and [import-linter](https://import-linter.readthedocs.io/en/stable/).

**Frontend tooling**
- [Vite features](https://vite.dev/guide/features.html).
- TypeScript: [JS to TS](https://www.typescriptlang.org/docs/handbook/intro-to-js-ts.html) and [Migrating from JavaScript](https://www.typescriptlang.org/docs/handbook/migrating-from-javascript.html).
- Linting: [typescript-eslint configs](https://typescript-eslint.io/users/configs/), [eslint-plugin-react-hooks](https://github.com/facebook/react/tree/main/packages/eslint-plugin-react-hooks), [ESLint config files](https://eslint.org/docs/latest/use/configure/configuration-files) and [ESLint v10 migration](https://eslint.org/docs/latest/use/migrate-to-10.0.0).
- [Prettier option philosophy](https://prettier.io/docs/option-philosophy).
- Knip: [getting started](https://knip.dev/overview/getting-started) and [handling issues](https://knip.dev/guides/handling-issues).

**Hooks, CI and platform**
- Hook managers: [pre-commit](https://pre-commit.com/), [lefthook](https://lefthook.dev/) and [husky](https://typicode.github.io/husky/).
- GitHub: [ruleset rules](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) and [PostgreSQL service containers](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers).
- [Node.js release schedule](https://github.com/nodejs/Release#release-schedule).
- [PostHog: 10,000 PRs a month is easy](https://posthog.com/blog/10k-prs-a-month): checked as an alternative candidate, and for its practices.
