import { useState, useEffect, useRef, useCallback } from 'react'
import { useAuth } from '../hooks/useAuth'
import { api } from '../lib/api'
import Sidebar from '../components/Sidebar'
import MessageList from '../components/MessageList'
import Composer from '../components/Composer'
import WelcomeScreen from '../components/WelcomeScreen'

export default function ChatPage() {
  const { user, signOut } = useAuth()
  const [sessions, setSessions] = useState([])
  const [activeId, setActiveId] = useState(null)
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(false)
  const [sending, setSending] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [sessionsLoading, setSessionsLoading] = useState(true)
  const bottomRef = useRef(null)

  // Load sessions
  useEffect(() => {
    async function load() {
      try {
        const data = await api.sessions.list()
        setSessions(Array.isArray(data) ? data : (data.results || []))
      } catch (e) { console.error(e) }
      finally { setSessionsLoading(false) }
    }
    load()
  }, [])

  // Load messages when session changes
  useEffect(() => {
    if (!activeId) { setMessages([]); return }
    setLoading(true)
    api.sessions.get(activeId)
      .then(data => {
        setMessages(data.messages || [])
      })
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [activeId])

  // Auto scroll
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  async function newSession() {
    try {
      const session = await api.sessions.create()
      setSessions(prev => [session, ...prev])
      setActiveId(session.id)
      setMessages([])
    } catch (e) { console.error(e) }
  }

  async function deleteSession(id) {
    try {
      await api.sessions.delete(id)
      setSessions(prev => prev.filter(s => s.id !== id))
      if (activeId === id) {
        setActiveId(null)
        setMessages([])
      }
    } catch (e) { console.error(e) }
  }

  async function sendMessage(content) {
    if (!content.trim() || sending) return

    let sessionId = activeId
    if (!sessionId) {
      try {
        const session = await api.sessions.create()
        setSessions(prev => [session, ...prev])
        setActiveId(session.id)
        sessionId = session.id
      } catch (e) { console.error(e); return }
    }

    const userMsg = {
      id: `tmp-${Date.now()}`,
      role: 'human',
      content: content.trim(),
      created_at: new Date().toISOString(),
    }
    setMessages(prev => [...prev, userMsg])
    setSending(true)

    try {
      const aiMsg = await api.messages.ask(sessionId, content.trim())
      setMessages(prev => [...prev, aiMsg])
      // Update session name if changed
      const updated = await api.sessions.get(sessionId)
      setSessions(prev => prev.map(s => s.id === sessionId ? { ...s, name: updated.name } : s))
    } catch (e) {
      setMessages(prev => [...prev, {
        id: `err-${Date.now()}`,
        role: 'ai',
        content: 'Sorry, something went wrong. Please try again.',
        error: true,
        created_at: new Date().toISOString(),
      }])
    } finally {
      setSending(false)
    }
  }

  return (
    <div style={{
      display: 'flex',
      height: '100dvh',
      background: 'var(--bg-base)',
      overflow: 'hidden',
    }}>
      <Sidebar
        open={sidebarOpen}
        sessions={sessions}
        activeId={activeId}
        loading={sessionsLoading}
        onSelect={(id) => { setActiveId(id) }}
        onNew={newSession}
        onDelete={deleteSession}
        onToggle={() => setSidebarOpen(v => !v)}
        user={user}
        onSignOut={signOut}
      />

      <main style={{
        flex: 1,
        display: 'flex',
        flexDirection: 'column',
        minWidth: 0,
        transition: 'margin-left 0.25s var(--ease-smooth)',
      }}>
        {/* Top bar */}
        <header style={{
          height: 52,
          display: 'flex',
          alignItems: 'center',
          padding: '0 16px',
          gap: 12,
          borderBottom: '1px solid var(--border-subtle)',
          flexShrink: 0,
        }}>
          {!sidebarOpen && (
            <button
              onClick={() => setSidebarOpen(true)}
              style={iconBtnStyle}
              title="Open sidebar"
            >
              <SidebarIcon />
            </button>
          )}
          <div style={{ flex: 1, minWidth: 0 }}>
            {activeId && sessions.find(s => s.id === activeId) && (
              <p style={{
                fontSize: 13,
                fontWeight: 500,
                color: 'var(--text-secondary)',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
              }}>
                {sessions.find(s => s.id === activeId)?.name || 'Untitled session'}
              </p>
            )}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <div style={{
              width: 7, height: 7, borderRadius: '50%',
              background: 'var(--green)',
              boxShadow: '0 0 0 2px var(--green-soft)',
            }} />
            <span style={{ fontSize: 12, color: 'var(--text-tertiary)' }}>Birr AI</span>
          </div>
        </header>

        {/* Chat area */}
        <div style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column', minHeight: 0 }}>
          {!activeId && messages.length === 0 ? (
            <WelcomeScreen onSend={sendMessage} onNewSession={newSession} />
          ) : (
            <div style={{
              flex: 1,
              overflowY: 'auto',
              padding: '24px 0',
            }}>
              <MessageList messages={messages} loading={loading} sending={sending} />
              <div ref={bottomRef} style={{ height: 1 }} />
            </div>
          )}

          {/* Composer always at bottom */}
          <div style={{
            padding: '12px 16px 16px',
            borderTop: messages.length > 0 || activeId ? '1px solid var(--border-subtle)' : 'none',
            background: 'var(--bg-base)',
          }}>
            <Composer onSend={sendMessage} sending={sending} />
          </div>
        </div>
      </main>
    </div>
  )
}

const iconBtnStyle = {
  width: 32,
  height: 32,
  borderRadius: 'var(--radius-md)',
  border: 'none',
  background: 'transparent',
  color: 'var(--text-tertiary)',
  cursor: 'pointer',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  transition: 'background 0.15s, color 0.15s',
  flexShrink: 0,
}

function SidebarIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <rect x="1" y="2" width="14" height="12" rx="2" stroke="currentColor" strokeWidth="1.3" />
      <line x1="5" y1="2" x2="5" y2="14" stroke="currentColor" strokeWidth="1.3" />
    </svg>
  )
}
