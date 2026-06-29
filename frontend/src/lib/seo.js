// Canonical site origin for SEO tags. Set VITE_SITE_URL to your deployed
// origin (e.g. https://birr-ai.app) so canonical/OG URLs are absolute.
export const SITE_URL = (import.meta.env.VITE_SITE_URL || '').replace(/\/$/, '')

export function canonicalUrl(path = '/') {
  if (!SITE_URL) return undefined
  return `${SITE_URL}${path.startsWith('/') ? path : `/${path}`}`
}
