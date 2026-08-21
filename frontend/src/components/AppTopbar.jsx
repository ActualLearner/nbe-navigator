import { Link, NavLink, useNavigate } from 'react-router-dom'
import { LogOut, Menu, UserCircle } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useAuth } from '../hooks/useAuth'
import BrandLockup from './brand/BrandLockup'
import ThemeToggle from './ThemeToggle'

const NAV_ITEMS = [
  { to: '/chat', label: 'Chat' },
  { to: '/documents', label: 'Documents' },
]

// DM Mono uppercase destinations with an accent underline on the active route —
// the one navbar used on every page so the chrome never shifts between surfaces.
function destClass({ isActive }) {
  return cn(
    'inline-flex h-14 items-center border-b-2 px-1 font-mono text-[11.5px] font-medium uppercase tracking-[0.12em] transition-colors',
    isActive
      ? 'border-primary text-primary'
      : 'border-transparent text-muted-foreground hover:text-foreground'
  )
}

function UserMenu({ user }) {
  const { signOut } = useAuth()
  const navigate = useNavigate()
  const initials = (user.user_metadata?.full_name || user.email || '?')
    .split(/[\s@.]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join('')

  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <button
          className="ml-1 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent font-sans text-[11px] font-semibold text-accent-foreground transition-transform hover:scale-105"
          aria-label="Account menu"
        >
          {initials}
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52">
        <div className="px-2 py-1.5">
          <p className="truncate text-sm font-medium">{user.user_metadata?.full_name || 'Account'}</p>
          <p className="truncate text-xs text-muted-foreground">{user.email}</p>
        </div>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link to="/account" className="cursor-pointer gap-2">
            <UserCircle className="h-4 w-4" />
            Account settings
          </Link>
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          className="cursor-pointer gap-2 text-destructive focus:text-destructive"
          onSelect={async () => {
            await signOut()
            navigate('/')
          }}
        >
          <LogOut className="h-4 w-4" />
          Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export function AppNav({ user, className }) {
  const { loading } = useAuth()

  return (
    <div className={cn('flex shrink-0 items-center gap-3', className)}>
      <nav className="hidden items-center gap-5 sm:flex" aria-label="Primary navigation">
        {NAV_ITEMS.map(({ to, label }) => (
          <NavLink key={to} to={to} className={destClass}>
            {label}
          </NavLink>
        ))}
      </nav>

      <div className="flex items-center gap-1">
        <ThemeToggle />
        {user ? (
          <UserMenu user={user} />
        ) : loading ? (
          /* Session still resolving — placeholder keeps the bar from flashing
             the signed-out actions and shifting when the avatar arrives. */
          <span className="ml-1 inline-block h-8 w-8 shrink-0 rounded-full bg-secondary" aria-hidden="true" />
        ) : (
          <div className="hidden items-center gap-2 sm:flex">
            <Button variant="ghost" size="sm" asChild>
              <Link to="/auth">Sign in</Link>
            </Button>
            <Button size="sm" asChild>
              <Link to="/auth">Get started</Link>
            </Button>
          </div>
        )}

        <div className="sm:hidden">
          <DropdownMenu modal={false}>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="icon" aria-label="Open navigation">
                <Menu className="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-48">
              {NAV_ITEMS.map(({ to, label }) => (
                <DropdownMenuItem key={to} asChild>
                  <NavLink to={to} className="cursor-pointer">{label}</NavLink>
                </DropdownMenuItem>
              ))}
              {!user && (
                <>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem asChild>
                    <Link to="/auth" className="cursor-pointer">Sign in</Link>
                  </DropdownMenuItem>
                </>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    </div>
  )
}

export default function AppTopbar({ user }) {
  return (
    <header className="sticky top-0 z-40 border-b bg-background/85 backdrop-blur">
      <div className="flex h-14 items-center justify-between gap-4 px-4 sm:px-6">
        <BrandLockup size="sm" to="/" showSubtitle={false} className="min-w-0" />
        <AppNav user={user} />
      </div>
    </header>
  )
}
