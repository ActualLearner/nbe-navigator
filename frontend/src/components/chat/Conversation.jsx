import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { toast } from '@/lib/toast'
import { useAuth } from '../../hooks/useAuth'
import { useConversation } from '../../hooks/useConversation'
import { useFollowAnswer } from '../../hooks/useFollowAnswer'
import { useSignInLink } from '../../hooks/useSignIn'
import { useStableCallback } from '../../hooks/useStableCallback'
import { api } from '../../lib/api'
import { getErrorMessage } from '../../lib/errors'
import Composer from '../Composer'
import GuestQuotaModal from '../GuestQuotaModal'
import MessageList from '../MessageList'
import WelcomeScreen from '../WelcomeScreen'

/**
 * What another page handed over in the address: a question to start from, and
 * the document it is about. Taken once, then cleared, so a reload doesn't bring
 * it back.
 */
function useHandoff() {
  const { pathname } = useLocation()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const doc = params.get('doc')
  const question = params.get('q') || ''
  const [draft, setDraft] = useState(question)
  const [scope, setScope] = useState(doc ? { id: Number(doc), title: params.get('docTitle') || `Document #${doc}` } : null)

  useEffect(() => {
    if (!question && !doc) return
    if (question) setDraft(question)
    navigate(pathname, { replace: true })
  }, [question, doc, pathname, navigate])

  const clearScope = useCallback(() => setScope(null), [])
  return { draft, setDraft, scope, clearScope }
}

/** The reader's name and today's answers; `answers` is null when unknown or unlimited. */
function useAccount(userId) {
  const [account, setAccount] = useState({ name: '', answers: null })
  useEffect(() => {
    if (!userId) return undefined
    let alive = true
    api.account.get()
      .then(data => { if (alive) setAccount({ name: data.full_name || '', answers: data.answers || null }) })
      .catch(console.error)
    return () => { alive = false }
  }, [userId])
  return { ...account, setAnswers: answers => setAccount(prev => ({ ...prev, answers })) }
}

/** One chat: its messages and the field to ask in. */
export default function Conversation({ sessionId, onStarted, onNamed, onMissing }) {
  const { user, isGuest } = useAuth()
  const signInLink = useSignInLink()
  const { draft, setDraft, scope, clearScope } = useHandoff()
  const { name, answers, setAnswers } = useAccount(user?.id)
  const [guestLimit, setGuestLimit] = useState({ open: false, message: '' })

  const chat = useConversation(sessionId, {
    onStarted,
    onMissing,
    onAnswered(id, answer) {
      if (answer.session_name) onNamed(id, answer.session_name)
      if (answer.answers) setAnswers(answer.answers)
    },
    // Blocked before any work: the reader gets the question back.
    onLimit(error, question) {
      setDraft(question)
      if (error.code !== 'rate_limited_burst' && answers) setAnswers({ ...answers, remaining: 0 })
      if (error.code === 'guest_quota_exhausted') {
        setGuestLimit({ open: true, message: getErrorMessage(error, 'Free answers are used up for today. Sign in for more.') })
      } else {
        toast.error(getErrorMessage(error, 'You’ve reached the answer limit. Please try again later.'))
      }
    },
  })
  const { scrollerRef, onScroll, follow } = useFollowAnswer(chat.messages, chat.visit)
  const options = { documentIds: scope ? [scope.id] : undefined }

  const send = useStableCallback(question => {
    setDraft('')
    follow()
    chat.ask(question, options)
  })
  const retry = useStableCallback(failed => {
    follow()
    chat.retry(failed, options)
  })

  return (
    <>
      <div ref={scrollerRef} onScroll={onScroll} className="min-h-0 flex-1 overflow-y-auto px-4 py-6">
        <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col">
          {!sessionId && chat.messages.length === 0
            ? <WelcomeScreen onSend={send} user={user} profileName={name} />
            : <MessageList messages={chat.messages} loading={chat.loading} onDelete={chat.remove} onRate={chat.rate} onRetry={retry} />}
        </div>
      </div>

      <div className="shrink-0 px-4 pb-3 pt-1">
        <Composer onSend={send} sending={chat.answering} initialValue={draft} scope={scope} onClearScope={clearScope} />
        <div className="mt-2 flex flex-wrap items-center justify-center gap-x-4 gap-y-0.5 text-center text-xs leading-relaxed text-muted-foreground">
          {answers && (isGuest || answers.remaining <= 5) && (
            <p>
              {answers.remaining} of {answers.limit} {isGuest ? 'free answers' : 'answers'} left today
              {isGuest && <span>. <Link {...signInLink} className="text-primary underline-offset-4 hover:underline">Sign in for more</Link></span>}
            </p>
          )}
          <p>Not legal advice. Check the source before you act.</p>
        </div>
      </div>

      <GuestQuotaModal open={guestLimit.open} onOpenChange={open => setGuestLimit(prev => ({ ...prev, open }))} message={guestLimit.message} />
    </>
  )
}
