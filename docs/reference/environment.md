# Required environment variables

Authoritative list of environment variables the app needs, by surface, and
where each is validated. Missing a required var should fail fast (at build or
startup), not mid-request.

## Frontend (Vite build)

Validated in `frontend/vite.config.js` (production build aborts if missing).

| Variable | Purpose |
|----------|---------|
| `VITE_API_URL` | Base URL of the Django API the SPA calls. |
| `VITE_SUPABASE_URL` | Supabase project URL for client auth. |
| `VITE_SUPABASE_ANON_KEY` | Supabase anon key for client auth. |

## Backend (Django runtime)

Validated in `backend/src/config/settings.py` when `DEBUG=False` (skipped
during `collectstatic`). A missing value raises `ImproperlyConfigured` at
startup.

| Variable | Purpose |
|----------|---------|
| `SECRET_KEY` | Django secret key (read unconditionally). |
| `DATABASE_URL` | Postgres connection string (Supabase pooler URL in prod). |
| `SUPABASE_URL` | Supabase project URL for JWT verification. |
| `GROQ_API_KEY` | Groq LLM API key (chat generation). |
| `GOOGLE_API_KEY` | Google API key (embeddings). |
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
