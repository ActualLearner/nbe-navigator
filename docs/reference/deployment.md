# Deployment and operations

How production runs, how to release and undo a release, and what to do when something breaks.
Settings are listed in [environment](environment.md), the hourly sync in [etl](etl.md).

## What runs where

| Part | Where | Cost |
|---|---|---|
| Site, <https://birrai.tech> | Vercel, project `nbe-navigator`, free plan | 0 |
| API, <https://birr-ai-api-eu-98896651617d.herokuapp.com> | Heroku app `birr-ai-api-eu`, one Basic web dyno, region eu, built from `backend/Dockerfile` | $7 a month |
| Database | Heroku Postgres 18 essential-0 with pgvector, 1 GB (about 270 MB used) | $5 a month |
| Hourly sync | Heroku Scheduler, a one-off Basic dyno: `python src/manage.py sync_docs --all --trigger scheduler` | cents (under an hour a day) |
| Email | Resend, from `noreply@birrai.tech` | 0 |
| Answers | Groq, then Gemini | 0 |
| Embeddings and scanned pages | Gemini | 0 |
| Errors and the sync alarm | Sentry | 0 |

The GitHub Student Pack covers $13 of Heroku a month. The domain's DNS is at its registrar.

## Release

Merge to `main`. `.github/workflows/deploy.yml` starts when CI passes:

```text
push the commit to Heroku
  build the image
  release phase (backend/scripts/release.sh): migrations, vector table
  new version takes traffic
wait for /api/health/
build and deploy the site on Vercel, if needed
```

- **The API goes first**, so the site never calls an endpoint that isn't there yet.
- **The old version serves while migrations run.** A migration must leave the tables usable
  by the release before it. Drop a column in two releases: first the code that uses it,
  then the column.
- **The site is built only when `frontend/` changed**, or on the first merge of a day (UTC),
  because the build copies the document list into the pages.
  <https://birrai.tech/build.txt> names the frontend tree and day of the live site. After
  changing a Vercel variable, build by hand: Actions, Deploy, Run workflow.
- **Vercel's free plan allows 100 deployments in 24 hours.** Over that the site step fails
  while the API is already out; the next merge tries again. Git pushes make no previews
  (`git.deploymentEnabled` in `frontend/vercel.json`); run `vercel deploy` for one.
- **Pause releases:** `gh variable set DEPLOY_ENABLED --body false`.
- **Secrets of the workflow:** `HEROKU_API_KEY`, `VERCEL_TOKEN`, `VERCEL_ORG_ID`,
  `VERCEL_PROJECT_ID`. The Vercel build runs on Vercel, because `vercel pull` returns the
  production variables only as `[SENSITIVE]`.

## Undo a release

```bash
heroku releases -a birr-ai-api-eu                # find the last good version
heroku releases:rollback v98 -a birr-ai-api-eu   # API
cd frontend && vercel rollback                   # site
```

A rollback restores code, not tables. Going back one release is safe if migrations follow the
rule above. To go back further, read the migrations in between first. Then revert the commit
on `main`, or the next merge releases it again.

## When something breaks

Start with these:

```bash
curl "https://birr-ai-api-eu-98896651617d.herokuapp.com/api/health/?deep=1"
heroku ps -a birr-ai-api-eu
heroku logs -n 300 -a birr-ai-api-eu
```

