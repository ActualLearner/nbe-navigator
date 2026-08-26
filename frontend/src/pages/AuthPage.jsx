import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Check, Eye, EyeOff, Loader2 } from 'lucide-react'
import BrandLockup from '../components/brand/BrandLockup'
import Guilloche from '../components/brand/Guilloche'
import ThemeToggle from '../components/ThemeToggle'
import { useAuth } from '../hooks/useAuth'
import { supabase } from '../lib/supabase'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { cn } from '@/lib/utils'

const MODES = { signin: 'signin', signup: 'signup', reset: 'reset', magic: 'magic', update: 'update' }

const MODE_COPY = {
  signin: {
    overline: 'Workspace access',
    title: 'Welcome back.',
    subtitle: 'Pick up your sessions, saved documents, and scoped chats.',
    submit: 'Sign in',
  },
  signup: {
    overline: 'New account',
    title: "Start exploring Ethiopia's financial documents.",
    subtitle: 'Free during beta. One account unlocks the full workspace:',
    submit: 'Create account',
  },
  reset: {
    overline: 'Account recovery',
    title: 'Reset your password.',
    subtitle: 'Enter your email and we will send a recovery link.',
    submit: 'Send recovery link',
  },
  magic: {
    overline: 'Passwordless',
    title: 'Sign in by email link.',
    subtitle: 'No password needed — we email you a one-time link.',
    submit: 'Email me a link',
  },
  update: {
    overline: 'Account recovery',
    title: 'Choose a new password.',
    subtitle: 'You followed a recovery link. Set the new password below.',
    submit: 'Set new password',
  },
}

const SIGNUP_BENEFITS = [
  'Cited answers to plain-language questions',
  'Saved documents, one heart away',
  'Chat history with resumable sessions',
  'Questions scoped to a single document',
]

