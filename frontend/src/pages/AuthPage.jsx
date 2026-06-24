import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Eye, EyeOff, Loader2 } from 'lucide-react'
import BrandLockup from '../components/brand/BrandLockup'
import ThemeToggle from '../components/ThemeToggle'
import { useAuth } from '../hooks/useAuth'
import { supabase } from '../lib/supabase'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'

const MODES = { signin: 'signin', signup: 'signup', reset: 'reset', magic: 'magic', update: 'update' }
const MODE_LABELS = {
  signin: 'Sign in',
  signup: 'Create account',
  reset: 'Reset password',
  magic: 'Magic link',
  update: 'New password',
}
const SUBTITLES = {
  signin: 'Welcome back. Pick up where you left off.',
  signup: 'Create an account to save documents and sessions.',
  reset: 'Enter your email and we will send a recovery link.',
  magic: 'Use a one-time email link instead of a password.',
  update: 'Set a new password after opening your recovery email.',
}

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
    <div className="relative grid min-h-dvh place-items-center bg-background px-4 py-10">
      <div className="absolute right-4 top-4">
        <ThemeToggle />
      </div>

      <div className="w-full max-w-[400px]">
        <div className="mb-6 flex flex-col items-center text-center">
          <BrandLockup size="lg" to="/" showSubtitle={false} />
          <h1 className="mt-5 font-serif text-3xl tracking-tight">{MODE_LABELS[mode]}</h1>
          <p className="mt-1.5 text-sm text-muted-foreground">{SUBTITLES[mode]}</p>
        </div>

        <Card>
          <CardContent className="pt-6">
            {isTabMode && (
              <Tabs value={mode} onValueChange={switchMode} className="mb-5">
                <TabsList className="grid w-full grid-cols-3">
                  <TabsTrigger value={MODES.signin}>Sign in</TabsTrigger>
                  <TabsTrigger value={MODES.signup}>Sign up</TabsTrigger>
                  <TabsTrigger value={MODES.magic}>Magic link</TabsTrigger>
                </TabsList>
              </Tabs>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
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
                  <Label htmlFor="password">Password</Label>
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
                <p className="rounded-md border border-[hsl(var(--success)/0.3)] bg-[hsl(var(--success)/0.1)] px-3 py-2 text-sm text-[hsl(var(--success))]">
                  {success}
                </p>
              )}

              <Button type="submit" className="w-full" disabled={loading}>
                {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                {loading ? 'Working…' : MODE_LABELS[mode]}
              </Button>
            </form>

            {mode !== MODES.update && (
              <div className="mt-4 flex items-center justify-between text-sm">
                <button
                  type="button"
                  className="text-muted-foreground transition-colors hover:text-foreground"
                  onClick={() => switchMode(mode === MODES.reset ? MODES.signin : MODES.reset)}
                >
                  {mode === MODES.reset ? 'Back to sign in' : 'Forgot password?'}
                </button>
                <Link to="/" className="text-muted-foreground transition-colors hover:text-foreground">
                  Home
                </Link>
              </div>
            )}
          </CardContent>
        </Card>

        <p className="mx-auto mt-6 max-w-xs text-center text-xs leading-relaxed text-muted-foreground">
          Birr AI helps you navigate public NBE materials. It is not legal advice or an official NBE interpretation.
        </p>
      </div>
    </div>
  )
}
