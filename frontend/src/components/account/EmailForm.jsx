import { useState } from 'react'
import { toast } from '@/lib/toast'
import { useSubmit } from '../../hooks/useSubmit'
import { auth } from '../../lib/auth'
import { getErrorMessage } from '../../lib/errors'
import CodeInput from '../CodeInput'
import Field from '../Field'
import SubmitButton from '../SubmitButton'

/** A new address counts once its owner enters the code sent to it. */
export default function EmailForm({ email, onChanged }) {
  const [wanted, setWanted] = useState(email)
  const [sentTo, setSentTo] = useState('')
  const [code, setCode] = useState('')
  const address = wanted.trim().toLowerCase()

  const { busy, submit } = useSubmit(async () => {
    if (!sentTo) {
      const result = await auth.requestEmailChange(address)
      if (!result.error) setSentTo(address)
      return result
    }
    const result = await auth.confirmEmailChange(sentTo, code)
    if (!result.error) {
      onChanged(result.data.user.email)
      setWanted(result.data.user.email)
      setSentTo('')
      setCode('')
      toast.success('Email updated.')
    }
    return result
  }, error => toast.error(getErrorMessage(error, 'Could not update your email.')))

  return (
    <form onSubmit={submit} className="space-y-3">
      <Field
        id="email"
        label="Email address"
        type="email"
        autoComplete="email"
        required
        value={wanted}
        onChange={event => { setWanted(event.target.value); setSentTo(''); setCode('') }}
        hint={sentTo ? `Enter the code we sent to ${sentTo}.` : 'Changing your email sends a 6-digit code to the new address.'}
      />
      {sentTo && <Field id="email_code" label="Code"><CodeInput id="email_code" value={code} onChange={setCode} autoFocus /></Field>}
      <SubmitButton variant="secondary" busy={busy} disabled={!sentTo && address === email}>
        {sentTo ? 'Confirm new email' : 'Send code'}
      </SubmitButton>
    </form>
  )
}