| What you see | Likely cause | What to do |
|---|---|---|
| `deep=1` answers 503 | The database is down or out of connections (essential-0 allows 20) | `heroku pg:info`, then `heroku pg:killall`, then [status.heroku.com](https://status.heroku.com) |
| Site loads, chat says it is busy | Groq's free limit, one or two questions a minute, and Gemini's | It clears within minutes. For more, pay Groq or Gemini; no code change |
| Every answer fails | A provider rejected its key: look for `401` or `403` in the logs | Replace the key with `heroku config:set`, which also restarts the app |
| "Couldn't find" for a document in the library | The document has no vectors yet | [How far indexing is](#how-far-indexing-is) |
| Sentry: missed or failed `hourly-sync` | The sync crashed or the scheduler stopped | `heroku logs --ps scheduler`, then the job in Dashboard, Scheduler |
| No new documents from one source | Its site refuses Heroku or changed | Admin, Harvest runs: `errors` says which. esx.et often refuses for hours |
| Sign-in codes or alerts don't arrive | Resend | Its dashboard lists every email. Alerts that failed are sent again on the next sync |
| The site won't open for some people | Their network's path to Vercel | See [Domain](#domain) |

Error reports leave out request bodies, variables, search text, link tokens, IP addresses and
cookies (`backend/src/config/sentry.py`).

## How far indexing is

```bash
heroku pg:psql -a birr-ai-api-eu -c "
  select s.slug, count(*) filter (where embedded) searchable, count(*) filter (where not embedded) waiting
  from documents_document d join documents_source s on s.id = d.source_id group by 1"
```

Gemini's free tier embeds 1,000 texts a day, of which the sync uses 800. It resets at
08:00 UTC. [ADR 0006](../adr/0006-shared-vectors-while-documents-wait.md) explains the order.

## Database

- **`DATABASE_URL` belongs to the add-on**, which changes it when credentials rotate. Never
  set it by hand.
- **Read:** `heroku pg:psql -a birr-ai-api-eu`. **Change data** only through migrations and
  tested management commands.
- **Search reads every vector** (`corpus_chunks`, about 0.1 to 0.2 seconds). There is no
  vector index on purpose: [ADR 0005](../adr/0005-exact-vector-search.md).
- **At 1 GB the database stops taking writes.** `heroku pg:info` shows the size.

### Backups

One is made daily at 02:00 UTC. Make one before a risky migration or command:

```bash
heroku pg:backups:capture -a birr-ai-api-eu
heroku pg:backups -a birr-ai-api-eu              # list
```

To look at a backup, or to take a few rows from it, restore it into an app of its own.
Tested on 2026-12-22: under a minute, and it costs cents. Delete the app afterwards; it holds
user data.

```bash
heroku create birr-restore --region eu --no-remote
heroku addons:create heroku-postgresql:essential-0 -a birr-restore --wait
heroku pg:backups:restore birr-ai-api-eu::b004 DATABASE_URL -a birr-restore --confirm birr-restore
heroku pg:psql -a birr-restore
heroku apps:destroy -a birr-restore --confirm birr-restore
```

To put production back to a backup. **Everything written since is lost**:

```bash
heroku maintenance:on -a birr-ai-api-eu
heroku pg:backups:capture -a birr-ai-api-eu      # keep the broken state too
heroku pg:backups:restore b004 DATABASE_URL -a birr-ai-api-eu --confirm birr-ai-api-eu
heroku restart -a birr-ai-api-eu
heroku maintenance:off -a birr-ai-api-eu
```

## Domain

`birrai.tech` is registered at a reseller of orderbox (`tech-domains.*.orderbox-dns.com`);
its DNS records are edited there. The API has no domain of its own.

If the host of the API changes, change these: `VITE_API_URL` on Vercel, `BACKEND_URL` and
`ALLOWED_HOSTS` on Heroku. If the site's domain changes: `VITE_SITE_URL`
on Vercel, `SITE_URL`, `CORS_ALLOWED_ORIGINS`
and `CSRF_TRUSTED_ORIGINS` on Heroku, and the sender domain at Resend.

## Set up from nothing

1. `heroku create <app> --region eu --stack container`, then
   `heroku addons:create heroku-postgresql:essential-0` and `heroku addons:create scheduler:standard`.
2. Set the required variables from [environment](environment.md), plus `SKIP_MIGRATE=true` (the
   release phase migrates; without it every dyno does so at boot), `EMAIL_HOST_PASSWORD` (a
   Resend key; the app won't start without it) and `SENTRY_DSN`.
   `heroku labs:enable runtime-dyno-metadata` gives error reports their release number.
3. Restore a backup, or start empty: the first full sync finds the documents, and indexing
   them on the free tier takes days.
4. Vercel: import `frontend/`, set `VITE_API_URL` and `VITE_SITE_URL`, add the domain.
5. Add the four workflow secrets, set `DEPLOY_ENABLED` to `true`, and merge something.
6. Scheduler: add the hourly job from the table above. It has no command line.
