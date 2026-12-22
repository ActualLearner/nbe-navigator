# Required environment variables

Authoritative list of environment variables the app needs, by surface, and
where each is validated. Missing a required var should fail fast (at build or
startup), not mid-request.

## Frontend (Vite build)

Validated in `frontend/vite.config.js` (production build aborts if missing).

| Variable | Purpose |
|----------|---------|
| `VITE_API_URL` | Base URL of the Django API the SPA calls. |

## Backend (Django runtime)

Validated in `backend/src/config/settings.py` when `DEBUG=False` (skipped
during `collectstatic`). A missing value raises `ImproperlyConfigured` at
startup.

| Variable | Purpose |
|----------|---------|
| `SECRET_KEY` | Django secret key (read unconditionally). |
| `DATABASE_URL` | Postgres connection string. Heroku Postgres sets it in production. |
| `GROQ_API_KEY` | Groq API key: first provider in every LLM chain. |
| `GOOGLE_API_KEY` | Google API key: embeddings, plus the Gemini fallbacks in every LLM chain. |
| `EMBEDDINGS_MODEL` | Embeddings model id, e.g. `gemini-embedding-001`. Resolved lazily in `core.embeddings`; validated here so it fails at startup. |

## ETL / cron

| Variable | Purpose | Where used |
|----------|---------|------------|
| `SYNC_SECRET` | Shared secret for the protected `/api/etl/harvest/` and `/api/etl/embed/` triggers (`X-Sync-Secret` header). | `backend/src/config/urls.py`, `settings.py` |

## Optional / defaulted

| Variable | Default | Purpose |
|----------|---------|---------|
| `DEBUG` | `False` | Django debug mode. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated allowed hosts. |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:3000,...` | Comma-separated CORS origins. |
| `VECTOR_ADAPTER` | (unset) | Set to `dummy` to use the in-memory vector store in tests. |
| `SITE_URL` | `https://birrai.tech` | Frontend origin for document and account links in alert emails. |
| `BACKEND_URL` | `https://birr-ai-api-eu-98896651617d.herokuapp.com` (`http://localhost:8000` with `DEBUG=True`) | Public Django origin for human and one-click email unsubscribe links. Set when the backend host changes. |

### Sign-in

The backend issues its own tokens (`users.tokens`, [ADR 0003](../adr/0003-own-auth.md)).
All of these are optional.

| Variable | Default | Purpose |
|----------|---------|---------|
| `AUTH_SIGNING_KEY` | derived from `SECRET_KEY` | HS256 key for access tokens. Rotating it (or `SECRET_KEY`) signs everyone out within 15 minutes, when their access token next needs a refresh check. |
| `AUTH_ACCESS_TOKEN_SECONDS` | `900` | Access-token lifetime. |
| `AUTH_REFRESH_TOKEN_DAYS` | `60` | Refresh-token lifetime; each use rotates it, so active users stay signed in. |
| `AUTH_REFRESH_REUSE_GRACE_SECONDS` | `30` | A rotated refresh token reused within this window (two tabs refreshing at once) is refused without revoking the session; later reuse revokes it. |
| `THROTTLE_AUTH` / `THROTTLE_AUTH_GUEST` | `20/min` / `30/hour` | Per-IP limits on sign-in endpoints and on new guest identities. |
| `NUM_PROXIES` | `1` on Heroku (`DYNO` set), else unset | Proxies in front of the app. Per-IP limits key on the address the last proxy appended to `X-Forwarded-For`; unset, DRF keys on the whole header, which a client can vary to dodge them. |

### Answer limits

Answers per fixed UTC day (`ANSWER_LIMITS`, `chat.services.rate_limits`). Burst limits are
fixed at 6 a minute for guests and 10 for accounts.

| Variable | Default | Purpose |
|----------|---------|---------|
| `GUEST_DAILY_ANSWERS` | `10` | Per guest identity. |
| `ACCOUNT_DAILY_ANSWERS` | `50` | Per signed-in account. |
| `GUEST_NETWORK_DAILY_ANSWERS` | `100` | All guests on one client network together (IPv6 by /64), since anyone can start a new guest. Keep it generous: offices and mobile carriers put many people behind one address. Accounts are never network-capped. |

### LLM providers

Every LLM call (chat answers, follow-up rephrasing, the question router and
document summaries) goes through `core.llm.build_llm`. It tries a chain of
`provider:model` entries in order. A rejected key, rate limit, 5xx or timeout
moves the call to the next entry and cools the failed entry down, so later
calls skip it. A stream falls back only before its first token. A bare model
id means Groq. A provider whose key is empty is skipped.

| Variable | Default | Purpose |
|----------|---------|---------|
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Primary model; first entry of both chains. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | First Gemini fallback. |
| `GEMINI_FAST_MODEL` | `gemini-flash-lite-latest` | Later Gemini fallback; a self-updating alias, so it survives model retirements. |
| `LLM_CHAIN` | `groq:$GROQ_MODEL,gemini:$GEMINI_MODEL,gemini:$GEMINI_FAST_MODEL,groq:openai/gpt-oss-20b` | Chain for answers, rephrasing and summaries. |
| `LLM_ROUTER_CHAIN` | `groq:$GROQ_MODEL,gemini:$GEMINI_MODEL` | Chain for the question router (short, because the regex planner is its fallback). |
| `LLM_TIMEOUT_SECONDS` | `30` | Per-provider request timeout for answers. |
| `LLM_COOLDOWN_SECONDS` | `60` | How long a rate-limited, failing or timed-out model is skipped. |
| `LLM_AUTH_COOLDOWN_SECONDS` | `600` | How long a provider is skipped after it rejects its key. Restarting the app (any `heroku config:set`) clears every cooldown. |
| `ANSWER_TEMPERATURE` / `ANSWER_MAX_TOKENS` | `0.2` / `2048` | Answer sampling. `ANSWER_MAX_TOKENS` applies to Groq only: Gemini's thinking tokens count against its cap, so it is not forwarded. |
