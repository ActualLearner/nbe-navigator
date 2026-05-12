import { useRef, useEffect } from 'react'

export default function Composer({ value, onChange, onSend, sending, draftHint }) {
  const textareaRef = useRef(null)

  // Auto resize
  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    const maxH = window.innerHeight * 0.4
    el.style.height = Math.min(el.scrollHeight, maxH) + 'px'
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
    onChange('')
    if (textareaRef.current) textareaRef.current.style.height = 'auto'
  }

  const canSend = value.trim().length > 0 && !sending

  return (
    <div style={{
      maxWidth: 760,
      margin: '0 auto',
      width: '100%',
    }}>
      <div style={{
        display: 'flex',
        alignItems: 'flex-end',
        gap: 8,
        background: 'var(--bg-surface)',
        border: '1px solid var(--border-default)',
        borderRadius: 'var(--radius-xl)',
        padding: '8px 8px 8px 16px',
        transition: 'border-color 0.2s var(--ease-smooth)',
      }}
      onFocusCapture={e => e.currentTarget.style.borderColor = 'var(--border-strong)'}
      onBlurCapture={e => e.currentTarget.style.borderColor = 'var(--border-default)'}
      >
        <textarea
          ref={textareaRef}
          value={value}
          onChange={e => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask about NBE directives, regulations, compliance requirements…"
          rows={1}
          style={{
            flex: 1,
            resize: 'none',
            border: 'none',
            outline: 'none',
            background: 'transparent',
            color: 'var(--text-primary)',
            fontSize: 14,
            lineHeight: 1.6,
            fontFamily: 'inherit',
            minHeight: 24,
            maxHeight: '40vh',
            overflowY: 'auto',
            padding: '2px 0',
          }}
          disabled={sending}
        />
        <button
          onClick={submit}
          disabled={!canSend}
          style={{
            width: 36,
            height: 36,
            borderRadius: 'var(--radius-md)',
            border: 'none',
            background: canSend ? 'var(--accent-soft)' : 'var(--bg-active)',
            color: canSend ? 'var(--accent-text)' : 'var(--text-disabled)',
            cursor: canSend ? 'pointer' : 'not-allowed',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            transition: 'all 0.15s var(--ease-smooth)',
            flexShrink: 0,
            transform: 'scale(1)',
          }}
          onMouseDown={e => { if (canSend) e.currentTarget.style.transform = 'scale(0.93)' }}
          onMouseUp={e => e.currentTarget.style.transform = 'scale(1)'}
          onMouseLeave={e => e.currentTarget.style.transform = 'scale(1)'}
        >
          {sending ? (
            <div style={{
              width: 14, height: 14,
              border: '2px solid var(--text-disabled)',
              borderTopColor: 'var(--accent-text)',
              borderRadius: '50%',
              animation: 'spin 0.7s linear infinite',
            }} />
          ) : (
            <svg width="15" height="15" viewBox="0 0 16 16" fill="none">
              <path d="M8 13V3M3 8l5-5 5 5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
          )}
        </button>
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 4, alignItems: 'center', marginTop: 8 }}>
        {draftHint ? (
          <p style={{ textAlign: 'center', fontSize: 11, color: 'var(--accent-text)' }}>{draftHint}</p>
        ) : null}
        <p style={{ textAlign: 'center', fontSize: 11, color: 'var(--text-disabled)' }}>
          Birr AI · Powered by NBE Navigator · Press Enter to send, Shift+Enter for new line
        </p>
      </div>
      <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>
    </div>
  )
}
