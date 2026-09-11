import posthog from 'posthog-js'

/*
  Funnel analytics (PostHog, EU-hosted). Two gates must both pass before any
  capture happens: a build-time key (VITE_POSTHOG_KEY) and the visitor's
  consent choice from the banner. Declining keeps the SDK uninitialised —
  no network calls, no cookies, no storage. The old build-time-only gate is
  gone: capturing without consent is no longer acceptable.
*/
const posthogKey = import.meta.env.VITE_POSTHOG_KEY
const CONSENT_KEY = 'analytics-consent'
let initialized = false

// 'granted' | 'declined' | null (null = not asked yet — SSR-safe).
export function analyticsConsent() {
  if (typeof window === 'undefined') return null
  return window.localStorage.getItem(CONSENT_KEY)
}

// Build-time flag: is analytics even configured? The consent banner hides
// entirely when this is false — nothing to consent to.
export const analyticsConfigured = Boolean(posthogKey) && typeof window !== 'undefined'

function initPosthog() {
  if (initialized || !posthogKey) return
  posthog.init(posthogKey, {
    api_host: 'https://eu.i.posthog.com',
    autocapture: false,
    capture_pageview: false,
  })
  initialized = true
}

// Live exported binding — flips true as soon as consent is granted mid-session.
export let analyticsEnabled = false

function refresh() {
  analyticsEnabled = analyticsConfigured && analyticsConsent() === 'granted'
  if (analyticsEnabled) initPosthog()
}
refresh()

export function grantAnalyticsConsent() {
  window.localStorage.setItem(CONSENT_KEY, 'granted')
  refresh()
}

export function declineAnalyticsConsent() {
  window.localStorage.setItem(CONSENT_KEY, 'declined')
  refresh()
}

export function trackPageview() {
  if (!analyticsEnabled) return
  posthog.capture('$pageview')
}

export function trackQuestionSent({ firstForSession }) {
  if (!analyticsEnabled) return
  posthog.capture('question_sent', { first_for_session: firstForSession })
}

export function trackDocumentOpened({ id, category }) {
  if (!analyticsEnabled) return
  posthog.capture('document_opened', { document_id: id, category: category || null })
}
