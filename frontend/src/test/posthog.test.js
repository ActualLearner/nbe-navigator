import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const posthogMock = vi.hoisted(() => ({
  imports: 0,
  init: vi.fn(),
  capture: vi.fn(),
}))

vi.mock('posthog-js', () => {
  posthogMock.imports += 1
  return {
    default: {
      init: posthogMock.init,
      capture: posthogMock.capture,
    },
  }
})

const CONSENT_KEY = 'analytics-consent'

async function importPosthogModule() {
  return import('../lib/posthog')
}

describe('posthog consent loading', () => {
  beforeEach(() => {
    vi.resetModules()
    vi.stubEnv('VITE_POSTHOG_KEY', 'phc_test')
    window.localStorage.clear()
    posthogMock.imports = 0
    posthogMock.init.mockClear()
    posthogMock.capture.mockClear()
  })

  afterEach(() => {
    vi.unstubAllEnvs()
  })

  it('does not import posthog or track without consent', async () => {
    const analytics = await importPosthogModule()

    expect(analytics.analyticsConfigured).toBe(true)
    expect(analytics.analyticsEnabled).toBe(false)

    analytics.trackPageview()
    analytics.trackQuestionSent({ firstForSession: true })
    analytics.trackDocumentOpened({ id: 7, category: 'Directives' })
    await new Promise((resolve) => setTimeout(resolve, 0))

    expect(posthogMock.imports).toBe(0)
    expect(posthogMock.init).not.toHaveBeenCalled()
    expect(posthogMock.capture).not.toHaveBeenCalled()
  })

  it('imports once and initializes once with the existing options when consent is granted', async () => {
    const analytics = await importPosthogModule()

    analytics.grantAnalyticsConsent()
    analytics.grantAnalyticsConsent()

    expect(analytics.analyticsEnabled).toBe(true)
    await vi.waitFor(() => expect(posthogMock.init).toHaveBeenCalledTimes(1))

    expect(posthogMock.imports).toBe(1)
    expect(posthogMock.init).toHaveBeenCalledWith('phc_test', {
      api_host: 'https://eu.i.posthog.com',
      autocapture: false,
      capture_pageview: false,
    })
  })

  it('delivers a capture queued while the module is still loading', async () => {
    const analytics = await importPosthogModule()

    analytics.grantAnalyticsConsent()
    analytics.trackQuestionSent({ firstForSession: true })

    expect(posthogMock.capture).not.toHaveBeenCalled()

    await vi.waitFor(() =>
      expect(posthogMock.capture).toHaveBeenCalledWith('question_sent', {
        first_for_session: true,
      })
    )
  })

  it('does not import posthog when analytics is declined', async () => {
    window.localStorage.setItem(CONSENT_KEY, 'declined')
    const analytics = await importPosthogModule()

    analytics.declineAnalyticsConsent()
    analytics.trackPageview()
    await new Promise((resolve) => setTimeout(resolve, 0))

    expect(analytics.analyticsEnabled).toBe(false)
    expect(posthogMock.imports).toBe(0)
    expect(posthogMock.init).not.toHaveBeenCalled()
    expect(posthogMock.capture).not.toHaveBeenCalled()
  })
})
