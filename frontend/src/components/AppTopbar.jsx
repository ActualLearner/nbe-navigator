import { Link, NavLink, useNavigate } from 'react-router-dom'
import { LogOut, Menu, Moon, Sun, UserCircle } from 'lucide-react'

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
import AlertBell from './alerts/AlertBell'
import BrandLockup from './brand/BrandLockup'
import { useTheme } from './ThemeToggle'



const NAV_ITEMS = [{ to: '/documents', label: 'Documents' }]

const SIGNED_IN_NAV = [
  { to: '/chat', label: 'Chat' },
  { to: '/documents', label: 'Documents' },
]

const PRIMARY_CTA = { to: '/chat', label: 'Get started' }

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

/* Theme control lives inside the account dropdown on every surface. */
function ThemeMenuItem() {
  const [theme, setTheme] = useTheme()
  const next = theme === 'dark' ? 'light' : 'dark'

  return (
    <DropdownMenuItem className="cursor-pointer gap-2" onSelect={() => setTheme(next)}>
      {theme === 'dark' ? (
        <Sun className="h-4 w-4" />
      ) : (
        <Moon className="h-4 w-4" />
      )}
      {theme === 'dark' ? 'Light mode' : 'Dark mode'}
    </DropdownMenuItem>
  )
}

/*
  One account button for every auth state — signed-in and signed-out navbars
  are identical; only the dropdown contents differ. Signed out it offers sign
  in and the theme switch; signed in it adds the account header, settings,
  and sign out.
*/
function AccountMenu({ user }) {
  const { signOut, isGuest } = useAuth()
  const navigate = useNavigate()
  // Invisible guests (#151 default-identity change): anonymous sessions are
  // authenticated (they can chat) but render exactly like signed-out —
  // generic avatar, Sign in menu. Nothing reveals guest-ness.
  const visiblySignedIn = Boolean(user) && !isGuest
  const displayName = user?.user_metadata?.full_name || user?.email
  const initials = (displayName || '?')
    .split(/[\s@.]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join('')

  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <button
          className="inline-flex size-8 shrink-0 items-center justify-center overflow-hidden rounded-full bg-accent text-accent-foreground transition-transform hover:scale-105"
          aria-label="Account menu"
        >
          {visiblySignedIn ? (
            <span className="font-sans text-[11px] font-semibold">{initials}</span>
          ) : (
            <UserCircle className="size-5" aria-hidden="true" />
          )}
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52">
        {visiblySignedIn && (
          <>
            <div className="px-2 py-1.5">
              <p className="truncate text-sm font-medium">{displayName || 'Account'}</p>
              <p className="truncate text-xs text-muted-foreground">
                {user.email}
              </p>
            </div>
            <DropdownMenuSeparator />
          </>
        )}
        <ThemeMenuItem />
        {visiblySignedIn ? (
          <>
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
          </>
        ) : (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link to="/auth" className="cursor-pointer gap-2">
                <UserCircle className="h-4 w-4" />
                Sign in
              </Link>
            </DropdownMenuItem>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export function AppNav({ user, className }) {
  const { loading, signOut, isGuest } = useAuth()
  const navigate = useNavigate()
  // Invisible guests (#151): authenticated but rendered signed-out — the
  // hamburger (and desktop dropdown) therefore offer Sign in, not Settings.
  const visiblySignedIn = Boolean(user) && !isGuest

  return (
    <div className={cn('flex shrink-0 items-center gap-3', className)}>
      {/* Signed in: Chat takes the lead slot and Documents follows — the old
          order. Signed out: Documents alone, with the Get started CTA. */}
      <nav className="hidden items-center gap-5 sm:flex" aria-label="Primary navigation">
        {(user ? SIGNED_IN_NAV : NAV_ITEMS).map(({ to, label }) => (
          <NavLink key={to} to={to} className={destClass}>
            {label}
          </NavLink>
        ))}
      </nav>

      {/* Desktop-only zone: CTA + account avatar. On mobile everything —
          nav, CTA, account, theme — folds into the single hamburger below. */}
      <div className="hidden sm:flex items-center gap-1 sm:gap-2">
        {/* Session still resolving — placeholder keeps the bar from flashing. */}
        {loading ? (
          <span className="inline-block size-8 shrink-0 rounded-full bg-secondary" aria-hidden="true" />
        ) : (
          <>
            {!user && (
              <Button size="sm" asChild>
                <Link to={PRIMARY_CTA.to}>{PRIMARY_CTA.label}</Link>
              </Button>
            )}
            {visiblySignedIn && <AlertBell user={user} />}
            <AccountMenu user={user} />
          </>
        )}
      </div>

      <div className="flex sm:hidden items-center gap-1.5">
        {visiblySignedIn && <AlertBell user={user} />}
        <DropdownMenu modal={false}>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="icon" aria-label="Open navigation">
              <Menu className="h-4 w-4" />
            </Button>
          </DropdownMenuTrigger>

          <DropdownMenuContent align="end" className="w-48">
            {(user ? SIGNED_IN_NAV : NAV_ITEMS).map(({ to, label }) => (
              <DropdownMenuItem key={to} asChild>
                <NavLink to={to} className="cursor-pointer">{label}</NavLink>
              </DropdownMenuItem>
            ))}
            {!user && (
              <DropdownMenuItem asChild>
                <Link to={PRIMARY_CTA.to} className="cursor-pointer font-medium">
                  {PRIMARY_CTA.label}
                </Link>
              </DropdownMenuItem>
            )}
            <DropdownMenuSeparator />
            {/* Account + theme live here on mobile — no separate avatar button. */}
            <ThemeMenuItem />
            {visiblySignedIn ? (
              <>
                <DropdownMenuItem asChild>
                  <Link to="/account" className="cursor-pointer">
                    <UserCircle className="h-4 w-4" />
                    Account settings
                  </Link>
                </DropdownMenuItem>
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
              </>
            ) : (
              <DropdownMenuItem asChild>
                <Link to="/auth" className="cursor-pointer">
                  <UserCircle className="h-4 w-4" />
                  Sign in
                </Link>
              </DropdownMenuItem>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  )
}

export default function AppTopbar({ user }) {
  return (
    <header className="sticky top-0 z-40 border-b bg-background/85 backdrop-blur">
      <div className="flex h-14 items-center justify-between gap-4 px-4 sm:px-6">
        <BrandLockup size="sm" to="/" className="min-w-0" />
        <AppNav user={user} />
      </div>
    </header>
  )
}
