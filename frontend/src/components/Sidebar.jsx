import { useRef, useState } from 'react'
import { ChevronsLeft, MessageSquarePlus, MoreHorizontal, Pencil, Search, Trash2 } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'

const UNNAMED = 'New chat'
const WEEK = 7 * 24 * 60 * 60 * 1000

/** The chats under the day they began; a group without chats is left out. */
function byAge(chats) {
  const midnight = new Date().setHours(0, 0, 0, 0)
  const group = ({ created_at }) => {
    const began = Date.parse(created_at)
    if (began >= midnight) return 'Today'
    return began >= midnight - WEEK ? 'Previous 7 days' : 'Older'
  }
  return ['Today', 'Previous 7 days', 'Older']
    .map(label => ({ label, chats: chats.filter(chat => group(chat) === label) }))
    .filter(({ chats: found }) => found.length > 0)
}

/** Enter or leaving the field keeps the new name, Escape the old one. */
function NameField({ name, onDone }) {
  const cancelled = useRef(false)
  return (
    <Input
      autoFocus
      defaultValue={name}
      aria-label="Chat name"
      className="h-9"
      onBlur={event => onDone(cancelled.current ? '' : event.target.value.trim())}
      onKeyDown={event => {
        cancelled.current = event.key === 'Escape'
        if (event.key === 'Enter' || event.key === 'Escape') event.currentTarget.blur()
      }}
    />
  )
}

function ChatRow({ chat, active, onSelect, onRename, onDelete }) {
  const [naming, setNaming] = useState(false)

  if (naming) {
    return (
      <NameField
        name={chat.name || ''}
        onDone={name => {
          setNaming(false)
          if (name && name !== chat.name) onRename(name)
        }}
      />
    )
  }
  return (
    <div className={cn('group relative rounded-lg transition-colors', active ? 'bg-accent text-accent-foreground' : 'text-muted-foreground hover:bg-secondary/60')}>
      <button
        type="button"
        onClick={onSelect}
        aria-current={active ? 'page' : undefined}
        className="block h-9 w-full truncate rounded-lg pl-3 pr-9 text-left text-sm"
      >
        {chat.name || UNNAMED}
      </button>
      <DropdownMenu modal={false}>
        <DropdownMenuTrigger asChild>
          <button
            type="button"
            className="absolute right-1 top-1 grid size-7 place-items-center rounded-md opacity-0 transition-opacity hover:bg-background hover:text-foreground focus-visible:opacity-100 group-hover:opacity-100 data-[state=open]:opacity-100 [@media(hover:none)]:opacity-100"
            aria-label={`Actions for ${chat.name || UNNAMED}`}
          >
            <MoreHorizontal className="size-4" aria-hidden="true" />
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-40">
          <DropdownMenuItem onSelect={() => setNaming(true)}><Pencil aria-hidden="true" />Rename</DropdownMenuItem>
          <DropdownMenuItem className="text-destructive focus:text-destructive" onSelect={onDelete}>
            <Trash2 aria-hidden="true" />Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  )
}

/** The reader's chats, beside the conversation or in a drawer on phones. */
export default function Sidebar({ sessions, activeId, loading, onSelect, onNew, onDelete, onRename, onClose }) {
  const [query, setQuery] = useState('')
  const wanted = query.trim().toLowerCase()
  const found = sessions.filter(({ name }) => (name || UNNAMED).toLowerCase().includes(wanted))

  return (
    <aside className="flex h-full min-h-0 flex-col bg-card" aria-label="Your chats">
      <div className="space-y-2 p-3">
        <div className="flex gap-2">
          <Button className="flex-1 justify-start" onClick={onNew}><MessageSquarePlus aria-hidden="true" />New chat</Button>
          <Button variant="secondary" size="icon" onClick={onClose} aria-label="Hide your chats"><ChevronsLeft aria-hidden="true" /></Button>
        </div>
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
          <Input
            value={query}
            onChange={event => setQuery(event.target.value)}
            placeholder="Search chats…"
            aria-label="Search chats"
            className="h-8 pl-8 text-[13px]"
          />
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {loading && Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="mb-1.5 h-9 w-full" />)}
        {!loading && found.length === 0 && (
          <p className="px-2 py-4 text-sm text-muted-foreground">
            {sessions.length === 0 ? 'Your chats will show here.' : `No chats match “${query.trim()}”.`}
          </p>
        )}
        {!loading && byAge(found).map(({ label, chats }) => (
          <section key={label} aria-label={label} className="space-y-0.5">
            <h2 className="px-2 pb-1 pt-3 font-sans text-xs tracking-normal text-muted-foreground">{label}</h2>
            {chats.map(chat => (
              <ChatRow
                key={chat.id}
                chat={chat}
                active={chat.id === activeId}
                onSelect={() => onSelect(chat.id)}
                onRename={name => onRename(chat.id, name)}
                onDelete={() => onDelete(chat.id)}
              />
            ))}
          </section>
        ))}
      </div>
    </aside>
  )
}
