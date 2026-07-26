import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, Eye, EyeOff, Loader2 } from 'lucide-react'
import BrandLockup from '../components/brand/BrandLockup'
import Guilloche from '../components/brand/Guilloche'
import ThemeToggle from '../components/ThemeToggle'
import { useAuth } from '../hooks/useAuth'
import { supabase } from '../lib/supabase'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'

const MODES = { signin: 'signin', signup: 'signup', reset: 'reset', magic: 'magic', update: 'update' }
const MODE_LABELS = {
  signin: 'Sign in',
  signup: 'Create account',
  reset: 'Reset password',
  magic: 'Send magic link',
  update: 'Set new password',
}
const MODE_TITLES = {
  signin: 'Welcome back.',
  signup: 'Create your account.',
  reset: 'Reset your password.',
  magic: 'Sign in by email link.',
  update: 'Choose a new password.',
}
const SUBTITLES = {
  signin: 'Pick up your sessions, saved documents, and scoped chats.',
  signup: 'Free during beta — save documents and keep chat history.',
  reset: 'Enter your email and we will send a recovery link.',
  magic: 'No password needed — we email you a one-time link.',
  update: 'You followed a recovery link. Set the new password below.',
}

const PANEL_FACTS = [
  { value: '314+', label: 'documents indexed' },
  { value: '11', label: 'categories' },
  { value: 'Nightly', label: 'sync with nbe.gov.et' },
]

export default function AuthPage() {
  const navigate = useNavigate()
  const { user } = useAuth()
  const [mode, setMode] = useState(MODES.signin)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => {
    const { data: { subscription } } = supabase.auth.onAuthStateChange((event) => {
      if (event === 'PASSWORD_RECOVERY') setMode(MODES.update)
    })
    return () => subscription.unsubscribe()
  }, [])

  useEffect(() => {
    if (user && mode !== MODES.update) navigate('/chat', { replace: true })
  }, [mode, navigate, user])

  function resetMessages() {
    setError('')
    setSuccess('')
  }

  function switchMode(nextMode) {
    setMode(nextMode)
    setPassword('')
    setConfirmPassword('')
    resetMessages()
  }

  async function handleSubmit(event) {
    event.preventDefault()
    resetMessages()
    setLoading(true)
    try {
      if (mode === MODES.signin) {
        const { error: authError } = await supabase.auth.signInWithPassword({ email, password })
        if (authError) throw authError
        navigate('/chat', { replace: true })
        return
      }
      if (mode === MODES.signup) {
        if (password.length < 8) throw new Error('Password must be at least 8 characters.')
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

  const needsPassword = mode === MODES.signin || mode === MODES.signup || mode === MODES.update
  const needsEmail = mode !== MODES.update
  const isTabMode = mode === MODES.signin || mode === MODES.signup || mode === MODES.magic

  return (
    <div className="grain flex min-h-dvh bg-background">
      {/* Brand panel — engraved-ledger treatment, hidden below lg */}
      <aside className="relative hidden w-[44%] flex-col justify-between overflow-hidden border-r bg-card p-10 lg:flex">
        <div className="hero-glow" />
        <div className="bg-dots" />
        <Guilloche
          className="-bottom-56 -left-48 h-[620px] w-[620px] opacity-[0.09] dark:opacity-[0.12]"
          style={{ maskImage: 'linear-gradient(to top, #000 55%, transparent)', WebkitMaskImage: 'linear-gradient(to top, #000 55%, transparent)' }}
        />

        <div className="relative">
          <BrandLockup size="md" to="/" />
        </div>

        <div className="relative max-w-sm">
          <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted-foreground">
            NBE document navigator
          </p>
          <h2 className="font-display mt-4 text-4xl leading-tight">
            Every NBE document. One <span className="text-primary">conversation</span> away.
          </h2>
          <p className="mt-4 text-sm leading-relaxed text-muted-foreground">
            Directives, proclamations, notices, and reports — searchable, explained,
            and always linked back to the official source.
          </p>

          <div className="mt-8 grid grid-cols-3 gap-px overflow-hidden rounded-lg border bg-border">
            {PANEL_FACTS.map((fact) => (
              <div key={fact.label} className="bg-card px-3 py-4">
                <p className="font-mono text-lg font-medium tracking-tight">{fact.value}</p>
                <p className="mt-1 font-mono text-[10px] uppercase leading-snug tracking-wider text-muted-foreground">
                  {fact.label}
                </p>
              </div>
            ))}
          </div>
        </div>

        <p className="relative text-xs text-muted-foreground">
          Independent tool — not an official NBE product.
        </p>
      </aside>

      {/* Form column */}
      <main className="relative flex flex-1 flex-col px-4 py-6 sm:px-10">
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
          <div className="w-full max-w-[400px]">
            <div className="mb-6 lg:hidden">
              <BrandLockup size="md" to="/" />
            </div>

            <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-primary">
              {mode === MODES.update ? 'Account recovery' : 'Workspace access'}
            </p>
            <h1 className="font-display mt-2 text-3xl">{MODE_TITLES[mode]}</h1>
            <p className="mt-2 text-sm text-muted-foreground">{SUBTITLES[mode]}</p>

            {isTabMode && (
              <Tabs value={mode} onValueChange={switchMode} className="mt-6">
                <TabsList className="grid w-full grid-cols-3">
                  <TabsTrigger value={MODES.signin}>Sign in</TabsTrigger>
                  <TabsTrigger value={MODES.signup}>Sign up</TabsTrigger>
                  <TabsTrigger value={MODES.magic}>Magic link</TabsTrigger>
                </TabsList>
              </Tabs>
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
                  <div className="flex items-center justify-between">
                    <Label htmlFor="password">Password</Label>
                    {mode === MODES.signin && (
                      <button
                        type="button"
                        className="text-xs text-muted-foreground transition-colors hover:text-primary"
                        onClick={() => switchMode(MODES.reset)}
                      >
                        Forgot password?
                      </button>
                    )}
                  </div>
                  <div className="relative">
                    <Input
                      id="password"
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="At least 8 characters"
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

              {error && (
                <p className="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive">
                  {error}
                </p>
              )}
              {success && (
                <p className="rounded-md border border-verdigris/30 bg-verdigris/10 px-3 py-2 text-sm text-verdigris">
                  {success}
                </p>
              )}

              <Button type="submit" className="w-full transition-transform hover:scale-[1.02] active:scale-[0.98]" disabled={loading}>
                {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                {loading ? 'Working…' : MODE_LABELS[mode]}
              </Button>
            </form>

            {mode === MODES.reset && (
              <button
                type="button"
                className="mt-4 text-sm text-muted-foreground transition-colors hover:text-foreground"
                onClick={() => switchMode(MODES.signin)}
              >
                ← Back to sign in
              </button>
            )}

            <p className="mt-8 text-xs leading-relaxed text-muted-foreground">
              Browsing the document index requires no account. Signing in adds chat,
              saved documents, and session history. Not legal advice or an official
              NBE interpretation.
            </p>
          </div>
        </div>
      </main>
    </div>
  )
}
