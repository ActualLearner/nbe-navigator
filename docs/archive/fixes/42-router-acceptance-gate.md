# Fix: Router acceptance-gate regression test (#42)

## Problem

`backend/src/chat/test_router.py` existed but was not a real regression
gate. It iterated the 50-question `CATALOGUE` and **printed** failures to
stdout — which caused CI to go green even when routing was broken. Specifically:

- `test_router_coverage` had no `assert` or `self.fail`/`self.assertEqual`
  calls, so any number of classification regressions produced a green test
  run with some noise on stdout.
- The test only checked `is_structural_only` and `wants_count` flags; it
  did not validate `intent`, `categories`, or `temporal_selection` at all,
  leaving those dimensions completely uncovered.

## Root cause

The original implementation used:

```python
if failures:
    print("Router classification failures:\n" + "\n".join(failures))
```

`print` does not fail a test. Whoever wrote it probably intended this as
a debugging helper, not a gate.

## Fix

`backend/src/chat/test_router.py` is rewritten to:

1. **Assert instead of print** — the final `if failures: print(…)` block
   is replaced with:

   ```python
   self.assertEqual(
       failures,
       [],
       "Router classification failures:\n" + "\n".join(failures),
   )
   ```

2. **Validate `intent`** — calls `analyze_question_plan` (already present
   in `question_signals.py`) and maps each catalogue `output_type` to its
   allowed intents via `_OUTPUT_TYPE_TO_INTENTS`. A mismatch appends an
   error to `failures`.

3. **Validate `categories`** (opt-in) — if an `AcceptanceQuestion` sets
   `expected_categories`, the actual `signals.categories` set must exactly
   match. Questions without `expected_categories` are not checked (avoids
   over-specification of incidental categories).

4. **Validate `temporal_selection`** (opt-in) — if a question sets
   `expected_selection`, `plan.temporal_selection` must match. Same opt-in
   philosophy.

## Verification

```
cd backend/src
DJANGO_SETTINGS_MODULE=config.settings \
DATABASE_URL="sqlite://:memory:" \
SECRET_KEY=x DEBUG=True \
SUPABASE_URL=http://localhost \
GROQ_API_KEY=x GOOGLE_API_KEY=x \
python -m django test chat.test_router --verbosity=2
```

Output:
```
test_router_coverage (chat.test_router.RouterCoverageTests.test_router_coverage) ... ok
Ran 1 test in 0.013s
OK
```

Full suite (`chat documents users`): **57 pass, 1 skipped**.

## Files changed

| File | Change |
|------|--------|
| `backend/src/chat/test_router.py` | Rewritten — adds `analyze_question_plan` call, intent/categories/selection assertions, replaces `print` with `self.assertEqual` |
| `docs/archive/fixes/42-router-acceptance-gate.md` | This document |

## Scope

No production code changed. The fix is test-only. `analyze_question_plan`
was already exported by `question_signals.py` and already tested indirectly;
this PR makes it part of the formal regression suite.
