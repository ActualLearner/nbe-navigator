import { History, MessageSquarePlus } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import Composer from '../components/Composer'
import MessageList from '../components/MessageList'
import Sidebar from '../components/Sidebar'
import WelcomeScreen from '../components/WelcomeScreen'
import AppTopbar from '../components/AppTopbar'
import GuestQuotaModal from '../components/GuestQuotaModal'
import Seo from '../components/Seo'
import { useAuth } from '../hooks/useAuth'
import { api } from '../lib/api'
import { getErrorMessage } from '../lib/errors'
import { trackQuestionSent } from '../lib/posthog'
import { cn } from '@/lib/utils'
import { toast } from '@/hooks/useToast'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent } from '@/components/ui/sheet'

const SIDEBAR_STORAGE_KEY = 'birr-chat-sidebar'
// Width model: opens at DEFAULT, draggable between MIN (just enough to read
// session names) and MAX (clamped so the chat column always keeps room).
// Dragging below MIN by a grace distance hands off to an animated collapse.
const SIDEBAR_DEFAULT = 280
const SIDEBAR_MIN = 220
const SIDEBAR_MAX = 400
const SIDEBAR_COLLAPSE_GRACE = 36
const CHAT_MIN_WIDTH = 480

function maxSidebarWidth() {
  return Math.max(SIDEBAR_MIN, Math.min(SIDEBAR_MAX, window.innerWidth - CHAT_MIN_WIDTH))
}

function loadSidebarPrefs() {
  try {
    const raw = window.localStorage.getItem(SIDEBAR_STORAGE_KEY)
    if (!raw) return { width: SIDEBAR_DEFAULT, collapsed: false }
    const parsed = JSON.parse(raw)
    return {
      width: Math.min(SIDEBAR_MAX, Math.max(SIDEBAR_MIN, Number(parsed.width) || SIDEBAR_DEFAULT)),
      collapsed: Boolean(parsed.collapsed),
    }
  } catch {
    return { width: SIDEBAR_DEFAULT, collapsed: false }
  }
}

function saveSidebarPrefs(prefs) {
  try {
    window.localStorage.setItem(SIDEBAR_STORAGE_KEY, JSON.stringify(prefs))
  } catch {
    // Storage may be unavailable (private mode); resizing still works in-session.
  }
}

function subscribeToResize(onChange) {
  window.addEventListener('resize', onChange)
  return () => window.removeEventListener('resize', onChange)
}

// /chat is prerendered without a window, as the narrow layout. The third
// argument makes hydration start from that same layout, then switch.
function useIsNarrow() {
  return useSyncExternalStore(subscribeToResize, () => window.innerWidth < 768, () => true)
}

