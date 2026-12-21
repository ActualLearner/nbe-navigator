/*
  Birr AI sign-in client: talks to the backend's /api/auth/ endpoints.

  The session ({ access_token, refresh_token, expires_at, user }) lives in
  localStorage so it survives reloads and is shared by tabs. Access tokens
  last 15 minutes; getSession() refreshes one shortly before it expires. Each
  refresh rotates the refresh token, so only one refresh runs at a time per
  tab, and a tab that loses a race adopts the pair the winning tab stored.

  Methods resolve to { data, error } so pages can branch without try/catch.
*/

const BASE = import.meta.env.VITE_API_URL || ''
const STORAGE_KEY = 'birr.session'
const REFRESH_MARGIN_MS = 60_000
const NETWORK_FAILURE = /failed to fetch|networkerror|load failed|network request failed/i

let current = null
let loaded = false
let refreshing = null
const listeners = new Set()

function readStored() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

function writeStored(session) {
  try {
    if (session) window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session))
    else window.localStorage.removeItem(STORAGE_KEY)
  } catch {
    // Private mode or blocked storage: the session still works for this tab.
  }
}

function load() {
  if (loaded || typeof window === 'undefined') return
  loaded = true
  current = readStored()
  window.addEventListener('storage', (event) => {
    if (event.key !== STORAGE_KEY) return
    current = readStored()
    emit(current ? 'TOKEN_REFRESHED' : 'SIGNED_OUT')
  })
}

function emit(event) {
  listeners.forEach((listener) => listener(event, current))
}

function toSession(payload) {
  return {
    access_token: payload.access_token,
    refresh_token: payload.refresh_token,
    expires_at: Date.now() + payload.expires_in * 1000,
    user: payload.user,
  }
}

function setSession(session, event) {
  current = session
  writeStored(session)
  emit(event)
}

function plainError(error) {
  if (error?.name === 'TypeError' && NETWORK_FAILURE.test(error.message || '')) {
    const offline = new Error('We couldn’t reach Birr AI. Check your connection and try again.')
    offline.network = true
    return offline
  }
  return error
}

async function call(path, body, { token } = {}) {
  let res
  try {
    res = await fetch(`${BASE}/api/auth/${path}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(body || {}),
    })
  } catch (error) {
    throw plainError(error)
  }
  const data = res.status === 204 ? null : await res.json().catch(() => null)
  if (!res.ok) {
    const fieldError = data && typeof data === 'object' && !data.detail
      ? Object.values(data).flat()[0]
      : null
    const error = new Error(data?.user_message || data?.detail || fieldError || 'Something went wrong. Please try again.')
    error.status = res.status
    error.code = data?.code
    throw error
  }
  return data
}

async function attempt(work) {
  try {
    return { data: await work(), error: null }
  } catch (error) {
    return { data: null, error }
  }
}

async function refresh() {
  const presented = current?.refresh_token
  if (!presented) return null
  try {
    const payload = await call('refresh/', { refresh_token: presented })
    setSession(toSession(payload), 'TOKEN_REFRESHED')
  } catch (error) {
    if (error.network) return current // offline: keep the session, retry later
    const stored = readStored()
    if (stored && stored.refresh_token !== presented) {
      current = stored // another tab rotated first; use its pair
    } else {
      setSession(null, 'SIGNED_OUT')
    }
  }
  return current
}

// The access token the caller should use, or null when signed out.
async function getSession({ forceRefresh = false } = {}) {
  load()
  if (current && (forceRefresh || current.expires_at - Date.now() < REFRESH_MARGIN_MS)) {
    refreshing = refreshing || refresh().finally(() => { refreshing = null })
    await refreshing
  }
  return { data: { session: current } }
}

function onAuthStateChange(callback) {
  load()
  listeners.add(callback)
  return { data: { subscription: { unsubscribe: () => listeners.delete(callback) } } }
}

// The current token rides along on sign-in calls so a guest's chats follow
// them into the account they sign in to.
function signedIn(payload) {
  setSession(toSession(payload), 'SIGNED_IN')
  return current
}

export const auth = {
  getSession,
  onAuthStateChange,

  signInAsGuest: () => attempt(async () => signedIn(await call('guest/'))),

  requestCode: (email) => attempt(() => call('code/', { email })),

  verifyCode: (email, code) => attempt(async () => {
    const { data: { session } } = await getSession()
    return signedIn(await call('code/verify/', { email, code }, { token: session?.access_token }))
  }),

  signInWithPassword: ({ email, password }) => attempt(async () => {
    const { data: { session } } = await getSession()
    return signedIn(await call('login/', { email, password }, { token: session?.access_token }))
  }),

  forgotPassword: (email) => attempt(() => call('password/forgot/', { email })),

  resetPassword: ({ email, code, password }) => attempt(async () => {
    const { data: { session } } = await getSession()
    return signedIn(await call('password/reset/', { email, code, password }, { token: session?.access_token }))
  }),

  changePassword: ({ currentPassword, password }) => attempt(async () => {
    const { data: { session } } = await getSession()
    const payload = await call(
      'password/change/',
      { current_password: currentPassword, password },
      { token: session?.access_token },
    )
    setSession(toSession(payload), 'USER_UPDATED')
    return current
  }),

  requestEmailChange: (email) => attempt(async () => {
    const { data: { session } } = await getSession()
    return call('email/', { email }, { token: session?.access_token })
  }),

  confirmEmailChange: (email, code) => attempt(async () => {
    const { data: { session } } = await getSession()
    const payload = await call('email/confirm/', { email, code }, { token: session?.access_token })
    setSession(toSession(payload), 'USER_UPDATED')
    return current
  }),

  signOut: async () => {
    load()
    const presented = current?.refresh_token
    setSession(null, 'SIGNED_OUT')
    if (presented) {
      try {
        await call('logout/', { refresh_token: presented })
      } catch {
        // Signed out locally either way; the token expires on its own.
      }
    }
    return { error: null }
  },
}

// Test seam: forget in-memory state so each test starts signed out.
export function __resetAuthForTests() {
  current = null
  loaded = false
  refreshing = null
  listeners.clear()
}
