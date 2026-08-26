import { useEffect, useState } from 'react'
import { supabase } from '../lib/supabase'

/*
  Shared auth store. A single Supabase session lookup + auth subscription feed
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

  supabase.auth.getSession()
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
  supabase.auth.onAuthStateChange((_event, session) => {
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
    return () => store.listeners.delete(listener)
  }, [])

  const signOut = () => supabase.auth.signOut()
  const signInAsGuest = () => supabase.auth.signInAnonymously()

  // Supabase marks anonymous sessions on the user object; guests are
  // authenticated (they pass PrivateRoute) but have no email/account yet.
  return {
    user: store.user,
    loading: store.loading,
    isGuest: Boolean(store.user?.is_anonymous),
    signOut,
    signInAsGuest,
  }
}
