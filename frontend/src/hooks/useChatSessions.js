import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { getErrorMessage } from '../lib/errors'
import { useAuth } from './useAuth'
import { toast } from '../lib/toast'

/** The reader's chats, newest first. Opening the page makes a visitor a guest. */
export function useChatSessions() {
  const { user, loading: authLoading, ensureSession } = useAuth()
  const userId = user?.id
  const [sessions, setSessions] = useState(/** @type {any[] | null} */ (null))

  useEffect(() => {
    if (authLoading || userId) return
    ensureSession().then(ready => { if (!ready) setSessions([]) })
  }, [authLoading, userId, ensureSession])

  useEffect(() => {
    if (!userId) return undefined
    let alive = true
    setSessions(null)
    api.sessions.list()
      .then(data => (Array.isArray(data) ? data : data.results || []))
      .catch(error => { console.error(error); return [] })
      .then(listed => {
        // A first question can start a chat before the list arrives.
        if (alive) setSessions(prev => [...(prev || []).filter(({ id }) => !listed.some(item => item.id === id)), ...listed])
      })
    return () => { alive = false }
  }, [userId])

  const patch = (id, changes) => setSessions(prev => (prev || []).map(item => item.id === id ? { ...item, ...changes } : item))

  return {
    sessions: sessions || [],
    loading: sessions === null,
    add: session => setSessions(prev => [session, ...(prev || [])]),
    setName: (id, name) => patch(id, { name }),
    async rename(id, name) {
      const before = sessions?.find(item => item.id === id)?.name
      patch(id, { name })
      try {
        await api.sessions.update(id, { name })
      } catch (error) {
        patch(id, { name: before })
        toast.error(getErrorMessage(error, 'The chat could not be renamed.'))
      }
    },
    /** @returns {Promise<boolean>} whether it is gone */
    async remove(id) {
      try {
        await api.sessions.delete(id)
      } catch (error) {
        toast.error(getErrorMessage(error, 'The chat could not be deleted.'))
        return false
      }
      setSessions(prev => (prev || []).filter(item => item.id !== id))
      return true
    },
  }
}
