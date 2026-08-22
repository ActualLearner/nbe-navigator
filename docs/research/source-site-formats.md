# Source site formats — connector research

Research on the four planned Connector sources for NBE Navigator: what CMS each runs, where
publications live, how listings are structured, and what will break a simple
"fetch listing page → extract PDF links" scraper.

All URLs below were fetched and verified on **2026-08-22**. Findings are from live HTTP fetches,
not guesses; anything not directly observed is marked as such.

---

## 1. NBE — National Bank of Ethiopia

**Homepage:** `https://nbe.gov.et/` (Amharic mirror at `https://nbe.gov.et/am/`)

### CMS

- **WordPress** (confirmed): `/wp-content/`, `/wp-includes/`, `wp-json` REST API, `xmlrpc.php`.
- Theme: Astra + Elementor page builder. Plugins of note: **LiteSpeed Cache**, **Search & Filter Pro**
  (drives the directive category filters), Site Kit by Google, Polylang (EN/AM).
- LiteSpeed rewrites JS with `type="litespeed/javascript"` + `data-src` lazy-loading attributes;
  static HTML still contains all links, so this does not block scraping.

### WordPress REST API — works

- `GET https://nbe.gov.et/wp-json/wp/v2/categories?per_page=100` → 200 JSON. Returns only the
  *standard* post categories (`Archive`, `Banking Business`, `Monetary Policy`, `Uncategorized`, …);
  the directive topic taxonomies are NOT standard categories.
- `GET https://nbe.gov.et/wp-json/wp/v2/types` → 200 JSON. Custom post types include:
  `files` (directives/documents), `nbe_news`, `birritu_magazine`, `monetary-policy`,
  `governace`, `create_events`, plus institution lists (`bank`, `insurers`, `microfinance`,
  `capital_goods`). A REST-based connector could query e.g.
  `/wp-json/wp/v2/files?per_page=100` instead of HTML scraping (worth prototyping).
- oEmbed endpoint also exposed.

### Where documents live

Listing pages (all under "Laws" and "Publications & Statistics" menus):

| Section | URL |
| --- | --- |
| Proclamation | `https://nbe.gov.et/mandates/proclamation/` |
| Regulation | `https://nbe.gov.et/mandates/regulation/` |
| Directives | `https://nbe.gov.et/mandates/directives/` |
| Guidelines | `https://nbe.gov.et/mandates/guidelines/` |
| Public Notice | `https://nbe.gov.et/public-notice-2/` |
| Forms | `https://nbe.gov.et/forms/` |
| Publications | `https://nbe.gov.et/publications-statistics/publications/` |
| Statistics | `https://nbe.gov.et/publications-statistics/statistics/` |
| Announcements | `https://nbe.gov.et/announcements/` |

Publications hub additionally links to periodical sections:
Quarterly Bulletin (`/publications-statistics/quarterly-bulletin/`),
Annual Report (`/publications-statistics/statistics/annual-report/`),
Birritu magazine (`/publications-statistics/birritu-magazine/`),
Financial Stability Report (`https://nbe.gov.et/fsr`).

### Listing structure (verified on `/mandates/directives/`)

- Card grid: each card is a link to an **intermediate detail page** at `https://nbe.gov.et/files/<slug>/`
  (e.g. `https://nbe.gov.et/files/fxd-05-2026/`) showing title + date.
- The detail page contains the direct PDF under `wp-content/uploads/YYYY/MM/<name>.pdf`
  (verified: FXD/05/2026 →
  `https://nbe.gov.et/wp-content/uploads/2026/05/DIRECTIVE-NO.-FXD_05_2026-AMENDMENT-TO-FOREIGN-EXCHANGE-DIRECTIVE-NO.-FXD-01-2024-.pdf`).
- So NBE directives are a **two-step scrape**: listing page → detail page → PDF. The listing cards do
  NOT link straight to PDFs (unlike some other NBE sections which historically did).
- Left sidebar shows topic filters with counts (Search & Filter Pro):
  `Archives(38)`, `Banking Business(46)`, `Capital Goods Finance Business(12)`,
  `Credit Reference Bureau(3)`, `Currency Management(6)`, `Financial Inclusion(9)`,
  `Financial Institutions Supervision(4)`, `Foreign Exchange Management(6)`,
  `Insurance Business(42)`, `ISMD(0)`, `Microfinance Business(23)`,
  `Movable Collateral Registry(2)`, `Open Market Operations(5)`, `Payment System(11)`.

