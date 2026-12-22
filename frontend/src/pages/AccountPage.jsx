import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { LogOut } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Separator } from '@/components/ui/separator'
import { Skeleton } from '@/components/ui/skeleton'
import EmailForm from '../components/account/EmailForm'
import PasswordForm from '../components/account/PasswordForm'
import ProfileForm from '../components/account/ProfileForm'
import SavedDocuments from '../components/account/SavedDocuments'
import EmailAlertsCard from '../components/alerts/EmailAlertsCard'
import AppTopbar from '../components/AppTopbar'
import Seo from '../components/Seo'
import { useAuth } from '../hooks/useAuth'
import { api, getErrorMessage } from '../lib/api'
import { formatDay } from '../lib/format'

function useAccount() {
  const [account, setAccount] = useState(/** @type {any} */ (null))
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let alive = true
    setError('')
    api.account.get()
      .then(data => { if (alive) setAccount(data) })
      .catch(err => { if (alive) setError(getErrorMessage(err, 'Could not load your account.')) })
    return () => { alive = false }
  }, [attempt])
  return {
    account,
    error,
    retry: () => setAttempt(n => n + 1),
    update: changes => setAccount(prev => ({ ...prev, ...changes })),
  }
}

function Section({ title, children }) {
  return (
    <Card className="p-6">
      <h2 className="mb-4 font-sans text-xs font-normal tracking-normal text-muted-foreground">{title}</h2>
      {children}
    </Card>
  )
}

function Settings({ account, onChange }) {
  const { signOut } = useAuth()
  const navigate = useNavigate()
  return (
    <div className="mt-7 grid gap-5 min-[780px]:grid-cols-[1fr_280px] min-[780px]:items-start">
      <div className="min-w-0 space-y-5">
        <EmailAlertsCard />
        <Section title="Profile"><ProfileForm account={account} /></Section>
        <Section title="Signing in">
          <EmailForm email={account.email} onChanged={email => onChange({ email })} />
          <Separator className="my-6" />
          <PasswordForm email={account.email} hasPassword={account.has_password} onSet={() => onChange({ has_password: true })} />
        </Section>
      </div>
      <aside className="space-y-5" aria-label="Your account">
        <Section title="Saved documents"><SavedDocuments /></Section>
        <div className="space-y-3 px-1">
          <p className="text-[13px] text-muted-foreground">Member since {formatDay(account.created_at, { month: 'long', year: 'numeric' })}</p>
          <Button variant="secondary" className="text-destructive" onClick={async () => { await signOut(); navigate('/', { replace: true }) }}>
            <LogOut aria-hidden="true" />Sign out
          </Button>
        </div>
      </aside>
    </div>
  )
}

function AccountPage() {
  const { account, error, retry, update } = useAccount()
  return (
    <div className="grain flex h-dvh flex-col overflow-hidden bg-background">
      <Seo title="Account · Birr AI" description="Manage your Birr AI profile, saved documents, and document alerts." path="/account" />
      <AppTopbar />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <main className="container max-w-4xl py-10 pb-20">
          <h1 className="font-display text-3xl">Account</h1>
          {account && <Settings account={account} onChange={update} />}
          {!account && error && (
            <div className="mt-7 space-y-4">
              <p role="alert" className="text-sm text-destructive">{error}</p>
              <Button onClick={retry}>Try again</Button>
            </div>
          )}
          {!account && !error && (
            <div className="mt-7 grid gap-5 min-[780px]:grid-cols-[1fr_280px]" role="status" aria-label="Loading your account">
              <Skeleton className="h-96 w-full rounded-xl" />
              <Skeleton className="h-40 w-full rounded-xl" />
            </div>
          )}
        </main>
      </div>
    </div>
  )
}

export { AccountPage as Component }
export default AccountPage
