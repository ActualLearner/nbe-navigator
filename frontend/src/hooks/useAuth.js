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
  provisioning: null,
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

function subscribe(listener) {
  initStore()
  store.listeners.add(listener)
  return () => { store.listeners.delete(listener) }
}

const signOut = () => auth.signOut()

/**
 * The default identity is a guest session issued by the backend: anyone can
 * chat without an account, and nothing in the UI reveals guest-ness. /chat
 * asks for it on opening and again before a question, and both share one
 * request, so a visitor never becomes two guests.
 * @returns {Promise<boolean>} whether there is a session to work with
 */
function ensureSession() {
  if (store.user) return Promise.resolve(true)
  store.provisioning ||= auth.signInAsGuest()
    .then(({ data, error }) => {
      if (error) {
        console.error('Guest session provisioning failed:', error)
        return false
      }
      store.user = data?.user ?? null
      publish()
      return Boolean(store.user)
    })
    .finally(() => { store.provisioning = null })
  return store.provisioning
}

export function useAuth() {
  const [, forceRender] = useState(0)
  useEffect(() => subscribe(() => forceRender(n => n + 1)), [])

  // Guests are authenticated (they pass PrivateRoute) but have no account yet.
  return {
    user: store.user,
    loading: store.loading,
    isGuest: Boolean(store.user?.is_guest),
    signOut,
    ensureSession,
  }
}
