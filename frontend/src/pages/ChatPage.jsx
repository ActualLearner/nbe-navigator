import { Bot, Menu, PanelLeftOpen, ShieldCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import Composer from '../components/Composer'
import MessageList from '../components/MessageList'
import Sidebar from '../components/Sidebar'
import WelcomeScreen from '../components/WelcomeScreen'
import { AppNav } from '../components/AppTopbar'
import { useAuth } from '../hooks/useAuth'
import { api } from '../lib/api'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent } from '@/components/ui/sheet'

function useIsNarrow() {
  const [narrow, setNarrow] = useState(() => window.innerWidth < 768)
  useEffect(() => {
    const update = () => setNarrow(window.innerWidth < 768)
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
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth >= 768)
  const [prefill, setPrefill] = useState(location.state?.prompt || '')
  const bottomRef = useRef(null)
  const skipNextLoadRef = useRef(null)
  const sendingRef = useRef(false)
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
    const trimmed = String(content || '').trim()
    if (!trimmed || sendingRef.current) return

    sendingRef.current = true
    setSending(true)
    setPrefill('')

    let currentSessionId = activeId
    let streamingId = ''

    try {
      if (!currentSessionId) {
        const session = await api.sessions.create()
        setSessions(prev => [session, ...prev])
        currentSessionId = session.id
        skipNextLoadRef.current = session.id
        navigate(`/chat/${session.id}`, { replace: true })
      }

      const timestamp = Date.now()
      const human = { id: `tmp-${timestamp}`, role: 'human', content: trimmed, created_at: new Date().toISOString() }
      streamingId = `stream-${timestamp}`
      setMessages(prev => [...prev, human, { id: streamingId, role: 'ai', content: '', streaming: true, created_at: new Date().toISOString() }])

      const aiMessage = await api.messages.ask(currentSessionId, trimmed, token => {
        setMessages(prev => prev.map(message => message.id === streamingId ? { ...message, content: `${message.content}${token}` } : message))
      })
      setMessages(prev => prev.map(message => message.id === streamingId ? { ...aiMessage, streaming: false } : message))
      if (aiMessage.session_name) {
        setSessions(prev => prev.map(session => session.id === currentSessionId ? { ...session, name: aiMessage.session_name } : session))
      }
    } catch (error) {
      const fallback = streamingId
        ? 'The assistant had trouble answering. Please try again.'
        : 'Could not start the chat. Please try again.'
      setMessages(prev => prev.filter(message => message.id !== streamingId).concat({
        id: `err-${Date.now()}`,
        role: 'ai',
        content: error.message || fallback,
        error: true,
        created_at: new Date().toISOString(),
      }))
    } finally {
      sendingRef.current = false
      setSending(false)
    }
  }

  const activeSession = sessions.find(session => session.id === activeId)
  const showSidebar = sidebarOpen && !narrow

  const sidebarProps = {
    sessions,
    activeId,
    loading: sessionsLoading,
    onSelect: id => navigate(`/chat/${id}`),
    onNew: newSession,
    onDelete: deleteSession,
    onRename: renameSession,
  }

  return (
    <div
      className={cn(
        'grid h-dvh overflow-hidden bg-background',
        showSidebar ? 'grid-cols-[280px_1fr]' : 'grid-cols-1'
      )}
    >
      {showSidebar && (
        <div className="min-h-0 border-r">
          <Sidebar {...sidebarProps} onClose={() => setSidebarOpen(false)} />
        </div>
      )}

      {narrow && (
        <Sheet open={mobileSidebarOpen} onOpenChange={setMobileSidebarOpen}>
          <SheetContent side="left" className="w-[300px] p-0" showClose={false}>
            <Sidebar {...sidebarProps} variant="drawer" onClose={() => setMobileSidebarOpen(false)} />
          </SheetContent>
        </Sheet>
      )}

      <main className="flex min-h-0 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b bg-background/80 px-4 backdrop-blur">
          <div className="flex min-w-0 items-center gap-2">
            {(narrow || !sidebarOpen) && (
              <Button variant="ghost" size="icon" onClick={openNavigation} aria-label={narrow ? 'Open navigation' : 'Expand sidebar'}>
                {narrow ? <Menu className="h-5 w-5" /> : <PanelLeftOpen className="h-5 w-5" />}
              </Button>
            )}
            <div className="min-w-0">
              <p className="truncate font-medium">{activeSession?.name || 'New chat'}</p>
              <p className="truncate text-xs text-muted-foreground">Ask, inspect citations, open official NBE files.</p>
            </div>
          </div>
          <AppNav user={user} />
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-6">
          <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col">
            {!activeId && messages.length === 0 ? (
              <WelcomeScreen onSend={sendMessage} user={user} profileName={profileName} sending={sending} />
            ) : (
              <MessageList messages={messages} loading={loading} sending={sending} onDeleteMessage={deleteMessage} />
            )}
            <div ref={bottomRef} />
          </div>
        </div>

        <div className="shrink-0 border-t bg-background/80 px-4 py-4 backdrop-blur">
          {prefill && (
            <div className="mx-auto mb-3 flex w-full max-w-3xl items-center justify-between gap-3 rounded-lg border bg-accent/40 px-4 py-2.5 text-sm">
              <span className="flex items-center gap-2 text-muted-foreground">
                <ShieldCheck className="h-4 w-4" /> Prompt loaded from document context.
              </span>
              <Button size="sm" onClick={() => sendMessage(prefill)}>
                <Bot className="h-4 w-4" /> Ask now
              </Button>
            </div>
          )}
          <Composer onSend={sendMessage} sending={sending} initialValue={prefill} />
        </div>
      </main>
    </div>
  )
}
