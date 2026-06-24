import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AtSign, BriefcaseBusiness, Building2, KeyRound, Loader2, LogOut, Save, UserCircle } from 'lucide-react'
import { toast } from 'sonner'
import AppTopbar from '../components/AppTopbar'
import { useAuth } from '../hooks/useAuth'
import { api, getErrorMessage } from '../lib/api'
import { supabase } from '../lib/supabase'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from '@/components/ui/select'

const EMPTY_FORM = { full_name: '', organization: '', role: '', preferred_home: 'chat' }

function Field({ icon: Icon, ...props }) {
  return (
    <div className="relative">
      <Icon className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
      <Input className="pl-9" {...props} />
    </div>
  )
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
        setAccountStats(data.stats || null)
      })
      .catch(err => { if (alive) toast.error(getErrorMessage(err, 'Could not load account settings.')) })
      .finally(() => { if (alive) setLoading(false) })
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
    setIdentitySaving(true)
    try {
      const trimmed = email.trim()
      if (!trimmed) throw new Error('Enter an email address.')
      const { error: authError } = await supabase.auth.updateUser({ email: trimmed })
      if (authError) throw authError
      toast.success('Email update started. Check your inbox to confirm the change if required.')
    } catch (err) {
      toast.error(err.message || 'Could not update email.')
    } finally {
      setIdentitySaving(false)
    }
  }

  async function updatePassword(event) {
    event.preventDefault()
    setIdentitySaving(true)
    try {
      if (password.length < 8) throw new Error('Password must be at least 8 characters.')
      const { error: authError } = await supabase.auth.updateUser({ password })
      if (authError) throw authError
      setPassword('')
      toast.success('Password updated.')
    } catch (err) {
      toast.error(err.message || 'Could not update password.')
    } finally {
      setIdentitySaving(false)
    }
  }

  async function handleSignOut() {
    await signOut()
    navigate('/', { replace: true })
  }

  return (
    <div className="min-h-dvh bg-background">
      <AppTopbar user={user} />
      <main className="container max-w-5xl py-8">
        <section className="mb-8 flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <Badge variant="secondary" className="mb-3 font-mono font-normal">Workspace profile</Badge>
            <h1 className="font-serif text-4xl tracking-tight">Account settings</h1>
            <p className="mt-2 text-muted-foreground">Update your profile, default workspace, email, and password.</p>
          </div>
          <Card className="px-5 py-4">
            <div className="font-mono text-2xl font-semibold">{accountStats?.saved_documents?.toLocaleString?.() ?? '…'}</div>
            <div className="text-xs text-muted-foreground">saved documents</div>
          </Card>
        </section>

        {loading ? (
          <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
            <Skeleton className="h-96 w-full rounded-lg" />
            <Skeleton className="h-96 w-full rounded-lg" />
          </div>
        ) : (
          <div className="grid gap-6 lg:grid-cols-[1fr_360px] lg:items-start">
            <Card asChild>
              <form onSubmit={saveProfile}>
                <CardHeader>
                  <p className="font-mono text-[11px] uppercase tracking-wide text-primary">App settings</p>
                  <CardTitle>Profile</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-2">
                    <Label htmlFor="full_name">Full name</Label>
                    <Field icon={UserCircle} id="full_name" value={form.full_name} onChange={e => updateField('full_name', e.target.value)} placeholder="Your name" maxLength={160} />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="organization">Organization</Label>
                    <Field icon={Building2} id="organization" value={form.organization} onChange={e => updateField('organization', e.target.value)} placeholder="Company, institution, or team" maxLength={160} />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="role">Role</Label>
                    <Field icon={BriefcaseBusiness} id="role" value={form.role} onChange={e => updateField('role', e.target.value)} placeholder="Founder, compliance, engineering…" maxLength={120} />
                  </div>
                  <div className="space-y-2">
                    <Label>Default workspace</Label>
                    <Select value={form.preferred_home} onValueChange={v => updateField('preferred_home', v)}>
                      <SelectTrigger><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="chat">Chat first</SelectItem>
                        <SelectItem value="documents">Documents first</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <Button type="submit" disabled={saving}>
                    {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
                    {saving ? 'Saving…' : 'Save settings'}
                  </Button>
                </CardContent>
              </form>
            </Card>

            <aside className="space-y-6">
              <Card asChild>
                <form onSubmit={updateEmail}>
                  <CardHeader>
                    <p className="font-mono text-[11px] uppercase tracking-wide text-primary">Identity</p>
                    <CardTitle>Email</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="space-y-2">
                      <Label htmlFor="email">Email address</Label>
                      <Field icon={AtSign} id="email" type="email" value={email} onChange={e => setEmail(e.target.value)} required />
                    </div>
                    <Button type="submit" variant="outline" disabled={identitySaving}>Update email</Button>
                  </CardContent>
                </form>
              </Card>

              <Card asChild>
                <form onSubmit={updatePassword}>
                  <CardHeader>
                    <p className="font-mono text-[11px] uppercase tracking-wide text-primary">Security</p>
                    <CardTitle>Password</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="space-y-2">
                      <Label htmlFor="new_password">New password</Label>
                      <Field icon={KeyRound} id="new_password" type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="At least 8 characters" minLength={8} />
                    </div>
                    <Button type="submit" variant="outline" disabled={identitySaving || !password}>Update password</Button>
                  </CardContent>
                </form>
              </Card>

              <Button variant="outline" className="w-full justify-start text-destructive hover:text-destructive" onClick={handleSignOut}>
                <LogOut className="h-4 w-4" />Sign out
              </Button>
            </aside>
          </div>
        )}
      </main>
    </div>
  )
}
