import posthog from 'posthog-js'

// Funnel analytics (PostHog). Fully inert unless VITE_POSTHOG_KEY is set at
// build time: no init, no network calls, no cookies. A cookie-consent banner
// is out of scope — capturing starts as soon as a key is present.
const posthogKey = import.meta.env.VITE_POSTHOG_KEY

export const analyticsEnabled = Boolean(posthogKey) && typeof window !== 'undefined'

if (analyticsEnabled) {
  posthog.init(posthogKey, {
    api_host: 'https://eu.i.posthog.com',
    autocapture: false,
    capture_pageview: false,
  })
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
