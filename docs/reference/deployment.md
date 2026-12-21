# Deployment Runbook

The backend runs on **Heroku** (container stack), the frontend on **Vercel**, and the database is **Heroku Postgres** (essential-0, pgvector) attached as `DATABASE_URL`. Supabase is no longer used: sign-in moved into the backend (ADR 0003) and the data moved to Heroku Postgres on 2026-12-21 (see "Database" below). Decisions: D38 (deployment shape), D43 (observability), D7 (schedulers).

Cost target: ≤ $13/mo, covered by the GitHub Student Developer Pack Heroku credit ($13/mo × 24 months).

## Architecture

```
Vercel (frontend) ──CORS──> Heroku Basic web dyno, region eu (Docker, heroku.yml)
                                │ DATABASE_URL (attachment, rotates with the add-on)
                                ▼
                          Heroku Postgres essential-0 (pgvector 0.8), eu
Heroku Scheduler (hourly, one-off dyno) ── sync_docs --all
```

- `heroku.yml` builds `backend/Dockerfile` (build context = `backend/`, which the Dockerfile expects).
- **Release phase** (`backend/scripts/release.sh`) runs migrations + vector init exactly once per deploy.
- The image entrypoint skips migration when `SKIP_MIGRATE=true` — set this config var or every dyno migrates on boot.

## Database

Heroku Postgres **essential-0** (1 GB, pgvector 0.8), attached as `DATABASE`.
About 230 MB is in use, mostly `corpus_chunks` (about 22k chunks of
`halfvec(1536)` under HNSW; see ADR 0004).

- **Never set `DATABASE_URL` by hand.** The attachment owns it and follows
  credential rotation. `heroku pg:info` shows the size and connections.
- **Backups:** take one before any risky migration with
  `heroku pg:backups:capture -a birr-ai-api-eu`, and list them with
  `heroku pg:backups`.
- **Moved from Supabase on 2026-12-21.** The Supabase project exceeded its
  egress quota, because 3072-dim unindexed vectors meant every question
  scanned the whole table, and it was suspended.
  - The move: maintenance on, web scaled to 0, then a one-off dyno
    binary-COPYed every table, converting embeddings with
    `l2_normalize(subvector(embedding, 1, 1536))::halfvec(1536)`.
  - Then `heroku pg:promote`, then a deploy with
    `RATE_LIMIT_MIGRATION_DRAINED=true`.
  - Row counts matched the source.

## One-time human steps

### 1. Claims (Student Pack)

- [ ] Heroku credit: claim at education.github.com/pack → Heroku ($13/mo, 24 months).
- [ ] Sentry education plan: same pack → Sentry. Note the DSN for step 3.

### 2. Create the app

```bash
heroku login
App `birr-ai-api-eu` created 2026-08-21 (stack container, region eu) per D45; web URL below.
```

### 3. Config vars

Set all of these (`heroku config:set KEY=value`, never commit real secrets):

