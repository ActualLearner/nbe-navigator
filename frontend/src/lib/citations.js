/*
  Numbered citations in chat answers (#270).

  The backend owns the mapping: the final answer text carries canonical
  [n] markers and `citations` lists {n, document_id, title, source_url, page,
  page_end} for exactly those numbers. This module only turns that data into
  links and labels, and finds the markers in rendered markdown.
*/
import { urlFileName, urlHost } from './format'

// Canonical markers only ([1][2]); the backend normalises every other form.
const MARKER_RE = /\[(\d{1,3})\]/g

// Link text and code never hold citations.
const SKIP_NODES = new Set(['link', 'linkReference', 'inlineCode', 'code'])

export function isPdfUrl(url) {
  try {
    return new URL(url).pathname.toLowerCase().endsWith('.pdf')
  } catch {
    return false
  }
}

/** Where a citation opens: the official file at the page, else the document. */
export function citationHref(citation) {
  const url = citation?.source_url
  const page = citation?.page
  if (url) {
    if (Number.isInteger(page) && page > 0 && isPdfUrl(url)) return `${url.split('#')[0]}#page=${page}`
    return url
  }
  if (citation?.document_id) return `/documents/${citation.document_id}`
  return null
}

export function citationTitle(citation) {
  if (citation?.title) return citation.title
  if (citation?.source_url) return urlFileName(citation.source_url)
  return 'Untitled document'
}

/** "p. 4" / "pp. 4–5" (short) or "page 4" / "pages 4–5" (long); '' when unknown. */
export function pageLabel(citation, { long = false } = {}) {
  const page = citation?.page
  if (!Number.isInteger(page) || page < 1) return ''
  const end = citation?.page_end
  if (Number.isInteger(end) && end > page) return long ? `pages ${page}–${end}` : `pp. ${page}–${end}`
  return long ? `page ${page}` : `p. ${page}`
}

export function citationAriaLabel(citation) {
  const page = pageLabel(citation, { long: true })
  return `Source ${citation.n}: ${citationTitle(citation)}${page ? `, ${page}` : ''}`
}

/** Valid citations of a message, keyed by number. Old messages have none. */
export function citationMap(citations) {
  const map = new Map()
  for (const citation of Array.isArray(citations) ? citations : []) {
    if (citation && Number.isInteger(citation.n) && !map.has(citation.n)) map.set(citation.n, citation)
  }
  return map
}

/**
 * The one list under an answer: each document once, with the citations that
 * name it. Cited documents come first, in the order of their numbers.
 */
export function answerSources({ content = '', documents = [], source_urls: urls = [] }, citations) {
  const cards = new Map(documents.filter(doc => doc?.id).map(doc => [doc.id, doc]))
  const sources = new Map()
  for (const citation of [...citations.values()].sort((a, b) => a.n - b.n)) {
    const { document_id: id, source_url: url } = citation
    const source = sources.get(id ?? url) || sourceOf(cards.get(id) || { id, title: citationTitle(citation), source_url: url })
    sources.set(id ?? url, { ...source, citations: [...source.citations, citation] })
  }
  for (const doc of cards.values()) {
    // Answers from before December 2026 link the documents in their text.
    if (!sources.has(doc.id) && !(doc.source_url && content.includes(`](${doc.source_url})`))) sources.set(doc.id, sourceOf(doc))
  }
  // The oldest answers only have addresses.
  if (cards.size === 0 && sources.size === 0) return urls.map(url => sourceOf({ title: urlFileName(url), source_url: url }))
  return [...sources.values()]
}

function sourceOf({ id = null, title, category = '', publication_date: date = '', source_url: url }) {
  return {
    key: id ?? url,
    title: title || 'Untitled document',
    href: id ? `/documents/${id}` : url,
    file: id ? url : null,
    detail: [category, date].filter(Boolean).join(' · ') || (url ? urlHost(url) : 'Birr AI library'),
    citations: [],
  }
}

function splitText(value) {
  const nodes = []
  let last = 0
  for (const match of value.matchAll(MARKER_RE)) {
    if (match.index > last) nodes.push({ type: 'text', value: value.slice(last, match.index) })
    nodes.push({
      type: 'citationMarker',
      children: [],
      data: { hName: 'sup', hProperties: { dataCitation: match[1] }, hChildren: [{ type: 'text', value: match[1] }] },
    })
    last = match.index + match[0].length
  }
  if (last === 0) return null
  if (last < value.length) nodes.push({ type: 'text', value: value.slice(last) })
  return nodes
}

function transform(node) {
  if (!Array.isArray(node.children) || SKIP_NODES.has(node.type)) return
  const children = []
  for (const child of node.children) {
    const split = child.type === 'text' ? splitText(child.value) : null
    if (split) {
      children.push(...split)
    } else {
      transform(child)
      children.push(child)
    }
  }
  node.children = children
}

/**
 * Remark plugin: every [n] in prose text becomes a <sup data-citation="n">
 * element, which AnswerText renders as a citation chip. Code and link text
 * are skipped, so `a[1]` and [1](url) stay as written.
 */
export function remarkCitations() {
  return (tree) => {
    transform(tree)
  }
}
