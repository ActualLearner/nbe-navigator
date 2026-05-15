import { useState, useEffect } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { supabase } from '../lib/supabase'
import { useAuth } from '../hooks/useAuth'

const MODES = { signin: 'signin', signup: 'signup', forgot: 'forgot' }

export default function AuthPage() {
  const [mode, setMode] = useState(MODES.signin)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const navigate = useNavigate()
  const { user } = useAuth()

  useEffect(() => { if (user) navigate('/chat', { replace: true }) }, [user, navigate])

  function reset() { setError(''); setSuccess('') }

  async function handleSubmit(e) {
    e.preventDefault()
    reset(); setLoading(true)
    try {
      if (mode === MODES.forgot) {
        const { error } = await supabase.auth.resetPasswordForEmail(email, {
          redirectTo: `${window.location.origin}/auth`,
        })
        if (error) throw error
        setSuccess('Password reset link sent — check your email.')
      } else if (mode === MODES.signin) {
        const { error } = await supabase.auth.signInWithPassword({ email, password })
        if (error) throw error
      } else {
        if (password.length < 8) throw new Error('Password must be at least 8 characters.')
        const { error } = await supabase.auth.signUp({ email, password })
        if (error) throw error
        setSuccess('Account created! Check your email to confirm before signing in.')
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const titles = {
    [MODES.signin]: { h: 'Welcome back', sub: 'Sign in to your account' },
    [MODES.signup]: { h: 'Create account', sub: 'Start using Birr AI for free' },
    [MODES.forgot]: { h: 'Reset password', sub: "We'll send you a reset link" },
  }

  return (
    <div style={{
      minHeight: '100dvh', display: 'flex',
      alignItems: 'center', justifyContent: 'center',
      background: 'var(--bg-base)', padding: '24px',
    }}>
      <div style={{ width: '100%', maxWidth: 380 }}>
        {/* Logo — links back to landing */}
        <Link to="/" style={{ textDecoration: 'none' }}>
          <div style={{ textAlign: 'center', marginBottom: 36 }}>
            <div style={{
              display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
              width: 48, height: 48, borderRadius: 14,
              background: 'var(--accent-soft)', border: '1px solid var(--accent-border)',
              marginBottom: 14, transition: 'border-color 0.15s',
            }}
              onMouseEnter={e => e.currentTarget.style.borderColor = 'var(--accent-text)'}
              onMouseLeave={e => e.currentTarget.style.borderColor = 'var(--accent-border)'}
            >
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
                <path d="M12 2L4 6v6c0 5.5 3.5 10.7 8 12 4.5-1.3 8-6.5 8-12V6L12 2z"
                  stroke="var(--accent-text)" strokeWidth="1.5" strokeLinejoin="round" />
                <path d="M9 12l2 2 4-4" stroke="var(--accent-text)" strokeWidth="1.5"
                  strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
            <h1 style={{ fontSize: 19, fontWeight: 600, color: 'var(--text-primary)', letterSpacing: '-0.02em' }}>
              NBE Navigator
            </h1>
            <p style={{ fontSize: 13, color: 'var(--text-tertiary)', marginTop: 3 }}>
              {titles[mode].sub}
            </p>
          </div>
        </Link>

        <div style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          borderRadius: 'var(--radius-xl)', padding: 28,
        }}>
          {/* Tab switcher — only for signin/signup */}
          {mode !== MODES.forgot && (
            <div style={{
              display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 4,
              background: 'var(--bg-base)', borderRadius: 'var(--radius-md)',
              padding: 4, marginBottom: 24,
            }}>
              {[MODES.signin, MODES.signup].map(m => (
                <button key={m} onClick={() => { setMode(m); reset() }}
                  style={{
                    padding: '8px 0', borderRadius: 'var(--radius-sm)',
                    border: 'none',
                    background: mode === m ? 'var(--bg-elevated)' : 'transparent',
                    color: mode === m ? 'var(--text-primary)' : 'var(--text-tertiary)',
                    fontSize: 13, fontWeight: 500,
                    cursor: 'pointer', fontFamily: 'inherit',
                    transition: 'all 0.2s var(--ease-smooth)',
                  }}>
                  {m === MODES.signin ? 'Sign in' : 'Sign up'}
                </button>
              ))}
            </div>
          )}

          <form onSubmit={handleSubmit}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <Field label="Email">
                <input
                  type="email" value={email} onChange={e => setEmail(e.target.value)}
                  placeholder="you@example.com" required
                  style={inputStyle}
                  onFocus={e => e.target.style.borderColor = 'var(--accent-border)'}
                  onBlur={e => e.target.style.borderColor = 'var(--border-default)'}
                />
              </Field>

              {mode !== MODES.forgot && (
                <Field label="Password">
                  <div style={{ position: 'relative' }}>
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={password} onChange={e => setPassword(e.target.value)}
                      placeholder="••••••••" required minLength={mode === MODES.signup ? 8 : 1}
                      style={{ ...inputStyle, paddingRight: 40 }}
                      onFocus={e => e.target.style.borderColor = 'var(--accent-border)'}
                      onBlur={e => e.target.style.borderColor = 'var(--border-default)'}
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword(v => !v)}
                      style={{
                        position: 'absolute', right: 10, top: '50%', transform: 'translateY(-50%)',
                        border: 'none', background: 'none', color: 'var(--text-tertiary)',
                        cursor: 'pointer', padding: 4, display: 'flex', alignItems: 'center',
                      }}
                    >
                      {showPassword ? <EyeOffIcon /> : <EyeIcon />}
                    </button>
                  </div>
                </Field>
              )}
            </div>

            {/* Forgot password link */}
            {mode === MODES.signin && (
              <button
                type="button"
                onClick={() => { setMode(MODES.forgot); reset() }}
                style={{
                  marginTop: 10, padding: 0, border: 'none', background: 'none',
                  color: 'var(--text-tertiary)', fontSize: 12, cursor: 'pointer',
                  fontFamily: 'inherit', transition: 'color 0.15s',
                }}
                onMouseEnter={e => e.currentTarget.style.color = 'var(--accent-text)'}
                onMouseLeave={e => e.currentTarget.style.color = 'var(--text-tertiary)'}
              >
                Forgot password?
              </button>
            )}

            {error && <Alert type="error">{error}</Alert>}
            {success && <Alert type="success">{success}</Alert>}

            <button
              type="submit" disabled={loading}
              style={{
                width: '100%', marginTop: 20,
                padding: '11px 0',
                background: loading ? 'var(--bg-active)' : 'var(--accent-soft)',
                border: '1px solid var(--accent-border)',
                borderRadius: 'var(--radius-md)',
                color: loading ? 'var(--text-tertiary)' : 'var(--accent-text)',
                fontSize: 14, fontWeight: 500,
                cursor: loading ? 'not-allowed' : 'pointer',
                fontFamily: 'inherit',
                transition: 'all 0.2s var(--ease-smooth)',
                transform: 'scale(1)',
              }}
              onMouseDown={e => { if (!loading) e.currentTarget.style.transform = 'scale(0.98)' }}
              onMouseUp={e => e.currentTarget.style.transform = 'scale(1)'}
              onMouseLeave={e => e.currentTarget.style.transform = 'scale(1)'}
            >
              {loading ? 'Please wait…'
                : mode === MODES.signin ? 'Sign in'
                  : mode === MODES.signup ? 'Create account'
                    : 'Send reset link'}
            </button>

            {/* Back to sign in when in forgot mode */}
            {mode === MODES.forgot && (
              <button
                type="button"
                onClick={() => { setMode(MODES.signin); reset() }}
                style={{
                  width: '100%', marginTop: 10, padding: '9px 0',
                  background: 'transparent', border: '1px solid var(--border-default)',
                  borderRadius: 'var(--radius-md)',
                  color: 'var(--text-secondary)', fontSize: 14, fontWeight: 500,
                  cursor: 'pointer', fontFamily: 'inherit',
                  transition: 'all 0.15s var(--ease-smooth)',
                }}
                onMouseEnter={e => { e.currentTarget.style.background = 'var(--bg-hover)'; e.currentTarget.style.color = 'var(--text-primary)' }}
                onMouseLeave={e => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.color = 'var(--text-secondary)' }}
              >
                ← Back to sign in
              </button>
            )}
          </form>
        </div>
      </div>
    </div>
  )
}

