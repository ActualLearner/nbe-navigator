/* Shared formatting helpers for document metadata and URLs. */

/** "YYYY" | "YYYY-MM" → "Mar 2026" (short) or "March 2026" (long). */
export function formatPublicationLabel(value, { fallbackYear, style = 'short' } = {}) {
  if (!value) return fallbackYear ? String(fallbackYear) : 'Unknown'
  const [year, month] = String(value).split('-')
  if (!month) return year
  return new Date(Number(year), Number(month) - 1).toLocaleDateString('en-US', {
    month: style,
    year: 'numeric',
  })
}

/** Hostname without www., with a safe fallback for malformed URLs. */
export function urlHost(url, fallback = 'nbe.gov.et') {
  try {
    return new URL(url).hostname.replace('www.', '')
  } catch {
    return fallback
  }
}

/** Last path segment of a URL (decoded) — a readable file name for source chips. */
export function urlFileName(url) {
  try {
    const segments = new URL(url).pathname.split('/').filter(Boolean)
    return decodeURIComponent(segments[segments.length - 1] || '') || urlHost(url)
  } catch {
    return url
  }
}

/** URL without its protocol/www prefix, for compact display. */
export function urlWithoutProtocol(url) {
  if (!url) return '—'
  return url.replace(/^https?:\/\/(www\.)?/, '')
}

/** Escape a string for use inside a RegExp. */
export function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}
