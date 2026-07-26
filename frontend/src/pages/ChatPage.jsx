import { Menu, PanelLeftOpen } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import Composer from '../components/Composer'
import MessageList from '../components/MessageList'
import Sidebar from '../components/Sidebar'
import WelcomeScreen from '../components/WelcomeScreen'
import AppTopbar from '../components/AppTopbar'
import { useAuth } from '../hooks/useAuth'
import { api } from '../lib/api'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent } from '@/components/ui/sheet'

const SIDEBAR_STORAGE_KEY = 'birr-chat-sidebar'
const SIDEBAR_MIN = 220
const SIDEBAR_MAX = 400
const SIDEBAR_COLLAPSE_BELOW = 180

function loadSidebarPrefs() {
  try {
    const raw = window.localStorage.getItem(SIDEBAR_STORAGE_KEY)
    if (!raw) return { width: 280, collapsed: false }
    const parsed = JSON.parse(raw)
    return {
      width: Math.min(SIDEBAR_MAX, Math.max(SIDEBAR_MIN, Number(parsed.width) || 280)),
      collapsed: Boolean(parsed.collapsed),
    }
  } catch {
    return { width: 280, collapsed: false }
  }
}

function saveSidebarPrefs(prefs) {
  try {
    window.localStorage.setItem(SIDEBAR_STORAGE_KEY, JSON.stringify(prefs))
  } catch {
    // Storage may be unavailable (private mode); resizing still works in-session.
  }
}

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
  const [searchParams, setSearchParams] = useSearchParams()
  const narrow = useIsNarrow()
  const [sessions, setSessions] = useState([])
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(false)
  const [sessionsLoading, setSessionsLoading] = useState(true)
  const [sending, setSending] = useState(false)
  const [profileName, setProfileName] = useState('')
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false)
  const [sidebar, setSidebar] = useState(loadSidebarPrefs)
  const [dragging, setDragging] = useState(false)
  const [prefill, setPrefill] = useState(location.state?.prompt || '')
  // Scoped ask: set from ?doc/&docTitle (document-detail hand-off) or router
  // state; cleared by the pill's ✕. Passed as document_ids on every ask.
  const [scope, setScope] = useState(() => {
    const doc = location.state?.documentIds?.[0] ?? searchParams.get('doc')
    if (!doc) return null
    return { id: Number(doc), title: searchParams.get('docTitle') || location.state?.documentTitle || `Document #${doc}` }
  })
  const bottomRef = useRef(null)
  const skipNextLoadRef = useRef(null)
  const sendingRef = useRef(false)
  const dragStateRef = useRef(null)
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

  // Fold the ?q= prefill from document-detail into the composer, then strip
  // the query string so refreshes don't re-arm it (the scope pill state stays).
  useEffect(() => {
    const q = searchParams.get('q')
    if (!q && !searchParams.get('doc')) return
    if (q) setPrefill(q)
    setSearchParams({}, { replace: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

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

  // Drag-to-resize: pointer events on the 4px handle. Dragging below the
  // collapse threshold snaps the panel closed; the reopen button restores it.
  const onDragStart = useCallback((event) => {
    event.preventDefault()
    dragStateRef.current = { startX: event.clientX, startWidth: sidebar.width }
    setDragging(true)
  }, [sidebar.width])

  useEffect(() => {
    if (!dragging) return undefined
    function onMove(event) {
      const state = dragStateRef.current
      if (!state) return
      const next = state.startWidth + (event.clientX - state.startX)
      if (next < SIDEBAR_COLLAPSE_BELOW) {
        setSidebar(prev => ({ ...prev, collapsed: true }))
        return
      }
      setSidebar(prev => ({
        ...prev,
        collapsed: false,
        width: Math.min(SIDEBAR_MAX, Math.max(SIDEBAR_MIN, next)),
      }))
    }
    function onUp() {
      dragStateRef.current = null
      setDragging(false)
    }
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
    return () => {
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
    }
  }, [dragging])

  useEffect(() => {
    saveSidebarPrefs(sidebar)
  }, [sidebar])

  function openNavigation() {
    if (narrow) {
      setMobileSidebarOpen(true)
      return
    }
    setSidebar(prev => ({ ...prev, collapsed: false }))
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
      }, { documentIds: scope ? [scope.id] : undefined })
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
  const showSidebar = !sidebar.collapsed && !narrow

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
    <div className="grain flex h-dvh flex-col overflow-hidden bg-background">
      <AppTopbar user={user} />

      <div className="flex min-h-0 flex-1">
        {showSidebar && (
          <div className="relative flex min-h-0 shrink-0" style={{ width: sidebar.width }}>
            <div className="min-h-0 flex-1 border-r">
              <Sidebar {...sidebarProps} onClose={() => setSidebar(prev => ({ ...prev, collapsed: true }))} />
            </div>
            <div
              role="separator"
              aria-orientation="vertical"
              aria-label="Resize sessions panel"
              onPointerDown={onDragStart}
              className={cn(
                'absolute -right-0.5 top-0 z-10 h-full w-1 cursor-col-resize transition-colors hover:bg-primary/40',
                dragging && 'bg-primary/60'
              )}
            />
          </div>
        )}

        {narrow && (
          <Sheet open={mobileSidebarOpen} onOpenChange={setMobileSidebarOpen}>
            <SheetContent side="left" className="w-[300px] p-0">
              <Sidebar {...sidebarProps} variant="drawer" onClose={() => setMobileSidebarOpen(false)} />
            </SheetContent>
          </Sheet>
        )}

        <main className={cn('flex min-h-0 flex-1 flex-col', dragging && 'select-none')}>
          <div className="flex h-11 shrink-0 items-center gap-2 border-b px-3">
            {(narrow || sidebar.collapsed) && (
              <Button variant="ghost" size="icon" className="h-8 w-8" onClick={openNavigation} aria-label={narrow ? 'Open sessions' : 'Show sessions'}>
                {narrow ? <Menu className="h-4 w-4" /> : <PanelLeftOpen className="h-4 w-4" />}
              </Button>
            )}
            <p className="truncate text-sm font-medium text-muted-foreground">
              {activeSession?.name || 'New chat'}
            </p>
          </div>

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

          <div className="shrink-0 border-t bg-background/85 px-4 py-3 backdrop-blur">
            <Composer
              onSend={sendMessage}
              sending={sending}
              initialValue={prefill}
              scope={scope}
              onClearScope={() => setScope(null)}
            />
          </div>
        </main>
      </div>
    </div>
  )
}