function Field({ label, children }) {
  return (
    <div>
      <label style={{ fontSize: 12, color: 'var(--text-secondary)', display: 'block', marginBottom: 6, fontWeight: 500 }}>
        {label}
      </label>
      {children}
    </div>
  )
}

function Alert({ type, children }) {
  const isError = type === 'error'
  return (
    <div style={{
      marginTop: 12, padding: '10px 12px',
      background: isError ? 'var(--red-soft)' : 'var(--green-soft)',
      border: `1px solid ${isError ? 'hsl(0,35%,22%)' : 'hsl(152,25%,20%)'}`,
      borderRadius: 'var(--radius-md)',
      color: isError ? 'hsl(0,60%,70%)' : 'hsl(152,45%,60%)',
      fontSize: 13, lineHeight: 1.5,
    }}>
      {children}
    </div>
  )
}

const inputStyle = {
  width: '100%', padding: '10px 12px',
  background: 'var(--bg-elevated)',
  border: '1px solid var(--border-default)',
  borderRadius: 'var(--radius-md)',
  color: 'var(--text-primary)', fontSize: 14,
  outline: 'none', fontFamily: 'inherit',
  transition: 'border-color 0.15s var(--ease-smooth)',
  display: 'block',
}

function EyeIcon() {
  return <svg width="15" height="15" viewBox="0 0 16 16" fill="none">
    <path d="M1 8s2.5-5 7-5 7 5 7 5-2.5 5-7 5-7-5-7-5z" stroke="currentColor" strokeWidth="1.3" />
    <circle cx="8" cy="8" r="2" stroke="currentColor" strokeWidth="1.3" />
  </svg>
}
function EyeOffIcon() {
  return <svg width="15" height="15" viewBox="0 0 16 16" fill="none">
    <path d="M2 2l12 12M6.5 6.6A2 2 0 0010 10M4 4.3C2.3 5.5 1 8 1 8s2.5 5 7 5c1.4 0 2.6-.4 3.7-1M7 3.1C7.3 3 7.7 3 8 3c4.5 0 7 5 7 5s-.7 1.4-2 2.7" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
  </svg>
}