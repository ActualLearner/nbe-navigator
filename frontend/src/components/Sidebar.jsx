import { useState, useRef, useEffect } from 'react'

export default function Sidebar({ open, sessions, activeId, loading, onSelect, onNew, onDelete, onRename, onToggle, user, onSignOut, isMobile }) {
  const [menuId, setMenuId] = useState(null)
  const [menuPos, setMenuPos] = useState({ x: 0, y: 0 })
  const [renaming, setRenaming] = useState(null)
  const [renameVal, setRenameVal] = useState('')
  const menuRef = useRef(null)
  const renameRef = useRef(null)

  // Close context menu on outside click
  useEffect(() => {
    if (!menuId) return
    function handler(e) {
      if (menuRef.current && !menuRef.current.contains(e.target)) setMenuId(null)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [menuId])

  // Focus rename input
  useEffect(() => {
    if (renaming) renameRef.current?.focus()
  }, [renaming])

  function openMenu(e, id) {
    e.stopPropagation()
    const rect = e.currentTarget.getBoundingClientRect()
    setMenuPos({ x: rect.right, y: rect.top })
    setMenuId(id)
  }

  function startRename(id, currentName) {
    setMenuId(null)
    setRenaming(id)
    setRenameVal(currentName || '')
  }

  function submitRename(id) {
    if (renameVal.trim()) onRename(id, renameVal.trim())
    setRenaming(null)
  }

  if (!open) return null

  const overlay = isMobile ? (
    <div
      onClick={onToggle}
      style={{
        position: 'fixed', inset: 0,
        background: 'rgba(0,0,0,0.5)',
        zIndex: 39,
        backdropFilter: 'blur(2px)',
      }}
    />
  ) : null

  return (
    <>
      {overlay}
      <aside style={{
        width: 256,
        flexShrink: 0,
        height: '100dvh',
        display: 'flex',
        flexDirection: 'column',
        background: 'var(--bg-surface)',
        borderRight: '1px solid var(--border-subtle)',
        overflow: 'hidden',
        position: isMobile ? 'fixed' : 'relative',
        left: 0, top: 0,
        zIndex: isMobile ? 40 : 'auto',
      }}>
        {/* Header */}
        <div style={{
          height: 52,
          display: 'flex', alignItems: 'center',
          padding: '0 12px', gap: 8,
          borderBottom: '1px solid var(--border-subtle)',
          flexShrink: 0,
        }}>
          <div style={{
            width: 28, height: 28, borderRadius: 8,
            background: 'var(--accent-soft)', border: '1px solid var(--accent-border)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
          }}>
            <ShieldCheck />
          </div>
          <span style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-primary)', letterSpacing: '-0.01em', flex: 1 }}>
            NBE Navigator
          </span>
          <Btn onClick={onToggle} title="Close sidebar"><SidebarIcon /></Btn>
        </div>

        {/* New chat */}
        <div style={{ padding: '12px 8px 8px' }}>
          <button
            onClick={onNew}
            style={{
              width: '100%',
              display: 'flex', alignItems: 'center', gap: 8,
              padding: '8px 10px',
              borderRadius: 'var(--radius-md)',
              border: '1px solid var(--border-default)',
              background: 'transparent',
              color: 'var(--text-secondary)',
              fontSize: 13, fontWeight: 500,
              cursor: 'pointer', fontFamily: 'inherit',
              transition: 'all 0.15s var(--ease-smooth)',
            }}
            onMouseEnter={e => { e.currentTarget.style.background = 'var(--bg-hover)'; e.currentTarget.style.color = 'var(--text-primary)' }}
            onMouseLeave={e => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.color = 'var(--text-secondary)' }}
          >
            <svg width="13" height="13" viewBox="0 0 14 14" fill="none">
              <path d="M7 1v12M1 7h12" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
            </svg>
            New conversation
          </button>
        </div>

        {/* Sessions */}
        <div style={{ flex: 1, overflowY: 'auto', padding: '0 8px 8px' }}>
          {loading ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6, padding: '8px 0' }}>
              {[80, 60, 90, 50].map((w, i) => (
                <div key={i} style={{
                  height: 36, borderRadius: 'var(--radius-md)',
                  background: 'var(--bg-elevated)',
                  animation: 'pulse 1.5s ease-in-out infinite',
                }} />
              ))}
            </div>
          ) : sessions.length === 0 ? (
            <div style={{ padding: '24px 8px', textAlign: 'center', color: 'var(--text-disabled)', fontSize: 13 }}>
              No conversations yet
            </div>
          ) : (
            <>
              <p style={{
                fontSize: 11, fontWeight: 500, color: 'var(--text-disabled)',
                textTransform: 'uppercase', letterSpacing: '0.06em',
                padding: '8px 8px 4px',
              }}>Recent</p>
              {sessions.map(s => (
                <div
                  key={s.id}
                  onClick={() => { onSelect(s.id); if (isMobile) onToggle() }}
                  style={{
                    display: 'flex', alignItems: 'center', gap: 6,
                    padding: '7px 8px',
                    borderRadius: 'var(--radius-md)',
                    background: activeId === s.id ? 'var(--bg-active)' : 'transparent',
                    cursor: 'pointer',
                    transition: 'background 0.12s var(--ease-smooth)',
                    border: activeId === s.id ? '1px solid var(--border-default)' : '1px solid transparent',
                    position: 'relative',
                  }}
                  onMouseEnter={e => { if (activeId !== s.id) e.currentTarget.style.background = 'var(--bg-hover)' }}
                  onMouseLeave={e => { if (activeId !== s.id) e.currentTarget.style.background = 'transparent' }}
                >
                  <svg width="13" height="13" viewBox="0 0 14 14" fill="none"
                    style={{ flexShrink: 0, color: activeId === s.id ? 'var(--accent-text)' : 'var(--text-disabled)' }}>
                    <path d="M7 1C3.7 1 1 3.4 1 6.5c0 1.3.5 2.5 1.3 3.4L1.5 13l3.2-1.3C5.6 12.5 6.3 12.5 7 12.5c3.3 0 6-2.4 6-5.5S10.3 1 7 1z"
                      stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
                  </svg>

                  {renaming === s.id ? (
                    <input
                      ref={renameRef}
                      value={renameVal}
                      onChange={e => setRenameVal(e.target.value)}
                      onKeyDown={e => {
                        if (e.key === 'Enter') submitRename(s.id)
                        if (e.key === 'Escape') setRenaming(null)
                        e.stopPropagation()
                      }}
                      onBlur={() => submitRename(s.id)}
                      onClick={e => e.stopPropagation()}
                      style={{
                        flex: 1, border: 'none', outline: 'none',
                        background: 'var(--bg-base)',
                        color: 'var(--text-primary)',
                        fontSize: 13, fontFamily: 'inherit',
                        borderRadius: 4, padding: '1px 4px',
                      }}
                    />
                  ) : (
                    <span style={{
                      flex: 1, fontSize: 13,
                      color: activeId === s.id ? 'var(--text-primary)' : 'var(--text-secondary)',
                      overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                      lineHeight: 1.4,
                    }}>
                      {s.name || 'Untitled'}
                    </span>
                  )}

                  <button
                    onClick={e => openMenu(e, s.id)}
                    style={{
                      flexShrink: 0, width: 22, height: 22,
                      borderRadius: 6, border: 'none',
                      background: menuId === s.id ? 'var(--bg-active)' : 'transparent',
                      color: 'var(--text-tertiary)',
                      cursor: 'pointer',
                      display: 'flex', alignItems: 'center', justifyContent: 'center',
                      transition: 'all 0.15s',
                      opacity: 0,
                    }}
                    className="session-menu-btn"
                  >
                    <DotsIcon />
                  </button>
                </div>
              ))}
            </>
          )}
        </div>

        {/* User footer */}
        <div style={{ padding: '8px', borderTop: '1px solid var(--border-subtle)', flexShrink: 0 }}>
          <div style={{
            display: 'flex', alignItems: 'center', gap: 8,
            padding: '8px 10px',
            borderRadius: 'var(--radius-md)',
            background: 'var(--bg-elevated)',
          }}>
            <div style={{
              width: 28, height: 28, borderRadius: '50%',
              background: 'var(--accent-soft)', border: '1px solid var(--accent-border)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              fontSize: 12, fontWeight: 600, color: 'var(--accent-text)', flexShrink: 0,
            }}>
              {user?.email?.[0]?.toUpperCase() || 'U'}
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <p style={{ fontSize: 12, color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontWeight: 500 }}>
                {user?.email?.split('@')[0] || 'User'}
              </p>
              <p style={{ fontSize: 11, color: 'var(--text-tertiary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {user?.email}
              </p>
            </div>
            <Btn onClick={onSignOut} title="Sign out"><SignOutIcon /></Btn>
          </div>
        </div>

        <style>{`
          @keyframes pulse { 0%,100%{opacity:0.4}50%{opacity:0.7} }
          .session-menu-btn { opacity: 0 !important; }
          div:hover > .session-menu-btn,
          div:focus-within > .session-menu-btn { opacity: 1 !important; }
        `}</style>
      </aside>

      {/* Context menu */}
      {menuId && (
        <div
          ref={menuRef}
          style={{
            position: 'fixed',
            left: Math.min(menuPos.x + 4, window.innerWidth - 160),
            top: menuPos.y,
            zIndex: 100,
            background: 'var(--bg-elevated)',
            border: '1px solid var(--border-default)',
            borderRadius: 'var(--radius-md)',
            padding: 4,
            minWidth: 148,
            boxShadow: '0 8px 24px rgba(0,0,0,0.35)',
          }}
        >
          {[
            {
              label: 'Rename',
              icon: <PencilIcon />,
              action: () => startRename(menuId, sessions.find(s => s.id === menuId)?.name),
            },
            {
              label: 'Delete',
              icon: <TrashIcon />,
              danger: true,
              action: () => { onDelete(menuId); setMenuId(null) },
            },
          ].map(item => (
            <button
              key={item.label}
              onClick={item.action}
              style={{
                width: '100%',
                display: 'flex', alignItems: 'center', gap: 8,
                padding: '7px 10px',
                borderRadius: 6,
                border: 'none',
                background: 'transparent',
                color: item.danger ? 'hsl(0,55%,62%)' : 'var(--text-secondary)',
                fontSize: 13, fontWeight: 500,
                cursor: 'pointer', fontFamily: 'inherit',
                textAlign: 'left',
                transition: 'background 0.12s',
              }}
              onMouseEnter={e => e.currentTarget.style.background = item.danger ? 'var(--red-soft)' : 'var(--bg-hover)'}
              onMouseLeave={e => e.currentTarget.style.background = 'transparent'}
            >
              {item.icon}
              {item.label}
            </button>
          ))}
        </div>
      )}
    </>
  )
}

