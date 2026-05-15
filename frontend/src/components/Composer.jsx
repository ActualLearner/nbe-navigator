import { useState, useRef, useLayoutEffect } from 'react'

export default function Composer({ onSend, sending }) {
  const [value, setValue] = useState('')
  const textareaRef = useRef(null)

  // Auto-resize: run after every render so it's pixel-perfect from the start
  useLayoutEffect(() => {
    const el = textareaRef.current
    if (!el) return
    // Reset then measure so shrinking works too
    el.style.height = '0px'
    const maxH = Math.floor(window.innerHeight * 0.38)
    el.style.height = Math.min(el.scrollHeight, maxH) + 'px'
    el.style.overflowY = el.scrollHeight > maxH ? 'auto' : 'hidden'
  }, [value])

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submit()
    }
  }

  function submit() {
    const trimmed = value.trim()
    if (!trimmed || sending) return
    onSend(trimmed)
    setValue('')
  }

  const canSend = value.trim().length > 0 && !sending

  return (
    <div style={{ maxWidth: 760, margin: '0 auto', width: '100%' }}>
      <div
        style={{
          display: 'flex',
          alignItems: 'flex-end',
          gap: 8,
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-default)',
          borderRadius: 'var(--radius-lg)',
          padding: '12px 12px 12px 16px',
          transition: 'border-color 0.2s var(--ease-smooth)',
        }}
        onFocusCapture={e => e.currentTarget.style.borderColor = 'var(--border-strong)'}
        onBlurCapture={e => e.currentTarget.style.borderColor = 'var(--border-default)'}
      >
        <textarea
          ref={textareaRef}
          value={value}
          onChange={e => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask about NBE directives, regulations, compliance…"
          rows={1}
          style={{
            flex: 1,
            resize: 'none',
            border: 'none',
            outline: 'none',
            background: 'transparent',
            color: 'var(--text-primary)',
            fontSize: 14,
            lineHeight: '22px',
            fontFamily: 'inherit',
            // Fixed single-line height: lineHeight=22px + no extra padding
            minHeight: '22px',
            height: '22px',
            padding: 0,
            margin: 0,
            display: 'block',
            verticalAlign: 'top',
          }}
          disabled={sending}
        />
        <button
          onClick={submit}
          disabled={!canSend}
          style={{
            width: 32, height: 32,
            borderRadius: 'var(--radius-md)',
            border: '1px solid transparent',
            background: canSend ? 'var(--accent-soft)' : 'var(--bg-active)',
            color: canSend ? 'var(--accent-text)' : 'var(--text-disabled)',
            cursor: canSend ? 'pointer' : 'not-allowed',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            transition: 'background 0.16s var(--ease-smooth), color 0.16s var(--ease-smooth), transform 0.16s var(--ease-smooth), border-color 0.16s var(--ease-smooth)',
            flexShrink: 0,
            transform: 'scale(1)',
          }}
          aria-label="Send message"
          onMouseDown={e => { if (canSend) e.currentTarget.style.transform = 'scale(0.92)' }}
          onMouseUp={e => e.currentTarget.style.transform = 'scale(1)'}
          onMouseLeave={e => e.currentTarget.style.transform = 'scale(1)'}
        >
          {sending ? (
            <div style={{
              width: 13, height: 13,
              border: '2px solid var(--text-disabled)',
              borderTopColor: 'var(--accent-text)',
              borderRadius: '50%',
              animation: 'spin 0.7s linear infinite',
            }} />
          ) : (
            <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
              <path d="M8 13V3M3 8l5-5 5 5" stroke="currentColor" strokeWidth="1.6"
                strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          )}
        </button>
      </div>
      <p style={{ textAlign: 'center', fontSize: 11, color: 'var(--text-disabled)', marginTop: 8 }}>
        Birr AI · Enter to send · Shift+Enter for new line
      </p>
      <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>
    </div>
  )
}
