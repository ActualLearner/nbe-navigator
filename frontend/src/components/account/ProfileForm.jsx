import { useState } from 'react'
import { cn } from '@/lib/utils'
import { toast } from '@/lib/toast'
import { useSubmit } from '../../hooks/useSubmit'
import { api, getErrorMessage } from '../../lib/api'
import { auth } from '../../lib/auth'
import Field from '../Field'
import SubmitButton from '../SubmitButton'

const TEXTS = [
  { id: 'full_name', label: 'Full name', placeholder: 'Your name', maxLength: 160, autoComplete: 'name' },
  { id: 'organization', label: 'Organization', placeholder: 'Company, institution, or team', maxLength: 160, autoComplete: 'organization' },
  { id: 'role', label: 'Role', placeholder: 'Founder, compliance, engineering…', maxLength: 120, autoComplete: 'organization-title' },
]
const HOMES = [{ value: 'chat', label: 'Chat' }, { value: 'documents', label: 'Documents' }]

export default function ProfileForm({ account }) {
  const [profile, setProfile] = useState(() => ({
    full_name: account.full_name || '',
    organization: account.organization || '',
    role: account.role || '',
    preferred_home: account.preferred_home || 'chat',
  }))
  const change = changes => setProfile(prev => ({ ...prev, ...changes }))

  const { busy, submit } = useSubmit(async () => {
    await api.account.update(profile)
    toast.success('Profile saved.')
    // The session carries the name in the top bar and the page to start on.
    await auth.getSession({ forceRefresh: true })
  }, error => toast.error(getErrorMessage(error, 'Could not save your profile.')))

  return (
    <form onSubmit={submit} className="space-y-4">
      {TEXTS.map(text => (
        <Field key={text.id} {...text} value={profile[text.id]} onChange={event => change({ [text.id]: event.target.value })} />
      ))}
      <fieldset>
        <legend className="mb-2 text-sm leading-none">Start on</legend>
        <div className="flex gap-1 rounded-xl bg-secondary p-1">
          {HOMES.map(({ value, label }) => {
            const chosen = profile.preferred_home === value
            return (
              <label
                key={value}
                className={cn(
                  'flex-1 cursor-pointer rounded-lg px-3 py-2 text-center text-sm transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring',
                  chosen ? 'bg-card text-primary' : 'text-muted-foreground hover:text-foreground',
                )}
              >
                <input type="radio" name="preferred_home" value={value} checked={chosen} onChange={() => change({ preferred_home: value })} className="sr-only" />
                {label}
              </label>
            )
          })}
        </div>
        <p className="mt-2 text-xs text-muted-foreground">The page that opens after you sign in.</p>
      </fieldset>
      <SubmitButton busy={busy}>Save changes</SubmitButton>
    </form>
  )
}
