import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { __resetAuthForTests, auth } from '../lib/auth'

const KEY = 'birr.session'

function payload(n, extra = {}) {
  return {
    access_token: `access-${n}`,
    refresh_token: `refresh-${n}`,
    expires_in: 900,
    user: { id: `u${n}`, email: '', is_guest: true, has_password: false },
    ...extra,
  }
}

function reply(status, body) {
  return Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) })
}

function store(session) {
  window.localStorage.setItem(KEY, JSON.stringify(session))
}

describe('auth client', () => {
  let fetchMock

  beforeEach(() => {
    window.localStorage.clear()
    __resetAuthForTests()
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => vi.unstubAllGlobals())

  it('starts a guest session and persists it for other tabs', async () => {
    fetchMock.mockReturnValueOnce(reply(201, payload(1)))
    const { data } = await auth.signInAsGuest()
    expect(data.user.is_guest).toBe(true)
    expect(JSON.parse(window.localStorage.getItem(KEY)).refresh_token).toBe('refresh-1')
  })

  it('refreshes an expiring token once, even for parallel callers', async () => {
    store({ ...payload(1), expires_at: Date.now() + 1000 })
    fetchMock.mockReturnValueOnce(reply(200, payload(2)))
    const [a, b] = await Promise.all([auth.getSession(), auth.getSession()])
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ refresh_token: 'refresh-1' })
    expect(a.data.session.access_token).toBe('access-2')
    expect(b.data.session.access_token).toBe('access-2')
  })

  it('adopts the pair another tab stored when it lost the refresh race', async () => {
    store({ ...payload(1), expires_at: Date.now() + 1000 })
    fetchMock.mockImplementationOnce(() => {
      store({ ...payload(3), expires_at: Date.now() + 900_000 }) // the other tab won
      return reply(401, { code: 'invalid_refresh' })
    })
    const { data } = await auth.getSession()
    expect(data.session?.access_token).toBe('access-3')
  })

  it('signs out when the refresh token is rejected outright', async () => {
    store({ ...payload(1), expires_at: Date.now() + 1000 })
    fetchMock.mockReturnValueOnce(reply(401, { code: 'invalid_refresh' }))
    const events = []
    auth.onAuthStateChange((event) => events.push(event))
    const { data } = await auth.getSession()
    expect(data.session).toBeNull()
    expect(events).toContain('SIGNED_OUT')
    expect(window.localStorage.getItem(KEY)).toBeNull()
  })

  it('keeps the session when offline instead of signing out', async () => {
    store({ ...payload(1), expires_at: Date.now() + 1000 })
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    const { data } = await auth.getSession()
    expect(data.session.refresh_token).toBe('refresh-1')
  })

  it("sends the guest's token when signing in so their chats move over", async () => {
    store({ ...payload(1), expires_at: Date.now() + 900_000 })
    fetchMock.mockReturnValueOnce(
      reply(200, payload(2, { user: { id: 'acct', email: 'a@example.com', is_guest: false } })),
    )
    const { data } = await auth.verifyCode('a@example.com', '123456')
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toMatch(/\/api\/auth\/code\/verify\/$/)
    expect(init.headers.Authorization).toBe('Bearer access-1')
    expect(data.user.is_guest).toBe(false)
  })

  it('returns the message the server wrote for people', async () => {
    // users/auth_views.py _error()
    fetchMock.mockReturnValueOnce(reply(400, { detail: 'That code is incorrect.', user_message: 'That code is incorrect.', code: 'invalid_code' }))
    const { error } = await auth.verifyCode('a@example.com', '000000')
    expect(error.userMessage).toBe('That code is incorrect.')
    expect(error.code).toBe('invalid_code')
  })

  it('signs out locally even if the server is unreachable', async () => {
    store({ ...payload(1), expires_at: Date.now() + 900_000 })
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    await auth.signOut()
    const { data } = await auth.getSession()
    expect(data.session).toBeNull()
  })
})
