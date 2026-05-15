import { useState, useRef, useEffect } from 'react'

export default function MessageList({ messages, loading, sending, onDeleteMessage, onDeleteAiMessage }) {
  if (loading) return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20, padding: '0 16px', maxWidth: 760, margin: '0 auto', width: '100%' }}>
      {[...Array(3)].map((_, i) => (
        <div key={i} style={{ display: 'flex', gap: 12, justifyContent: i % 2 === 0 ? 'flex-end' : 'flex-start' }}>
          <div style={{
            height: 44, width: i % 2 === 0 ? '60%' : '75%',
            borderRadius: 12, background: 'var(--bg-elevated)',
            animation: 'shimmer 1.5s ease-in-out infinite',
          }} />
        </div>
      ))}
      <style>{`@keyframes shimmer{0%,100%{opacity:0.4}50%{opacity:0.7}}`}</style>
    </div>
  )

  return (
    <div style={{
      display: 'flex', flexDirection: 'column', gap: 4,
      padding: '0 16px', maxWidth: 760, margin: '0 auto', width: '100%',
    }}>
      {messages.map((msg) => (
        <Message
          key={msg.id} msg={msg}
          onDelete={() => onDeleteMessage && onDeleteMessage(msg)}
        />
      ))}
      {sending && <ThinkingIndicator />}
    </div>
  )
}

