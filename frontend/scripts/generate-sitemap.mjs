#!/usr/bin/env node
//
// generate-sitemap.mjs
//
// Emits public/sitemap.xml from the build-time document snapshot.
// Run before `vite build` so the generated file is copied into dist/ verbatim.
//
// Indexable routes only:
//   /                       (priority 1.0)
//   /documents, /new        (priority 0.8)
//   /topics/<slug>          (priority 0.8)
//   /documents/<id>         (priority 0.6, lastmod from updated_at)
//
// Auth-gated routes (/chat, /account, /auth) are intentionally excluded.
//
// Base URL comes from VITE_SITE_URL. If it's empty we still emit a sitemap with
// ROOT-RELATIVE paths so the build never breaks, but note: Google requires
// ABSOLUTE URLs in a sitemap, so VITE_SITE_URL MUST be set in production.
//
// This script must never fail the build: any error is logged and we exit 0.

import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import { topics } from '../src/data/topics.js';

try {
  const __dirname = dirname(fileURLToPath(import.meta.url));

  const snapshotPath = resolve(__dirname, '../src/data/documents.generated.json');
  const outPath = resolve(__dirname, '../public/sitemap.xml');

  // Trailing slash stripped so we can safely template `${base}/path`.
  const base = (process.env.VITE_SITE_URL || '').replace(/\/$/, '');
  if (!base) {
    console.warn(
      '[generate-sitemap] VITE_SITE_URL is empty — emitting root-relative URLs. ' +
        'Set VITE_SITE_URL in production; Google requires absolute URLs.'
    );
  }

  let docs = [];
  try {
    docs = JSON.parse(readFileSync(snapshotPath, 'utf8'));
    if (!Array.isArray(docs)) docs = [];
  } catch (err) {
    console.warn(
      `[generate-sitemap] Could not read/parse ${snapshotPath}: ${err.message}. ` +
        'Emitting sitemap with static routes only.'
    );
    docs = [];
  }

  // Format an ISO date (or anything Date can parse) to YYYY-MM-DD; null if invalid.
  const toLastmod = (value) => {
    if (!value) return null;
    const d = new Date(value);
    if (Number.isNaN(d.getTime())) return null;
    return d.toISOString().slice(0, 10);
  };

  const xmlEscape = (s) =>
    String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&apos;');

  const urlTag = (path, priority, lastmod) => {
    const loc = xmlEscape(`${base}${path}`);
    const lines = [
      '  <url>',
      `    <loc>${loc}</loc>`,
      lastmod ? `    <lastmod>${lastmod}</lastmod>` : null,
      `    <priority>${priority}</priority>`,
      '  </url>',
    ].filter(Boolean);
    return lines.join('\n');
  };

  const entries = [
    urlTag('/', '1.0', null),
    urlTag('/documents', '0.8', null),
    urlTag('/new', '0.8', null),
    ...topics.map(({ slug }) => urlTag(`/topics/${slug}`, '0.8', null)),
  ];

  for (const doc of docs) {
    if (doc == null || doc.id == null) continue;
    entries.push(
      urlTag(`/documents/${doc.id}`, '0.6', toLastmod(doc.updated_at))
    );
  }

  const xml =
    '<?xml version="1.0" encoding="UTF-8"?>\n' +
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
    entries.join('\n') +
    '\n</urlset>\n';

  writeFileSync(outPath, xml, 'utf8');
  console.log(
    `[generate-sitemap] Wrote ${outPath} with ${entries.length} URLs ` +
      `(${docs.length} documents).`
  );
} catch (err) {
  // Build resilience: log and exit 0 so the build pipeline continues.
  console.error(`[generate-sitemap] Unexpected error: ${err && err.stack ? err.stack : err}`);
  process.exit(0);
}
