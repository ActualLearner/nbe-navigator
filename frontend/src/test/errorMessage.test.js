import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../lib/auth', () => ({ auth: { getSession: vi.fn(async () => ({ data: { session: null } })) } }))

const { api } = await import('../lib/api')
const { apiError, getErrorMessage, shownError } = await import('../lib/errors')
const { __resetAuthForTests, auth: realAuth } = await vi.importActual('../lib/auth')

// What a suspended third-party service said to visitors before (#242).
const UPSTREAM = 'Service for this project is restricted due to the following violations: exceed_egress_quota.'

function respond(body, { status, type }) {
  return new Response(body, { status, headers: type ? { 'Content-Type': type } : {} })
}

describe('getErrorMessage', () => {
  it.each(['Failed to fetch', 'NetworkError when attempting to fetch resource.', 'Load failed'])(
    'turns the browser network error "%s" into plain language',
    (raw) => {
      expect(getErrorMessage(new TypeError(raw), 'fallback')).toBe(
        'We couldn’t reach Birr AI. Check your connection and try again.'
      )
    }
  )

  it('shows the message the API wrote for people', () => {
    const error = apiError(429, { code: 'rate_limited_daily', user_message: 'You’ve used today’s 50 answers.' })
    expect(getErrorMessage(error, 'fallback')).toBe('You’ve used today’s 50 answers.')
    expect(error.code).toBe('rate_limited_daily')
  })

  it('shows a form’s own check', () => {
    expect(getErrorMessage(shownError('Passwords do not match.'), 'fallback')).toBe('Passwords do not match.')
  })

  it.each([
    ['a thrown error’s text', new Error(UPSTREAM)],
    ['a JavaScript exception', new TypeError("Cannot read properties of undefined (reading 'map')")],
    ['an API body without a user message', apiError(402, { message: UPSTREAM, detail: UPSTREAM })],
    ['an API response with no body', apiError(502, null)],
    ['nothing at all', undefined],
  ])('never shows %s', (_, error) => {
    expect(getErrorMessage(error, 'Could not load documents.')).toBe('Could not load documents.')
  })
})

describe('API responses', () => {
  let fetchMock
  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })
  afterEach(() => vi.unstubAllGlobals())

  async function failure(call) {
    try {
      await call()
    } catch (error) {
      return error
    }
    throw new Error('expected the call to fail')
  }

  it.each([
    ['plain text', UPSTREAM, 'text/plain'],
    ['an HTML error page', `<html><body><h1>${UPSTREAM}</h1></body></html>`, 'text/html'],
    ['JSON without a user message', JSON.stringify({ message: UPSTREAM }), 'application/json'],
  ])('a failure answered with %s shows the page’s fallback', async (_, body, type) => {
    fetchMock.mockResolvedValue(respond(body, { status: 503, type }))
    const error = await failure(() => api.documents.list())
    expect(error.status).toBe(503)
    expect(getErrorMessage(error, 'Could not load documents.')).toBe('Could not load documents.')
  })

  it('a failure the API explains shows its explanation', async () => {
    fetchMock.mockResolvedValue(respond(JSON.stringify({ detail: 'Not found.', user_message: 'We could not find that item.' }), { status: 404, type: 'application/json' }))
    const error = await failure(() => api.documents.list())
    expect(getErrorMessage(error, 'fallback')).toBe('We could not find that item.')
  })
})

describe('sign-in responses', () => {
  let fetchMock
  beforeEach(() => {
    __resetAuthForTests()
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })
  afterEach(() => vi.unstubAllGlobals())

  it('an upstream failure during sign-in shows a plain message, not the upstream text', async () => {
    fetchMock.mockResolvedValue(respond(JSON.stringify({ message: UPSTREAM }), { status: 402, type: 'application/json' }))
    const { error } = await realAuth.requestCode('reader@example.com')
    expect(getErrorMessage(error, 'We could not complete that request. Please try again.'))
      .toBe('We could not complete that request. Please try again.')
  })

  it('a sign-in error the API explains is shown', async () => {
    fetchMock.mockResolvedValue(respond(JSON.stringify({ code: 'invalid_code', user_message: 'That code has expired. Request a new one.' }), { status: 400, type: 'application/json' }))
    const { error } = await realAuth.verifyCode('reader@example.com', '123456')
    expect(error.code).toBe('invalid_code')
    expect(getErrorMessage(error, 'fallback')).toBe('That code has expired. Request a new one.')
  })
})
