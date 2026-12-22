import { useState } from 'react'
import { Bell, BellRing } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { toast } from '../../lib/toast'
import { api, getErrorMessage } from '../../lib/api'
import { useSignIn } from '../../hooks/useSignIn'

/**
 * Follow a law: an email when a later law replaces or amends it.
 * `followId` is the reader's entry, or null when they don't follow it.
 */
export default function FollowButton({ documentId, followId, user, onChange }) {
  const signIn = useSignIn()
  const [busy, setBusy] = useState(false)
  const following = Boolean(followId)

  async function toggle() {
    if (!user) return signIn()
    setBusy(true)
    try {
      if (following) {
        await api.alerts.unwatch(followId)
        onChange(null)
      } else {
        const entry = await api.alerts.watch(documentId)
        onChange(entry.id)
        toast.success("You'll get an email when a later law changes this one.")
      }
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not update what you follow.'))
    } finally {
      setBusy(false)
    }
  }

  const Icon = following ? BellRing : Bell
  return (
    <Button variant="secondary" onClick={toggle} disabled={busy} aria-pressed={following}>
      <Icon aria-hidden="true" />
      {following ? 'Following' : 'Follow changes'}
    </Button>
  )
}
