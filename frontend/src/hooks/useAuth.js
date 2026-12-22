import { useEffect, useState } from 'react'
import { auth } from '../lib/auth'

/*
  Shared auth store. A single session lookup + auth subscription feed
  every useAuth() consumer, so navigating between pages never re-resolves the
  session from scratch — which used to flash the signed-out navbar for a frame
  on each route change.
*/
const store = {
  user: null,
  loading: true,
  initialized: false,
  listeners: new Set(),
}

function publish() {
  store.listeners.forEach((listener) => listener())
}

function initStore() {
  if (store.initialized || typeof window === 'undefined') return
  store.initialized = true

  auth.getSession()
    .then(({ data: { session } }) => {
      store.user = session?.user ?? null
    })
    .catch((error) => {
      console.error(error)
      store.user = null
    })
    .finally(() => {
      store.loading = false
      publish()
    })

  // Deliberately never unsubscribed: one app-lifetime listener.
  auth.onAuthStateChange((_event, session) => {
    store.user = session?.user ?? null
    store.loading = false
    publish()
  })
}

export function useAuth() {
  const [, forceRender] = useState(0)

  useEffect(() => {
    initStore()
    const listener = () => forceRender((n) => n + 1)
    store.listeners.add(listener)
    return () => { store.listeners.delete(listener) }
  }, [])

  const signOut = () => auth.signOut()
  const signInAsGuest = () => auth.signInAsGuest()

  // The default identity is a guest session issued by the backend: anyone can
  // chat without an account, and nothing in the UI reveals guest-ness.
  // ensureSession() is the lazy provisioning point — called by /chat on mount
  // or before the first ask.
  const ensureSession = async () => {
    if (store.user) return true
    const { data, error } = await auth.signInAsGuest()
    if (error) {
      console.error('Guest session provisioning failed:', error)
      return false
    }
    store.user = data?.user ?? null
    publish()
    return Boolean(store.user)
  }

  // Guests are authenticated (they pass PrivateRoute) but have no account yet.
  return {
    user: store.user,
    loading: store.loading,
    isGuest: Boolean(store.user?.is_guest),
    signOut,
    signInAsGuest,
    ensureSession,
  }
}
