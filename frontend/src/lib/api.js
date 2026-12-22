import { auth } from './auth'
import { apiError, shownError } from './errors'

export { getErrorMessage } from './errors'

const BASE = import.meta.env.VITE_API_URL

function isJsonContentType(contentType) {
  return contentType.includes('application/json') || contentType.includes('+json')
}

// Parsed JSON body of a response, or null. Non-JSON bodies (a proxy's HTML
// error page, plain text from an upstream service) are never shown, so they
// aren't kept.
async function readResponseBody(res) {
  if (res.status === 204) return null
  const contentType = (res.headers.get('content-type') || '').toLowerCase()
  if (!isJsonContentType(contentType)) return null
  try {
    return await res.json()
  } catch {
    return null
  }
}

async function getToken({ forceRefresh = false } = {}) {
  const { data: { session } } = await auth.getSession({ forceRefresh })
  if (!session) throw new Error('Not authenticated')
  return session.access_token
}

// Returns the access token if a session exists, otherwise null — never throws.
// Used for public endpoints so anonymous visitors can read while logged-in
// users still get their per-user fields (e.g. saved_by_current_user).
async function getOptionalToken() {
  try {
    const { data: { session } } = await auth.getSession()
    return session?.access_token ?? null
  } catch {
    return null
  }
}

async function publicRequest(path, options = {}) {
  const token = await getOptionalToken()
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  })
  const data = await readResponseBody(res)
  if (!res.ok) {
    throw apiError(res.status, data)
  }
  return data
}

async function request(path, options = {}) {
  const send = (token) => fetch(`${BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
      ...options.headers,
    },
  })
  let res = await send(await getToken())
  // The access token can expire between the freshness check and the server
  // (clock skew, a sleeping laptop): refresh once and retry.
  if (res.status === 401) res = await send(await getToken({ forceRefresh: true }))
  const data = await readResponseBody(res)
  if (!res.ok) {
    throw apiError(res.status, data)
  }
  return data
}

async function streamRequest(path, options = {}, onEvent) {
  const send = (token) => fetch(`${BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
      ...options.headers,
    },
  })
  let res = await send(await getToken())
  if (res.status === 401) res = await send(await getToken({ forceRefresh: true }))

  if (!res.ok) throw apiError(res.status, await readResponseBody(res))

  if (!res.body) throw shownError('This browser can’t receive answers. Please update it and try again.')

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done })

    const events = buffer.split('\n\n')
    buffer = events.pop() || ''

    for (const event of events) {
      const data = event
        .split('\n')
        .filter(line => line.startsWith('data: '))
        .map(line => line.slice(6))
        .join('\n')

      if (!data) continue

      const payload = JSON.parse(data)
      if (payload.error) throw apiError(res.status, payload)
      onEvent?.(payload)
      if (payload.done) return payload
    }

    if (done) break
  }

  throw new Error('Stream ended before the response completed.')
}

function withQuery(basePath, params = {}) {
  const qs = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') qs.set(key, value)
  })
  const query = qs.toString()
  return `${basePath}${query ? `?${query}` : ''}`
}

export const api = {
  sessions: {
    list: () => request('/api/sessions/'),
    create: () => request('/api/sessions/', { method: 'POST' }),
    get: (id) => request(`/api/sessions/${id}/`),
    update: (id, data) => request(`/api/sessions/${id}/`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    }),
    delete: (id) => request(`/api/sessions/${id}/`, { method: 'DELETE' }),
  },
  messages: {
    list: (sessionId) => request(`/api/sessions/${sessionId}/messages/`),
    // documentIds (optional) scopes the question to specific documents — used
    // by the document-detail "ask about this document" flow.
    // onRestart: a model broke off and the next one starts the answer over.
    ask: (sessionId, content, onToken, { documentIds = [], onRestart = undefined } = {}) =>
      streamRequest(`/api/sessions/${sessionId}/messages/ask/`, {
        method: 'POST',
        body: JSON.stringify({
          content,
          ...(documentIds?.length ? { document_ids: documentIds } : {}),
        }),
      }, payload => {
        if (payload.restart) onRestart?.()
        if (payload.token) onToken?.(payload.token)
      }),
    delete: (sessionId, messageId) =>
      request(`/api/sessions/${sessionId}/messages/${messageId}/`, { method: 'DELETE' }),
    // value is 'up', 'down', or null (null clears stored feedback).
    feedback: (sessionId, messageId, value) =>
      request(`/api/sessions/${sessionId}/messages/${messageId}/feedback/`, {
        method: 'POST',
        body: JSON.stringify({ feedback: value }),
      }),
  },
  account: {
    get: () => request('/api/account/'),
    update: (data) => request('/api/account/', {
      method: 'PATCH',
      body: JSON.stringify(data),
    }),
  },
  documents: {
    // Public reads (anonymous-friendly); saving still requires auth.
    list: (params = {}) => publicRequest(withQuery('/api/documents/', params)),
    status: () => publicRequest('/api/documents/status/'),
    saved: (params = {}) => request(withQuery('/api/documents/saved/', params)),
    get: (id, { includeMarkdown = false } = {}) =>
      publicRequest(withQuery(`/api/documents/${id}/`, { include_markdown: includeMarkdown ? 'true' : '' })),
    save: (id) => request(`/api/documents/${id}/save/`, { method: 'POST' }),
    unsave: (id) => request(`/api/documents/${id}/save/`, { method: 'DELETE' }),
    // Categories grouped by source (#76) — powers the grouped filter rail.
    categoriesGrouped: () => publicRequest('/api/documents/categories/'),
  },
  sources: {
    list: () => publicRequest('/api/sources/'),
  },
  alerts: {
    subscriptions: () => request('/api/alerts/subscriptions/'),
    // source: slug string for one source, or null for all sources.
    subscribe: (source) => request('/api/alerts/subscriptions/', {
      method: 'POST',
      body: JSON.stringify({ source }),
    }),
    unsubscribe: (id) => request(`/api/alerts/subscriptions/${id}/`, { method: 'DELETE' }),
    // Watchlist (#188)
    watchlist: () => request('/api/alerts/watchlist/'),
    watch: (documentId) => request('/api/alerts/watchlist/', {
      method: 'POST',
      body: JSON.stringify({ document_id: documentId }),
    }),
    unwatch: (id) => request(`/api/alerts/watchlist/${id}/`, { method: 'DELETE' }),
    // In-App Inbox (#188)
    inbox: (params = {}) => request(withQuery('/api/alerts/inbox/', params)),
    markRead: (id, unread = false) => request(`/api/alerts/inbox/${id}/read/`, {
      method: 'PATCH',
      body: JSON.stringify({ unread }),
    }),
    markAllRead: () => request('/api/alerts/inbox/mark-all-read/', {
      method: 'POST',
    }),
  },
}
