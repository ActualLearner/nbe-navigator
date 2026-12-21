import { lazy, Suspense, useState, useEffect, useCallback } from 'react'

import { Bell } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { api } from '../../lib/api'

const AlertDrawer = lazy(() => import('./AlertDrawer'))

export function AlertBell({ user }) {
  const [open, setOpen] = useState(false)
  const [drawerMounted, setDrawerMounted] = useState(false)
  const [unreadCount, setUnreadCount] = useState(0)

  const loadUnreadCount = useCallback(async () => {
    if (!user) return
    try {
      const res = await api.alerts.inbox({ page_size: 1 })
      if (typeof res?.unread_count === 'number') {
        setUnreadCount(res.unread_count)
      }
    } catch {
      // Quiet fail if network/auth not ready
    }
  }, [user])

  useEffect(() => {
    loadUnreadCount()
    // Poll unread count every 60 seconds when user is active
    const timer = setInterval(loadUnreadCount, 60000)
    return () => clearInterval(timer)
  }, [loadUnreadCount])

  if (!user) return null

  const displayCount = unreadCount > 9 ? '9+' : unreadCount

  return (
    <>
      <button
        type="button"
        onClick={() => {
          setDrawerMounted(true)
          setOpen((prev) => !prev)
        }}
        className="relative inline-flex size-8 shrink-0 items-center justify-center rounded-full text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors"
        aria-label={unreadCount > 0 ? `${unreadCount} unread notifications` : 'Notifications'}
        title="Notifications"
      >
        <Bell className="size-4" aria-hidden="true" />
        {unreadCount > 0 && (
          <span className="absolute -top-0.5 -right-0.5 flex min-w-4 h-4 items-center justify-center rounded-full bg-primary px-1 text-[10px] font-semibold text-primary-foreground leading-none animate-in zoom-in-50">
            {displayCount}
          </span>
        )}
      </button>

      {drawerMounted && (
        <Suspense fallback={null}>
          <AlertDrawer
            open={open}
            onOpenChange={setOpen}
            onUnreadCountChange={setUnreadCount}
          />
        </Suspense>
      )}
    </>
  )
}

export default AlertBell
