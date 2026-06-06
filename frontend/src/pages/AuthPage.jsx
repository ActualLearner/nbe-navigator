import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Eye, EyeOff, KeyRound, LockKeyhole, Mail, ShieldCheck } from 'lucide-react'
import BrandLockup from '../components/brand/BrandLockup'
import { useAuth } from '../hooks/useAuth'
import { supabase } from '../lib/supabase'

const MODES = {
  signin: 'signin',
  signup: 'signup',
  reset: 'reset',
  magic: 'magic',
  update: 'update',
}

const MODE_LABELS = {
  [MODES.signin]: 'Sign in',
  [MODES.signup]: 'Create account',
  [MODES.reset]: 'Reset password',
  [MODES.magic]: 'Magic link',
  [MODES.update]: 'New password',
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
        setSuccess('Magic link sent. Check your email to open the Birr-AI workspace.')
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

  return (
    <div className="auth-shell app-page">
      <aside className="auth-context">
        <BrandLockup size="lg" to="/" />
        <div className="stack" style={{ maxWidth: 680 }}>
          <span className="badge badge-accent"><ShieldCheck size={14} />Private workspace</span>
          <h1 className="hero-title" style={{ fontSize: 52 }}>Sign in to search, ask, and verify NBE documents.</h1>
          <p className="section-copy">
            Accounts let Birr-AI keep your chat sessions separate while the document index stays connected to official NBE source URLs.
          </p>
        </div>
        <div className="surface" style={{ padding: 20 }}>
          <p className="section-kicker">Included auth flows</p>
          <div className="stack" style={{ gap: 8 }}>
            <span className="cluster"><Mail size={16} color="var(--accent-text)" />Email/password accounts</span>
            <span className="cluster"><KeyRound size={16} color="var(--accent-text)" />Password reset by email</span>
            <span className="cluster"><LockKeyhole size={16} color="var(--accent-text)" />Magic-link sign in when enabled</span>
          </div>
        </div>
      </aside>

      <main className="auth-panel">
        <form className="auth-form stack" onSubmit={handleSubmit}>
          <div>
            <p className="section-kicker">Birr-AI account</p>
            <h2 style={{ fontSize: 28 }}>{MODE_LABELS[mode]}</h2>
            <p className="helper-text" style={{ marginTop: 8 }}>
              {mode === MODES.reset
                ? 'Enter your email and Supabase will send a password recovery link.'
                : mode === MODES.magic
                  ? 'Use a one-time email link instead of a password.'
                  : mode === MODES.update
                    ? 'Set a new password after opening your recovery email.'
                    : 'Use the workspace to ask questions and inspect official source links.'}
            </p>
          </div>

          <div className="tabs" role="tablist" aria-label="Auth mode">
            {[MODES.signin, MODES.signup, MODES.magic].map(item => (
              <button key={item} type="button" className={mode === item ? 'tab tab-active' : 'tab'} onClick={() => switchMode(item)}>
                {MODE_LABELS[item]}
              </button>
            ))}
          </div>

          {needsEmail && (
            <label>
              <span className="label">Email</span>
              <input className="input" type="email" value={email} onChange={event => setEmail(event.target.value)} placeholder="you@example.com" required />
            </label>
          )}

          {needsPassword && (
            <label>
              <span className="label">Password</span>
              <span style={{ position: 'relative', display: 'block' }}>
                <input
                  className="input"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={event => setPassword(event.target.value)}
                  placeholder="At least 8 characters"
                  minLength={mode === MODES.signin ? 1 : 8}
                  required
                  style={{ paddingRight: 48 }}
                />
                <button type="button" className="btn btn-ghost icon-btn" onClick={() => setShowPassword(value => !value)} aria-label={showPassword ? 'Hide password' : 'Show password'} style={{ position: 'absolute', right: 4, top: 4, minHeight: 36, width: 36, minWidth: 36 }}>
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </span>
            </label>
          )}

          {mode === MODES.update && (
            <label>
              <span className="label">Confirm password</span>
              <input className="input" type={showPassword ? 'text' : 'password'} value={confirmPassword} onChange={event => setConfirmPassword(event.target.value)} placeholder="Repeat your new password" required minLength={8} />
            </label>
          )}

          {error && <div className="alert alert-error">{error}</div>}
          {success && <div className="alert alert-success">{success}</div>}

          <button className="btn btn-primary" type="submit" disabled={loading} style={{ width: '100%' }}>
            {loading ? 'Working...' : MODE_LABELS[mode]}
          </button>

          <div className="split" style={{ alignItems: 'center' }}>
            <button type="button" className="btn btn-ghost" onClick={() => switchMode(mode === MODES.reset ? MODES.signin : MODES.reset)}>
              {mode === MODES.reset ? 'Back to sign in' : 'Forgot password?'}
            </button>
            <Link className="btn btn-ghost" to="/">Home</Link>
          </div>
        </form>
      </main>
    </div>
  )
}
