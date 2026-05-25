import { supabase } from './supabase'

const BASE = import.meta.env.VITE_API_URL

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
  if (res.status === 204) return null
  const data = await res.json()
  if (!res.ok) {
    const error = new Error(data.user_message || data.detail || `Request failed: ${res.status}`)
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
      const data = await res.json()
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
}