### Category names visible in navigation (verbatim)

Top menu: About Us · Monetary Policies · **Laws** · Market & Rates · Financial Institutions ·
**Publications & Statistics** · News & Events · Contact Us.

Under Laws: `Proclamation`, `Regulation`, `Directives`, `Guidelines`, `Public Notice`, `Forms`.
Under Publications & Statistics: `Publications`, `Statistics`. Under News & Events: `Announcements`.

### Scraper risk: LOW–MEDIUM

- Server-rendered HTML; links extractable without JS.
- Two-hop listing→detail→PDF means the current "extract PDF links from listing" assumption needs an
  extra fetch per document (or switch to the wp-json `files` post type if it exposes the PDF meta).
- LiteSpeed caching can serve stale pages briefly after publishes.
- No pagination observed on directives page (single long grid); verify for older/larger sections.

---

## 2. ESX — Ethiopian Securities Exchange

**Homepage:** `https://esx.et/` — domain confirmed (not esxethiopia.com, which is an older/parked
address; `academy.esx.et` is a separate subdomain).

### CMS

- **WordPress** (confirmed): assets under `/wp-content/uploads/…`, wp-json root returns HTTP 200.
- `GET https://esx.et/wp-json/wp/v2/categories?per_page=100` → 200 JSON. Categories include:
  `News`, `Press Release`, `Events`, `Featured News`, `careers`, `Jobs`, `opps`,
  committee archives (`GCC_Committee`, `RAC_Committee`, `SBDT_Committee`, `board_meeeting`) —
  plus leftover junk/spam categories (`Garageband`, `Soundtoys Plugins`, `Stellar Blade`),
  so don't trust categories blindly.
- Market-prices widget on the homepage renders via client-side JS ("Loading market data...") — that
  section is JS-only, but it's market data, not publications.

### Where documents live

Key listing pages:

| Section | URL |
| --- | --- |
| Regulatory Framework | `https://esx.et/news-and-resources/regulatory-framework/` |
| Latest News | `https://esx.et/news-and-resources/latest-news/` |
| Press Release | `https://esx.et/news-and-resources/press-release/` |
| Events | `https://esx.et/news-and-resources/events/` |
| Newsletter | `https://esx.et/news-and-resources/newsletter-2/` |

(Note: footer/nav inconsistently mixes `/news-and-media/...` and `/news-and-resources/...`
paths — both resolve, but canonical section pages use `news-and-resources`.)

### Document format

- **Direct PDF links** on the Regulatory Framework page, hosted under
  `/wp-content/uploads/YYYY/MM/…pdf`. Verified examples:
  - Rulebook (English): `https://esx.et/wp-content/uploads/2025/02/RULEBOOKOFTHEETHIOPIANSECURITIESEXCHANGE2024.pdf`
  - Rulebook (Amharic): `/wp-content/uploads/2025/06/ESX-rulebook-Amharic-Version.pdf`
  - Interpretative Guideline: `/wp-content/uploads/2025/06/Interpretative-Guideline-to-ESX-rule-book-2024.pdf`
  - Fees Schedule First Amendment: `/wp-content/uploads/2026/05/Fees-Schedule-–-First-Amendment-May-2026.pdf`
  - OTC Rules amendments, Main Market Trading Manual (`/wp-content/uploads/2026/07/Main-Market-Manual-1.pdf`)
- News posts are HTML articles (no attached PDF necessarily). Mixed format overall:
  Regulatory Framework = PDFs; News/Press = HTML pages.

### Category names visible in navigation (verbatim)

Main nav: Home · About · Equity Market · Fixed Income Market · Members ·
**News and Resources** · ESX Academy.
Under News and Resources: `Latest News`, `Events`, `Gallery`, `Press Release`,
`Regulatory Framework`, `Newsletter`.

The Regulatory Framework page itself is a curated static layout (cover image + heading +
description + one or two "View …" buttons per document), grouped by document family —
no table, no pagination, no category filter.

### Scraper risk: LOW

- Server-rendered HTML with direct `.pdf` hrefs on the Regulatory Framework page — fits the existing
  "listing page → PDF links" model perfectly.
- Caveats: it's a hand-curated page (documents appear as design blocks, not a uniform list), so
  selectors must be tolerant; low document volume; watch for relative URLs (resolve against `esx.et`).

