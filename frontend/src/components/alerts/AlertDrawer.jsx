import { useState, useEffect, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, Check, CheckCheck, FileText, Loader2 } from 'lucide-react'

import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { ScrollArea } from '@/components/ui/scroll-area'
import { api, getErrorMessage } from '../../lib/api'
import { toast } from '../../hooks/useToast'
import { formatPublicationLabel } from '../../lib/format'
import { cn } from '../../lib/utils'

export default function AlertDrawer({ open, onOpenChange, onUnreadCountChange }) {
  const navigate = useNavigate()
  const [alerts, setAlerts] = useState([])
  const [unreadCount, setUnreadCount] = useState(0)
  const [loading, setLoading] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [hasMore, setHasMore] = useState(false)
  const [unreadOnly, setUnreadOnly] = useState(false)

  const fetchInbox = useCallback(async (isUnread = unreadOnly) => {
    setLoading(true)
    try {
      const res = await api.alerts.inbox({ unread: isUnread ? 'true' : '' })
      setAlerts(res.results || [])
      setUnreadCount(res.unread_count || 0)
      setHasMore(Boolean(res.has_more))
      onUnreadCountChange?.(res.unread_count || 0)
    } catch (err) {
      toast.error(getErrorMessage(err, 'Failed to load notifications.'))
    } finally {
      setLoading(false)
    }
  }, [unreadOnly, onUnreadCountChange])

  useEffect(() => {
    if (open) {
      fetchInbox(unreadOnly)
    }
  }, [open, unreadOnly, fetchInbox])

  const handleLoadMore = async () => {
    if (loadingMore || !hasMore) return
    const lastId = alerts[alerts.length - 1]?.id
    if (!lastId) return
    setLoadingMore(true)
    try {
      const res = await api.alerts.inbox({
        unread: unreadOnly ? 'true' : '',
        before: lastId,
      })
      setAlerts((prev) => [...prev, ...(res.results || [])])
      setHasMore(Boolean(res.has_more))
      if (typeof res.unread_count === 'number') {
        setUnreadCount(res.unread_count)
        onUnreadCountChange?.(res.unread_count)
      }
    } catch (err) {
      toast.error(getErrorMessage(err, 'Failed to load more notifications.'))
    } finally {
      setLoadingMore(false)
    }
  }

  const handleMarkRead = async (e, alertId, currentRead) => {
    e.stopPropagation()
    try {
      await api.alerts.markRead(alertId, currentRead) // if currentRead true, mark unread; else mark read
      if (unreadOnly && !currentRead) {
        // In "Unread only" mode, marking an item read removes it from the feed
        // immediately — showing a read item in an unread-only list is confusing.
        setAlerts((prev) => prev.filter((a) => a.id !== alertId))
      } else {
        setAlerts((prev) =>
          prev.map((a) =>
            a.id === alertId ? { ...a, is_read: !currentRead, read_at: !currentRead ? new Date().toISOString() : null } : a
          )
        )
      }
      const nextCount = currentRead ? unreadCount + 1 : Math.max(0, unreadCount - 1)
      setUnreadCount(nextCount)
      onUnreadCountChange?.(nextCount)
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not update notification.'))
    }
  }

  const handleMarkAllRead = async () => {
    try {
      await api.alerts.markAllRead()
      setAlerts((prev) => prev.map((a) => ({ ...a, is_read: true, read_at: new Date().toISOString() })))
      setUnreadCount(0)
      onUnreadCountChange?.(0)
      toast.success('All notifications marked as read.')
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not mark all as read.'))
    }
  }

  const handleAlertClick = (alert) => {
    if (!alert.is_read) {
      api.alerts.markRead(alert.id, false).catch(() => {})
      const nextCount = Math.max(0, unreadCount - 1)
      setUnreadCount(nextCount)
      onUnreadCountChange?.(nextCount)
    }
    onOpenChange(false)
    if (alert.document_id) {
      navigate(`/documents/${alert.document_id}`)
    }
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="flex w-full flex-col p-0 sm:max-w-md">
        <SheetHeader className="border-b px-6 py-4">
          {/* The sheet's close button sits in the right corner. */}
          <div className="flex items-center justify-between pr-6">
            <div className="flex items-center gap-2">
              <SheetTitle className="text-base">Notifications</SheetTitle>
              {unreadCount > 0 && (
                <Badge variant="secondary" className="px-1.5 py-0.5 text-xs tabular-nums">
                  {unreadCount}
                </Badge>
              )}
            </div>
            {unreadCount > 0 && (
              <Button
                variant="ghost"
                size="sm"
                className="h-8 text-xs text-muted-foreground hover:text-foreground"
                onClick={handleMarkAllRead}
              >
                <CheckCheck className="mr-1.5 size-3.5" />
                Mark all read
              </Button>
            )}
          </div>
          <div className="flex gap-2 pt-2">
            <Button
              variant={!unreadOnly ? 'secondary' : 'ghost'}
              size="sm"
              className="h-7 text-xs"
              onClick={() => setUnreadOnly(false)}
            >
              All
            </Button>
            <Button
              variant={unreadOnly ? 'secondary' : 'ghost'}
              size="sm"
              className="h-7 text-xs"
              onClick={() => setUnreadOnly(true)}
            >
              Unread only
            </Button>
          </div>
        </SheetHeader>

        <ScrollArea className="flex-1 px-4 py-2">
          {loading ? (
            <div className="flex h-40 items-center justify-center">
              <Loader2 className="size-5 animate-spin text-muted-foreground" />
            </div>
          ) : alerts.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-16 text-center px-4">
              <div className="rounded-full bg-muted p-3 mb-3">
                <Bell className="size-6 text-muted-foreground" />
              </div>
              <p className="text-sm text-foreground">
                {unreadOnly ? 'No unread notifications' : 'No notifications yet'}
              </p>
              <p className="mt-1 text-xs text-muted-foreground max-w-xs">
                {unreadOnly
                  ? 'You are all caught up! Switch to "All" to view previous alerts.'
                  : 'Follow a law from its page, or turn on email alerts in your account. News shows up here too.'}
              </p>
            </div>
          ) : (
            <div className="space-y-1 py-1">
              {alerts.map((item) => (
                <div
                  key={item.id}
                  className={cn(
                    'group relative flex items-start gap-3 rounded-lg p-3 text-left transition-colors hover:bg-muted/60',
                    !item.is_read ? 'bg-accent/40' : 'text-muted-foreground'
                  )}
                >
                  <div className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-md bg-background border text-primary">
                    <FileText className="size-4" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-xs text-muted-foreground">
                        {item.source_name || item.source_slug?.toUpperCase()}
                      </span>
                      {!item.is_read && (
                        <span className="size-1.5 shrink-0 rounded-full bg-primary" aria-label="Unread" />
                      )}
                    </div>
                    {/* The overlay makes the whole row the click target. */}
                    <button
                      type="button"
                      onClick={() => handleAlertClick(item)}
                      className="mt-0.5 line-clamp-2 text-left text-xs text-foreground after:absolute after:inset-0 after:rounded-lg focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-ring"
                    >
                      {item.document_title || item.document_filename}
                    </button>
                    {item.changed_law_title && (
                      <p className="mt-1 text-xs text-muted-foreground">Changes {item.changed_law_title}, which you follow</p>
                    )}
                    <div className="mt-1.5 flex items-center gap-2 text-[11px] text-muted-foreground">
                      <span>{item.category || 'Directives'}</span>
                      {item.publication_date && (
                        <>
                          <span>•</span>
                          <span>{formatPublicationLabel(item.publication_date.replace(/-01$/, ''))}</span>
                        </>
                      )}
                    </div>
                  </div>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="relative size-7 shrink-0 opacity-0 transition-opacity focus-visible:opacity-100 group-hover:opacity-100"
                    title={item.is_read ? 'Mark as unread' : 'Mark as read'}
                    onClick={(e) => handleMarkRead(e, item.id, item.is_read)}
                  >
                    <Check className={cn('size-3.5', item.is_read ? 'text-muted-foreground' : 'text-primary')} />
                  </Button>
                </div>
              ))}
              {hasMore && (
                <div className="pt-2 pb-1 text-center">
                  <Button
                    variant="ghost"
                    size="sm"
                    className="w-full text-xs text-muted-foreground hover:text-foreground"
                    disabled={loadingMore}
                    onClick={handleLoadMore}
                  >
                    {loadingMore ? (
                      <>
                        <Loader2 className="mr-1.5 size-3.5 animate-spin" />
                        Loading...
                      </>
                    ) : (
                      'Load older notifications'
                    )}
                  </Button>
                </div>
              )}
            </div>
          )}
        </ScrollArea>
      </SheetContent>
    </Sheet>
  )
}
