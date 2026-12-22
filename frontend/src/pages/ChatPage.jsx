import { History, MessageSquarePlus } from 'lucide-react'
import { useNavigate, useParams } from 'react-router-dom'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import AppTopbar from '../components/AppTopbar'
import ChatPanel from '../components/chat/ChatPanel'
import Conversation from '../components/chat/Conversation'
import Seo from '../components/Seo'
import Sidebar from '../components/Sidebar'
import { useAuth } from '../hooks/useAuth'
import { useChatPanel } from '../hooks/useChatPanel'
import { useChatSessions } from '../hooks/useChatSessions'

function ChatPage() {
  const { user } = useAuth()
  const { sessionId } = useParams()
  const navigate = useNavigate()
  const chats = useChatSessions()
  const panel = useChatPanel()

  function goTo(path) {
    navigate(path)
    if (panel.narrow) panel.setOpen(false)
  }

  function onStarted(session, { open }) {
    chats.add(session)
    if (open) navigate(`/chat/${session.id}`, { replace: true })
  }

  async function onDelete(id) {
    if (await chats.remove(id) && id === sessionId) navigate('/chat', { replace: true })
  }

  return (
    <div className="grain flex h-dvh flex-col overflow-hidden bg-background">
      <Seo title="Chat · Birr AI" description="Ask about the public documents of Ethiopia's financial institutions — every answer linked to its official source." path="/chat" />
      <AppTopbar user={user} />

      <div className={cn('flex min-h-0 flex-1', panel.dragging && 'select-none')}>
        <ChatPanel panel={panel}>
          <Sidebar
            sessions={chats.sessions}
            loading={chats.loading}
            activeId={sessionId}
            onNew={() => goTo('/chat')}
            onSelect={id => goTo(`/chat/${id}`)}
            onRename={chats.rename}
            onDelete={onDelete}
            onClose={() => panel.setOpen(false)}
          />
        </ChatPanel>

        {/* min-w-0: a long title inside must wrap, not widen the page. */}
        <main className="relative flex min-h-0 min-w-0 flex-1 flex-col">
          {/* Phones: a row of its own, so it never covers the conversation. */}
          <div className="flex shrink-0 items-center justify-between px-2 pt-2 md:hidden">
            <Button variant="ghost" size="sm" className="text-muted-foreground" onClick={() => panel.setOpen(true)}>
              <History /> Your chats
            </Button>
            {sessionId && (
              <Button variant="ghost" size="sm" className="text-muted-foreground" onClick={() => goTo('/chat')}>
                <MessageSquarePlus /> New chat
              </Button>
            )}
          </div>
          {!panel.narrow && !panel.open && (
            <Button variant="secondary" size="icon" className="absolute left-3 top-3 z-20" onClick={() => panel.setOpen(true)} aria-label="Show your chats">
              <History />
            </Button>
          )}

          <Conversation
            sessionId={sessionId}
            onStarted={onStarted}
            onNamed={chats.setName}
            onMissing={() => navigate('/chat', { replace: true })}
          />
        </main>
      </div>
    </div>
  )
}

export { ChatPage as Component }
export default ChatPage
