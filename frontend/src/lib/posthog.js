/*
  Funnel analytics (PostHog, EU-hosted). Two gates must both pass before any
  capture happens: a build-time key (VITE_POSTHOG_KEY) and the visitor's
  consent choice from the banner. Declining keeps the SDK uninitialised —
  no network calls, no cookies, no storage. The old build-time-only gate is
  gone: capturing without consent is no longer acceptable.
*/
const posthogKey = import.meta.env.VITE_POSTHOG_KEY
const CONSENT_KEY = 'analytics-consent'
const POSTHOG_OPTIONS = {
  api_host: 'https://eu.i.posthog.com',
  autocapture: false,
  capture_pageview: false,
}

let initialized = false
let posthogPromise = null
let posthogClient = null
let pendingCaptures = []

// 'granted' | 'declined' | null (null = not asked yet — SSR-safe).
export function analyticsConsent() {
  if (typeof window === 'undefined') return null
  return window.localStorage.getItem(CONSENT_KEY)
}

// Build-time flag: is analytics even configured? The consent banner hides
// entirely when this is false — nothing to consent to.
export const analyticsConfigured = Boolean(posthogKey) && typeof window !== 'undefined'

function sendCapture(client, event, properties) {
  if (properties === undefined) {
    client.capture(event)
  } else {
    client.capture(event, properties)
  }
}

function loadPosthog() {
  if (!posthogKey) return Promise.resolve(null)
  if (!posthogPromise) {
    posthogPromise = import('posthog-js')
      .then((module) => {
        if (!analyticsEnabled) {
          posthogPromise = null
          return null
        }
        const posthog = module.default ?? module
        if (!initialized) {
          posthog.init(posthogKey, POSTHOG_OPTIONS)
          initialized = true
        }
        posthogClient = posthog
        const captures = pendingCaptures
        pendingCaptures = []
        for (const { event, properties } of captures) {
          sendCapture(posthog, event, properties)
        }
        return posthog
      })
      .catch(() => {
        posthogPromise = null
        return null
      })
  }
  return posthogPromise
}

// Live exported binding — flips true as soon as consent is granted mid-session.
export let analyticsEnabled = false

function refresh() {
  analyticsEnabled = analyticsConfigured && analyticsConsent() === 'granted'
  if (analyticsEnabled) {
    loadPosthog()
  } else {
    pendingCaptures = []
  }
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

function capture(event, properties) {
  if (!analyticsEnabled) return
  if (posthogClient) {
    sendCapture(posthogClient, event, properties)
    return
  }
  pendingCaptures.push({ event, properties })
  loadPosthog()
}

export function trackPageview() {
  capture('$pageview')
}

export function trackQuestionSent({ firstForSession }) {
  capture('question_sent', { first_for_session: firstForSession })
}

export function trackDocumentOpened({ id, category }) {
  capture('document_opened', { document_id: id, category: category || null })
}
