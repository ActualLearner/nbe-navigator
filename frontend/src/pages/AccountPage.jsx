import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AtSign, BriefcaseBusiness, Building2, KeyRound, LogOut, Save, UserCircle, X } from 'lucide-react'
import AppTopbar from '../components/AppTopbar'
import { useAuth } from '../hooks/useAuth'
import { api, getErrorMessage } from '../lib/api'
import { supabase } from '../lib/supabase'

const EMPTY_FORM = {
  full_name: '',
  organization: '',
  role: '',
  preferred_home: 'chat',
}

export default function AccountPage() {
  const navigate = useNavigate()
  const { user, signOut } = useAuth()
  const [form, setForm] = useState(EMPTY_FORM)
  const [accountStats, setAccountStats] = useState(null)
  const [email, setEmail] = useState(user?.email || '')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [identitySaving, setIdentitySaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError('')
    api.account.get()
      .then(data => {
        if (!alive) return
        setForm({
          full_name: data.full_name || '',
          organization: data.organization || '',
          role: data.role || '',
          preferred_home: data.preferred_home || 'chat',
        })
        setEmail(data.email || user?.email || '')
        setAccountStats(data.stats || null)
      })
      .catch(err => { if (alive) setError(getErrorMessage(err, 'Could not load account settings.')) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [user?.email])

  useEffect(() => {
    if (!success) return undefined
    const timer = window.setTimeout(() => setSuccess(''), 3600)
    return () => window.clearTimeout(timer)
  }, [success])

  function updateField(name, value) {
    setForm(prev => ({ ...prev, [name]: value }))
    setSuccess('')
    setError('')
  }

  async function saveProfile(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setSuccess('')
    try {
      const data = await api.account.update(form)
      setForm({
        full_name: data.full_name || '',
        organization: data.organization || '',
        role: data.role || '',
        preferred_home: data.preferred_home || 'chat',
      })
      setAccountStats(data.stats || null)
      setSuccess('Account settings saved.')
    } catch (err) {
      setError(getErrorMessage(err, 'Could not save account settings.'))
    } finally {
      setSaving(false)
    }
  }

  async function updateEmail(event) {
    event.preventDefault()
    setIdentitySaving(true)
    setError('')
    setSuccess('')
    try {
      const trimmed = email.trim()
      if (!trimmed) throw new Error('Enter an email address.')
      const { error: authError } = await supabase.auth.updateUser({ email: trimmed })
      if (authError) throw authError
      setSuccess('Email update started. Check your email to confirm the change if required.')
    } catch (err) {
      setError(err.message || 'Could not update email.')
    } finally {
      setIdentitySaving(false)
    }
  }

  async function updatePassword(event) {
    event.preventDefault()
    setIdentitySaving(true)
    setError('')
    setSuccess('')
    try {
      if (password.length < 8) throw new Error('Password must be at least 8 characters.')
      const { error: authError } = await supabase.auth.updateUser({ password })
      if (authError) throw authError
      setPassword('')
      setSuccess('Password updated.')
    } catch (err) {
      setError(err.message || 'Could not update password.')
    } finally {
      setIdentitySaving(false)
    }
  }

  async function handleSignOut() {
    await signOut()
    navigate('/', { replace: true })
  }

  return (
    <div className="app-page">
      <AppTopbar user={user} />

      <main className="page-grid account-page">
        <section className="split account-hero">
          <div className="stack" style={{ gap: 12 }}>
            <div className="cluster">
              <span className="badge badge-accent">Workspace profile</span>
              <span className="badge">Account access</span>
            </div>
            <h1 className="section-title">Account settings</h1>
            <p className="section-copy">Update your profile, default workspace, email, and password.</p>
          </div>
          <div className="metric" style={{ minWidth: 220 }}>
            <div className="metric-value">{accountStats?.saved_documents?.toLocaleString?.() ?? '...'}</div>
            <div className="metric-label">saved documents</div>
          </div>
        </section>

        {error && <div className="alert alert-error account-alert">{error}</div>}
        {success && (
          <div className="alert alert-success account-alert notice-alert" role="status">
            <span>{success}</span>
            <button className="btn btn-ghost icon-btn notice-close" type="button" onClick={() => setSuccess('')} aria-label="Dismiss notice"><X size={16} /></button>
          </div>
        )}

        {loading ? (
          <section className="surface account-loading">
            <p className="secondary">Loading account settings...</p>
          </section>
        ) : (
          <section className="account-layout">
            <form className="surface stack account-card" onSubmit={saveProfile}>
              <div>
                <p className="section-kicker">App settings</p>
                <h2 className="panel-title">Profile</h2>
              </div>

              <label>
                <span className="label">Full name</span>
                <span className="input-shell">
                  <UserCircle size={16} />
                  <input className="input input-with-icon" value={form.full_name} onChange={event => updateField('full_name', event.target.value)} placeholder="Your name" maxLength={160} />
                </span>
              </label>

              <label>
                <span className="label">Organization</span>
                <span className="input-shell">
                  <Building2 size={16} />
                  <input className="input input-with-icon" value={form.organization} onChange={event => updateField('organization', event.target.value)} placeholder="Company, institution, or team" maxLength={160} />
                </span>
              </label>

              <label>
                <span className="label">Role</span>
                <span className="input-shell">
                  <BriefcaseBusiness size={16} />
                  <input className="input input-with-icon" value={form.role} onChange={event => updateField('role', event.target.value)} placeholder="Founder, compliance, engineering..." maxLength={120} />
                </span>
              </label>

              <label>
                <span className="label">Default workspace</span>
                <select className="select" value={form.preferred_home} onChange={event => updateField('preferred_home', event.target.value)}>
                  <option value="chat">Chat first</option>
                  <option value="documents">Documents first</option>
                </select>
              </label>

              <button className="btn btn-primary" type="submit" disabled={saving}>
                <Save size={16} />{saving ? 'Saving...' : 'Save settings'}
              </button>
            </form>

            <aside className="stack">
              <form className="surface stack account-card" onSubmit={updateEmail}>
                <div>
                  <p className="section-kicker">Identity</p>
                  <h2 className="panel-title">Email</h2>
                </div>
                <label>
                  <span className="label">Email address</span>
                  <span className="input-shell">
                    <AtSign size={16} />
                    <input className="input input-with-icon" type="email" value={email} onChange={event => setEmail(event.target.value)} required />
                  </span>
                </label>
                <button className="btn" type="submit" disabled={identitySaving}>Update email</button>
              </form>

              <form className="surface stack account-card" onSubmit={updatePassword}>
                <div>
                  <p className="section-kicker">Security</p>
                  <h2 className="panel-title">Password</h2>
                </div>
                <label>
                  <span className="label">New password</span>
                  <span className="input-shell">
                    <KeyRound size={16} />
                    <input className="input input-with-icon" type="password" value={password} onChange={event => setPassword(event.target.value)} placeholder="At least 8 characters" minLength={8} />
                  </span>
                </label>
                <button className="btn" type="submit" disabled={identitySaving || !password}>Update password</button>
              </form>

              <button className="btn account-signout-btn" onClick={handleSignOut} style={{ width: '100%', justifyContent: 'flex-start' }}>
                <LogOut size={16} />Sign out
              </button>
            </aside>
          </section>
        )}
      </main>
    </div>
  )
}
