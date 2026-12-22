import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ArrowLeft, Eye, EyeOff, Loader2 } from 'lucide-react'
import Guilloche from '../components/brand/Guilloche'
import Seo from '../components/Seo'
import { useAuth } from '../hooks/useAuth'
import { auth } from '../lib/auth'
import { getErrorMessage, shownError } from '../lib/errors'
import CodeInput from '../components/CodeInput'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { cn } from '@/lib/utils'

// Accounts are proven by emailed codes; a password is an optional shortcut.
// "code" and "reset" are the second steps of "email" and "forgot".
const MODES = { email: 'email', code: 'code', password: 'password', forgot: 'forgot', reset: 'reset' }

const MODE_COPY = {
  email: {
    overline: 'Sign in or sign up',
    title: 'Welcome to Birr AI.',
    subtitle: "Enter your email and we'll send you a 6-digit code. New here? The code creates your account.",
    submit: 'Email me a code',
  },
  code: {
    overline: 'Check your email',
    title: 'Enter your code.',
    submit: 'Continue',
  },
  password: {
    overline: 'Workspace access',
    title: 'Welcome back.',
    subtitle: 'Sign in with the password you set on your account.',
    submit: 'Sign in',
  },
  forgot: {
    overline: 'Account recovery',
    title: 'Reset your password.',
    subtitle: "We'll email you a code to choose a new password.",
    submit: 'Email me a code',
  },
  reset: {
    overline: 'Account recovery',
    title: 'Choose a new password.',
    submit: 'Set new password',
  },
}

/*
  Message area with reserved height: mounting an error or success message must
  never push the form controls down.
*/
function StatusMessage({ error, success }) {
  return (
    <div aria-live="polite">
      {error && (
        <p className="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive">
          {error}
        </p>
      )}
      {!error && success && (
        <p className="rounded-md border border-verdigris/30 bg-verdigris/10 px-3 py-2 text-sm text-verdigris">
          {success}
        </p>
      )}
    </div>
  )
}

