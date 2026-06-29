import { Link, NavLink } from 'react-router-dom'
import { Bot, FileText, Menu, UserCircle } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import BrandLockup from './brand/BrandLockup'
import ThemeToggle from './ThemeToggle'

const NAV_ITEMS = [
  { to: '/chat', label: 'Chat', icon: Bot },
  { to: '/documents', label: 'Documents', icon: FileText },
  { to: '/account', label: 'Account', icon: UserCircle },
]

function deskClass({ isActive }) {
  return cn(
    'inline-flex h-9 items-center gap-2 rounded-md px-3 text-sm font-medium transition-colors',
    isActive
      ? 'bg-secondary text-foreground'
      : 'text-muted-foreground hover:bg-secondary/60 hover:text-foreground'
  )
}

export function AppNav({ user, className }) {
  // Signed-in visitors get the full workspace nav; signed-out visitors (who can
  // now reach the public document pages) get the same sign-in nav as the
  // landing page, so the two surfaces stay consistent.
  if (!user) {
    return (
      <div className={cn('flex shrink-0 items-center gap-1', className)}>
        <nav className="hidden items-center gap-1 sm:flex" aria-label="Primary navigation">
          <Button variant="ghost" asChild>
            <NavLink to="/documents">Documents</NavLink>
          </Button>
          <Button variant="ghost" asChild>
            <Link to="/auth">Sign in</Link>
          </Button>
          <Button asChild>
            <Link to="/auth">Open workspace</Link>
          </Button>
          <ThemeToggle className="ml-1" />
        </nav>

        <div className="flex items-center gap-1 sm:hidden">
          <ThemeToggle />
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="icon" aria-label="Open navigation">
                <Menu className="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-48">
              <DropdownMenuItem asChild><NavLink to="/documents" className="cursor-pointer">Documents</NavLink></DropdownMenuItem>
              <DropdownMenuItem asChild><Link to="/auth" className="cursor-pointer">Sign in</Link></DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem asChild><Link to="/auth" className="cursor-pointer">Open workspace</Link></DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    )
  }

  return (
    <div className={cn('flex shrink-0 items-center gap-1', className)}>
      <nav className="hidden items-center gap-1 lg:flex" aria-label="Primary navigation">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} className={deskClass}>
            <Icon className="h-4 w-4" />
            {label}
          </NavLink>
        ))}
        <ThemeToggle className="ml-1" />
      </nav>

      <div className="flex items-center gap-1 lg:hidden">
        <ThemeToggle />
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="icon" aria-label="Open navigation">
              <Menu className="h-4 w-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-48">
            {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
              <DropdownMenuItem key={to} asChild>
                <NavLink to={to} className="cursor-pointer gap-2">
                  <Icon className="h-4 w-4" />
                  {label}
                </NavLink>
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  )
}

export default function AppTopbar({ user }) {
  return (
    <header className="sticky top-0 z-40 border-b bg-background/80 backdrop-blur">
      <div className="flex h-14 items-center justify-between gap-4 px-4">
        <BrandLockup size="md" to="/" className="min-w-0" />
        <AppNav user={user} />
      </div>
    </header>
  )
}
