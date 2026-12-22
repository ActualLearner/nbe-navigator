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
import { useSignInLink } from '../hooks/useSignIn'
import { useTheme } from '../hooks/useTheme'
import AlertBell from './alerts/AlertBell'
import BrandLockup from './brand/BrandLockup'

const CHAT = { to: '/chat', label: 'Chat' }
const DOCUMENTS = { to: '/documents', label: 'Documents' }
const START = { to: '/chat', label: 'Get started' }

/** The end of both menus: the theme, then the account or a way into one. */
function AccountItems({ account }) {
  const { signOut } = useAuth()
  const navigate = useNavigate()
  const signInLink = useSignInLink()
  const [theme, setTheme] = useTheme()
  const dark = theme === 'dark'
  const ThemeIcon = dark ? Sun : Moon

  return (
    <>
      <DropdownMenuItem onSelect={() => setTheme(dark ? 'light' : 'dark')}>
        <ThemeIcon aria-hidden="true" />{dark ? 'Light mode' : 'Dark mode'}
      </DropdownMenuItem>
      <DropdownMenuItem asChild>
        {account
          ? <Link to="/account"><UserCircle aria-hidden="true" />Account settings</Link>
          : <Link {...signInLink}><UserCircle aria-hidden="true" />Sign in</Link>}
      </DropdownMenuItem>
      {account && (
        <>
          <DropdownMenuSeparator />
          <DropdownMenuItem
            className="text-destructive focus:text-destructive"
            onSelect={async () => { await signOut(); navigate('/') }}
          >
            <LogOut aria-hidden="true" />Sign out
          </DropdownMenuItem>
        </>
      )}
    </>
  )
}

function initials(name) {
  return name.split(/[\s@.]+/).filter(Boolean).slice(0, 2).map(part => part[0].toUpperCase()).join('')
}

function AccountMenu({ account }) {
  const name = account?.user_metadata?.full_name || account?.email || ''
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          className="hidden size-8 shrink-0 items-center justify-center rounded-full bg-accent text-[11px] text-accent-foreground transition-colors hover:bg-secondary sm:inline-flex"
          aria-label="Account menu"
        >
          {account ? initials(name) : <UserCircle className="size-5" aria-hidden="true" />}
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52">
        {account && (
          <>
            <div className="px-2 py-1.5">
              <p className="truncate text-sm">{name}</p>
              {name !== account.email && <p className="truncate text-xs text-muted-foreground">{account.email}</p>}
            </div>
            <DropdownMenuSeparator />
          </>
        )}
        <AccountItems account={account} />
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

/** Phones: the pages, the account and the theme behind one button. */
function PhoneMenu({ account, links }) {
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <Button variant="secondary" size="icon" className="sm:hidden" aria-label="Open navigation">
          <Menu aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52">
        {links.map(({ to, label }) => (
          <DropdownMenuItem key={label} asChild><Link to={to}>{label}</Link></DropdownMenuItem>
        ))}
        <DropdownMenuSeparator />
        <AccountItems account={account} />
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export default function AppTopbar() {
  const { user, isGuest, loading } = useAuth()
  // A guest can chat, but is offered to sign in like anyone without an account (#151).
  const account = user && !isGuest ? user : null
  const pages = user ? [CHAT, DOCUMENTS] : [DOCUMENTS]
  return (
    <header className="sticky top-0 z-40 border-b bg-background/85 backdrop-blur">
      <div className="flex h-14 items-center gap-2 px-4 sm:px-6">
        <BrandLockup size="sm" to="/" className="mr-auto min-w-0" />
        <nav className="mr-1 hidden items-center gap-5 sm:flex" aria-label="Primary navigation">
          {pages.map(({ to, label }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) => cn(
                'inline-flex h-14 items-center px-1 text-[13px] transition-colors',
                isActive ? 'text-primary' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {label}
            </NavLink>
          ))}
        </nav>
        {!loading && !user && (
          <Button size="sm" className="hidden sm:inline-flex" asChild><Link to={START.to}>{START.label}</Link></Button>
        )}
        {account && <AlertBell />}
        {loading
          ? <span className="hidden size-8 shrink-0 rounded-full bg-secondary sm:block" aria-hidden="true" />
          : <AccountMenu account={account} />}
        <PhoneMenu account={account} links={user ? pages : [...pages, START]} />
      </div>
    </header>
  )
}
