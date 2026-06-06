import { BookmarkCheck, FileText, MessageSquarePlus, MoreHorizontal, PanelLeftClose, Pencil, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import BrandLockup from './brand/BrandLockup'

export default function Sidebar({ sessions, activeId, loading, onSelect, onNew, onDelete, onRename, onClose, variant = 'desktop' }) {
  const [menuId, setMenuId] = useState(null)
  const [renamingId, setRenamingId] = useState(null)
  const [renameValue, setRenameValue] = useState('')
  const menuRef = useRef(null)

  useEffect(() => {
    if (!menuId) return
    function close(event) {
      if (menuRef.current && !menuRef.current.contains(event.target)) setMenuId(null)
    }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [menuId])

  function beginRename(session) {
    setRenamingId(session.id)
    setRenameValue(session.name || '')
    setMenuId(null)
  }

  function submitRename(id) {
    const next = renameValue.trim()
    if (next) onRename(id, next)
    setRenamingId(null)
  }

  return (
    <aside className={variant === 'drawer' ? 'chat-sidebar chat-sidebar-drawer' : 'chat-sidebar'}>
      <div className="split sidebar-header">
        <BrandLockup size="sm" to="/" />
        <button className="btn btn-ghost icon-btn" onClick={onClose} aria-label="Collapse sidebar">
          <PanelLeftClose size={16} />
        </button>
      </div>

      <div className="stack" style={{ padding: 12, gap: 8 }}>
        <button className="btn btn-primary" onClick={onNew} style={{ width: '100%' }}><MessageSquarePlus size={16} />New chat</button>
        <Link className="btn" to="/documents" onClick={onClose} style={{ width: '100%' }}><FileText size={16} />Document index</Link>
        <Link className="btn" to="/documents?saved=true" onClick={onClose} style={{ width: '100%' }}><BookmarkCheck size={16} />Saved documents</Link>
      </div>

      <div style={{ flex: 1, overflow: 'auto', padding: '0 8px 12px' }}>
        <p className="helper-text" style={{ padding: '8px 8px' }}>Recent sessions</p>
        {loading && Array.from({ length: 5 }).map((_, index) => <div key={index} className="card" style={{ height: 40, marginBottom: 8, animation: 'pulse 1.4s var(--ease-smooth) infinite' }} />)}
        {!loading && sessions.length === 0 && <p className="helper-text" style={{ padding: 16 }}>No conversations yet.</p>}
        {!loading && sessions.map(session => (
          <div key={session.id} className="card" style={{ marginBottom: 8, background: activeId === session.id ? 'var(--bg-surface)' : 'transparent', borderColor: activeId === session.id ? 'var(--border-default)' : 'transparent', position: 'relative' }}>
            <button className="btn btn-ghost" onClick={() => { onSelect(session.id); if (variant === 'drawer') onClose?.() }} style={{ width: '100%', justifyContent: 'flex-start', minHeight: 40, paddingRight: 40 }}>
              {renamingId === session.id ? (
                <input className="input" value={renameValue} onChange={event => setRenameValue(event.target.value)} onBlur={() => submitRename(session.id)} onKeyDown={event => { if (event.key === 'Enter') submitRename(session.id); if (event.key === 'Escape') setRenamingId(null); event.stopPropagation() }} autoFocus style={{ minHeight: 28, padding: '4px 8px' }} onClick={event => event.stopPropagation()} />
              ) : (
                <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{session.name || 'Untitled session'}</span>
              )}
            </button>
            <button className="btn btn-ghost icon-btn" onClick={(event) => { event.stopPropagation(); setMenuId(menuId === session.id ? null : session.id) }} aria-label="Session actions" style={{ position: 'absolute', right: 4, top: 4, width: 32, minWidth: 32, minHeight: 32 }}><MoreHorizontal size={16} /></button>
            {menuId === session.id && (
              <div ref={menuRef} className="surface" style={{ position: 'absolute', right: 4, top: 40, zIndex: 20, minWidth: 148, padding: 4 }}>
                <button className="btn btn-ghost" onClick={() => beginRename(session)} style={{ width: '100%', justifyContent: 'flex-start', minHeight: 36 }}><Pencil size={14} />Rename</button>
                <button className="btn btn-ghost btn-danger" onClick={() => { onDelete(session.id); setMenuId(null) }} style={{ width: '100%', justifyContent: 'flex-start', minHeight: 36 }}><Trash2 size={14} />Delete</button>
              </div>
            )}
          </div>
        ))}
      </div>
    </aside>
  )
}
