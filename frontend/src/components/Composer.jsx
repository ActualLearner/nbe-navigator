import { Send, Loader2 } from 'lucide-react'
import { useLayoutEffect, useRef, useState } from 'react'

export default function Composer({ onSend, sending, initialValue = '' }) {
  const [value, setValue] = useState(initialValue)
  const textareaRef = useRef(null)

  useLayoutEffect(() => {
    if (initialValue) setValue(initialValue)
  }, [initialValue])

  useLayoutEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = '0px'
    const maxHeight = Math.floor(window.innerHeight * 0.36)
    el.style.height = `${Math.min(el.scrollHeight, maxHeight)}px`
    el.style.overflowY = el.scrollHeight > maxHeight ? 'auto' : 'hidden'
  }, [value])

  function submit() {
    const trimmed = value.trim()
    if (!trimmed || sending) return
    onSend(trimmed)
    setValue('')
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }

  const canSend = Boolean(value.trim()) && !sending

  return (
    <div>
      <div className="composer">
        <textarea
          ref={textareaRef}
          value={value}
          onChange={event => setValue(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask about NBE documents, recent releases, source links, summaries..."
          rows={1}
          disabled={sending}
        />
        <button className="btn btn-primary icon-btn" onClick={submit} disabled={!canSend} aria-label="Send message">
          {sending ? <Loader2 className="spin" size={16} /> : <Send size={16} />}
        </button>
      </div>
      <p className="helper-text" style={{ textAlign: 'center', marginTop: 8 }}>Enter to send · Shift+Enter for a new line · Verify important answers against official NBE links</p>
    </div>
  )
}