function AuthPage() {
  const navigate = useNavigate()
  // Where the reader was when something asked them to sign in (useSignIn).
  const next = useLocation().state?.from || '/chat'
  const { user, isGuest } = useAuth()
  const [mode, setMode] = useState(MODES.email)
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  // Someone with an account has nothing to do here. Guests stay to sign in;
  // their chats move into the account automatically.
  useEffect(() => {
    if (user && !isGuest) navigate(next, { replace: true })
  }, [isGuest, navigate, next, user])

  function switchMode(nextMode) {
    setMode(nextMode)
    setCode('')
    setPassword('')
    setConfirmPassword('')
    setError('')
    setSuccess('')
  }

  // The code step's subtitle already says where the code went; only a
  // resend needs its own confirmation.
  async function sendCode(nextMode, { resent = false } = {}) {
    const request = nextMode === MODES.reset ? auth.forgotPassword : auth.requestCode
    const { error: sendError } = await request(email.trim())
    if (sendError) throw sendError
    switchMode(nextMode)
    if (resent) setSuccess('We sent a new code. It expires in 10 minutes.')
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSuccess('')
    setLoading(true)
    try {
      if (mode === MODES.email) {
        await sendCode(MODES.code)
        return
      }
      if (mode === MODES.forgot) {
        await sendCode(MODES.reset)
        return
      }
      let result
      if (mode === MODES.code) {
        result = await auth.verifyCode(email.trim(), code)
      } else if (mode === MODES.password) {
        result = await auth.signInWithPassword({ email: email.trim(), password })
      } else if (mode === MODES.reset) {
        if (password.length < 8) throw shownError('Password must be at least 8 characters.')
        if (password !== confirmPassword) throw shownError('Passwords do not match.')
        result = await auth.resetPassword({ email: email.trim(), code, password })
      }
      if (result?.error) throw result.error
      navigate(next, { replace: true })
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  async function resend() {
    setError('')
    setLoading(true)
    try {
      await sendCode(mode, { resent: true })
    } catch (err) {
      setError(getErrorMessage(err, 'We could not send a new code. Please try again.'))
    } finally {
      setLoading(false)
    }
  }

  const copy = MODE_COPY[mode]
  const codeStep = mode === MODES.code || mode === MODES.reset
  const subtitle = codeStep
    ? `We sent a 6-digit code to ${email.trim()}. It expires in 10 minutes.${mode === MODES.reset ? ' Enter it with your new password.' : ''}`
    : copy.subtitle
  const needsEmail = !codeStep
  const needsPassword = mode === MODES.password || mode === MODES.reset
  const isNewPassword = mode === MODES.reset

  return (
    <div className="grain relative flex min-h-dvh flex-col overflow-hidden bg-background">
      <Seo title="Sign in · Birr AI" description="Sign in to Birr AI to ask the public documents of Ethiopia's financial institutions." path="/auth" />
      {/* Ambient brand texture behind the centered card */}
      <div className="hero-glow" />
      <div className="bg-dots" />
      <Guilloche
        className="-top-56 -right-48 h-[620px] w-[620px] opacity-[0.07] dark:opacity-[0.1]"
        style={{
          maskImage: 'linear-gradient(to bottom, #000 55%, transparent)',
          WebkitMaskImage: 'linear-gradient(to bottom, #000 55%, transparent)',
        }}
      />

      <main className="relative z-10 flex flex-1 flex-col px-4 py-6 sm:px-10">
        <div className="flex items-center justify-between">
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 text-sm text-muted-foreground transition-colors hover:text-foreground"
          >
            <ArrowLeft className="h-4 w-4" /> Home
          </Link>
        </div>

        <div className="flex flex-1 items-center justify-center">
          <div className="w-full max-w-[420px]">

            <div className="rounded-xl border bg-card p-6 sm:p-8">
              <p className="text-xs text-primary">
                {copy.overline}
              </p>
              <h1 className="font-display mt-2 text-3xl">{copy.title}</h1>
              <p className="mt-2 text-sm text-muted-foreground">{subtitle}</p>

              <form onSubmit={handleSubmit} className="mt-3 space-y-4">
                {needsEmail && (
                  <div className="space-y-2">
                    <Label htmlFor="email">Email</Label>
                    <Input
                      id="email"
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="name@company.com"
                      autoComplete="email"
                      required
                    />
                  </div>
                )}

                {codeStep && (
                  <div className="space-y-2">
                    <Label htmlFor="code">Code</Label>
                    <CodeInput id="code" value={code} onChange={setCode} autoFocus />
                  </div>
                )}

                {needsPassword && (
                  <div className="space-y-2">
                    <div className="flex h-5 items-center justify-between">
                      <Label htmlFor="password">{isNewPassword ? 'New password' : 'Password'}</Label>
                      <button
                        type="button"
                        onClick={() => switchMode(MODES.forgot)}
                        className={cn(
                          'text-xs text-muted-foreground transition-colors hover:text-primary',
                          mode !== MODES.password && 'pointer-events-none opacity-0'
                        )}
                        tabIndex={mode === MODES.password ? 0 : -1}
                        aria-hidden={mode !== MODES.password}
                      >
                        Forgot password?
                      </button>
                    </div>
                    <div className="relative">
                      <Input
                        id="password"
                        type={showPassword ? 'text' : 'password'}
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        placeholder={isNewPassword ? 'At least 8 characters' : 'Your password'}
                        autoComplete={isNewPassword ? 'new-password' : 'current-password'}
                        minLength={isNewPassword ? 8 : 1}
                        required
                        className="pr-10"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((v) => !v)}
                        className="absolute right-1 top-1 grid h-7 w-7 place-items-center rounded text-muted-foreground transition-colors hover:text-foreground"
                        aria-label={showPassword ? 'Hide password' : 'Show password'}
                      >
                        {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                      </button>
                    </div>
                  </div>
                )}

                {isNewPassword && (
                  <div className="space-y-2">
                    <Label htmlFor="confirm">Confirm password</Label>
                    <Input
                      id="confirm"
                      type={showPassword ? 'text' : 'password'}
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="Repeat your new password"
                      minLength={8}
                      required
                    />
                  </div>
                )}

                <StatusMessage error={error} success={success} />

                <Button
                  type="submit"
                  className="w-full transition-transform hover:scale-[1.01] active:scale-[0.99]"
                  disabled={loading}
                >
                  {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                  {loading ? 'Working…' : copy.submit}
                </Button>

              </form>

              {/* Mode switching lives below the form as prose links. */}
              <div className="mt-6 space-y-1.5 border-t pt-5 text-sm text-muted-foreground">
                {mode === MODES.email && (
                  <p>
                    Set a password on your account?{' '}
                    <button type="button" onClick={() => switchMode(MODES.password)} className="font-normal text-primary hover:underline">
                      Sign in with password
                    </button>
                  </p>
                )}
                {mode === MODES.password && (
                  <p>
                    Prefer no password?{' '}
                    <button type="button" onClick={() => switchMode(MODES.email)} className="font-normal text-primary hover:underline">
                      Email me a code instead
                    </button>
                  </p>
                )}
                {codeStep && (
                  <>
                    <p>
                      No email?{' '}
                      <button type="button" onClick={resend} disabled={loading} className="font-normal text-primary hover:underline">
                        Send a new code
                      </button>
                    </p>
                    <p>
                      <button
                        type="button"
                        onClick={() => switchMode(mode === MODES.reset ? MODES.forgot : MODES.email)}
                        className="font-normal text-primary hover:underline"
                      >
                        Use a different email
                      </button>
                    </p>
                  </>
                )}
                {mode === MODES.forgot && (
                  <p>
                    <button type="button" onClick={() => switchMode(MODES.password)} className="font-normal text-primary hover:underline">
                      ← Back to sign in
                    </button>
                  </p>
                )}
              </div>
            </div>

          </div>
        </div>
      </main>
    </div>
  )
}

export { AuthPage as Component }
export default AuthPage
