import { useState } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import { ArrowLeft, Eye, EyeOff } from 'lucide-react'
import { Input } from '@/components/ui/input'
import Guilloche from '../components/brand/Guilloche'
import CodeInput from '../components/CodeInput'
import Field from '../components/Field'
import Seo from '../components/Seo'
import SubmitButton from '../components/SubmitButton'
import { useAuth } from '../hooks/useAuth'
import { checkNewPassword, MIN_PASSWORD, useSubmit } from '../hooks/useSubmit'
import { auth } from '../lib/auth'
import { getErrorMessage } from '../lib/errors'

const EMPTY = { email: '', code: '', password: '', repeated: '' }

/*
  Accounts are proven by emailed codes; a password is an optional shortcut.
  `sends` names the step that asks for the emailed code, `sentBy` the one that
  can send another. The other steps sign in.
*/
const STEPS = {
  email: {
    overline: 'Sign in or sign up',
    title: 'Welcome to Birr AI.',
    subtitle: "Enter your email and we'll send you a 6-digit code. New here? The code creates your account.",
    button: 'Email me a code',
    fields: ['email'],
    run: ({ email }) => auth.requestCode(email),
    sends: 'code',
    links: [{ before: 'Set a password on your account?', label: 'Sign in with password', to: 'password' }],
  },
  code: {
    overline: 'Check your email',
    title: 'Enter your code.',
    button: 'Continue',
    fields: ['code'],
    run: ({ email, code }) => auth.verifyCode(email, code),
    sentBy: 'email',
    links: [{ label: 'Use a different email', to: 'email' }],
  },
  password: {
    overline: 'Workspace access',
    title: 'Welcome back.',
    subtitle: 'Sign in with the password you set on your account.',
    button: 'Sign in',
    fields: ['email', 'password'],
    run: ({ email, password }) => auth.signInWithPassword({ email, password }),
    links: [
      { before: 'Prefer no password?', label: 'Email me a code instead', to: 'email' },
      { before: 'Forgot it?', label: 'Reset your password', to: 'forgot' },
    ],
  },
  forgot: {
    overline: 'Account recovery',
    title: 'Reset your password.',
    subtitle: "We'll email you a code to choose a new password.",
    button: 'Email me a code',
    fields: ['email'],
    run: ({ email }) => auth.forgotPassword(email),
    sends: 'reset',
    links: [{ label: 'Back to sign in', to: 'password' }],
  },
  reset: {
    overline: 'Account recovery',
    title: 'Choose a new password.',
    button: 'Set new password',
    fields: ['code', 'newPassword'],
    run: ({ email, code, password, repeated }) => {
      checkNewPassword(password, repeated)
      return auth.resetPassword({ email, code, password })
    },
    sentBy: 'forgot',
    links: [{ label: 'Use a different email', to: 'forgot' }],
  },
}

function PasswordInput({ id, shown, onToggle, ...input }) {
  const Icon = shown ? EyeOff : Eye
  return (
    <div className="relative">
      <Input id={id} type={shown ? 'text' : 'password'} required className="pr-10" {...input} />
      <button
        type="button"
        onClick={onToggle}
        className="absolute right-1.5 top-1.5 grid size-7 place-items-center rounded-lg text-muted-foreground transition-colors hover:text-foreground"
        aria-label={shown ? 'Hide password' : 'Show password'}
      >
        <Icon className="size-4" aria-hidden="true" />
      </button>
    </div>
  )
}

function StepFields({ fields, values, onChange }) {
  const [shown, setShown] = useState(false)
  const field = name => ({ value: values[name], onChange: event => onChange({ [name]: event.target.value }) })
  const visibility = { shown, onToggle: () => setShown(!shown) }
  return (
    <>
      {fields.includes('email') && (
        <Field id="email" label="Email" type="email" placeholder="name@company.com" autoComplete="email" required {...field('email')} />
      )}
      {fields.includes('code') && (
        <Field id="code" label="Code"><CodeInput id="code" value={values.code} onChange={code => onChange({ code })} autoFocus /></Field>
      )}
      {fields.includes('password') && (
        <Field id="password" label="Password">
          <PasswordInput id="password" placeholder="Your password" autoComplete="current-password" {...visibility} {...field('password')} />
        </Field>
      )}
      {fields.includes('newPassword') && (
        <>
          <Field id="password" label="New password">
            <PasswordInput id="password" placeholder={`At least ${MIN_PASSWORD} characters`} minLength={MIN_PASSWORD} autoComplete="new-password" {...visibility} {...field('password')} />
          </Field>
          <Field id="repeated" label="Repeat new password" type={shown ? 'text' : 'password'} autoComplete="new-password" required {...field('repeated')} />
        </>
      )}
    </>
  )
}

