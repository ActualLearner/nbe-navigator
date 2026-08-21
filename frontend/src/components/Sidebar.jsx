import { ChevronsLeft, MessageSquarePlus, MoreHorizontal, Pencil, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

const DAY_MS = 24 * 60 * 60 * 1000

// Group sessions by created_at into Today / Previous 7 days / Older.
function groupSessions(sessions) {
  const now = Date.now()
  const groups = { today: [], week: [], older: [] }
  sessions.forEach((session) => {
    const created = new Date(session.created_at).getTime()
    if (!Number.isFinite(created)) {
      groups.older.push(session)
      return
    }
    const age = now - created
    if (age < DAY_MS && new Date(created).toDateString() === new Date(now).toDateString()) {
      groups.today.push(session)
    } else if (age < 7 * DAY_MS) {
      groups.week.push(session)
    } else {
      groups.older.push(session)
    }
  })
  return [
    { label: 'Today', items: groups.today },
    { label: 'Previous 7 days', items: groups.week },
    { label: 'Older', items: groups.older },
  ].filter((group) => group.items.length > 0)
}

export default function Sidebar({
  sessions,
  activeId,
  loading,
  onSelect,
  onNew,
  onDelete,
  onRename,
  onClose,
  variant = 'desktop',
}) {
  const [renamingId, setRenamingId] = useState(null)
  const [renameValue, setRenameValue] = useState('')
  const [query, setQuery] = useState('')

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return sessions
    return sessions.filter((session) => (session.name || 'untitled session').toLowerCase().includes(q))
  }, [sessions, query])

  const groups = useMemo(() => groupSessions(filtered), [filtered])

  function beginRename(session) {
    setRenamingId(session.id)
    setRenameValue(session.name || '')
  }

  function submitRename(id) {
    const next = renameValue.trim()
    if (next) onRename(id, next)
    setRenamingId(null)
  }

  return (
    <aside className="flex h-full min-h-0 flex-col bg-card">
      <div className="space-y-2 p-3">
        <div className="flex gap-2">
          <Button className="flex-1 justify-start" onClick={onNew}>
            <MessageSquarePlus className="h-4 w-4" /> New chat
          </Button>
          <Button variant="outline" size="icon" onClick={onClose} aria-label="Hide sessions">
            <ChevronsLeft className="h-4 w-4" />
          </Button>
        </div>
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search chats…"
            className="h-8 pl-8 text-[13px]"
          />
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {loading &&
          Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="mb-1.5 h-9 w-full" />
          ))}

        {!loading && sessions.length === 0 && (
          <p className="px-2 py-4 text-sm text-muted-foreground">No conversations yet.</p>
        )}

        {!loading && sessions.length > 0 && filtered.length === 0 && (
          <p className="px-2 py-4 text-sm text-muted-foreground">No chats match “{query.trim()}”.</p>
        )}

        {!loading &&
          groups.map((group) => (
            <div key={group.label}>
              <p className="px-2 pb-1 pt-3 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
                {group.label}
              </p>
              {group.items.map((session) => {
                const isActive = activeId === session.id
                return (
                  <div
                    key={session.id}
                    className={cn(
                      'group relative mb-0.5 rounded-md transition-colors',
                      isActive ? 'bg-accent' : 'hover:bg-secondary/60'
                    )}
                  >
                    {renamingId === session.id ? (
                      <Input
                        value={renameValue}
                        onChange={(e) => setRenameValue(e.target.value)}
                        onBlur={() => submitRename(session.id)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') submitRename(session.id)
                          if (e.key === 'Escape') setRenamingId(null)
                        }}
                        autoFocus
                        className="h-9"
                      />
                    ) : (
                      <>
                        <button
                          onClick={() => {
                            onSelect(session.id)
                            if (variant === 'drawer') onClose?.()
                          }}
                          className={cn(
                            'flex h-9 w-full items-center truncate rounded-md px-3 pr-9 text-left text-sm transition-colors',
                            isActive ? 'font-medium text-accent-foreground' : 'text-muted-foreground'
                          )}
                        >
                          <span className="truncate">{session.name || 'Untitled session'}</span>
                        </button>
                        <DropdownMenu modal={false}>
                          <DropdownMenuTrigger asChild>
                            <button
                              className="absolute right-1 top-1 grid h-7 w-7 place-items-center rounded text-muted-foreground opacity-0 transition-opacity hover:bg-background hover:text-foreground focus:opacity-100 group-hover:opacity-100 data-[state=open]:opacity-100"
                              aria-label="Session actions"
                            >
                              <MoreHorizontal className="h-4 w-4" />
                            </button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end" className="w-40">
                            <DropdownMenuItem onClick={() => beginRename(session)}>
                              <Pencil className="h-4 w-4" /> Rename
                            </DropdownMenuItem>
                            <DropdownMenuItem
                              className="text-destructive focus:text-destructive"
                              onClick={() => onDelete(session.id)}
                            >
                              <Trash2 className="h-4 w-4" /> Delete
                            </DropdownMenuItem>
                          </DropdownMenuContent>
                        </DropdownMenu>
                      </>
                    )}
                  </div>
                )
              })}
            </div>
          ))}
      </div>
    </aside>
  )
}
