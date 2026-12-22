#!/usr/bin/env node
/**
 * Build-time document snapshot generator.
 *
 * Crawls the PUBLIC documents list endpoint and writes a lean JSON snapshot
 * (metadata + summary only — no full extracted text) that vite-react-ssg reads
 * to (a) enumerate the static /documents/:id routes and (b) prerender real
 * content into the HTML for SEO. The client hydrates and refreshes live data
 * (filters, full markdown, per-user saved state) after load.
 *
 * Resilient by design: if the API is unreachable, an existing committed
 * snapshot is kept (so deploys never break on a transient API outage) and the
 * build continues. Set SNAPSHOT_API_URL (or VITE_API_URL) to the public API.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = dirname(fileURLToPath(import.meta.url))
const OUT_FILE = resolve(__dirname, '../src/data/documents.generated.json')
const API_BASE = (process.env.SNAPSHOT_API_URL || process.env.VITE_API_URL || '').replace(/\/$/, '')
const PAGE_SIZE = 48

/** Keep only the fields needed for cards, detail headers, and SEO meta. */
function pick(doc) {
  return {
    id: doc.id,
    title: doc.display_title || doc.title || doc.filename || 'Untitled document',
    summary: doc.summary || '',
    category: doc.category || '',
    publication_date: doc.publication_date || null,
    upload_year: doc.upload_year || null,
    upload_month: doc.upload_month || null,
    file_type: doc.file_type || 'file',
    source_url: doc.source_url || '',
    source_name: doc.source_name || '',
    source_slug: doc.source_slug || '',
    // "replaced" or "amended" by a later law.
    status: doc.status || '',
    // The chat can search it.
    embedded: Boolean(doc.embedded),
    source_host: doc.source_host || '',
    source_page: doc.source_page || '',
    created_at: doc.created_at || null,
    updated_at: doc.updated_at || null,
  }
}

function keepExisting(reason) {
  const had = existsSync(OUT_FILE)
  console.warn(`[doc-snapshot] ${reason}; ${had ? 'keeping existing snapshot.' : 'writing empty snapshot.'}`)
  if (!had) {
    mkdirSync(dirname(OUT_FILE), { recursive: true })
    writeFileSync(OUT_FILE, '[]\n')
  } else {
    // Touch nothing — the committed snapshot stays the source of truth.
    const count = JSON.parse(readFileSync(OUT_FILE, 'utf8')).length
    console.warn(`[doc-snapshot] existing snapshot has ${count} documents.`)
  }
}

async function main() {
  if (!API_BASE) return keepExisting('No SNAPSHOT_API_URL/VITE_API_URL set')

  const docs = []
  try {
    let page = 1
    for (;;) {
      const url = `${API_BASE}/api/documents/?page=${page}&page_size=${PAGE_SIZE}&sort=-created_at`
      const res = await fetch(url)
      if (!res.ok) throw new Error(`HTTP ${res.status} on page ${page}`)
      const body = await res.json()
      for (const doc of body.results || []) docs.push(pick(doc))
      if (!body.next) break
      page += 1
      if (page > 1000) throw new Error('pagination guard tripped')
    }
  } catch (err) {
    return keepExisting(`Fetch failed (${err.message})`)
  }

  mkdirSync(dirname(OUT_FILE), { recursive: true })
  writeFileSync(OUT_FILE, `${JSON.stringify(docs, null, 2)}\n`)
  console.log(`[doc-snapshot] wrote ${docs.length} documents to src/data/documents.generated.json`)
}

main().catch((err) => {
  // Never fail the build on snapshot generation.
  keepExisting(`Unexpected error (${err.message})`)
})
