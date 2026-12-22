import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { api } from '../lib/api'
import { getErrorMessage } from '../lib/errors'
import { trackQuestionSent } from '../lib/posthog'
import { useAuth } from './useAuth'
import { useStableCallback } from './useStableCallback'
import { toast } from '../lib/toast'

/** Collects streamed text and shows it once per frame; words arrive faster than that. */
function oncePerFrame(show) {
  let text = ''
  let frame = 0
  const schedule = () => { frame ||= requestAnimationFrame(() => { frame = 0; show(text) }) }
  return {
    add(token) { text += token; schedule() },
    restart() { text = ''; schedule() },
    stop() { cancelAnimationFrame(frame) },
  }
}

/**
 * The messages of one chat: loading, asking, rating and deleting.
 *
 * @param {string | undefined} sessionId undefined until a first question starts the chat
 * @param {object} handlers
 * @param {(session: any, view: { open: boolean }) => void} handlers.onStarted a first question
 *   made this chat; `open` unless the reader has moved on
 * @param {(sessionId: string, answer: any) => void} handlers.onAnswered
 * @param {(error: any, question: string) => void} handlers.onLimit nothing was saved
 * @param {() => void} handlers.onMissing the chat could not be opened
 */
export function useConversation(sessionId, { onStarted, onAnswered, onLimit, onMissing }) {
  const { ensureSession } = useAuth()
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(false)
  // "New chat" on an unsaved chat is a new visit to the same address.
  const { key } = useLocation()
  const visit = sessionId || key
  const missing = useStableCallback(onMissing)

  // The chat that a question here just started: its messages are on screen.
  const startedHere = useRef(null)
  const onScreen = useRef(messages)
  useEffect(() => {
    onScreen.current = messages
    return () => { onScreen.current = [] }
  }, [messages])

  useEffect(() => {
    if (sessionId && startedHere.current === sessionId) return undefined
    startedHere.current = null
    setMessages([])
    setLoading(Boolean(sessionId))
    if (!sessionId) return undefined
    let alive = true
    api.sessions.get(sessionId)
      .then(data => { if (alive) setMessages(data.messages || []) })
      .catch(error => {
        if (!alive) return
        console.error(error)
        missing()
      })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [visit, sessionId, missing])

  const patch = (id, changes) => setMessages(prev => prev.map(item => item.id === id ? { ...item, ...changes } : item))
  const drop = (...ids) => setMessages(prev => prev.filter(item => !ids.includes(item.id)))
  const answering = messages.some(message => message.streaming)

  const ask = useStableCallback(async (question, { documentIds = undefined } = {}) => {
    if (answering) return
    trackQuestionSent({ firstForSession: messages.length === 0 })

    const now = Date.now()
    const asked = { id: `question-${now}`, role: 'human', content: question }
    const draft = { id: `answer-${now}`, role: 'ai', content: '', streaming: true }
    setMessages(prev => [...prev, asked, draft])

    const text = oncePerFrame(content => patch(draft.id, { content }))
    let chatId = sessionId
    try {
      await ensureSession()
      if (!chatId) {
        const session = await api.sessions.create()
        chatId = session.id
        const stillHere = onScreen.current.some(({ id }) => id === draft.id)
        if (stillHere) startedHere.current = chatId
        onStarted(session, { open: stillHere })
      }
      const answer = await api.messages.ask(chatId, question, text.add, { documentIds, onRestart: text.restart })
      text.stop()
      patch(draft.id, { ...answer, streaming: false })
      if (answer.question_id) patch(asked.id, { id: answer.question_id })
      onAnswered(chatId, answer)
    } catch (error) {
      text.stop()
      if (error.status === 429) {
        drop(asked.id, draft.id)
        onLimit(error, question)
      } else {
        const fallback = chatId ? 'The answer didn’t come through.' : 'The chat could not start.'
        patch(draft.id, { content: getErrorMessage(error, fallback), streaming: false, error: true })
      }
    }
  })

  // The server keeps a question whose answer failed, and reuses it here.
  const retry = useStableCallback((failed, options) => {
    const question = messages.slice(0, messages.indexOf(failed)).findLast(message => message.role === 'human')
    if (!question) return
    drop(failed.id, question.id)
    ask(question.content, options)
  })

  // Shown at once, and taken back if the server says no. Rating again clears it.
  const rate = useStableCallback(async (message, value) => {
    const feedback = message.feedback === value ? null : value
    patch(message.id, { feedback })
    try {
      await api.messages.feedback(sessionId, message.id, feedback)
    } catch (error) {
      patch(message.id, { feedback: message.feedback })
      toast.error(getErrorMessage(error, 'Your rating was not saved.'))
    }
  })

  const remove = useStableCallback(async message => {
    try {
      await api.messages.delete(sessionId, message.id)
      drop(message.id)
    } catch (error) {
      toast.error(getErrorMessage(error, 'The message could not be deleted.'))
    }
  })

  return { messages, loading, answering, visit, ask, retry, rate, remove }
}
