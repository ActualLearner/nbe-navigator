import { lazy, Suspense, useEffect, useState } from 'react'
import { Bell } from 'lucide-react'
import { api } from '../../lib/api'

const AlertDrawer = lazy(() => import('./AlertDrawer'))
const MINUTE = 60_000

/** How many alerts are unread, asked every minute while someone is looking. */
function useUnreadAlerts() {
  const [unread, setUnread] = useState(0)
  useEffect(() => {
    const check = () => {
      if (document.hidden) return
      api.alerts.inbox({ page_size: 1 })
        .then(({ unread_count }) => setUnread(unread_count))
        .catch(() => {}) // the next minute asks again
    }
    check()
    const timer = setInterval(check, MINUTE)
    document.addEventListener('visibilitychange', check)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', check)
    }
  }, [])
  return { unread, setUnread }
}

export default function AlertBell() {
  const { unread, setUnread } = useUnreadAlerts()
  // undefined until the first click, which loads the drawer's code.
  const [open, setOpen] = useState(/** @type {boolean | undefined} */ (undefined))

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="relative inline-flex size-8 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground"
        aria-label={unread > 0 ? `${unread} unread notifications` : 'Notifications'}
      >
        <Bell className="size-4" aria-hidden="true" />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-primary px-1 text-[10px] leading-none text-primary-foreground">
            {unread > 9 ? '9+' : unread}
          </span>
        )}
      </button>
      {open !== undefined && (
        <Suspense fallback={null}>
          <AlertDrawer open={open} onOpenChange={setOpen} onUnreadCountChange={setUnread} />
        </Suspense>
      )}
    </>
  )
}
