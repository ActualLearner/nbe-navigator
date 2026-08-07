# Fix #39 — Chat page refresh returns a Vercel platform 404

**Issue:** https://github.com/ActualLearner/nbe-navigator/issues/39
**Severity:** P0 — refreshing or deep-linking any dynamic chat URL breaks the
app for the user (they see Vercel's plain-text 404 page, not the SPA).
**Branch:** `fix/chat-refresh-404` (cut from `origin/main` @ `ddd7303`, which
already contains #38's `stream_answer`/`_retrieve` fix).

---

## 1. Symptom

Refreshing (or deep-linking) a dynamic chat URL such as
`https://birr-ai.abdellah-shafi.dev/chat/0b13640d-16ce-45c4-a092-9918d18cfcbc`
returns a **Vercel platform 404** — a plain-text error page served directly by
Vercel's edge, before React Router ever gets a chance to run — instead of
loading the SPA and letting `PrivateRoute` / `ChatPage` handle the session id.
The route itself is real and correctly declared:

```js
// frontend/src/App.jsx:56
{ path: '/chat/:sessionId', element: <PrivateRoute><ChatPage /></PrivateRoute> },
```

but the request never reaches client-side code, because no HTML is ever
returned for that path.

## 2. Probe table (production, before the fix)

| Path | HTTP | Content-Type | Why |
|------|------|---------------|-----|
| `/` | 200 | `text/html` | prerendered `index.html` (static file, served directly) |
| `/documents` | 200 | `text/html` | prerendered `documents.html` (static file) |
| `/chat` | 200 | `text/html` | prerendered `chat.html` (static file) |
| `/account` | 200 | `text/html` | prerendered `account.html` (static file) |
| `/chat/0b13640d-...` | **404** | `text/plain` | no static file at this path; rewrite did not fire |
| `/nonexistent-xyz` | **404** | `text/plain` | no static file; rewrite did not fire |
| `/documents/foo-bar` | **404** | `text/plain` | no static file (only enumerated document ids are prerendered); rewrite did not fire |

The tell is `/nonexistent-xyz`: a dotless path with no dots at all, which
*should* have matched the old rewrite's negative-lookahead source, still 404s
with `content-type: text/plain` (Vercel's own error page, not
`index.html`'s `text/html`). That proves the rewrite itself was never applying
— it's not merely that `/chat/:sessionId` is a special case.

## 3. Root cause

`frontend/vercel.json` (before):

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "cleanUrls": true,
  "trailingSlash": false,
  "rewrites": [
    { "source": "/((?!.*\\.).*)", "destination": "/index.html" }
  ]
}
```

The intent was "rewrite any path that contains no dot to `/index.html`", using
a negative-lookahead so that dotted asset paths (`/assets/app.js`,
`sitemap.xml`) would fall through to their real files instead of being
rewritten. Two things combine to break this in production:

1. **Vercel's rewrite matcher (path-to-regexp) does not reliably apply this
   negative-lookahead `source` pattern.** Empirically — see the probe table —
   even a plain dotless unknown path (`/nonexistent-xyz`) never gets rewritten
   to `index.html`; it 404s from Vercel's edge instead. The lookahead-based
   `source` is not a supported/guaranteed construct for Vercel's routing layer,
   so the fallback effectively never fires for *any* path in this project.
2. **`vite-react-ssg` only prerenders the public routes.** Per
   `frontend/src/App.jsx:45-67`, only `/`, `/documents`,
   `/documents/:documentId` (via `getStaticPaths`, enumerated at build time)
   are rendered to physical `.html` files, plus the top-level shells for
   `/chat`, `/account`, `/auth`. `/chat/:sessionId` — the auth-gated,
   client-rendered route — has **no** static output by design. So it entirely
   depends on the rewrite to serve any HTML at all, and the rewrite was
   silently broken.

Net effect: only paths matching a physical file in `dist/` ever returned
content; everything else — every session id, every typo, every unknown path —
hit Vercel's own 404 instead of the SPA shell.

## 4. The fix

Replace the negative-lookahead rewrite with the conventional, universally
supported SPA catch-all (`frontend/vercel.json`, in full):

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "cleanUrls": true,
  "trailingSlash": false,
  "rewrites": [
    { "source": "/(.*)", "destination": "/index.html" }
  ]
}
```

## 5. Why filesystem-priority makes this safe for SEO

Vercel's documented request-handling order is: **check the static filesystem
output first; only apply `rewrites` if no file matches.** (This is the
standard, framework-agnostic Vercel behaviour — not something configured
per-project.) That means:

- `/`, `/documents`, `/documents/<id>` (for every id enumerated at build time),
  `/chat`, `/account`, `/auth` — all resolve to their prerendered
  `index.html` / `documents.html` / `documents/<id>.html` / `chat.html` /
  `account.html` / `auth.html` files directly. The rewrite never runs for
  these paths because the filesystem check already satisfied the request.
  **SEO prerendering for the public pages is unaffected.**
- Hashed build assets under `/assets/*` (e.g. `assets/app-BgqRKGdC.js`,
  `assets/app-CrR2EeAz.css`), `sitemap.xml`, `robots.txt`, and `/brand/*`
  (static public files) all exist as real files in `dist/`, so they are also
  served as-is, with their correct content types — never rewritten to HTML.
- Only paths with **no** matching static file — `/chat/<uuid>`,
  `/documents/<unknown-id>`, any typo/unknown path — fall through to
  `/index.html`, where the client-side React Router takes over and renders
  the right page (or, for `/chat/:sessionId`, `PrivateRoute` redirects to
  `/auth` if the user isn't logged in, which is the existing, correct
  behaviour).

The catch-all works here specifically *because* Vercel checks the filesystem
before rewrites — we no longer need the source pattern itself to distinguish
"has a dot" (asset) from "no dot" (route); the filesystem check does that job
more reliably than the regex ever did.

## 6. Verification steps

Local (already performed, see report):
```bash
cd frontend
npm ci
npm run build   # requires VITE_API_URL / VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY
                # to be set (existing prod env-var guard in vite.config.js);
                # confirms dist/ still contains index.html, documents.html,
                # chat.html, account.html, auth.html, assets/, sitemap.xml,
                # robots.txt, brand/, and per-document detail pages.
```

Preview deploy (to be done by the supervising agent/maintainer before merge —
not performed here per task constraints):

1. Deploy a **preview** (do not touch the production alias):
   `cd frontend && vercel` (project `nbe-navigator`, org
   `actuallearners-projects`).
2. Re-run the probe table above against the preview URL and confirm:

   | Path | Expected HTTP | Expected Content-Type |
   |------|---------------|------------------------|
   | `/chat/<any-uuid>` | 200 | `text/html` (app boots, then `PrivateRoute` redirects to `/auth` if logged out) |
   | `/nonexistent-xyz` | 200 | `text/html` (SPA shell renders the `*` → `/` redirect route) |
   | `/` | 200 | `text/html`, **prerendered** (view-source shows real landing page markup/meta, not an empty `<div id="root">` shell) |
   | `/documents` | 200 | `text/html`, **prerendered** (view-source shows the document list, not an empty shell) |
   | `/documents/<known-id>` | 200 | `text/html`, prerendered detail page |
3. Confirm `/assets/<hash>.js` still serves with
   `content-type: application/javascript` (or `text/javascript`), not
   rewritten to HTML — i.e. the filesystem check, not the rewrite, is serving
   it.
4. Confirm `sitemap.xml` and `robots.txt` still serve with their correct
   content types and contents intact.
5. Only after all of the above are green: promote to production (merge this
   PR, or `vercel --prod` if deploying manually).

## 7. Scope / non-goals

- **In scope:** the `rewrites` entry in `frontend/vercel.json` only. No
  application code, routes, or build scripts changed.
- **Out of scope:**
  - Vercel Project Settings (Root Directory / Output Directory / Framework
    preset) — Option B in the issue. Only pursue if Option A somehow still
    404s on a preview deploy; not expected to be necessary based on the
    filesystem-priority behaviour documented above.
  - Any change to which routes `vite-react-ssg` prerenders
    (`frontend/src/App.jsx`) — `/chat/:sessionId` remains intentionally
    client-only (auth-gated, per-session content has no SEO value).
  - A CI/e2e smoke test hitting a live preview URL — noted as a nice-to-have
    in the issue, not implemented here.

## 8. Acceptance criteria

- [ ] Refreshing `/chat/<sessionId>` loads the app (then behaves per auth
      state) instead of a 404.
- [ ] Prerendered public pages `/` and `/documents` still return their static
      SEO HTML (verified via view-source, not just a 200 status).
- [ ] Static assets, `sitemap.xml`, `robots.txt` unaffected.
- [ ] Change verified on a preview deploy before hitting production.

## 9. Files

- `frontend/vercel.json` (the fix)
- `docs/archive/fixes/39-chat-refresh-404.md` (this doc)