| Key | Value | Notes |
|---|---|---|
| `SECRET_KEY` | existing Django secret | copy from Render |
| `DEBUG` | `False` | |
| `ALLOWED_HOSTS` | `birr-ai-api-eu-98896651617d.herokuapp.com` | |
| `DATABASE_URL` | set by the Heroku Postgres attachment | never set by hand: the add-on rotates credentials and updates the attachment |
| `GROQ_API_KEY` | existing | |
| `GOOGLE_API_KEY` | existing | embeddings + extraction |
| `EMBEDDINGS_MODEL` | `gemini-embedding-001` | note plural |
| `CORS_ALLOWED_ORIGINS` | `https://birrai.tech,https://www.birrai.tech` | every Vercel origin actually used |
| `CSRF_TRUSTED_ORIGINS` | same list as CORS | |
| `SKIP_MIGRATE` | `true` | required — release phase owns migrations (D38) |
| `VITE_POSTHOG_KEY` | PostHog public key | funnel analytics (`question_sent`, `document_opened`, pageviews); set as a **Vercel** env var — frontend build only, fully inert when unset |
| `EMAIL_HOST_PASSWORD` | Resend API key (aliases: `EMAIL_PASSWORD`, `RESEND_API_KEY`) | alert email SMTP (#78); required when the SMTP backend is active, startup fails without it; host/user/port default to `smtp.resend.com:465` as `resend`. `SITE_URL` (default `https://birrai.tech`) builds frontend links; `BACKEND_URL` (default current Heroku API origin) builds unsubscribe links and must follow any backend host change |
| `SENTRY_DSN` | Sentry project DSN (EU ingest) | error reports and 10% of traces (D43), `backend/src/config/sentry.py`; nothing is sent when unset. `SENTRY_ENVIRONMENT` defaults to `production`. Releases are tagged with `HEROKU_RELEASE_VERSION`, which needs `heroku labs:enable runtime-dyno-metadata` (enabled) |

Error reports leave out request bodies, stack-frame variables, query strings, unsubscribe tokens, IP addresses and cookies. Sentry's Google GenAI integration is off: it reported every failed Gemini call, including the 429s and 503s the provider chain recovers from. The code that gives up logs the failure itself.

### 4. Deploy & verify

```bash
git push heroku main          # or enable the GitHub integration
heroku ps:scale web=1:basic
heroku logs --tail            # watch release phase, then boot
curl https://birr-ai-api-eu-98896651617d.herokuapp.com/api/health/?deep=1
```

Expect `{"status": "ok", "database": "ok"}`. Check `heroku releases` shows the release phase task succeeded.

### One-time guarded quota migration (#204)

`chat.0009_ratelimitcounter_window_kind` changes counter identities. Its
post-migration rows are incompatible with the old application's counter
lookups and inserts. The release script and the Docker entrypoint's migration
path therefore run `guard_rate_limit_migration` **before any migration**. If
0009 is pending, deployment fails closed unless an operator explicitly sets
`RATE_LIMIT_MIGRATION_DRAINED=true`. A failed guard leaves the database and the
currently running release unchanged. Once 0009 is applied, this confirmation
is no longer needed for later releases.

This flag records an operator's confirmation; it does not stop traffic or
drain processes. Do not set it merely to bypass a failed automatic deployment.
An operator must perform this maintenance deployment explicitly:

1. Pause automatic deployments and scheduling while arranging the maintenance
   window. Enable maintenance mode on every backend serving this database,
   scale its web processes to zero, and wait for old web processes to exit.
   Stop or drain one-off jobs and any other old application processes using
   the same database. Confirm no old writer remains before continuing.
2. Only after the drain, set `RATE_LIMIT_MIGRATION_DRAINED=true` for the backend
   release environment and deploy this version. Keep web processes at zero
   and maintenance mode enabled while the release runs migration 0009.
   Initial installations with no old writers also require this explicit
   confirmation before their first migration.
3. Verify the release succeeded and `python src/manage.py showmigrations chat`
   reports 0009 applied. If it failed, keep traffic stopped and investigate;
   do not start old code against a partially changed schema.
4. Unset `RATE_LIMIT_MIGRATION_DRAINED`, start the new web release, and verify
   it boots successfully. Resume traffic and scheduling, then check the deep
   health endpoint and a chat request. Restore automatic deployments.

**Rollback of this change also requires stopped writers.** Enter maintenance,
scale web processes to zero, and stop/drain one-offs as above. With this
version's migration files still available, inspect the migration plan and
run `python src/manage.py migrate chat 0008_chattransfertoken` before restoring
the old application release. The reverse migration conservatively combines
colliding counts without resetting usage. Confirm the reverse migration
succeeded, restore the old code, then resume web traffic and scheduling.
`heroku releases:rollback` alone does not reverse the database migration.

### 5. Harvest scheduling (D7, final)

**Heroku Scheduler runs the pipeline hourly** as a one-off Basic dyno: `python src/manage.py sync_docs --all --trigger scheduler` (~$2–3/mo within the student credit). Configured in Dashboard → birr-ai-api-eu → Scheduler — the one piece of Heroku with no CLI/API.


`sync_docs` takes a Postgres advisory lock and exits fast when nothing is new, so overlapping runs are harmless. Its last stage, housekeeping (`users.housekeeping.prune_expired`), deletes rate-limit counters older than two days, day-old sign-in codes, dead refresh tokens, and guests idle past the refresh-token lifetime, along with their chats. Run it alone with `sync_docs --all --stage housekeeping`. Verify recent runs: Django admin → Harvest Runs (`trigger=scheduler`), or `heroku logs --ps scheduler -a birr-ai-api-eu`.

### 6. Healthchecks.io (job monitoring, D43)

1. Create a check named `scheduled-etl` (period: **1 hour**, grace ~30 min — the workflow runs hourly).
2. Copy the ping URL → repo Settings → Secrets → `HEALTHCHECK_PING_URL`.
3. The workflow pings `/start`, then success or `/fail` on every run; a missing ping alerts when runs stop happening.

### 7. Uptime monitors (Better Stack, D43)

- Monitor 1: `https://birr-ai-api-eu-98896651617d.herokuapp.com/api/health/` (30s interval)
- Monitor 2: `https://birrai.tech` frontend
- Alerting: email.

## Cutover

1. Confirm Heroku serves chat SSE end-to-end (send a real chat message against the Heroku URL).
2. Vercel project → Settings → Environment Variables:
   - `VITE_API_URL` = `https://birr-ai-api-eu-98896651617d.herokuapp.com` (no trailing slash)
   - Redeploy so the build-time snapshot picks up the new origin.
3. Smoke-test the production site: landing stats, documents rail, chat, refresh-on-chat-route.

## Releasing

`.github/workflows/deploy.yml` releases `main` after CI passes on a push: it
force-pushes the commit to Heroku's git remote (which builds the image and runs
the release phase: guard, migrations, vector-table upgrade), waits for
`/api/health/`, then has Vercel build and deploy the frontend to production (`vercel deploy --prod`). The build runs on Vercel, not on the runner, because the production variables are Vercel secrets that `vercel pull` only returns as `[SENSITIVE]`. The
backend always goes first, so a frontend never ships ahead of the API it calls.

