import { useState, useEffect, useRef } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { api } from '../lib/api'
import Sidebar from '../components/Sidebar'
import MessageList from '../components/MessageList'
import Composer from '../components/Composer'
import WelcomeScreen from '../components/WelcomeScreen'

function useIsMobile() {
  const [mobile, setMobile] = useState(() => window.innerWidth < 768)
  useEffect(() => {
    const fn = () => setMobile(window.innerWidth < 768)
    window.addEventListener('resize', fn)
    return () => window.removeEventListener('resize', fn)
  }, [])
  return mobile
}

export default function ChatPage() {
  const { user, signOut } = useAuth()
  const { sessionId: routeSessionId } = useParams()
  const navigate = useNavigate()
  const isMobile = useIsMobile()
  const [sessions, setSessions] = useState([])
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(false)
  const [sessionsLoading, setSessionsLoading] = useState(true)
  const [sending, setSending] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(!isMobile)
  const bottomRef = useRef(null)
  const skipNextLoadRef = useRef(null)
  const activeId = routeSessionId || null

  // sync sidebar with mobile breakpoint
  useEffect(() => { setSidebarOpen(!isMobile) }, [isMobile])

  // load sessions
  useEffect(() => {
    setSessionsLoading(true)
    api.sessions.list()
      .then(data => setSessions(Array.isArray(data) ? data : (data.results || [])))
      .catch(console.error)
      .finally(() => setSessionsLoading(false))
  }, [])

  // load messages on session switch
  useEffect(() => {
    if (!activeId) { setMessages([]); return }
    if (skipNextLoadRef.current === activeId) {
      skipNextLoadRef.current = null
      return
    }
    setLoading(true)
    api.sessions.get(activeId)
      .then(data => setMessages(data.messages || []))
      .catch(e => {
        console.error(e)
        navigate('/chat', { replace: true })
      })
      .finally(() => setLoading(false))
  }, [activeId, navigate])

  // scroll to bottom
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  function newSession() {
    navigate('/chat')
    setMessages([])
    if (isMobile) setSidebarOpen(false)
  }

  async function deleteSession(id) {
    try {
      await api.sessions.delete(id)
      setSessions(prev => prev.filter(s => s.id !== id))
      if (activeId === id) {
        navigate('/chat', { replace: true })
        setMessages([])
      }
    } catch (e) { console.error(e) }
  }

  async function renameSession(id, name) {
    setSessions(prev => prev.map(s => s.id === id ? { ...s, name } : s))
    try {
      const updated = await api.sessions.update(id, { name })
      setSessions(prev => prev.map(s => s.id === id ? { ...s, ...updated } : s))
    } catch (e) {
      console.error(e)
    }
  }

  async function deleteMessage(msg) {
    try {
      await api.messages.delete(activeId, msg.id)
      setMessages(prev => prev.filter(m => m.id !== msg.id))
    } catch (e) { console.error(e) }
  }

  async function sendMessage(content) {
    if (!content.trim() || sending) return

    let sessionId = activeId
    if (!sessionId) {
      try {
        const s = await api.sessions.create()
        setSessions(prev => [s, ...prev])
        sessionId = s.id
        skipNextLoadRef.current = s.id
        navigate(`/chat/${s.id}`, { replace: true })
        if (isMobile) setSidebarOpen(false)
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

    const streamingId = `stream-${Date.now()}`
    setMessages(prev => [...prev, {
      id: streamingId,
      role: 'ai',
      content: '',
      created_at: new Date().toISOString(),
      streaming: true,
    }])

    try {
      const aiMsg = await api.messages.ask(sessionId, content.trim(), token => {
        setMessages(prev => prev.map(m =>
          m.id === streamingId ? { ...m, content: m.content + token } : m
        ))
      })

      setMessages(prev => prev.map(m =>
        m.id === streamingId ? { ...aiMsg, streaming: false } : m
      ))

      if (aiMsg.session_name) {
        setSessions(prev => prev.map(s =>
          s.id === sessionId ? { ...s, name: aiMsg.session_name } : s
        ))
      }
    } catch (e) {
      console.error(e)
      setMessages(prev => prev.filter(m => m.id !== streamingId).concat({
        id: `err-${Date.now()}`,
        role: 'ai',
        content: e.message || 'We could not send your message. Please try again.',
        error: true,
        created_at: new Date().toISOString(),
      }))
    } finally {
      setSending(false)
    }
  }

  const activeSession = sessions.find(s => s.id === activeId)

  return (
    <div style={{ display: 'flex', height: '100dvh', background: 'var(--bg-base)', overflow: 'hidden' }}>
      <Sidebar
        open={sidebarOpen}
        sessions={sessions}
        activeId={activeId}
        loading={sessionsLoading}
        onSelect={id => { navigate(`/chat/${id}`); if (isMobile) setSidebarOpen(false) }}
        onNew={newSession}
        onDelete={deleteSession}
        onRename={renameSession}
        onToggle={() => setSidebarOpen(v => !v)}
        user={user}
        onSignOut={signOut}
        isMobile={isMobile}
      />

      <main style={{
        flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0,
        // prevent main from going under mobile sidebar
        position: 'relative',
      }}>
        {/* Header */}
        <header style={{
          height: 52, display: 'flex', alignItems: 'center',
          padding: '0 16px', gap: 12,
          borderBottom: '1px solid var(--border-subtle)',
          flexShrink: 0, background: 'var(--bg-base)',
          zIndex: 10,
        }}>
          {!sidebarOpen && (
            <button
              onClick={() => setSidebarOpen(true)}
              title="Open sidebar"
              aria-label="Open sidebar"
              style={{
                width: 32, height: 32, borderRadius: 'var(--radius-md)',
                border: '1px solid transparent', background: 'transparent', color: 'var(--text-tertiary)',
                cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center',
                transition: 'background 0.16s var(--ease-smooth), color 0.16s var(--ease-smooth), border-color 0.16s var(--ease-smooth)',
                flexShrink: 0,
              }}
              onMouseEnter={e => {
                e.currentTarget.style.background = 'var(--bg-hover)'
                e.currentTarget.style.borderColor = 'var(--border-subtle)'
                e.currentTarget.style.color = 'var(--text-secondary)'
              }}
              onMouseLeave={e => {
                e.currentTarget.style.background = 'transparent'
                e.currentTarget.style.borderColor = 'transparent'
                e.currentTarget.style.color = 'var(--text-tertiary)'
              }}
            >
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                <rect x="1" y="2" width="14" height="12" rx="2" stroke="currentColor" strokeWidth="1.4" />
                <line x1="5" y1="2" x2="5" y2="14" stroke="currentColor" strokeWidth="1.4" />
              </svg>
            </button>
          )}

          <div style={{ flex: 1, minWidth: 0 }}>
            {activeSession && (
              <p style={{
                fontSize: 13, fontWeight: 500, color: 'var(--text-secondary)',
                overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
              }}>
                {activeSession.name || 'Untitled session'}
              </p>
            )}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
            <button
              onClick={() => navigate('/documents')}
              style={{
                display: 'flex', alignItems: 'center', gap: 6,
                padding: '6px 10px',
                borderRadius: 'var(--radius-md)',
                border: '1px solid var(--border-subtle)',
                background: 'var(--bg-surface)',
                color: 'var(--text-secondary)',
                cursor: 'pointer',
                fontSize: 12,
                fontWeight: 500,
                transition: 'all 0.15s var(--ease-smooth)',
              }}
              onMouseEnter={e => {
                e.currentTarget.style.background = 'var(--bg-hover)'
                e.currentTarget.style.color = 'var(--text-primary)'
              }}
              onMouseLeave={e => {
                e.currentTarget.style.background = 'var(--bg-surface)'
                e.currentTarget.style.color = 'var(--text-secondary)'
              }}
            >
              <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden>
                <path d="M3 2h7l3 3v9H3V2z" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
                <path d="M10 2v3h3" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
              </svg>
              Documents
            </button>
          </div>
        </header>

        {/* Chat area */}
        <div style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column', minHeight: 0 }}>
          {!activeId && messages.length === 0 ? (
            <WelcomeScreen onSend={sendMessage} />
          ) : (
            <div style={{ flex: 1, overflowY: 'auto', padding: '20px 0' }}>
              <MessageList
                messages={messages}
                loading={loading}
                sending={sending}
                onDeleteMessage={deleteMessage}
              />
              <div ref={bottomRef} style={{ height: 1 }} />
            </div>
          )}

          <div style={{
            padding: '12px 16px 20px',
            borderTop: (messages.length > 0 || activeId) ? '1px solid var(--border-subtle)' : 'none',
            background: 'var(--bg-base)',
            flexShrink: 0,
          }}>
            <Composer onSend={sendMessage} sending={sending} />
          </div>
        </div>
      </main>
    </div>
  )
}