function TextButton(props) {
  return <button type="button" className="text-primary hover:underline disabled:opacity-50" {...props} />
}

function SignInCard() {
  const [name, setName] = useState('email')
  const [values, setValues] = useState(EMPTY)
  const [error, setError] = useState('')
  const [resent, setResent] = useState(false)
  const step = STEPS[name]
  const change = changes => setValues(prev => ({ ...prev, ...changes }))

  // Keeps the email address, which every way in starts from.
  function goTo(next) {
    setName(next)
    setValues({ ...EMPTY, email: values.email.trim() })
    setError('')
    setResent(false)
  }

  const showError = fallback => err => setError(getErrorMessage(err, fallback))
  const form = useSubmit(async () => {
    setError('')
    setResent(false)
    const result = await step.run({ ...values, email: values.email.trim() })
    if (!result.error && step.sends) goTo(step.sends)
    return result
  }, showError())
  const again = useSubmit(async () => {
    setError('')
    setResent(false)
    const result = await STEPS[step.sentBy].run(values)
    if (!result.error) { change({ code: '' }); setResent(true) }
    return result
  }, showError('We could not send a new code. Please try again.'))
  const busy = form.busy || again.busy

  return (
    <div className="w-full max-w-[420px] rounded-xl border bg-card p-6 sm:p-8">
      <p className="text-xs text-primary">{step.overline}</p>
      <h1 className="mt-2 font-display text-3xl">{step.title}</h1>
      <p className="mt-2 text-sm text-muted-foreground">
        {step.sentBy ? `We sent a 6-digit code to ${values.email}. It expires in 10 minutes.` : step.subtitle}
      </p>

      <form onSubmit={form.submit} className="mt-5 space-y-4">
        <StepFields key={name} fields={step.fields} values={values} onChange={change} />
        <div aria-live="polite" className="empty:!mt-0">
          {error && <p className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>}
          {resent && <p className="rounded-lg bg-verdigris/10 px-3 py-2 text-sm text-verdigris">We sent a new code. It expires in 10 minutes.</p>}
        </div>
        <SubmitButton busy={busy} className="w-full">{step.button}</SubmitButton>
      </form>

      <div className="mt-6 space-y-1.5 border-t pt-5 text-sm text-muted-foreground">
        {step.sentBy && <p>No email? <TextButton onClick={again.submit} disabled={busy}>Send a new code</TextButton></p>}
        {step.links.map(({ before = '', label, to }) => (
          <p key={label}>{before} <TextButton onClick={() => goTo(to)}>{label}</TextButton></p>
        ))}
      </div>
    </div>
  )
}

function AuthPage() {
  const { state } = useLocation()
  const { user, isGuest } = useAuth()

  // Signed in, just now or before: back to where the reader was (useSignIn), or to
  // the page they chose as their home. Guests stay to sign in; their chats move along.
  if (user && !isGuest) {
    const home = user.preferred_home === 'documents' ? '/documents' : '/chat'
    return <Navigate to={state?.from || home} replace />
  }

  return (
    <div className="grain relative flex min-h-dvh flex-col overflow-hidden bg-background">
      <Seo title="Sign in · Birr AI" description="Sign in to Birr AI to ask the public documents of Ethiopia's financial institutions." path="/auth" />
      <div className="hero-glow" />
      <div className="bg-dots" />
      <Guilloche
        className="-right-48 -top-56 h-[620px] w-[620px] opacity-[0.07] dark:opacity-[0.1]"
        style={{
          maskImage: 'linear-gradient(to bottom, #000 55%, transparent)',
          WebkitMaskImage: 'linear-gradient(to bottom, #000 55%, transparent)',
        }}
      />
      <main className="relative z-10 flex flex-1 flex-col px-4 py-6 sm:px-10">
        <Link to="/" className="inline-flex items-center gap-1.5 self-start text-sm text-muted-foreground transition-colors hover:text-foreground">
          <ArrowLeft className="size-4" aria-hidden="true" />Home
        </Link>
        <div className="flex flex-1 items-center justify-center py-6"><SignInCard /></div>
      </main>
    </div>
  )
}

export { AuthPage as Component }
export default AuthPage