/*
  Message area with reserved height: mounting an error or success message must
  never push the form controls down.
*/
function StatusMessage({ error, success }) {
  return (
    <div className="min-h-[42px]" aria-live="polite">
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

export default function AuthPage() {
  const navigate = useNavigate()
  const { user, isGuest, signInAsGuest } = useAuth()
  const [mode, setMode] = useState(MODES.signin)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [guestLoading, setGuestLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => {
    const { data: { subscription } } = supabase.auth.onAuthStateChange((event) => {
      if (event === 'PASSWORD_RECOVERY') setMode(MODES.update)
    })
    return () => subscription.unsubscribe()
  }, [])

  // Permanent accounts go straight to the workspace. Guest sessions stay here
  // so they can convert themselves by signing up or signing in.
  useEffect(() => {
    if (user && !isGuest && mode !== MODES.update) navigate('/chat', { replace: true })
  }, [isGuest, mode, navigate, user])

  function switchMode(nextMode) {
    setMode(nextMode)
    setPassword('')
    setConfirmPassword('')
    setError('')
    setSuccess('')
  }

  async function handleContinueAsGuest() {
    setError('')
    setSuccess('')
    setGuestLoading(true)
    try {
      const { error: authError } = await signInAsGuest()
      if (authError) throw authError
      navigate('/chat', { replace: true })
    } catch (err) {
      setError(err.message || 'We could not start a guest session. Please try again.')
      setGuestLoading(false)
    }
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSuccess('')
    setLoading(true)
    try {
      if (mode === MODES.signin) {
        // A guest signing in with existing credentials replaces the anonymous
        // session outright (Supabase forbids re-signing-in over one), so the
        // guest chat history is left behind — acceptable trade-off.
        if (isGuest) await supabase.auth.signOut()
        const { error: authError } = await supabase.auth.signInWithPassword({ email, password })
        if (authError) throw authError
        navigate('/chat', { replace: true })
        return
      }
      if (mode === MODES.signup) {
        if (password.length < 8) throw new Error('Password must be at least 8 characters.')
        // Signing up from a guest session converts the anonymous user into a
        // permanent account in place — keeping every chat they had as a guest.
        if (isGuest) {
          const { error: authError } = await supabase.auth.updateUser({ email, password })
          if (authError) throw authError
          navigate('/chat', { replace: true })
          return
        }
        const { error: authError } = await supabase.auth.signUp({ email, password })
        if (authError) throw authError
        setSuccess('Account created. Check your email if confirmation is required, then sign in.')
        setMode(MODES.signin)
        setPassword('')
        return
      }
      if (mode === MODES.reset) {
        const { error: authError } = await supabase.auth.resetPasswordForEmail(email, {
          redirectTo: `${window.location.origin}/auth`,
        })
        if (authError) throw authError
        setSuccess('Password reset link sent. Check your email and return here to set a new password.')
        return
      }
      if (mode === MODES.magic) {
        const { error: authError } = await supabase.auth.signInWithOtp({
          email,
          options: { emailRedirectTo: `${window.location.origin}/chat` },
        })
        if (authError) throw authError
        setSuccess('Magic link sent. Check your email to open the Birr AI workspace.')
        return
      }
      if (mode === MODES.update) {
        if (password.length < 8) throw new Error('Password must be at least 8 characters.')
        if (password !== confirmPassword) throw new Error('Passwords do not match.')
        const { error: authError } = await supabase.auth.updateUser({ password })
        if (authError) throw authError
        setSuccess('Password updated. You can continue to the workspace.')
        setPassword('')
        setConfirmPassword('')
        return
      }
    } catch (err) {
      setError(err.message || 'We could not complete that request. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  const copy = MODE_COPY[mode]
  const needsPassword = mode === MODES.signin || mode === MODES.signup || mode === MODES.update
  const needsEmail = mode !== MODES.update
  const isSignup = mode === MODES.signup
  const showsGuestButton = mode === MODES.signin || mode === MODES.signup

  return (
    <div className="grain relative flex min-h-dvh flex-col overflow-hidden bg-background">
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
          <ThemeToggle />
        </div>

        <div className="flex flex-1 items-center justify-center py-10">
          <div className="w-full max-w-[420px]">
            <div className="mb-6">
              <BrandLockup size="md" to="/" />
            </div>

            <div className="border-border/60 rounded-2xl border bg-card/95 p-6 shadow-[0_20px_50px_-25px_rgba(15,23,42,0.25)] backdrop-blur-sm sm:p-8 dark:shadow-[0_20px_60px_-25px_rgba(0,0,0,0.7)]">
              <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-primary">
                {copy.overline}
              </p>
              <h1 className="font-display mt-2 text-3xl">{copy.title}</h1>
              <p className="mt-2 text-sm text-muted-foreground">{copy.subtitle}</p>

              {/* Sign-up is visually its own page: a benefits checklist replaces
                  the compact sign-in framing. */}
              {isSignup && (
                <ul className="mt-4 space-y-2">
                  {SIGNUP_BENEFITS.map((benefit) => (
                    <li key={benefit} className="flex items-start gap-2.5 text-sm text-foreground/90">
                      <span className="mt-0.5 grid h-4.5 w-4.5 shrink-0 place-items-center rounded-full bg-verdigris/15 p-0.5 text-verdigris">
                        <Check className="h-3 w-3" strokeWidth={3} />
                      </span>
                      {benefit}
                    </li>
                  ))}
                </ul>
              )}

              <form onSubmit={handleSubmit} className="mt-6 space-y-4">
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

                {needsPassword && (
                  <div className="space-y-2">
                    <div className="flex h-5 items-center justify-between">
                      <Label htmlFor="password">Password</Label>
                      <button
                        type="button"
                        onClick={() => switchMode(MODES.reset)}
                        className={cn(
                          'text-xs text-muted-foreground transition-colors hover:text-primary',
                          mode !== MODES.signin && 'pointer-events-none opacity-0'
                        )}
                        tabIndex={mode === MODES.signin ? 0 : -1}
                        aria-hidden={mode !== MODES.signin}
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
                        placeholder={mode === MODES.signin ? 'Your password' : 'At least 8 characters'}
                        autoComplete={mode === MODES.signin ? 'current-password' : 'new-password'}
                        minLength={mode === MODES.signin ? 1 : 8}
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

                {mode === MODES.update && (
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
                  disabled={loading || guestLoading}
                >
                  {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                  {loading ? 'Working…' : copy.submit}
                </Button>

                {/* Guests skip the form entirely: an anonymous session opens the
                    full workspace, and signing up later converts it in place. */}
                {showsGuestButton && (
                  <>
                    <div className="flex items-center gap-3" aria-hidden="true">
                      <span className="h-px flex-1 bg-border" />
                      <span className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                        or
                      </span>
                      <span className="h-px flex-1 bg-border" />
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      className="w-full"
                      disabled={loading || guestLoading}
                      onClick={handleContinueAsGuest}
                    >
                      {guestLoading && <Loader2 className="h-4 w-4 animate-spin" />}
                      Continue as guest <ArrowRight className="h-4 w-4" />
                    </Button>
                  </>
                )}
              </form>

              {/* Mode switching lives below the form as prose links, so sign-in
                  and sign-up read as distinct pages rather than tabs. */}
              <div className="mt-6 space-y-1.5 border-t pt-5 text-sm text-muted-foreground">
                {mode === MODES.signin && (
                  <>
                    <p>
                      New to Birr AI?{' '}
                      <button type="button" onClick={() => switchMode(MODES.signup)} className="font-medium text-primary hover:underline">
                        Create an account
                      </button>
                    </p>
                    <p>
                      Prefer no password?{' '}
                      <button type="button" onClick={() => switchMode(MODES.magic)} className="font-medium text-primary hover:underline">
                        Sign in by email link
                      </button>
                    </p>
                  </>
                )}
                {mode === MODES.signup && (
                  <p>
                    Already have an account?{' '}
                    <button type="button" onClick={() => switchMode(MODES.signin)} className="font-medium text-primary hover:underline">
                      Sign in
                    </button>
                  </p>
                )}
                {(mode === MODES.reset || mode === MODES.magic) && (
                  <p>
                    <button type="button" onClick={() => switchMode(MODES.signin)} className="font-medium text-primary hover:underline">
                      ← Back to sign in
                    </button>
                  </p>
                )}
              </div>
            </div>

            <p className="mt-6 text-xs leading-relaxed text-muted-foreground">
              Browsing the document index requires no account. Guests can chat right away —
              create an account afterwards to keep the conversation. Not legal advice or an
              official interpretation of any listed institution.
            </p>
          </div>
        </div>
      </main>
    </div>
  )
}
