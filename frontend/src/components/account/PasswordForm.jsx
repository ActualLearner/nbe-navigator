import { useState } from 'react'
import { toast } from '@/lib/toast'
import { checkNewPassword, MIN_PASSWORD, useSubmit } from '../../hooks/useSubmit'
import { auth } from '../../lib/auth'
import { getErrorMessage } from '../../lib/errors'
import CodeInput from '../CodeInput'
import Field from '../Field'
import SubmitButton from '../SubmitButton'

const EMPTY = { current: '', code: '', password: '', repeated: '' }

/**
 * Changing a password takes the current one. A first password takes an emailed code,
 * so that a borrowed session can't lock the owner out.
 */
export default function PasswordForm({ email, hasPassword, onSet }) {
  const [codeSent, setCodeSent] = useState(false)
  const [values, setValues] = useState(EMPTY)
  const field = (name, id) => ({ id, value: values[name], onChange: event => setValues(prev => ({ ...prev, [name]: event.target.value })) })

  const { busy, submit } = useSubmit(async () => {
    if (!hasPassword && !codeSent) {
      const result = await auth.forgotPassword(email)
      if (!result.error) setCodeSent(true)
      return result
    }
    const { current, code, password, repeated } = values
    checkNewPassword(password, repeated)
    const result = hasPassword
      ? await auth.changePassword({ currentPassword: current, password })
      : await auth.resetPassword({ email, code, password })
    if (!result.error) {
      setValues(EMPTY)
      setCodeSent(false)
      onSet()
      toast.success(hasPassword ? 'Password updated. Other devices were signed out.' : 'Password set.')
    }
    return result
  }, error => toast.error(getErrorMessage(error, 'Could not update your password.')))

  if (!hasPassword && !codeSent) {
    return (
      <form onSubmit={submit} className="space-y-3">
        <p className="text-sm text-muted-foreground">You sign in with emailed codes. Add a password to also sign in with one.</p>
        <SubmitButton variant="secondary" busy={busy}>Add a password</SubmitButton>
      </form>
    )
  }
  return (
    <form onSubmit={submit} className="space-y-3">
      {hasPassword
        ? <Field label="Current password" type="password" autoComplete="current-password" required {...field('current', 'current_password')} />
        : <Field id="password_code" label={`Code sent to ${email}`}><CodeInput id="password_code" value={values.code} onChange={code => setValues(prev => ({ ...prev, code }))} autoFocus /></Field>}
      <Field label="New password" type="password" autoComplete="new-password" placeholder={`At least ${MIN_PASSWORD} characters`} minLength={MIN_PASSWORD} required {...field('password', 'new_password')} />
      <Field label="Repeat new password" type="password" autoComplete="new-password" required {...field('repeated', 'repeated_password')} />
      <SubmitButton variant="secondary" busy={busy}>{hasPassword ? 'Update password' : 'Set password'}</SubmitButton>
    </form>
  )
}