---

## 3. ECMA — Ethiopian Capital Market Authority

**Homepage:** `https://ecma.gov.et/` — confirmed official site.

### CMS

- **WordPress** (confirmed): `/wp-content/`, Elementor, Amharic mirror at `/am/`.
- **REST API is blocked**: `GET https://ecma.gov.et/wp-json/` → **401**
  `{"code":"rest_forbidden","message":"You are not authorized to access this API."}`.
  wp/v2 endpoints likewise 401. HTML scraping only.
- Downloads run through the **WP Download Manager (wpdm)** plugin: every document has an
  intermediate page at `https://ecma.gov.at/download/<slug>/` and category filtering uses the
  plugin's taxonomy: `?tax%5Bwpdmcategory%5D=<slug>`.

### Where documents live

- Main listing: `https://ecma.gov.et/laws-regulation/`
- News/media: `https://ecma.gov.et/media/`; Knowledge Center: `https://ecma.gov.et/knowledge-center/`

### Listing structure (verified on `/laws-regulation/`)

- One page containing four tabbed sections: `Directives`, `Draft – Directives`, `Proclamation`,
  `Guidelines`. Each renders an HTML **table**: columns `Title | Categories | Update Date | Download`.
- Pagination: `?cp=2` style links (e.g. `https://ecma.gov.et/laws-regulation/?cp=2`), separate per tab.
- Category filter links like `https://ecma.gov.et/laws-regulation/?tax%5Bwpdmcategory%5D=directives`.
- Each row's title links to the wpdm download page, e.g.
  `https://ecma.gov.et/download/capital-market-proclamation-no-1248-2021/`, which shows metadata
  (Version / Download count / File Size / File Count / Create Date / Last Updated) and a
  `[Download]` button pointing to `#unlock`. The actual file URL is **not** present in the listing
  HTML; obtaining the file requires triggering the wpdm unlock/download flow (JS/POST or the
  plugin's `?wpdmdl=` download-link format) — needs runtime verification with a real browser or by
  replaying the wpdm request.

### Category names observed (verbatim)

Tabs on Laws & Regulation: `Directives`, `Draft – Directives`, `Proclamation`, `Guidelines`.

wpdm categories seen on rows: `Directives`, `Directive (amharic)`, `Draft – Directives`,
`Draft-Directives (amharic)`, `Proclamation`, `Guidelines`.

Site nav: Home · About · Laws & Regulation · Licensing · Investor · Supervision · News.
Quick links add: `Media`, `Regulatory Sandbox`, `Knowledge Center`, `IPO Clinic`.

Homepage also embeds a "Media Centre — Authority Update Announcements" table with per-item
download links (same `/download/<slug>/` pattern).

### Scraper risk: MEDIUM–HIGH

- Listing HTML is fine (server-rendered tables, predictable pagination), but the **final PDF URL is
  behind the WP Download Manager flow** (`#unlock` anchor), so the simple "extract .pdf hrefs"
  scraper stops one step short. Needs either wpdm download-link emulation or headless-browser
  click-through.
- wp-json disabled → no API fallback.

---

## 4. MoR — Ministry of Revenue

**Homepage:** `https://www.mor.gov.et/` — confirmed official site ("MOR IT Center" is the stated
author). The old Liferay-style path `https://www.mor.gov.et/web/mor/home` now just serves the same SPA.

### Platform

- **NOT WordPress.** It is a JavaScript single-page app (Vite-built React bundle:
  `<div id="root"></div>` shell + `/assets/index-EqKj68Py.js`). Zero server-rendered content.
- **TLS caveat:** the server presents an incomplete certificate chain — plain `curl` fails with
  `unable to get local issuer certificate` and strict HTTPS clients may refuse. Scrapers must be
  configured to tolerate/handle this (e.g. custom CA bundle or verification bypass — assess risk).

### Critical finding: there IS an open JSON REST API

The SPA talks to a backend at `https://www.mor.gov.et/api/*` (Node/Express — 404s return Express
error pages). Endpoints verified working (HTTP 200, JSON, no auth):

| Endpoint | Returns |
| --- | --- |
| `GET /api/domestic-proclamation-categories` | Categories, e.g. "Sharing of Revenue Proclamation", "Federal Tax Administration Proclamation" (fields: `id`, `name` (Amharic), `engName`) |
| `GET /api/custom-proclamation-categories` | Customs proclamation categories ("Custom Proclamations") |
| `GET /api/domestic-proclamations` | Items with `title`, `number`, `year`, **direct `pdfFile` URL** (`https://www.mor.gov.et/DomesticProclamations/<file>.pdf`) and `coverPage` image |
| `GET /api/custom-proclamations` | Same shape, files under `/CustomProclamations/` |
| `GET /api/domestic-directive-categories` / `custom-directive-categories` | Directive categories, e.g. "Cash Register Machine Directives", "Higher Education Cost Sharing Directives" |
| `GET /api/custom-directive-by-category/{id}` (and domestic equivalent; same pattern for regulations) | Directives filtered by category, with direct `pdfFile` URLs |
| `GET /api/forms` (+ `/api/forms-by-category/{id}`) | Forms with direct `pdfFile` URLs under `/Forms/` |
| `GET /api/news?page=N&limit=8` | News items; thumbnails returned inline as base64 JPEG |
| `GET /api/other-documents` | ⚠️ Works but returns ~218 MB — PDFs embedded base64-inline in JSON, not URL-referenced. Do not hit casually. |

So although the website is unscrapeable without JS, **the best connector path for MoR is the JSON
API, not HTML scraping.**

### Document format

Direct PDFs served from paths like `/DomesticProclamations/…pdf`, `/CustomDirectives/…pdf`,
`/Forms/…pdf` (URLs come pre-built in API responses). Filenames are Amharic and URL-encoded.

### Category names observed (from API, verbatim English where provided)

Proclamations: `Sharing of Revenue Proclamation`, `Federal Tax Administration Proclamation`,
`Custom Proclamations` (የጉምሩክ አዋጆች). Directives: `Cash Register Machine Directives`,
`Highr Education Cost Shering Directives` [sic]. Most names are Amharic-first with optional
English `engName`.

Site navigation (rendered client-side; per indexed snippets): Regulations, Proclamations, Directives,
News — plus Recent Publications cards with an "Open" action.

### Scraper risk: HIGH for HTML scraping, LOW via API

- Plain HTML fetchers get an empty `<div id="root">` shell — nothing to extract.
- Use `https://www.mor.gov.et/api/*` instead. Risks: undocumented/unversioned API (could change),
  broken TLS chain, some endpoints return enormous inline-base64 payloads (`other-documents`),
  mixed Amharic filenames requiring careful encoding.

---

## Summary

| Source | CMS | Document format | Listing mechanism | Categories observed | Scraper risk |
| --- | --- | --- | --- | --- | --- |
| NBE (nbe.gov.et) | WordPress (Astra/Elementor, LiteSpeed; open wp-json) | PDF via intermediate `/files/<slug>/` detail pages | Server-rendered card grids; Search&Filter topic sidebar; wp-json custom post types (`files`, `nbe_news`, …) available | Proclamation, Regulation, Directives, Guidelines, Public Notice, Forms, Publications, Statistics, Announcements | Low–Medium (two-hop listing→detail→PDF; consider wp-json instead) |
| ESX (esx.et) | WordPress (open wp-json) | Direct PDFs (`/wp-content/uploads/…`); news = HTML pages | Curated static "Regulatory Framework" page + standard WP news archives | Latest News, Events, Gallery, Press Release, Regulatory Framework, Newsletter | Low (direct .pdf hrefs; hand-curated layout) |
| ECMA (ecma.gov.et) | WordPress + WP Download Manager (**wp-json returns 401**) | PDFs behind `/download/<slug>/` unlock flow | Server-rendered tables (Title/Categories/Update Date/Download); tabs per doc type; pagination `?cp=N`; filter `?tax[wpdmcategory]=X` | Directives, Draft – Directives, Proclamation, Guidelines, Directive (amharic), Draft-Directives (amharic) | Medium–High (final file URL gated by wpdm unlock; no API fallback) |
| MoR (mor.gov.et) | Custom React SPA (Vite) over Node API — **not** WordPress | Direct PDFs referenced in API JSON (some endpoints return base64 inline) | Client-side rendering only; **open JSON API at `/api/*`** is the real listing mechanism | Domestic/Custom Proclamations & Directives categories (mostly Amharic + engName), Forms categories | High via HTML (empty SPA shell, broken TLS chain); Low via `/api/*` (undocumented but stable-looking) |
