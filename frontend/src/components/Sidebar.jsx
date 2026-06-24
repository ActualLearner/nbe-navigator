import { BookmarkCheck, MessageSquarePlus, MoreHorizontal, PanelLeftClose, Pencil, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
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
import BrandLockup from './brand/BrandLockup'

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
      <div className="flex h-14 items-center justify-between gap-2 border-b px-4">
        <BrandLockup size="sm" to="/" showSubtitle={false} />
        <Button variant="ghost" size="icon" onClick={onClose} aria-label="Collapse sidebar">
          <PanelLeftClose className="h-4 w-4" />
        </Button>
      </div>

      <div className="space-y-2 p-3">
        <Button className="w-full justify-start" onClick={onNew}>
          <MessageSquarePlus className="h-4 w-4" /> New chat
        </Button>
        <Button variant="outline" className="w-full justify-start" asChild>
          <Link to="/documents?saved=true" onClick={onClose}>
            <BookmarkCheck className="h-4 w-4" /> Saved documents
          </Link>
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        <p className="px-2 py-2 font-mono text-[11px] uppercase tracking-wider text-muted-foreground">
          Recent sessions
        </p>

        {loading &&
          Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="mb-1.5 h-9 w-full" />
          ))}

        {!loading && sessions.length === 0 && (
          <p className="px-2 py-4 text-sm text-muted-foreground">No conversations yet.</p>
        )}

        {!loading &&
          sessions.map((session) => {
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
                        isActive ? 'font-medium text-foreground' : 'text-muted-foreground'
                      )}
                    >
                      <span className="truncate">{session.name || 'Untitled session'}</span>
                    </button>
                    <DropdownMenu>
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
    </aside>
  )
}
