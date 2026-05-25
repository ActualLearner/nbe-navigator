import { supabase } from './supabase'

const BASE = import.meta.env.VITE_API_URL

function isJsonContentType(contentType) {
  return contentType.includes('application/json') || contentType.includes('+json')
}

function htmlToText(html) {
  if (typeof document === 'undefined') return html
  const parser = new DOMParser()
  const parsed = parser.parseFromString(html, 'text/html')
  const text = parsed.body?.textContent?.trim() || ''
  return text || html
}

async function readResponseBody(res) {
  if (res.status === 204) return null

  const contentType = (res.headers.get('content-type') || '').toLowerCase()

  if (isJsonContentType(contentType)) {
    try {
      return await res.json()
    } catch {
      // Fall through to text parsing below if the body is malformed JSON.
    }
  }

  const text = await res.text()
  if (!text) return null

  if (contentType.includes('text/html') || text.trim().startsWith('<')) {
    return {
      detail: text,
      user_message: 'The server had trouble processing that request. Please try again.',
      raw: htmlToText(text),
    }
  }

  return {
    detail: text,
    user_message: text,
  }
}

function buildRequestError(status, payload) {
  if (payload && typeof payload === 'object') {
    return new Error(payload.user_message || payload.detail || `Request failed: ${status}`)
  }

  return new Error(String(payload || `Request failed: ${status}`))
}

async function getToken() {
  const { data: { session } } = await supabase.auth.getSession()
  if (!session) throw new Error('Not authenticated')
  return session.access_token
}

async function request(path, options = {}) {
  const token = await getToken()
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
      ...(options.headers || {}),
    },
  })
  const data = await readResponseBody(res)
  if (!res.ok) {
    const error = buildRequestError(res.status, data)
    error.status = res.status
    error.response = data
    throw error
  }
  return data
}

async function streamRequest(path, options = {}, onEvent) {
  const token = await getToken()
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
      ...(options.headers || {}),
    },
  })

  if (!res.ok) {
    let detail = `Request failed: ${res.status}`
    try {
      const data = await readResponseBody(res)
      detail = data.user_message || data.detail || detail
    } catch {
      // Streaming errors may not be JSON.
    }
    const error = new Error(detail)
    error.status = res.status
    throw error
  }

  if (!res.body) throw new Error('Streaming is not supported by this browser.')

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
      if (payload.error) {
        const error = new Error(payload.user_message || payload.error)
        throw error
      }
      onEvent?.(payload)
      if (payload.done) return payload
    }

    if (done) break
  }

  const error = new Error('Stream ended before the response completed.')
  throw error
}

// Sessions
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
    ask: (sessionId, content, onToken) =>
      streamRequest(`/api/sessions/${sessionId}/messages/ask/`, {
        method: 'POST',
        body: JSON.stringify({ content }),
      }, payload => {
        if (payload.token) onToken?.(payload.token)
      }),
    delete: (sessionId, messageId) =>
      request(`/api/sessions/${sessionId}/messages/${messageId}/`, { method: 'DELETE' }),
  },
  documents: {
    list: (params = {}) => {
      const qs = new URLSearchParams()
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined && value !== null && value !== '') qs.set(key, value)
      })
      const query = qs.toString()
      return request(`/api/documents/${query ? `?${query}` : ''}`)
    },
    get: (id, { includeMarkdown = false } = {}) =>
      request(`/api/documents/${id}/${includeMarkdown ? '?include_markdown=true' : ''}`),
  },
}
