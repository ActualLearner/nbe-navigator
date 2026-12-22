import { useState } from 'react'
import { api, getErrorMessage } from '../lib/api'
import { useAuth } from './useAuth'
import { useSignIn } from './useSignIn'

/**
 * Save a document, or take it off the saved list. The change shows at once, and
 * is taken back if it fails.
 * @param {{ id: number, saved_by_current_user?: boolean }} doc
 * @param {(changes: { saved_by_current_user: boolean }) => void} onChange
 * @param {() => void} [onSaved] called when the server has it
 */
export function useSaveDocument(doc, onChange, onSaved) {
  const { user } = useAuth()
  const signIn = useSignIn()
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function toggle() {
    if (!user) return signIn()
    const saved = !doc.saved_by_current_user
    setSaving(true)
    setError('')
    onChange({ saved_by_current_user: saved })
    try {
      await (saved ? api.documents.save(doc.id) : api.documents.unsave(doc.id))
      onSaved?.()
    } catch (err) {
      onChange({ saved_by_current_user: !saved })
      setError(getErrorMessage(err, 'Could not update saved document.'))
    } finally {
      setSaving(false)
    }
  }

  return { saving, error, toggle }
}
