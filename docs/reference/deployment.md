# Deployment Runbook — Heroku Migration (#75)

Backend moves from Render to **Heroku** (container stack). Frontend stays on **Vercel**. Database stays on **Supabase** via the session-mode pooler (D39) — Heroku Postgres is not used. Decisions: D38 (deployment shape), D39 (database connections), D43 (observability), D7 (schedulers).

Cost target: ≤ $13/mo, covered by the GitHub Student Developer Pack Heroku credit ($13/mo × 24 months).

## Architecture

```
Vercel (frontend) ──CORS──> Heroku Basic web dyno, region eu (Docker, heroku.yml)
                                │ session pooler :5432
                                ▼
                          Supabase Postgres, eu-central-1
Heroku Scheduler (hourly, one-off dyno) ── sync_docs --all
```

- `heroku.yml` builds `backend/Dockerfile` (build context = `backend/`, which the Dockerfile expects).
- **Release phase** (`backend/scripts/release.sh`) runs migrations + vector init exactly once per deploy.
- The image entrypoint skips migration when `SKIP_MIGRATE=true` — set this config var or every dyno migrates on boot.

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

Set all of these (`heroku config:set KEY=value`, values from the current Render service / Supabase dashboard — never commit real secrets):

| Key | Value | Notes |
|---|---|---|
| `SECRET_KEY` | existing Django secret | copy from Render |
| `DEBUG` | `False` | |
| `ALLOWED_HOSTS` | `birr-ai-api-eu-98896651617d.herokuapp.com` | |
| `DATABASE_URL` | Supabase **session-pooler** URL, port **5432**, `sslmode=require` | D39; NOT transaction pooler by default |
| `SUPABASE_URL` | existing | |
| `GROQ_API_KEY` | existing | |
| `GOOGLE_API_KEY` | existing | embeddings + extraction |
| `EMBEDDINGS_MODEL` | `gemini-embedding-001` | note plural; GH secret stays singular (see etl.yml comment) |
| `CORS_ALLOWED_ORIGINS` | `https://birrai.tech,https://www.birrai.tech` | every Vercel origin actually used |
| `CSRF_TRUSTED_ORIGINS` | same list as CORS | |
| `SKIP_MIGRATE` | `true` | required — release phase owns migrations (D38) |
| `VITE_POSTHOG_KEY` | PostHog public key | funnel analytics (`question_sent`, `document_opened`, pageviews); set as a **Vercel** env var — frontend build only, fully inert when unset |
| `EMAIL_PASSWORD` | Resend API key | alert email SMTP (#78); host/user/port default to `smtp.resend.com:465` as `resend`. `SITE_URL` (default `https://birrai.tech`) builds frontend links; `BACKEND_URL` (default current Heroku API origin) builds unsubscribe links and must follow any backend host change |

Sentry wiring (D43) is a separate backend ticket — the DSN gets added as a config var when the SDK lands.

### 4. Deploy & verify

```bash
git push heroku main          # or enable the GitHub integration
heroku ps:scale web=1:basic
heroku logs --tail            # watch release phase, then boot
curl https://birr-ai-api-eu-98896651617d.herokuapp.com/api/health/?deep=1
```

Expect `{"status": "ok", "database": "ok"}`. Check `heroku releases` shows the release phase task succeeded.

### 5. Harvest scheduling (D7, final)

**Heroku Scheduler runs the pipeline hourly** as a one-off Basic dyno: `python src/manage.py sync_docs --all --trigger scheduler` (~$2–3/mo within the student credit). Configured in Dashboard → birr-ai-api-eu → Scheduler — the one piece of Heroku with no CLI/API.

GitHub Actions keeps a **manual-dispatch-only** workflow (`.github/workflows/etl.yml`) as a backstop button; no schedule.

`sync_docs` takes a Postgres advisory lock and exits fast when nothing is new, so overlapping runs are harmless. Verify recent runs: Django admin → Harvest Runs (`trigger=scheduler`), or `heroku logs --ps scheduler -a birr-ai-api-eu`.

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

## Retire Render

- [ ] Delete the `nbe-navigator` web service on Render (after cutover is verified).
- [ ] Delete the Telegram chatbot service on Render (confirmed unwanted, 2026-08-21).
- [ ] Keep Supabase unchanged — it outlives both compute platforms.

## Rollback

Repoint `VITE_API_URL` at the Render URL and redeploy Vercel — until Render services are deleted, rollback is one env var + redeploy. After Render deletion, rollback is `heroku releases:rollback <v>` for backend regressions.
