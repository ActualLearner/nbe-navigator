import { NavLink } from 'react-router-dom'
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

export function AppNav({ className }) {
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
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <a href="https://nbe.gov.et" target="_blank" rel="noopener noreferrer" className="cursor-pointer gap-2">
                <FileText className="h-4 w-4" />
                NBE website
              </a>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  )
}

export default function AppTopbar() {
  return (
    <header className="sticky top-0 z-40 border-b bg-background/80 backdrop-blur">
      <div className="flex h-14 items-center justify-between gap-4 px-4">
        <BrandLockup size="md" to="/" className="min-w-0" />
        <AppNav />
      </div>
    </header>
  )
}
