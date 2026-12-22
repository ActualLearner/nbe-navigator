import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Bell, Bookmark, Loader2, LogOut, Plus, X } from 'lucide-react'
import { toast } from '@/hooks/useToast'

import AppTopbar from '../components/AppTopbar'
import Seo from '../components/Seo'
import { useAuth } from '../hooks/useAuth'
import { api, getErrorMessage } from '../lib/api'
import { auth } from '../lib/auth'
import { shownError } from '../lib/errors'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import CodeInput from '@/components/CodeInput'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Separator } from '@/components/ui/separator'

const EMPTY_FORM = { full_name: '', organization: '', role: '', preferred_home: 'chat' }

const HOME_OPTIONS = [
  { value: 'chat', label: 'Chat' },
  { value: 'documents', label: 'Documents' },
]

function Overline({ children, className = '' }) {
  return (
    <p className={cn('text-xs text-muted-foreground', className)}>
      {children}
    </p>
  )
}

function memberSince(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleDateString('en-US', { month: 'short', year: 'numeric' })
}

function subscriptionLabel(sub) {
  return sub.source ? sub.source_name || sub.source : 'All sources'
}

function NotificationsCard() {
  const [subs, setSubs] = useState(null)
  const [sources, setSources] = useState([])
  const [picked, setPicked] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let alive = true
    api.alerts.subscriptions()
      .then(data => { if (alive) setSubs(Array.isArray(data) ? data : []) })
      .catch(() => { if (alive) setSubs([]) })
    api.sources.list()
      .then(data => { if (alive) setSources(Array.isArray(data) ? data : []) })
      .catch(() => {})
    return () => { alive = false }
  }, [])

  async function addSubscription(event) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    try {
      // Empty choice means all sources.
      const created = await api.alerts.subscribe(picked === '' ? null : picked)
      setSubs(prev => [...(prev || []), created])
      setPicked('')
      toast.success('Email alerts on.')
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not subscribe.'))
    } finally {
      setBusy(false)
    }
  }

  async function removeSubscription(id) {
    try {
      await api.alerts.unsubscribe(id)
      setSubs(prev => (prev || []).filter(s => s.id !== id))
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not unsubscribe.'))
    }
  }

  const availableSources = sources.filter(
    s => !(subs || []).some(sub => sub.source === s.slug),
  )

  return (
    <Card>
      <CardContent className="pt-6">
        <Overline>Notifications</Overline>
        <p className="mt-3 text-[13px] text-muted-foreground">
          Get an email when new documents land.
        </p>

        {(subs || []).length > 0 && (
          <div className="mt-4 divide-y">
            {subs.map(sub => (
              <div key={sub.id} className="flex items-center justify-between py-2.5 text-[13.5px]">
                <span className="flex min-w-0 items-center gap-2">
                  <Bell className="h-3.5 w-3.5 shrink-0 text-verdigris" />
                  {subscriptionLabel(sub)}
                </span>
                <button
                  type="button"
                  onClick={() => removeSubscription(sub.id)}
                  aria-label={`Unsubscribe from ${subscriptionLabel(sub)}`}
                  className="rounded p-1 text-muted-foreground transition-colors hover:text-destructive"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        )}
        {subs?.length === 0 && (
          <p className="mt-4 text-[13px] text-muted-foreground">
            No alerts yet — pick a source below to start.
          </p>
        )}

        {sources.length > 0 && (
          <form onSubmit={addSubscription} className="mt-4 flex gap-2.5">
            <select
              value={picked}
              onChange={e => setPicked(e.target.value)}
              aria-label="Choose a source for email alerts"
              className="h-9 w-full rounded-lg border border-input bg-background px-3 text-[13.5px] outline-none transition-colors focus:border-primary/50"
            >
              <option value="">All sources</option>
              {availableSources.map(s => (
                <option key={s.slug} value={s.slug}>{s.name}</option>
              ))}
            </select>
            <Button type="submit" variant="outline" disabled={busy}>
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
              Add
            </Button>
          </form>
        )}
      </CardContent>
    </Card>
  )
}

function AccountPage() {
  const navigate = useNavigate()
  const { user, signOut } = useAuth()
  const [form, setForm] = useState(EMPTY_FORM)
  const [accountStats, setAccountStats] = useState(null)
  const [createdAt, setCreatedAt] = useState(null)
  const [email, setEmail] = useState(user?.email || '')
  const [accountEmail, setAccountEmail] = useState(user?.email || '')
  const [emailCodeSentTo, setEmailCodeSentTo] = useState('')
  const [emailCode, setEmailCode] = useState('')
  const [hasPassword, setHasPassword] = useState(false)
  const [currentPassword, setCurrentPassword] = useState('')
  const [password, setPassword] = useState('')
  const [passwordConfirm, setPasswordConfirm] = useState('')
  const [passwordCodeSent, setPasswordCodeSent] = useState(false)
  const [passwordCode, setPasswordCode] = useState('')
  const [savedDocs, setSavedDocs] = useState(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [emailSaving, setEmailSaving] = useState(false)
  const [passwordSaving, setPasswordSaving] = useState(false)

  useEffect(() => {
    let alive = true
    setLoading(true)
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
        setAccountEmail(data.email || user?.email || '')
        setHasPassword(Boolean(data.has_password))
        setAccountStats(data.stats || null)
        setCreatedAt(data.created_at || null)
      })
      .catch(err => { if (alive) toast.error(getErrorMessage(err, 'Could not load account settings.')) })
      .finally(() => { if (alive) setLoading(false) })

    api.documents.saved({ page_size: 3 })
      .then(data => {
        if (!alive) return
        setSavedDocs(Array.isArray(data) ? data.slice(0, 3) : data?.results?.slice(0, 3) || [])
      })
      .catch(() => { if (alive) setSavedDocs([]) })

    return () => { alive = false }
  }, [user?.email])

  function updateField(name, value) {
    setForm(prev => ({ ...prev, [name]: value }))
  }

  async function saveProfile(event) {
    event.preventDefault()
    setSaving(true)
    try {
      const data = await api.account.update(form)
      setForm({
        full_name: data.full_name || '',
        organization: data.organization || '',
        role: data.role || '',
        preferred_home: data.preferred_home || 'chat',
      })
      setAccountStats(data.stats || null)
      toast.success('Account settings saved.')
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not save account settings.'))
    } finally {
      setSaving(false)
    }
  }

  async function updateEmail(event) {
    event.preventDefault()
    setEmailSaving(true)
    try {
      const trimmed = email.trim().toLowerCase()
      if (!trimmed) throw shownError('Enter an email address.')
      if (!emailCodeSentTo) {
        const { error } = await auth.requestEmailChange(trimmed)
        if (error) throw error
        setEmailCodeSentTo(trimmed)
        toast.success(`We sent a 6-digit code to ${trimmed}.`)
        return
      }
      const { data, error } = await auth.confirmEmailChange(emailCodeSentTo, emailCode)
      if (error) throw error
      setAccountEmail(data.user.email)
      setEmail(data.user.email)
      setEmailCodeSentTo('')
      setEmailCode('')
      toast.success('Email updated.')
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not update email.'))
    } finally {
      setEmailSaving(false)
    }
  }

  async function updatePassword(event) {
    event.preventDefault()
    setPasswordSaving(true)
    try {
      if (!hasPassword && !passwordCodeSent) {
        // A first password is set with an emailed code, never by the session
        // alone, so a borrowed session cannot lock the owner out.
        const { error } = await auth.forgotPassword(accountEmail)
        if (error) throw error
        setPasswordCodeSent(true)
        toast.success(`We sent a 6-digit code to ${accountEmail}.`)
        return
      }
      if (password.length < 8) throw shownError('Password must be at least 8 characters.')
      if (password !== passwordConfirm) throw shownError('Passwords do not match.')
      const { error } = hasPassword
        ? await auth.changePassword({ currentPassword, password })
        : await auth.resetPassword({ email: accountEmail, code: passwordCode, password })
      if (error) throw error
      setHasPassword(true)
      setPasswordCodeSent(false)
      setPasswordCode('')
      setCurrentPassword('')
      setPassword('')
      setPasswordConfirm('')
      toast.success(hasPassword ? 'Password updated. Other devices were signed out.' : 'Password set.')
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not update password.'))
    } finally {
      setPasswordSaving(false)
    }
  }

  async function handleSignOut() {
    await signOut()
    navigate('/', { replace: true })
  }

  return (
    <div className="grain flex h-dvh flex-col overflow-hidden bg-background">
      <Seo title="Account · Birr AI" description="Manage your Birr AI profile, saved documents, and document alerts." path="/account" />
      <AppTopbar user={user} />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <main className="container max-w-4xl py-10 pb-20">
          <h1 className="font-display text-3xl">Account</h1>

          {loading ? (
            <div className="mt-7 grid gap-5 min-[780px]:grid-cols-[1fr_280px]">
              <Skeleton className="h-96 w-full rounded-xl" />
              <Skeleton className="h-64 w-full rounded-xl" />
            </div>
          ) : (
            <div className="mt-7 grid gap-5 min-[780px]:grid-cols-[1fr_280px] min-[780px]:items-start">
              <div className="min-w-0 space-y-5">
                <NotificationsCard />

                <Card>
                  <form onSubmit={saveProfile}>
                    <CardContent className="pt-6">
                      <Overline>Profile</Overline>
                      <div className="mt-4 space-y-4">
                        <div className="space-y-2">
                          <Label htmlFor="full_name">Full name</Label>
                          <Input id="full_name" value={form.full_name} onChange={e => updateField('full_name', e.target.value)} placeholder="Your name" maxLength={160} />
                        </div>
                        <div className="space-y-2">
                          <Label htmlFor="organization">Organization</Label>
                          <Input id="organization" value={form.organization} onChange={e => updateField('organization', e.target.value)} placeholder="Company, institution, or team" maxLength={160} />
                        </div>
                        <div className="space-y-2">
                          <Label htmlFor="role">Role</Label>
                          <Input id="role" value={form.role} onChange={e => updateField('role', e.target.value)} placeholder="Founder, compliance, engineering…" maxLength={120} />
                        </div>
                        <div className="space-y-2">
                          <Label>Preferred home page</Label>
                          <div className="flex gap-2.5" role="radiogroup" aria-label="Preferred home page">
                            {HOME_OPTIONS.map(option => {
                              const active = form.preferred_home === option.value
                              return (
                                <button
                                  key={option.value}
                                  type="button"
                                  role="radio"
                                  aria-checked={active}
                                  onClick={() => updateField('preferred_home', option.value)}
                                  className={cn(
                                    'flex-1 rounded-lg border px-3 py-2.5 text-center text-[13.5px] transition-colors',
                                    active
                                      ? 'border-primary bg-accent font-normal text-primary'
                                      : 'text-muted-foreground hover:border-primary/40 hover:text-foreground'
                                  )}
                                >
                                  {option.label}
                                </button>
                              )
                            })}
                          </div>
                        </div>
                        <Button type="submit" disabled={saving} className="transition-transform hover:scale-[1.02] active:scale-[0.98]">
                          {saving && <Loader2 className="h-4 w-4 animate-spin" />}
                          {saving ? 'Saving…' : 'Save changes'}
                        </Button>
                      </div>
                    </CardContent>
                  </form>
                </Card>

                <Card>
                  <CardContent className="pt-6">
                    <Overline>Security</Overline>

                    <form onSubmit={updateEmail} className="mt-4 space-y-3">
                      <div className="space-y-2">
                        <Label htmlFor="email">Email address</Label>
                        <Input
                          id="email"
                          type="email"
                          value={email}
                          onChange={e => { setEmail(e.target.value); setEmailCodeSentTo(''); setEmailCode('') }}
                          required
                        />
                        <p className="text-xs text-muted-foreground">
                          {emailCodeSentTo
                            ? `Enter the code we sent to ${emailCodeSentTo}.`
                            : 'Changing your email sends a 6-digit code to the new address.'}
                        </p>
                      </div>
                      {emailCodeSentTo && (
                        <div className="space-y-2">
                          <Label htmlFor="email_code">Code</Label>
                          <CodeInput id="email_code" value={emailCode} onChange={setEmailCode} />
                        </div>
                      )}
                      <Button
                        type="submit"
                        variant="outline"
                        disabled={emailSaving || (!emailCodeSentTo && email.trim().toLowerCase() === accountEmail)}
                      >
                        {emailSaving && <Loader2 className="h-4 w-4 animate-spin" />}
                        {emailSaving ? 'Working…' : emailCodeSentTo ? 'Confirm new email' : 'Send code'}
                      </Button>
                    </form>

                    <Separator className="my-6" />

                    <form onSubmit={updatePassword} className="space-y-3">
                      {!hasPassword && !passwordCodeSent && (
                        <p className="text-sm text-muted-foreground">
                          You sign in with emailed codes. Add a password to also sign in with one.
                        </p>
                      )}
                      {hasPassword && (
                        <div className="space-y-2">
                          <Label htmlFor="current_password">Current password</Label>
                          <Input id="current_password" type="password" value={currentPassword} onChange={e => setCurrentPassword(e.target.value)} autoComplete="current-password" required />
                        </div>
                      )}
                      {passwordCodeSent && (
                        <div className="space-y-2">
                          <Label htmlFor="password_code">Code sent to {accountEmail}</Label>
                          <CodeInput id="password_code" value={passwordCode} onChange={setPasswordCode} />
                        </div>
                      )}
                      {(hasPassword || passwordCodeSent) && (
                        <>
                          <div className="space-y-2">
                            <Label htmlFor="new_password">New password</Label>
                            <Input id="new_password" type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="At least 8 characters" minLength={8} autoComplete="new-password" />
                          </div>
                          <div className="space-y-2">
                            <Label htmlFor="confirm_password">Confirm new password</Label>
                            <Input id="confirm_password" type="password" value={passwordConfirm} onChange={e => setPasswordConfirm(e.target.value)} minLength={8} autoComplete="new-password" />
                          </div>
                        </>
                      )}
                      <Button
                        type="submit"
                        variant="outline"
                        disabled={passwordSaving || ((hasPassword || passwordCodeSent) && (!password || !passwordConfirm))}
                      >
                        {passwordSaving && <Loader2 className="h-4 w-4 animate-spin" />}
                        {passwordSaving
                          ? 'Working…'
                          : hasPassword ? 'Update password' : passwordCodeSent ? 'Set password' : 'Add a password'}
                      </Button>
                    </form>
                  </CardContent>
                </Card>

                <Button variant="outline" onClick={handleSignOut} className="text-destructive hover:text-destructive">
                  <LogOut className="h-4 w-4" />Sign out
                </Button>
              </div>

              <aside className="space-y-4">
                <Card>
                  <CardContent className="pt-5">
                    <h2 className="font-display text-sm">Your activity</h2>
                    <div className="mt-3 flex items-center justify-between border-t py-2.5 text-[13.5px]">
                      <span className="text-muted-foreground">Saved documents</span>
                      <b className="tabular-nums">
                        {accountStats?.saved_documents?.toLocaleString?.() ?? '—'}
                      </b>
                    </div>
                    <div className="flex items-center justify-between border-t py-2.5 text-[13.5px]">
                      <span className="text-muted-foreground">Member since</span>
                      <b className="font-normal">{memberSince(createdAt)}</b>
                    </div>
                  </CardContent>
                </Card>

                <Card>
                  <CardContent className="pt-5">
                    <h2 className="font-display text-sm">Saved documents</h2>
                    {savedDocs === null && (
                      <div className="mt-3 space-y-2">
                        <Skeleton className="h-5 w-full" />
                        <Skeleton className="h-5 w-4/5" />
                      </div>
                    )}
                    {savedDocs?.length === 0 && (
                      <p className="mt-3 text-[13px] text-muted-foreground">
                        Nothing saved yet — tap the heart on any document to keep it here.
                      </p>
                    )}
                    {savedDocs?.length > 0 && (
                      <div className="mt-2 divide-y">
                        {savedDocs.map(doc => (
                          <Link
                            key={doc.id}
                            to={`/documents/${doc.id}`}
                            className="flex items-start gap-2 py-2.5 text-[13px] leading-snug text-foreground transition-colors hover:text-primary"
                          >
                            <Bookmark aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 fill-verdigris text-verdigris" />
                            <span className="min-w-0">{doc.display_title || doc.title || doc.filename}</span>
                          </Link>
                        ))}
                      </div>
                    )}
                    <Link
                      to="/documents?saved=true"
                      className="mt-3 inline-block text-xs text-primary transition-colors hover:underline"
                    >
                      View all →
                    </Link>
                  </CardContent>
                </Card>
              </aside>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}

export { AccountPage as Component }
export default AccountPage