// ─── tiny icon components ────────────────────────────────────────────────────
const iconStyle = { display: 'flex', alignItems: 'center', justifyContent: 'center' }

function Btn({ onClick, title, children }) {
  return (
    <button onClick={onClick} title={title} style={{
      width: 28, height: 28, borderRadius: 'var(--radius-sm)',
      border: 'none', background: 'transparent', color: 'var(--text-tertiary)',
      cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center',
      transition: 'background 0.12s, color 0.12s', flexShrink: 0,
    }}
      onMouseEnter={e => { e.currentTarget.style.background = 'var(--bg-hover)'; e.currentTarget.style.color = 'var(--text-secondary)' }}
      onMouseLeave={e => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.color = 'var(--text-tertiary)' }}
    >
      {children}
    </button>
  )
}

function ShieldCheck() {
  return <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
    <path d="M12 2L4 6v6c0 5.5 3.5 10.7 8 12 4.5-1.3 8-6.5 8-12V6L12 2z" stroke="var(--accent-text)" strokeWidth="1.8" strokeLinejoin="round" />
    <path d="M9 12l2 2 4-4" stroke="var(--accent-text)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
}
function SidebarIcon() {
  return <svg width="15" height="15" viewBox="0 0 16 16" fill="none">
    <rect x="1" y="2" width="14" height="12" rx="2" stroke="currentColor" strokeWidth="1.3" />
    <line x1="5" y1="2" x2="5" y2="14" stroke="currentColor" strokeWidth="1.3" />
  </svg>
}
function DotsIcon() {
  return <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
    <circle cx="4" cy="8" r="1.2" fill="currentColor" />
    <circle cx="8" cy="8" r="1.2" fill="currentColor" />
    <circle cx="12" cy="8" r="1.2" fill="currentColor" />
  </svg>
}
function PencilIcon() {
  return <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
    <path d="M11 2.5a1.5 1.5 0 012.1 2.1L5.5 12.2 2 13.5l1.3-3.5L11 2.5z" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
  </svg>
}
function TrashIcon() {
  return <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
    <path d="M2 4h12M5 4V2.5a.5.5 0 01.5-.5h5a.5.5 0 01.5.5V4M6 7v5M10 7v5M3 4l.9 9.1a1 1 0 001 .9h6.2a1 1 0 001-.9L13 4" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
}
function SignOutIcon() {
  return <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
    <path d="M5 12H2.5A1.5 1.5 0 011 10.5v-7A1.5 1.5 0 012.5 2H5M9 10l4-3-4-3M13 7H5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
}