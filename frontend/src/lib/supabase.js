import { createClient } from '@supabase/supabase-js'

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY

// In the browser the vars are required, so fail fast to surface misconfiguration.
if (typeof window !== 'undefined' && (!supabaseUrl || !supabaseAnonKey)) {
  throw new Error('Missing Supabase environment variables. Check your .env file.')
}

// Construct the client lazily. It is only ever used client-side (auth lives in
// effects/handlers), so deferring creation keeps static prerendering from
// instantiating Supabase at all — which otherwise fails on Node < 22, where
// its realtime client has no native WebSocket to construct.
let client = null
function getClient() {
  if (!client) {
    client = createClient(
      supabaseUrl || 'https://placeholder.supabase.co',
      supabaseAnonKey || 'placeholder-anon-key',
    )
  }
  return client
}

export const supabase = new Proxy(
  {},
  {
    get(_target, prop) {
      const value = getClient()[prop]
      return typeof value === 'function' ? value.bind(getClient()) : value
    },
  },
)
