import { NavLink } from 'react-router-dom'
import { Bot, FileText, UserCircle } from 'lucide-react'
import BrandLockup from './brand/BrandLockup'
import ThemeToggle from './ThemeToggle'

export function AppNav({ user, className = 'topbar-nav' }) {
  return (
    <nav className={className} aria-label="Primary navigation">
      <NavLink className="topbar-nav-link" to="/chat"><Bot size={16} />Chat</NavLink>
      <NavLink className="topbar-nav-link" to="/documents"><FileText size={16} />Documents</NavLink>
      <NavLink className="account-nav-link" to="/account" aria-label="Open account settings">
        <UserCircle size={16} />
        <span className="account-nav-text">Account</span>
      </NavLink>
      <ThemeToggle />
    </nav>
  )
}

export default function AppTopbar({ user }) {
  return (
    <header className="topbar app-topbar">
      <div className="page-grid topbar-inner">
        <BrandLockup size="md" to="/" />
        <AppNav user={user} />
      </div>
    </header>
  )
}
