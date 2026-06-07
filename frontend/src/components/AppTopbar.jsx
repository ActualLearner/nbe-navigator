import { NavLink } from 'react-router-dom'
import { Bot, FileText, UserCircle } from 'lucide-react'
import BrandLockup from './brand/BrandLockup'
import ThemeToggle from './ThemeToggle'
import MobileNavMenu from './MobileNavMenu'

function NavItems({ linkClass = 'topbar-nav-link' }) {
  return (
    <>
      <NavLink className={linkClass} to="/chat" role="menuitem"><Bot size={16} />Chat</NavLink>
      <NavLink className={linkClass} to="/documents" role="menuitem"><FileText size={16} />Documents</NavLink>
      <NavLink className={linkClass} to="/account" role="menuitem"><UserCircle size={16} />Account</NavLink>
    </>
  )
}

export function AppNav({ className = 'topbar-nav' }) {
  return (
    <div className="nav-cluster">
      <nav className={`${className} nav-desktop`} aria-label="Primary navigation">
        <NavItems />
        <ThemeToggle />
      </nav>
      <MobileNavMenu className="nav-mobile" label="Open navigation">
        <NavItems linkClass="mobile-nav-link" />
        <div className="mobile-nav-divider" />
        <div className="mobile-nav-row">
          <span className="helper-text mono">Theme</span>
          <ThemeToggle />
        </div>
      </MobileNavMenu>
    </div>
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