function Message({ msg, onDelete }) {
  const isHuman = msg.role === 'human'
  const [copied, setCopied] = useState(false)
  const [sourcesOpen, setSourcesOpen] = useState(false)
  const [showActions, setShowActions] = useState(false)
  const panelRef = useRef(null)

  const urls = msg.source_urls || []

  useEffect(() => {
    if (!sourcesOpen) return
    function handler(e) {
      if (panelRef.current && !panelRef.current.contains(e.target)) setSourcesOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [sourcesOpen])

  function copy() {
    navigator.clipboard.writeText(msg.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }

  return (
    <div
      style={{
        display: 'flex',
        justifyContent: isHuman ? 'flex-end' : 'flex-start',
        padding: '3px 0',
        position: 'relative',
      }}
      onMouseEnter={() => setShowActions(true)}
      onMouseLeave={() => { if (!sourcesOpen) setShowActions(false) }}
    >
      {!isHuman && (
        <div style={{
          width: 28, height: 28, borderRadius: 8,
          background: 'var(--accent-soft)', border: '1px solid var(--accent-border)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          flexShrink: 0, marginRight: 10, marginTop: 6,
        }}>
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none">
            <path d="M12 2L4 6v6c0 5.5 3.5 10.7 8 12 4.5-1.3 8-6.5 8-12V6L12 2z"
              stroke="var(--accent-text)" strokeWidth="2" strokeLinejoin="round" />
            <path d="M9 12l2 2 4-4" stroke="var(--accent-text)" strokeWidth="2"
              strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
      )}

      <div style={{
        maxWidth: isHuman ? '78%' : '88%',
        display: 'flex', flexDirection: 'column', gap: 6,
        alignItems: isHuman ? 'flex-end' : 'flex-start',
      }}>
        {/* Bubble */}
        <div style={{
          padding: isHuman ? '10px 14px' : '12px 16px',
          borderRadius: isHuman ? '14px 14px 4px 14px' : '4px 14px 14px 14px',
          background: isHuman ? 'var(--bg-elevated)' : 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          color: msg.error ? 'hsl(0,55%,65%)' : 'var(--text-primary)',
          fontSize: 14, lineHeight: 1.65, wordBreak: 'break-word',
        }}>
          {isHuman
            ? <p style={{ margin: 0, whiteSpace: 'pre-wrap' }}>{msg.content}</p>
            : <AiContent content={msg.content} />
          }
        </div>

        {/* Action row */}
        <div style={{
          display: 'flex', alignItems: 'center', gap: 4,
          opacity: showActions ? 1 : 0,
          transition: 'opacity 0.15s var(--ease-smooth)',
          flexDirection: isHuman ? 'row-reverse' : 'row',
        }}>
          {/* Copy */}
          <ActionBtn onClick={copy} title="Copy">
            {copied
              ? <CheckIcon />
              : <CopyIcon />
            }
            <span style={{ fontSize: 11, marginLeft: 3 }}>{copied ? 'Copied' : 'Copy'}</span>
          </ActionBtn>

          {/* Sources pill (AI only) */}
          {!isHuman && urls.length > 0 && (
            <div style={{ position: 'relative' }}>
              <ActionBtn
                onClick={() => setSourcesOpen(v => !v)}
                active={sourcesOpen}
                title="View sources"
              >
                <SourceIcon />
                <span style={{ fontSize: 11, marginLeft: 3 }}>{urls.length} source{urls.length > 1 ? 's' : ''}</span>
              </ActionBtn>

              {/* Sources panel */}
              {sourcesOpen && (
                <div
                  ref={panelRef}
                  style={{
                    position: 'fixed',
                    right: 16, top: 64,
                    width: 320,
                    maxHeight: 'calc(100dvh - 80px)',
                    background: 'var(--bg-elevated)',
                    border: '1px solid var(--border-default)',
                    borderRadius: 'var(--radius-lg)',
                    overflow: 'hidden',
                    display: 'flex', flexDirection: 'column',
                    zIndex: 50,
                    boxShadow: '0 12px 40px rgba(0,0,0,0.4)',
                    animation: 'slideIn 0.18s var(--ease-out)',
                  }}
                >
                  <div style={{
                    padding: '12px 16px',
                    borderBottom: '1px solid var(--border-subtle)',
                    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                  }}>
                    <span style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-primary)' }}>
                      {urls.length} source{urls.length > 1 ? 's' : ''}
                    </span>
                    <button
                      onClick={() => setSourcesOpen(false)}
                      style={{
                        width: 24, height: 24, borderRadius: 6,
                        border: 'none', background: 'transparent',
                        color: 'var(--text-tertiary)', cursor: 'pointer',
                        display: 'flex', alignItems: 'center', justifyContent: 'center',
                      }}
                    >
                      <XIcon />
                    </button>
                  </div>
                  <div style={{ overflowY: 'auto', padding: '8px' }}>
                    {urls.map((url, i) => {
                      let host = url
                      try { host = new URL(url).hostname.replace('www.', '') } catch { }
                      return (
                        <a
                          key={i}
                          href={url}
                          target="_blank"
                          rel="noopener noreferrer"
                          style={{
                            display: 'flex', alignItems: 'flex-start', gap: 10,
                            padding: '10px',
                            borderRadius: 'var(--radius-md)',
                            textDecoration: 'none',
                            transition: 'background 0.12s',
                          }}
                          onMouseEnter={e => e.currentTarget.style.background = 'var(--bg-hover)'}
                          onMouseLeave={e => e.currentTarget.style.background = 'transparent'}
                        >
                          <div style={{
                            width: 28, height: 28, borderRadius: 6, flexShrink: 0,
                            background: 'var(--accent-soft)', border: '1px solid var(--accent-border)',
                            display: 'flex', alignItems: 'center', justifyContent: 'center',
                            fontSize: 12, fontWeight: 700, color: 'var(--accent-text)',
                          }}>
                            {i + 1}
                          </div>
                          <div style={{ flex: 1, minWidth: 0 }}>
                            <p style={{
                              fontSize: 12, fontWeight: 500, color: 'var(--text-primary)',
                              overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                              marginBottom: 2,
                            }}>{host}</p>
                            <p style={{
                              fontSize: 11, color: 'var(--text-tertiary)',
                              overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                            }}>{url}</p>
                          </div>
                          <ExternalIcon />
                        </a>
                      )
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Delete */}
          <ActionBtn onClick={onDelete} title="Delete message" danger>
            <TrashIcon />
          </ActionBtn>
        </div>
      </div>

      <style>{`
        @keyframes slideIn {
          from { opacity: 0; transform: translateY(-6px) scale(0.98); }
          to { opacity: 1; transform: translateY(0) scale(1); }
        }
      `}</style>
    </div>
  )
}

function ActionBtn({ onClick, children, title, active, danger }) {
  return (
    <button
      onClick={onClick}
      title={title}
      style={{
        display: 'flex', alignItems: 'center',
        padding: '4px 8px',
        borderRadius: 6, border: 'none',
        background: active ? 'var(--accent-soft)' : 'transparent',
        color: danger ? 'var(--text-disabled)' : active ? 'var(--accent-text)' : 'var(--text-disabled)',
        cursor: 'pointer', fontFamily: 'inherit',
        transition: 'all 0.12s',
      }}
      onMouseEnter={e => {
        e.currentTarget.style.background = danger ? 'var(--red-soft)' : 'var(--bg-hover)'
        e.currentTarget.style.color = danger ? 'hsl(0,55%,60%)' : 'var(--text-secondary)'
      }}
      onMouseLeave={e => {
        e.currentTarget.style.background = active ? 'var(--accent-soft)' : 'transparent'
        e.currentTarget.style.color = danger ? 'var(--text-disabled)' : active ? 'var(--accent-text)' : 'var(--text-disabled)'
      }}
    >
      {children}
    </button>
  )
}

function AiContent({ content }) {
  const lines = content.split('\n')
  const elements = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (line.startsWith('### ')) {
      elements.push(<h3 key={i} style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-primary)', margin: '12px 0 4px', lineHeight: 1.4 }}>{line.slice(4)}</h3>)
    } else if (line.startsWith('## ')) {
      elements.push(<h2 key={i} style={{ fontSize: 15, fontWeight: 600, margin: '16px 0 6px', lineHeight: 1.4 }}>{line.slice(3)}</h2>)
    } else if (line.startsWith('# ')) {
      elements.push(<h1 key={i} style={{ fontSize: 16, fontWeight: 600, margin: '16px 0 8px', lineHeight: 1.4 }}>{line.slice(2)}</h1>)
    } else if (line.startsWith('- ') || line.startsWith('* ')) {
      const items = []
      while (i < lines.length && (lines[i].startsWith('- ') || lines[i].startsWith('* '))) {
        items.push(<li key={i} style={{ margin: '2px 0' }}>{renderInline(lines[i].slice(2))}</li>)
        i++
      }
      elements.push(<ul key={`ul-${i}`} style={{ paddingLeft: 20, margin: '6px 0' }}>{items}</ul>)
      continue
    } else if (/^\d+\. /.test(line)) {
      const items = []
      while (i < lines.length && /^\d+\. /.test(lines[i])) {
        items.push(<li key={i} style={{ margin: '2px 0' }}>{renderInline(lines[i].replace(/^\d+\. /, ''))}</li>)
        i++
      }
      elements.push(<ol key={`ol-${i}`} style={{ paddingLeft: 20, margin: '6px 0' }}>{items}</ol>)
      continue
    } else if (line.startsWith('```')) {
      const codeLines = []
      i++
      while (i < lines.length && !lines[i].startsWith('```')) { codeLines.push(lines[i]); i++ }
      elements.push(
        <pre key={i} style={{
          background: 'var(--bg-base)', border: '1px solid var(--border-subtle)',
          borderRadius: 'var(--radius-md)', padding: '12px 14px', margin: '8px 0',
          overflowX: 'auto', fontSize: 13, lineHeight: 1.5,
          color: 'var(--text-secondary)', fontFamily: 'ui-monospace, monospace',
        }}>
          <code>{codeLines.join('\n')}</code>
        </pre>
      )
    } else if (line.trim() === '') {
      if (elements.length > 0) elements.push(<div key={`sp-${i}`} style={{ height: 6 }} />)
    } else {
      elements.push(<p key={i} style={{ margin: '2px 0', lineHeight: 1.65 }}>{renderInline(line)}</p>)
    }
    i++
  }
  return <div style={{ all: 'unset', display: 'block' }}>{elements}</div>
}

function renderInline(text) {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**'))
      return <strong key={i} style={{ fontWeight: 600 }}>{part.slice(2, -2)}</strong>
    if (part.startsWith('`') && part.endsWith('`'))
      return <code key={i} style={{
        fontFamily: 'ui-monospace, monospace', fontSize: '0.9em',
        padding: '1px 5px', borderRadius: 4,
        background: 'var(--bg-active)', color: 'var(--accent-text)',
      }}>{part.slice(1, -1)}</code>
    return part
  })
}

function ThinkingIndicator() {
  return (
    <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10, padding: '6px 0' }}>
      <div style={{
        width: 28, height: 28, borderRadius: 8, flexShrink: 0,
        background: 'var(--accent-soft)', border: '1px solid var(--accent-border)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
      }}>
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none">
          <path d="M12 2L4 6v6c0 5.5 3.5 10.7 8 12 4.5-1.3 8-6.5 8-12V6L12 2z"
            stroke="var(--accent-text)" strokeWidth="2" strokeLinejoin="round" />
        </svg>
      </div>
      <div style={{
        padding: '12px 16px',
        borderRadius: '4px 14px 14px 14px',
        background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)',
        display: 'flex', gap: 5, alignItems: 'center',
      }}>
        {[0, 1, 2].map(i => (
          <div key={i} style={{
            width: 6, height: 6, borderRadius: '50%',
            background: 'var(--text-tertiary)',
            animation: `bounce 1.2s ease-in-out ${i * 0.2}s infinite`,
          }} />
        ))}
      </div>
      <style>{`@keyframes bounce{0%,80%,100%{transform:translateY(0);opacity:0.4}40%{transform:translateY(-5px);opacity:1}}`}</style>
    </div>
  )
}

// ─── icons ───────────────────────────────────────────────────────────────────
function CopyIcon() {
  return <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
    <rect x="4" y="1" width="7" height="8" rx="1.5" stroke="currentColor" strokeWidth="1.2" />
    <path d="M8 9v1.5A1.5 1.5 0 016.5 12h-5A1.5 1.5 0 010 10.5v-7A1.5 1.5 0 011.5 2H3" stroke="currentColor" strokeWidth="1.2" />
  </svg>
}
function CheckIcon() {
  return <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
    <path d="M2 6l3 3 5-5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
}
function SourceIcon() {
  return <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
    <path d="M9 7.5v2A1.5 1.5 0 017.5 11h-5A1.5 1.5 0 011 9.5v-5A1.5 1.5 0 012.5 3h2M7 1h4v4M5.5 6.5L11 1" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
}
function TrashIcon() {
  return <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
    <path d="M1.5 3h9M4.5 3V2h3v1M5 5.5v3M7 5.5v3M2 3l.7 7.1a1 1 0 001 .9h4.6a1 1 0 001-.9L10 3" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
}
function XIcon() {
  return <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
    <path d="M2 2l8 8M10 2l-8 8" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
  </svg>
}
function ExternalIcon() {
  return <svg width="11" height="11" viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0, marginTop: 2, color: 'var(--text-disabled)' }}>
    <path d="M9 7.5v2A1.5 1.5 0 017.5 11h-5A1.5 1.5 0 011 9.5v-5A1.5 1.5 0 012.5 3h2M7 1h4v4M5.5 6.5L11 1" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
}