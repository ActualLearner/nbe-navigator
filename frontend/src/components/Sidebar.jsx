import { useState } from 'react'

export default function Sidebar({ open, sessions, activeId, loading, onSelect, onNew, onDelete, onToggle, user, onSignOut }) {
  const [hoveredId, setHoveredId] = useState(null)
  const [confirmDelete, setConfirmDelete] = useState(null)

  function handleDelete(e, id) {
    e.stopPropagation()
    if (confirmDelete === id) {
      onDelete(id)
      setConfirmDelete(null)
    } else {
      setConfirmDelete(id)
      setTimeout(() => setConfirmDelete(null), 3000)
    }
  }

  if (!open) return null

  return (
    <aside style={{
      width: 256,
      flexShrink: 0,
      height: '100dvh',
      display: 'flex',
      flexDirection: 'column',
      background: 'var(--bg-surface)',
      borderRight: '1px solid var(--border-subtle)',
      overflow: 'hidden',
    }}>
      {/* Header */}
      <div style={{
        height: 52,
        display: 'flex',
        alignItems: 'center',
        padding: '0 12px',
        gap: 8,
        borderBottom: '1px solid var(--border-subtle)',
        flexShrink: 0,
      }}>
        {/* Logo mark */}
        <div style={{
          width: 28, height: 28,
          borderRadius: 8,
          background: 'var(--accent-soft)',
          border: '1px solid var(--accent-border)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          flexShrink: 0,
        }}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
            <path d="M12 2L4 6v6c0 5.5 3.5 10.7 8 12 4.5-1.3 8-6.5 8-12V6L12 2z" stroke="var(--accent-text)" strokeWidth="1.8" strokeLinejoin="round" />
            <path d="M9 12l2 2 4-4" stroke="var(--accent-text)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
        <span style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-primary)', letterSpacing: '-0.01em', flex: 1 }}>
          NBE Navigator
        </span>
        <button onClick={onToggle} style={iconBtn} title="Close sidebar">
          <svg width="15" height="15" viewBox="0 0 16 16" fill="none">
            <rect x="1" y="2" width="14" height="12" rx="2" stroke="currentColor" strokeWidth="1.3" />
            <line x1="5" y1="2" x2="5" y2="14" stroke="currentColor" strokeWidth="1.3" />
          </svg>
        </button>
      </div>

      {/* New chat button */}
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
            fontSize: 13,
            fontWeight: 500,
            cursor: 'pointer',
            fontFamily: 'inherit',
            transition: 'all 0.15s var(--ease-smooth)',
          }}
          onMouseEnter={e => { e.currentTarget.style.background = 'var(--bg-hover)'; e.currentTarget.style.color = 'var(--text-primary)' }}
          onMouseLeave={e => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.color = 'var(--text-secondary)' }}
        >
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
            <path d="M7 1v12M1 7h12" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
          New conversation
        </button>
      </div>

      {/* Sessions list */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '0 8px 8px' }}>
        {loading ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, padding: '8px 0' }}>
            {[80, 60, 90, 50].map((w, i) => (
              <div key={i} style={{
                height: 36,
                borderRadius: 'var(--radius-md)',
                background: 'var(--bg-elevated)',
                animation: 'pulse 1.5s ease-in-out infinite',
                opacity: 0.6 + i * 0.1,
              }} />
            ))}
          </div>
        ) : sessions.length === 0 ? (
          <div style={{ padding: '24px 8px', textAlign: 'center', color: 'var(--text-disabled)', fontSize: 13 }}>
            No conversations yet
          </div>
        ) : (
          <>
            <p style={{ fontSize: 11, fontWeight: 500, color: 'var(--text-disabled)', textTransform: 'uppercase', letterSpacing: '0.06em', padding: '8px 8px 4px' }}>
              Recent
            </p>
            {sessions.map(s => (
              <div
                key={s.id}
                onClick={() => onSelect(s.id)}
                onMouseEnter={() => setHoveredId(s.id)}
                onMouseLeave={() => { setHoveredId(null) }}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 6,
                  padding: '7px 8px',
                  borderRadius: 'var(--radius-md)',
                  background: activeId === s.id ? 'var(--bg-active)' : hoveredId === s.id ? 'var(--bg-hover)' : 'transparent',
                  cursor: 'pointer',
                  transition: 'background 0.12s var(--ease-smooth)',
                  border: activeId === s.id ? '1px solid var(--border-default)' : '1px solid transparent',
                }}
              >
                <svg width="13" height="13" viewBox="0 0 14 14" fill="none" style={{ flexShrink: 0, color: activeId === s.id ? 'var(--accent-text)' : 'var(--text-disabled)' }}>
                  <path d="M7 1C3.7 1 1 3.4 1 6.5c0 1.3.5 2.5 1.3 3.4L1.5 13l3.2-1.3C5.6 12.5 6.3 12.5 7 12.5c3.3 0 6-2.4 6-5.5S10.3 1 7 1z" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
                </svg>
                <span style={{
                  flex: 1,
                  fontSize: 13,
                  color: activeId === s.id ? 'var(--text-primary)' : 'var(--text-secondary)',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                  lineHeight: 1.4,
                }}>
                  {s.name || 'Untitled'}
                </span>
                {(hoveredId === s.id || confirmDelete === s.id) && (
                  <button
                    onClick={e => handleDelete(e, s.id)}
                    title={confirmDelete === s.id ? 'Click again to confirm' : 'Delete'}
                    style={{
                      flexShrink: 0,
                      width: 22, height: 22,
                      borderRadius: 6,
                      border: 'none',
                      background: confirmDelete === s.id ? 'var(--red-soft)' : 'transparent',
                      color: confirmDelete === s.id ? 'var(--red)' : 'var(--text-tertiary)',
                      cursor: 'pointer',
                      display: 'flex', alignItems: 'center', justifyContent: 'center',
                      transition: 'all 0.15s',
                    }}
                  >
                    <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
                      <path d="M1.5 3h9M4.5 3V2h3v1M5 5.5v3M7 5.5v3M2 3l.7 7.1a1 1 0 001 .9h4.6a1 1 0 001-.9L10 3" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </button>
                )}
              </div>
            ))}
          </>
        )}
      </div>

      {/* Footer user area */}
      <div style={{
        padding: '8px',
        borderTop: '1px solid var(--border-subtle)',
        flexShrink: 0,
      }}>
        <div style={{
          display: 'flex', alignItems: 'center', gap: 8,
          padding: '8px 10px',
          borderRadius: 'var(--radius-md)',
          background: 'var(--bg-elevated)',
        }}>
          <div style={{
            width: 28, height: 28, borderRadius: 'var(--radius-full)',
            background: 'var(--accent-soft)',
            border: '1px solid var(--accent-border)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: 12, fontWeight: 600, color: 'var(--accent-text)',
            flexShrink: 0,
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
          <button onClick={onSignOut} style={iconBtn} title="Sign out">
            <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
              <path d="M5 12H2.5A1.5 1.5 0 011 10.5v-7A1.5 1.5 0 012.5 2H5M9 10l4-3-4-3M13 7H5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        </div>
      </div>

      <style>{`
        @keyframes pulse {
          0%, 100% { opacity: 0.4; }
          50% { opacity: 0.7; }
        }
      `}</style>
    </aside>
  )
}

const iconBtn = {
  width: 28, height: 28,
  borderRadius: 'var(--radius-sm)',
  border: 'none',
  background: 'transparent',
  color: 'var(--text-tertiary)',
  cursor: 'pointer',
  display: 'flex', alignItems: 'center', justifyContent: 'center',
  transition: 'background 0.12s, color 0.12s',
  flexShrink: 0,
}
