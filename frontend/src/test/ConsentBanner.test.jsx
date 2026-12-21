import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/lib/posthog', () => ({
  analyticsConfigured: true,
  analyticsConsent: () => null,
  grantAnalyticsConsent: vi.fn(),
  declineAnalyticsConsent: vi.fn(),
}))

const { default: ConsentBanner } = await import('../components/ConsentBanner')

function shellHeightRule() {
  return [...document.querySelectorAll('style')].map((el) => el.textContent).find((text) => text.includes('.h-dvh'))
}

describe('ConsentBanner', () => {
  beforeEach(() => {
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ height: 120 })
  })
  afterEach(() => vi.restoreAllMocks())

  it('shortens the page shells by its own height while it is open', async () => {
    render(<MemoryRouter><ConsentBanner /></MemoryRouter>)

    await screen.findByRole('dialog', { name: 'Analytics consent' })
    expect(shellHeightRule()).toBe('.h-dvh { height: calc(100dvh - 120px); }')

    fireEvent.click(screen.getByRole('button', { name: 'Decline' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(shellHeightRule()).toBeUndefined()
  })
})
