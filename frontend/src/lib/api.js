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
  if (!res.ok) throw new Error(data.detail || `Request failed: ${res.status}`)
  return data
}

// Sessions
export const api = {
  sessions: {
    list: () => request('/api/sessions/'),
    create: () => request('/api/sessions/', { method: 'POST' }),
    get: (id) => request(`/api/sessions/${id}/`),
    delete: (id) => request(`/api/sessions/${id}/`, { method: 'DELETE' }),
  },
  messages: {
    list: (sessionId) => request(`/api/sessions/${sessionId}/messages/`),
    ask: (sessionId, content) =>
      request(`/api/sessions/${sessionId}/messages/ask/`, {
        method: 'POST',
        body: JSON.stringify({ content }),
      }),
    delete: (sessionId, messageId) =>
      request(`/api/sessions/${sessionId}/messages/${messageId}/`, { method: 'DELETE' }),
  },
}