- **Off switch:** the workflow does nothing unless the repository variable
  `DEPLOY_ENABLED` is `true` (`gh variable set DEPLOY_ENABLED --body false` to pause).
- **Secrets:** `HEROKU_API_KEY` (a dedicated authorization, "GitHub Actions
  deploy: nbe-navigator" in `heroku authorizations`), `VERCEL_TOKEN` (scoped to
  this project), `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`.
- **Manual run:** Actions → Deploy → Run workflow (deploys the tip of `main`).
- Vercel's Git integration still builds previews for pull requests, but pushes
  to `main` don't deploy production by themselves (`frontend/vercel.json`
  `git.deploymentEnabled.main = false`).

Rollback: `heroku releases:rollback -a birr-ai-api-eu` for the API (only when
no migration in between is irreversible), and `cd frontend && vercel rollback`
for the site.

## Retire Render

- [ ] Delete the `nbe-navigator` web service on Render (after cutover is verified).
- [ ] Delete the Telegram chatbot service on Render (confirmed unwanted, 2026-08-21).

## Rollback

Repoint `VITE_API_URL` at the Render URL and redeploy Vercel — until Render services are deleted, rollback is one env var + redeploy. After Render deletion, rollback is `heroku releases:rollback <v>` for backend regressions. For the quota-counter identity change (#204), first follow the guarded maintenance rollback above; restoring old application code against migration 0009 is unsafe.
