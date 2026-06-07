import { Menu, X } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'

export default function MobileNavMenu({ children, label = 'Open menu', className = '' }) {
  const [open, setOpen] = useState(false)
  const location = useLocation()
  const wrapRef = useRef(null)
  const panelId = useId()

  useEffect(() => {
    setOpen(false)
  }, [location.pathname, location.search])

  useEffect(() => {
    if (!open) return undefined
    function onPointerDown(event) {
      if (wrapRef.current && !wrapRef.current.contains(event.target)) setOpen(false)
    }
    function onKeyDown(event) {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  return (
    <div className={`mobile-nav ${className}`.trim()} ref={wrapRef}>
      <button
        type="button"
        className="btn icon-btn mobile-nav-trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={panelId}
        aria-label={open ? 'Close menu' : label}
        onClick={() => setOpen(value => !value)}
      >
        {open ? <X size={18} /> : <Menu size={18} />}
      </button>

      {open && (
        <>
          <button className="mobile-nav-backdrop" aria-hidden="true" tabIndex={-1} onClick={() => setOpen(false)} />
          <div className="mobile-nav-sheet" id={panelId} role="menu" aria-label="Navigation">
            {children}
          </div>
        </>
      )}
    </div>
  )
}
