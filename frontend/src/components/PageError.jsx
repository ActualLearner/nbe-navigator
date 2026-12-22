import { RotateCcw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'
import BrandLockup from './brand/BrandLockup'

const RELOADED_AT = 'birr.reloaded-at'
const ONCE_PER_MS = 60_000

/** Whether loading the page again may help; true at most once a minute. */
function claimReload() {
  try {
    if (!navigator.onLine || Date.now() - Number(window.sessionStorage.getItem(RELOADED_AT)) < ONCE_PER_MS) return false
    window.sessionStorage.setItem(RELOADED_AT, String(Date.now()))
    return true
  } catch {
    return false // Without storage we could not tell a second time from the first.
  }
}

/**
 * Any page that fails to load or draw. A release replaces the site's files, so
 * a tab opened before it asks for ones that are gone; loading the page again
 * gets the new ones, and the reader only sees this if that didn't help.
 */
export default function PageError() {
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (claimReload()) window.location.reload()
    else setFailed(true)
  }, [])

  if (!failed) return null
  return (
    <main className="grid min-h-dvh place-items-center bg-background px-6">
      <div className="flex max-w-sm flex-col items-start gap-4">
        <BrandLockup size="sm" to="/" />
        <h1 className="text-2xl">This page didn’t load</h1>
        <p className="text-sm leading-relaxed text-muted-foreground">Check your connection, then try again.</p>
        <Button onClick={() => window.location.reload()}><RotateCcw /> Try again</Button>
      </div>
    </main>
  )
}
