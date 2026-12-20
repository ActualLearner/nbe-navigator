import { describe, expect, it, vi } from 'vitest'

vi.mock('../lib/supabase', () => ({ supabase: { auth: { getSession: vi.fn() } } }))

const { getErrorMessage } = await import('../lib/api')

describe('getErrorMessage', () => {
  it.each(['Failed to fetch', 'NetworkError when attempting to fetch resource.', 'Load failed'])(
    'turns the browser network error "%s" into plain language',
    (raw) => {
      expect(getErrorMessage(new TypeError(raw), 'fallback')).toBe(
        'We couldn’t reach Birr AI. Check your connection and try again.'
      )
    }
  )

  it('keeps the server-provided user message', () => {
    const error = new Error('HTTP 429')
    error.userMessage = 'You have reached today’s limit.'
    expect(getErrorMessage(error, 'fallback')).toBe('You have reached today’s limit.')
  })

  it('uses the fallback when nothing better is known', () => {
    expect(getErrorMessage(undefined, 'Could not load documents.')).toBe('Could not load documents.')
  })
})
