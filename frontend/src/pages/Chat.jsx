import { useState, useEffect, useRef } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { api } from '../lib/api'
import BrandMark from '../components/brand/BrandMark'
import MessageBubble from '../components/chat/MessageBubble'
import TypingIndicator from '../components/chat/TypingIndicator'
import ChatComposer from '../components/chat/ChatComposer'
import './Chat.css'

export default function Chat() {
  const { sessionId } = useParams()
  const navigate = useNavigate()
  const { user, signOut } = useAuth()

  const [sessions, setSessions] = useState([])
  const [activeSession, setActiveSession] = useState(null)
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [loadingSessions, setLoadingSessions] = useState(true)
  const [loadingMessages, setLoadingMessages] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [error, setError] = useState('')
  const [draftHint, setDraftHint] = useState('')

  const bottomRef = useRef(null)
  const inputRef = useRef(null)

  // Load sessions list
  useEffect(() => {
    api.sessions.list()
      .then(setSessions)
      .catch(() => setError('Failed to load sessions.'))
      .finally(() => setLoadingSessions(false))
  }, [])

  // Load session when sessionId param changes
  useEffect(() => {
    if (!sessionId) {
      setActiveSession(null)
      setMessages([])
      return
    }
    setLoadingMessages(true)
    api.sessions.get(sessionId)
      .then(data => {
        setActiveSession(data)
        setMessages(data.messages || [])
      })
      .catch(() => {
        setError('Session not found.')
        navigate('/chat')
      })
      .finally(() => setLoadingMessages(false))
  }, [sessionId])

  // Scroll to bottom on new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  useEffect(() => {
    function onEditMessage(event) {
      if (typeof event.detail === 'string') {
        setInput(event.detail)
        setDraftHint('Reusing an earlier answer as a prompt')
        inputRef.current?.focus()
      }
    }

    window.addEventListener('birr:edit-message', onEditMessage)
    return () => window.removeEventListener('birr:edit-message', onEditMessage)
  }, [])

  async function createSession() {
    try {
      const session = await api.sessions.create()
      setSessions(prev => [session, ...prev])
      navigate(`/chat/${session.id}`)
    } catch {
      setError('Could not create session.')
    }
  }

  async function deleteSession(id, e) {
    e.stopPropagation()
    try {
      await api.sessions.delete(id)
      setSessions(prev => prev.filter(s => s.id !== id))
      if (sessionId === id) navigate('/chat')
    } catch {
      setError('Could not delete session.')
    }
  }

  async function sendMessage(e) {
    e.preventDefault()
    const content = input.trim()
    if (!content || sending || !activeSession) return

    setInput('')
    setSending(true)
    setError('')

    // Optimistic human message
    const tempMsg = {
      id: `temp-${Date.now()}`,
      role: 'human',
      content,
      created_at: new Date().toISOString(),
    }
    setMessages(prev => [...prev, tempMsg])

    try {
      const aiMsg = await api.messages.ask(activeSession.id, content)
      setMessages(prev => [...prev, aiMsg])

      // Update session name if it changed (first message sets it)
      api.sessions.get(activeSession.id).then(updated => {
        setActiveSession(updated)
        setSessions(prev => prev.map(s => s.id === updated.id ? { ...s, name: updated.name, message_count: updated.message_count } : s))
      })
    } catch (err) {
      setError(err.message || 'Failed to get a response.')
      setMessages(prev => prev.filter(m => m.id !== tempMsg.id))
    } finally {
      setSending(false)
      inputRef.current?.focus()
    }
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) sendMessage(e)
  }

  async function copyMessage(content) {
    try {
      await navigator.clipboard.writeText(content)
    } catch {
      // ignore clipboard failures
    }
  }

  function editMessage(content) {
    setInput(content)
    setDraftHint('Reusing an earlier answer as a prompt')
    inputRef.current?.focus()
  }

  const sessionName = (s) => s.name || 'New conversation'

  return (
    <div className={`chat-layout ${sidebarOpen ? 'sidebar-open' : ''}`}>

      {/* ── Sidebar ── */}
      <aside className="chat-sidebar">
        <div className="sidebar-header">
            <div className="l-nav-logo">
            <BrandMark />
            <span className="l-nav-name">NBE <span>Navigator</span></span>
          </div>
          <button className="sidebar-toggle-btn" onClick={() => setSidebarOpen(false)} title="Close sidebar">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M11 3L6 8l5 5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
          </button>
        </div>

        <button className="btn btn-gold new-chat-btn" onClick={createSession}>
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><path d="M7 2v10M2 7h10" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg>
          New chat
        </button>

        <div className="sessions-list">
          {loadingSessions ? (
            <div className="sessions-loading"><span className="loader" /></div>
          ) : sessions.length === 0 ? (
            <p className="sessions-empty">No conversations yet.</p>
          ) : (
            sessions.map(s => (
              <div
                key={s.id}
                className={`session-item ${sessionId === s.id ? 'active' : ''}`}
                onClick={() => navigate(`/chat/${s.id}`)}
              >
                <div className="session-item-inner">
                  <span className="session-item-name">{sessionName(s)}</span>
                  <span className="session-item-meta">{s.message_count} msg</span>
                </div>
                <button
                  className="btn btn-danger session-del"
                  onClick={(e) => deleteSession(s.id, e)}
                  title="Delete"
                >
                  <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2 2l8 8M10 2l-8 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg>
                </button>
              </div>
            ))
          )}
        </div>

        <div className="sidebar-footer">
          <div className="sidebar-user">
            <div className="sidebar-user-avatar">
              {user?.email?.[0]?.toUpperCase() || '?'}
            </div>
            <span className="sidebar-user-email">{user?.email}</span>
          </div>
          <button className="btn btn-ghost sidebar-signout" onClick={signOut}>
            <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><path d="M9 2h2a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H9M6 10l4-4-4-4M10 7H2" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" /></svg>
            Sign out
          </button>
        </div>
      </aside>

      {/* ── Main ── */}
      <main className="chat-main">
        {/* Topbar (mobile + collapsed) */}
        <div className="chat-topbar">
          {!sidebarOpen && (
            <button className="sidebar-toggle-btn" onClick={() => setSidebarOpen(true)}>
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M2 4h12M2 8h12M2 12h12" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg>
            </button>
          )}
          <span className="chat-topbar-title">
            {activeSession ? sessionName(activeSession) : 'Birr AI'}
          </span>
        </div>

        {/* Messages */}
        <div className="chat-messages">
          {!sessionId ? (
            <div className="chat-empty">
              <BrandMark size="lg" />
              <h2 className="chat-empty-title">How can I help?</h2>
              <p className="chat-empty-sub">
                Ask me anything about NBE directives, licensing rules,<br />
                capital requirements, or FinTech regulations in Ethiopia.
              </p>
              <button className="btn btn-gold" onClick={createSession}>
                Start a conversation
              </button>
            </div>
          ) : loadingMessages ? (
            <div className="chat-loading"><span className="loader" /></div>
          ) : (
            <>
              {messages.map(msg => (
                <MessageBubble
                  key={msg.id}
                  msg={msg}
                  onCopy={() => copyMessage(msg.content)}
                  onEdit={() => editMessage(msg.content)}
                />
              ))}
              {sending && <TypingIndicator />}
              <div ref={bottomRef} />
            </>
          )}
        </div>

        {/* Error */}
        {error && (
          <div className="chat-error-bar">
            {error}
            <button onClick={() => setError('')}>✕</button>
          </div>
        )}

        {/* Input */}
        {sessionId && (
          <ChatComposer
            input={input}
            setInput={setInput}
            inputRef={inputRef}
            sending={sending}
            draftHint={draftHint}
            onSubmit={sendMessage}
            onKeyDown={handleKeyDown}
          />
        )}
      </main>
    </div>
  )
}
