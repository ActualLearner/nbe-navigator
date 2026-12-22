import { useState } from 'react'
import { shownError } from '../lib/errors'

/**
 * A form's request: busy while `work` runs, and `onError` when it fails. `work` may
 * throw, or resolve to { error } as lib/auth does.
 */
export function useSubmit(work, onError) {
  const [busy, setBusy] = useState(false)
  async function submit(event) {
    event?.preventDefault()
    setBusy(true)
    try {
      const result = await work()
      if (result?.error) throw result.error
    } catch (error) {
      onError(error)
    } finally {
      setBusy(false)
    }
  }
  return { busy, submit }
}

export const MIN_PASSWORD = 8

export function checkNewPassword(password, repeated) {
  if (password.length < MIN_PASSWORD) throw shownError(`Password must be at least ${MIN_PASSWORD} characters.`)
  if (password !== repeated) throw shownError('Passwords do not match.')
}
