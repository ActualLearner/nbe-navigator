import { formatPublicationLabel } from './format'

// Canonical site origin for SEO tags. Set VITE_SITE_URL to your deployed
// origin (e.g. https://birr-ai.app) so canonical/OG URLs are absolute.
export const SITE_URL = (import.meta.env.VITE_SITE_URL || '').replace(/\/$/, '')

export function canonicalUrl(path = '/') {
  if (!SITE_URL) return undefined
  return `${SITE_URL}${path.startsWith('/') ? path : `/${path}`}`
}

/** A document's summary, or a sentence made of what we know about it. */
export function documentDescription(doc) {
  if (!doc) return ''
  const summary = (doc.summary || '').trim()
  if (summary) return summary.length > 300 ? `${summary.slice(0, 297)}…` : summary
  const facts = [
    doc.title,
    [doc.category, doc.source_name && `from the ${doc.source_name}`].filter(Boolean).join(' '),
    doc.publication_date && `published ${formatPublicationLabel(doc.publication_date, { style: 'long' })}`,
  ]
  return `${facts.filter(Boolean).join(', ')}. Read the text and open the official source on Birr AI.`
}