function ChatPage() {
  const { user, isGuest, ensureSession, loading: authLoading } = useAuth()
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
  const [quotaModalOpen, setQuotaModalOpen] = useState(false)
  // Today's answers ({ limit, remaining, resets_at }) from the account and
  // after each reply; null when unknown or unlimited. Enforcement is
  // server-side.
  const [answers, setAnswers] = useState(null)
  const [quotaMessage, setQuotaMessage] = useState('')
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
  const scrollerRef = useRef(null)
  // Follow the answer as it grows, unless the reader scrolled up.
  const followRef = useRef(true)
  const followedToRef = useRef(0)
  const skipNextLoadRef = useRef(null)
  const sendingRef = useRef(false)
  const dragStateRef = useRef(null)
  const activeId = sessionId || null

  // Default identity: anyone opening /chat gets an anonymous session
  // provisioned silently — no guest concept, no auth step.
  useEffect(() => {
    if (!authLoading && !user) {
      ensureSession().catch(() => setSessionsLoading(false))
    }
  }, [authLoading, user, ensureSession])

  // Both follow the identity: a first visit provisions the guest after mount,
  // and signing in swaps it for the account's own chats and allowance.
  const userId = user?.id
  useEffect(() => {
    if (!userId) return undefined
    let alive = true
    api.sessions.list()
      .then(data => { if (alive) setSessions(Array.isArray(data) ? data : (data.results || [])) })
      .catch(console.error)
      .finally(() => { if (alive) setSessionsLoading(false) })
    return () => { alive = false }
  }, [userId])

  useEffect(() => {
    if (!userId) return undefined
    let alive = true
    api.account.get()
      .then(data => {
        if (!alive) return
        setProfileName(data.full_name || '')
        setAnswers(data.answers || null)
      })
      .catch(console.error)
    return () => { alive = false }
  }, [userId])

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
      setLoading(false)
      return
    }
    if (skipNextLoadRef.current === activeId) {
      skipNextLoadRef.current = null
      setLoading(false)
      return
    }
    let alive = true
    setMessages([])
    setLoading(true)
    api.sessions.get(activeId)
      .then(data => { if (alive) setMessages(data.messages || []) })
      .catch(error => {
        if (!alive) return
        console.error(error)
        navigate('/chat', { replace: true })
      })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [activeId, navigate])

  useEffect(() => {
    followRef.current = true
    followedToRef.current = 0
    if (scrollerRef.current) scrollerRef.current.scrollTop = 0
  }, [activeId])

  useEffect(() => {
    const scroller = scrollerRef.current
    const question = [...(scroller?.querySelectorAll('[data-question]') || [])].at(-1)
    if (!question || !followRef.current) return
    // Down to the end, but never past the question: a long answer is read from its start.
    const end = scroller.scrollHeight - scroller.clientHeight
    const questionTop = scroller.scrollTop + question.getBoundingClientRect().top - scroller.getBoundingClientRect().top - 16
    const target = Math.min(end, questionTop)
    if (target <= scroller.scrollTop) return
    scroller.scrollTop = target
    followedToRef.current = scroller.scrollTop
  }, [messages])

  function onScroll() {
    if (scrollerRef.current.scrollTop < followedToRef.current - 8) followRef.current = false
  }

  // Drag-to-resize with animated collapse hand-off: while dragging, width
  // follows the pointer between MIN and the viewport-aware max with NO
  // transition; past MIN by a grace distance we exit drag mode and let the
  // width transition animate the panel closed.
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
      if (next < SIDEBAR_MIN - SIDEBAR_COLLAPSE_GRACE) {
        // Hand off to the animated collapse; stop tracking the pointer.
        dragStateRef.current = null
        setDragging(false)
        setSidebar(prev => ({ ...prev, collapsed: true }))
        return
      }
      setSidebar(prev => ({
        ...prev,
        collapsed: false,
        width: Math.min(maxSidebarWidth(), Math.max(SIDEBAR_MIN, next)),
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

  // Keep the panel within bounds if the window shrinks under it.
  useEffect(() => {
    function onResize() {
      setSidebar(prev => prev.collapsed ? prev : { ...prev, width: Math.min(prev.width, maxSidebarWidth()) })
    }
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  useEffect(() => {
    saveSidebarPrefs(sidebar)
  }, [sidebar])

  function openNavigation() {
    if (narrow) {
      setMobileSidebarOpen(true)
      return
    }
    // Reopen at the comfortable default, not wherever the drag left off.
    setSidebar({ collapsed: false, width: Math.min(SIDEBAR_DEFAULT, maxSidebarWidth()) })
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

  // Optimistic 👍/👎; clicking the active value clears it. Rolled back if the
  // server rejects the update. Only persisted messages (numeric ids) are
  // rateable — tmp/stream/err ids don't exist on the backend yet.
  async function rateMessage(message, value) {
    if (!activeId || typeof message.id !== 'number') return
    const next = message.feedback === value ? null : value
    const previous = message.feedback
    setMessages(prev => prev.map(item => item.id === message.id ? { ...item, feedback: next } : item))
    try {
      await api.messages.feedback(activeId, message.id, next)
    } catch (error) {
      console.error(error)
      setMessages(prev => prev.map(item => item.id === message.id ? { ...item, feedback: previous } : item))
    }
  }

  // The server keeps a question whose answer failed, and reuses it here.
  function retry(failed) {
    const index = messages.findIndex(message => message.id === failed.id)
    const question = messages.slice(0, index).reverse().find(message => message.role === 'human')
    if (!question) return
    setMessages(prev => prev.filter(message => message.id !== failed.id && message.id !== question.id))
    sendMessage(question.content)
  }

  async function sendMessage(content) {
    const trimmed = String(content || '').trim()
    if (!trimmed || sendingRef.current) return

    sendingRef.current = true
    setSending(true)
    setPrefill('')
    followRef.current = true

    // Funnel analytics: fired on every send; first_for_session marks the
    // first message of the session (empty transcript before this turn).
    trackQuestionSent({ firstForSession: messages.length === 0 })

    let currentSessionId = activeId
    let streamingId = ''
    let humanId = ''

    try {
      // Identity may still be provisioning on a first visit — wait for it so
      // the first ask never fires unauthenticated.
      if (!user) await ensureSession()
      if (!currentSessionId) {
        const session = await api.sessions.create()
        setSessions(prev => [session, ...prev])
        currentSessionId = session.id
        skipNextLoadRef.current = session.id
        navigate(`/chat/${session.id}`, { replace: true })
      }

      const timestamp = Date.now()
      humanId = `tmp-${timestamp}`
      streamingId = `stream-${timestamp}`
      setMessages(prev => [...prev, { id: humanId, role: 'human', content: trimmed, created_at: new Date().toISOString() }, { id: streamingId, role: 'ai', content: '', streaming: true, created_at: new Date().toISOString() }])

      const aiMessage = await api.messages.ask(currentSessionId, trimmed, token => {
        setMessages(prev => prev.map(message => message.id === streamingId ? { ...message, content: `${message.content}${token}` } : message))
      }, {
        documentIds: scope ? [scope.id] : undefined,
        onRestart: () => setMessages(prev => prev.map(message => message.id === streamingId ? { ...message, content: '' } : message)),
      })
      setMessages(prev => prev.map(message => message.id === streamingId ? { ...aiMessage, streaming: false } : message))
      if (aiMessage.session_name) {
        setSessions(prev => prev.map(session => session.id === currentSessionId ? { ...session, name: aiMessage.session_name } : session))
      }
      if (aiMessage.answers) setAnswers(aiMessage.answers)
    } catch (error) {
      // Over an allowance: the backend blocked the turn before any work and
      // saved nothing, so drop the optimistic turn and give the text back.
      // Guests are offered sign-in, which brings their chats along.
      if (error.status === 429) {
        setMessages(prev => prev.filter(message => message.id !== streamingId && message.id !== humanId))
        setPrefill(trimmed)
        if (error.code !== 'rate_limited_burst') setAnswers(prev => prev && { ...prev, remaining: 0 })
        if (error.code === 'guest_quota_exhausted') {
          setQuotaMessage(getErrorMessage(error, 'Free answers are used up for today. Sign in for more.'))
          setQuotaModalOpen(true)
        } else {
          toast.error(getErrorMessage(error, 'You’ve reached the answer limit. Please try again later.'))
        }
        return
      }
      const fallback = streamingId
        ? 'The answer didn’t come through.'
        : 'The chat could not start.'
      setMessages(prev => prev.filter(message => message.id !== streamingId).concat({
        id: `err-${Date.now()}`,
        role: 'ai',
        content: getErrorMessage(error, fallback),
        error: true,
        created_at: new Date().toISOString(),
      }))
    } finally {
      sendingRef.current = false
      setSending(false)
    }
  }

  const desktopSidebarWidth = !narrow && !sidebar.collapsed ? sidebar.width : 0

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
      <Seo title="Chat · Birr AI" description="Ask about the public documents of Ethiopia's financial institutions — every answer linked to its official source." path="/chat" />
      <AppTopbar user={user} />

      <div className="flex min-h-0 flex-1">
        {/* Desktop sessions panel — always mounted; width animates open/closed
            (transition suspended mid-drag so resize tracks the pointer 1:1). */}
        {!narrow && (
          <div
            className={cn(
              'relative min-h-0 shrink-0 overflow-hidden',
              !dragging && 'transition-[width] duration-300 ease-out'
            )}
            style={{ width: desktopSidebarWidth }}
            aria-hidden={sidebar.collapsed}
          >
            {/* Inner keeps the panel's own width during the slide so content
                doesn't reflow while the wrapper animates shut. */}
            <div className="h-full border-r" style={{ width: Math.max(sidebar.width, SIDEBAR_MIN) }}>
              <Sidebar {...sidebarProps} onClose={() => setSidebar(prev => ({ ...prev, collapsed: true }))} />
            </div>
            <div
              role="separator"
              aria-orientation="vertical"
              aria-label="Resize sessions panel"
              onPointerDown={onDragStart}
              className={cn(
                'absolute right-0 top-0 z-10 h-full w-1.5 cursor-col-resize transition-colors hover:bg-primary/40',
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

        {/* min-w-0: a long title inside must wrap, not widen the page. */}
        <main className={cn('relative flex min-h-0 min-w-0 flex-1 flex-col', dragging && 'select-none')}>
          {/* Phones: a row of its own, so it never covers the conversation. */}
          <div className="flex shrink-0 items-center justify-between px-2 pt-2 md:hidden">
            <Button variant="ghost" size="sm" className="text-muted-foreground" onClick={openNavigation}>
              <History /> Your chats
            </Button>
            {messages.length > 0 && (
              <Button variant="ghost" size="sm" className="text-muted-foreground" onClick={newSession}>
                <MessageSquarePlus /> New chat
              </Button>
            )}
          </div>
          {sidebar.collapsed && (
            <Button
              variant="secondary"
              size="icon"
              className="absolute left-3 top-3 z-20 hidden md:inline-flex"
              onClick={openNavigation}
              aria-label="Show your chats"
            >
              <History />
            </Button>
          )}

          <div ref={scrollerRef} onScroll={onScroll} className="min-h-0 flex-1 overflow-y-auto px-4 py-6">
            <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col">
              {!activeId && messages.length === 0 ? (
                <WelcomeScreen onSend={sendMessage} user={user} profileName={profileName} sending={sending} />
              ) : (
                <MessageList messages={messages} loading={loading} onDeleteMessage={deleteMessage} onFeedback={rateMessage} onRetry={retry} />
              )}
            </div>
          </div>

          <div className="shrink-0 px-4 pb-3 pt-1">
            <Composer
              onSend={sendMessage}
              sending={sending}
              initialValue={prefill}
              scope={scope}
              onClearScope={() => setScope(null)}
            />
            <div className="mt-2 flex flex-wrap items-center justify-center gap-x-4 gap-y-0.5 text-center text-xs leading-relaxed text-muted-foreground">
              {answers && (isGuest || answers.remaining <= 5) && (
                <p>
                  {answers.remaining} of {answers.limit} {isGuest ? 'free answers' : 'answers'} left today
                  {isGuest && <span>. <Link to="/auth" className="text-primary underline-offset-4 hover:underline">Sign in for more</Link></span>}
                </p>
              )}
              <p>Not legal advice. Check the source before you act.</p>
            </div>
          </div>
        </main>
      </div>

      <GuestQuotaModal open={quotaModalOpen} onOpenChange={setQuotaModalOpen} message={quotaMessage} />
    </div>
  )
}

export { ChatPage as Component }
export default ChatPage
