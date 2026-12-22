import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bell, Loader2, Plus, X } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { toast } from '../../hooks/useToast'
import { api, getErrorMessage } from '../../lib/api'

function Row({ children, removeLabel, onRemove }) {
  return (
    <li className="flex items-center justify-between gap-3 py-2.5 text-[13.5px]">
      <span className="flex min-w-0 items-start gap-2">
        <Bell aria-hidden="true" className="mt-0.5 size-3.5 shrink-0 text-verdigris" />
        <span className="min-w-0">{children}</span>
      </span>
      <button
        type="button"
        onClick={onRemove}
        aria-label={removeLabel}
        className="shrink-0 rounded p-1 text-muted-foreground transition-colors hover:text-destructive"
      >
        <X className="size-4" />
      </button>
    </li>
  )
}

const sourceLabel = sub => (sub.source ? sub.source_name || sub.source : 'All sources')

/** What this account gets emails about: new documents by source, and followed laws. */
export default function EmailAlertsCard() {
  const [subs, setSubs] = useState(/** @type {any[] | null} */ (null))
  const [laws, setLaws] = useState(/** @type {any[]} */ ([]))
  const [sources, setSources] = useState(/** @type {any[]} */ ([]))
  const [picked, setPicked] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let alive = true
    const load = (request, set) => request
      .catch(() => [])
      .then(data => { if (alive) set(Array.isArray(data) ? data : []) })
    load(api.alerts.subscriptions(), setSubs)
    load(api.alerts.watchlist(), setLaws)
    load(api.sources.list(), setSources)
    return () => { alive = false }
  }, [])

  async function subscribe(event) {
    event.preventDefault()
    setBusy(true)
    try {
      // An empty choice means all sources.
      const created = await api.alerts.subscribe(picked || null)
      setSubs(prev => [...(prev || []), created])
      setPicked('')
      toast.success('Email alerts on.')
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not turn on email alerts.'))
    } finally {
      setBusy(false)
    }
  }

  async function unsubscribe(sub) {
    try {
      await api.alerts.unsubscribe(sub.id)
      setSubs(prev => (prev || []).filter(s => s.id !== sub.id))
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not turn off this alert.'))
    }
  }

  async function unfollow(entry) {
    try {
      await api.alerts.unwatch(entry.id)
      setLaws(prev => prev.filter(l => l.id !== entry.id))
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not stop following this law.'))
    }
  }

  const everything = (subs || []).some(sub => !sub.source)
  const available = sources.filter(s => !(subs || []).some(sub => sub.source === s.slug))

  return (
    <Card>
      <CardContent className="pt-6">
        <h2 className="font-sans text-xs font-normal tracking-normal text-muted-foreground">Email alerts</h2>
        <p className="mt-3 text-[13px] text-muted-foreground">
          New documents, in one email on the day they are found.
        </p>

        {subs?.length > 0 && (
          <ul className="mt-3 divide-y">
            {subs.map(sub => (
              <Row key={sub.id} removeLabel={`Stop emails from ${sourceLabel(sub)}`} onRemove={() => unsubscribe(sub)}>
                {sourceLabel(sub)}
              </Row>
            ))}
          </ul>
        )}

        {subs && !everything && sources.length > 0 && (
          <form onSubmit={subscribe} className="mt-4 flex gap-2.5">
            <select
              value={picked}
              onChange={e => setPicked(e.target.value)}
              aria-label="Choose a source for email alerts"
              className="h-9 w-full min-w-0 rounded-xl border border-input bg-background px-3 text-[13.5px] outline-none transition-colors focus:border-primary/50"
            >
              <option value="">All sources</option>
              {available.map(s => (
                <option key={s.slug} value={s.slug}>{s.name}</option>
              ))}
            </select>
            <Button type="submit" variant={subs.length ? 'secondary' : 'default'} disabled={busy}>
              {busy ? <Loader2 className="size-4 animate-spin" /> : <Plus className="size-4" />}
              Email me
            </Button>
          </form>
        )}

        {laws.length > 0 && (
          <>
            <p className="mt-6 text-[13px] text-muted-foreground">
              Laws you follow. You get an email when a later law changes one.
            </p>
            <ul className="mt-2 divide-y">
              {laws.map(entry => (
                <Row key={entry.id} removeLabel={`Stop following ${entry.document.title}`} onRemove={() => unfollow(entry)}>
                  <Link to={`/documents/${entry.document.id}`} className="transition-colors hover:text-primary">
                    {entry.document.title}
                  </Link>
                </Row>
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  )
}
