import { Bot, Menu, PanelLeftOpen, ShieldCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import Composer from '../components/Composer'
import MessageList from '../components/MessageList'
import Sidebar from '../components/Sidebar'
import WelcomeScreen from '../components/WelcomeScreen'
import { AppNav } from '../components/AppTopbar'
import BrandLockup from '../components/brand/BrandLockup'
import { useAuth } from '../hooks/useAuth'
import { api } from '../lib/api'

function useIsNarrow() {
  const [narrow, setNarrow] = useState(() => window.innerWidth < 980)
  useEffect(() => {
    const update = () => setNarrow(window.innerWidth < 980)
    window.addEventListener('resize', update)
    return () => window.removeEventListener('resize', update)
  }, [])
  return narrow
}

export default function ChatPage() {
  const { user } = useAuth()
  const { sessionId } = useParams()
  const location = useLocation()
  const navigate = useNavigate()
  const narrow = useIsNarrow()
  const [sessions, setSessions] = useState([])
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(false)
  const [sessionsLoading, setSessionsLoading] = useState(true)
  const [sending, setSending] = useState(false)
  const [profileName, setProfileName] = useState('')
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth >= 980)
  const [prefill, setPrefill] = useState(location.state?.prompt || '')
  const bottomRef = useRef(null)
  const skipNextLoadRef = useRef(null)
  const activeId = sessionId || null

  useEffect(() => {
    api.sessions.list()
      .then(data => setSessions(Array.isArray(data) ? data : (data.results || [])))
      .catch(console.error)
      .finally(() => setSessionsLoading(false))
  }, [])

  useEffect(() => {
    let alive = true
    api.account.get()
      .then(data => { if (alive) setProfileName(data.full_name || '') })
      .catch(console.error)
    return () => { alive = false }
  }, [])

  useEffect(() => {
    const prompt = location.state?.prompt
    if (!prompt) return
    setPrefill(prompt)
    navigate(location.pathname, { replace: true, state: null })
  }, [location.pathname, location.state, navigate])

  useEffect(() => {
    if (!activeId) {
      setMessages([])
      return
    }
    if (skipNextLoadRef.current === activeId) {
      skipNextLoadRef.current = null
      return
    }
    setLoading(true)
    api.sessions.get(activeId)
      .then(data => setMessages(data.messages || []))
      .catch(error => {
        console.error(error)
        navigate('/chat', { replace: true })
      })
      .finally(() => setLoading(false))
  }, [activeId, navigate])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, sending])

  function openNavigation() {
    if (narrow) {
      setMobileSidebarOpen(true)
      return
    }
    setSidebarOpen(true)
  }

  function newSession() {
    navigate('/chat')
    setMessages([])
    setMobileSidebarOpen(false)
  }

  async function deleteSession(id) {
    await api.sessions.delete(id)
    setSessions(prev => prev.filter(session => session.id !== id))
    if (activeId === id) {
      navigate('/chat', { replace: true })
      setMessages([])
    }
  }

  async function renameSession(id, name) {
    setSessions(prev => prev.map(session => session.id === id ? { ...session, name } : session))
    try {
      const updated = await api.sessions.update(id, { name })
      setSessions(prev => prev.map(session => session.id === id ? { ...session, ...updated } : session))
    } catch (error) {
      console.error(error)
    }
  }

  async function deleteMessage(message) {
    if (!activeId || String(message.id).startsWith('tmp') || String(message.id).startsWith('stream')) return
    await api.messages.delete(activeId, message.id)
    setMessages(prev => prev.filter(item => item.id !== message.id))
  }

  async function sendMessage(content) {
    const trimmed = content.trim()
    if (!trimmed || sending) return
    setPrefill('')

    let currentSessionId = activeId
    if (!currentSessionId) {
      const session = await api.sessions.create()
      setSessions(prev => [session, ...prev])
      currentSessionId = session.id
      skipNextLoadRef.current = session.id
      navigate(`/chat/${session.id}`, { replace: true })
    }

    const human = { id: `tmp-${Date.now()}`, role: 'human', content: trimmed, created_at: new Date().toISOString() }
    const streamingId = `stream-${Date.now()}`
    setMessages(prev => [...prev, human, { id: streamingId, role: 'ai', content: '', streaming: true, created_at: new Date().toISOString() }])
    setSending(true)

    try {
      const aiMessage = await api.messages.ask(currentSessionId, trimmed, token => {
        setMessages(prev => prev.map(message => message.id === streamingId ? { ...message, content: `${message.content}${token}` } : message))
      })
      setMessages(prev => prev.map(message => message.id === streamingId ? { ...aiMessage, streaming: false } : message))
      if (aiMessage.session_name) {
        setSessions(prev => prev.map(session => session.id === currentSessionId ? { ...session, name: aiMessage.session_name } : session))
      }
    } catch (error) {
      setMessages(prev => prev.filter(message => message.id !== streamingId).concat({ id: `err-${Date.now()}`, role: 'ai', content: error.message || 'The assistant had trouble answering. Please try again.', error: true, created_at: new Date().toISOString() }))
    } finally {
      setSending(false)
    }
  }

  const activeSession = sessions.find(session => session.id === activeId)

  return (
    <div className={sidebarOpen && !narrow ? 'chat-shell app-page' : 'chat-shell chat-shell-collapsed app-page'}>
      {!narrow && sidebarOpen && (
        <Sidebar
          sessions={sessions}
          activeId={activeId}
          loading={sessionsLoading}
          onSelect={id => navigate(`/chat/${id}`)}
          onNew={newSession}
          onDelete={deleteSession}
          onRename={renameSession}
          onClose={() => setSidebarOpen(false)}
        />
      )}

      {narrow && mobileSidebarOpen && (
        <div className="mobile-sidebar-overlay" role="dialog" aria-modal="true" aria-label="Chat navigation">
          <Sidebar
            sessions={sessions}
            activeId={activeId}
            loading={sessionsLoading}
            onSelect={id => navigate(`/chat/${id}`)}
            onNew={newSession}
            onDelete={deleteSession}
            onRename={renameSession}
            onClose={() => setMobileSidebarOpen(false)}
            variant="drawer"
          />
          <button className="mobile-sidebar-backdrop" aria-label="Close sidebar" onClick={() => setMobileSidebarOpen(false)} />
        </div>
      )}

      <main className="chat-main">
        <header className="chat-header">
          <div className="cluster" style={{ minWidth: 0 }}>
            {(narrow || !sidebarOpen) && <button className="btn btn-ghost icon-btn" onClick={openNavigation} aria-label={narrow ? 'Open navigation' : 'Expand sidebar'}>{narrow ? <Menu size={18} /> : <PanelLeftOpen size={18} />}</button>}
            {narrow && <BrandLockup size="sm" to="/" />}
            <div className="chat-header-title">
              <p style={{ fontWeight: 800, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{activeSession?.name || 'New chat'}</p>
              <p className="helper-text">Ask, inspect citations, open official NBE files.</p>
            </div>
          </div>
          <AppNav user={user} className="nav-actions app-header-nav" />
        </header>

        <div className="message-scroll">
          {!activeId && messages.length === 0 ? <WelcomeScreen onSend={sendMessage} user={user} profileName={profileName} /> : <MessageList messages={messages} loading={loading} sending={sending} onDeleteMessage={deleteMessage} />}
          <div ref={bottomRef} />
        </div>

        <div className="composer-wrap">
          {prefill && (
            <div className="message-stack" style={{ marginBottom: 12 }}>
              <div className="alert" style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center' }}>
                <span className="cluster"><ShieldCheck size={16} />Prompt loaded from document context.</span>
                <button className="btn btn-primary" onClick={() => sendMessage(prefill)}><Bot size={16} />Ask now</button>
              </div>
            </div>
          )}
          <Composer onSend={sendMessage} sending={sending} initialValue={prefill} />
        </div>
      </main>
    </div>
  )
}
