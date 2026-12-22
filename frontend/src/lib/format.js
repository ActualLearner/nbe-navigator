/* Shared formatting helpers for document metadata and URLs. */

/**
 * @param {string | null | undefined} value
 * @param {{ style?: "short" | "long" }} [options]
 * "YYYY" | "YYYY-MM" | "YYYY-MM-DD" → "2026" / "Mar 2026" / "Mar 21, 2026". */
export function formatPublicationLabel(value, { style = 'short' } = {}) {
  if (!value) return 'No date'
  const [year, month, day] = String(value).split('-')
  if (!month) return year
  return new Date(Number(year), Number(month) - 1, day ? Number(day) : 1).toLocaleDateString('en-US', {
    ...(day ? { day: 'numeric' } : {}),
    month: style,
    year: 'numeric',
  })
}

/**
 * ISO time → "Dec 22, 2026".
 * In Ethiopian time everywhere: a page is rendered once at build time in another
 * time zone, and React redraws the whole page when the visitor's date differs.
 * @param {string | null | undefined} value
 * @param {Intl.DateTimeFormatOptions} [parts]
 */
export function formatDay(value, parts = { day: 'numeric', month: 'short', year: 'numeric' }) {
  const date = new Date(value ?? NaN)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleDateString('en-US', { ...parts, timeZone: 'Africa/Addis_Ababa' })
}

const AGO = new Intl.RelativeTimeFormat('en')

/** ISO time → "just now", "12 minutes ago", "3 hours ago", "2 days ago". */
export function formatTimeAgo(value) {
  const minutes = Math.floor((Date.now() - new Date(value).getTime()) / 60_000)
  if (minutes < 1) return 'just now'
  if (minutes < 60) return AGO.format(-minutes, 'minute')
  if (minutes < 48 * 60) return AGO.format(-Math.floor(minutes / 60), 'hour')
  return AGO.format(-Math.floor(minutes / (24 * 60)), 'day')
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

/** "pdf" → "PDF". Some official links don't say what they lead to. */
export function fileTypeLabel(type) {
  return !type || type === 'other' ? 'File' : type.toUpperCase()
}
