import { useState } from 'react'

export default function MessageList({ messages, loading, sending }) {
  if (loading) return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20, padding: '0 24px', maxWidth: 760, margin: '0 auto', width: '100%' }}>
      {[...Array(3)].map((_, i) => (
        <div key={i} style={{ display: 'flex', gap: 12, justifyContent: i % 2 === 0 ? 'flex-end' : 'flex-start' }}>
          <div style={{
            height: 44,
            width: i % 2 === 0 ? '60%' : '75%',
            borderRadius: 12,
            background: 'var(--bg-elevated)',
            animation: 'shimmer 1.5s ease-in-out infinite',
          }} />
        </div>
      ))}
      <style>{`@keyframes shimmer { 0%,100% { opacity:0.4; } 50% { opacity:0.7; } }`}</style>
    </div>
  )

  return (
    <div style={{
      display: 'flex',
      flexDirection: 'column',
      gap: 4,
      padding: '0 16px',
      maxWidth: 760,
      margin: '0 auto',
      width: '100%',
    }}>
      {messages.map((msg, idx) => (
        <Message key={msg.id} msg={msg} isLast={idx === messages.length - 1} />
      ))}
      {sending && <ThinkingIndicator />}
    </div>
  )
}

function Message({ msg }) {
  const isHuman = msg.role === 'human'
  const [copied, setCopied] = useState(false)

  function copy() {
    navigator.clipboard.writeText(msg.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }

  return (
    <div style={{
      display: 'flex',
      justifyContent: isHuman ? 'flex-end' : 'flex-start',
      padding: '2px 0',
    }}>
      {!isHuman && (
        <div style={{
          width: 28, height: 28, borderRadius: 8,
          background: 'var(--accent-soft)',
          border: '1px solid var(--accent-border)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          flexShrink: 0, marginRight: 10, marginTop: 4,
        }}>
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none">
            <path d="M12 2L4 6v6c0 5.5 3.5 10.7 8 12 4.5-1.3 8-6.5 8-12V6L12 2z" stroke="var(--accent-text)" strokeWidth="2" strokeLinejoin="round" />
            <path d="M9 12l2 2 4-4" stroke="var(--accent-text)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
      )}
      <div style={{
        maxWidth: isHuman ? '78%' : '88%',
        display: 'flex',
        flexDirection: 'column',
        gap: 4,
        alignItems: isHuman ? 'flex-end' : 'flex-start',
      }}>
        <div style={{
          padding: isHuman ? '10px 14px' : '12px 16px',
          borderRadius: isHuman ? '14px 14px 4px 14px' : '4px 14px 14px 14px',
          background: isHuman ? 'var(--bg-elevated)' : 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          color: msg.error ? 'hsl(0,55%,65%)' : 'var(--text-primary)',
          fontSize: 14,
          lineHeight: 1.65,
          wordBreak: 'break-word',
          position: 'relative',
        }}>
          {isHuman ? (
            <p style={{ margin: 0, whiteSpace: 'pre-wrap' }}>{msg.content}</p>
          ) : (
            <AiContent content={msg.content} />
          )}
        </div>

        {/* Sources */}
        {msg.source_urls && msg.source_urls.length > 0 && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, padding: '4px 0' }}>
            {msg.source_urls.map((url, i) => (
              <a key={i} href={url} target="_blank" rel="noopener noreferrer"
                style={{
                  display: 'flex', alignItems: 'center', gap: 4,
                  padding: '3px 8px',
                  borderRadius: 'var(--radius-full)',
                  border: '1px solid var(--border-subtle)',
                  background: 'var(--bg-surface)',
                  color: 'var(--text-tertiary)',
                  fontSize: 11,
                  textDecoration: 'none',
                  transition: 'all 0.15s',
                }}
                onMouseEnter={e => { e.currentTarget.style.color = 'var(--accent-text)'; e.currentTarget.style.borderColor = 'var(--accent-border)' }}
                onMouseLeave={e => { e.currentTarget.style.color = 'var(--text-tertiary)'; e.currentTarget.style.borderColor = 'var(--border-subtle)' }}
              >
                <svg width="10" height="10" viewBox="0 0 12 12" fill="none">
                  <path d="M9 7.5v2A1.5 1.5 0 017.5 11h-5A1.5 1.5 0 011 9.5v-5A1.5 1.5 0 012.5 3h2M7 1h4v4M5.5 6.5L11 1" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
                Source {i + 1}
              </a>
            ))}
          </div>
        )}

        {/* Copy action for AI */}
        {!isHuman && (
          <button onClick={copy} style={{
            display: 'flex', alignItems: 'center', gap: 4,
            padding: '3px 8px',
            borderRadius: 'var(--radius-sm)',
            border: 'none',
            background: 'transparent',
            color: 'var(--text-disabled)',
            fontSize: 12,
            cursor: 'pointer',
            fontFamily: 'inherit',
            transition: 'color 0.15s',
          }}
            onMouseEnter={e => e.currentTarget.style.color = 'var(--text-tertiary)'}
            onMouseLeave={e => e.currentTarget.style.color = 'var(--text-disabled)'}
          >
            <svg width="11" height="11" viewBox="0 0 12 12" fill="none">
              <rect x="4" y="1" width="7" height="8" rx="1.5" stroke="currentColor" strokeWidth="1.2" />
              <path d="M8 9v1.5A1.5 1.5 0 016.5 12h-5A1.5 1.5 0 010 10.5v-7A1.5 1.5 0 011.5 2H3" stroke="currentColor" strokeWidth="1.2" />
            </svg>
            {copied ? 'Copied' : 'Copy'}
          </button>
        )}
      </div>
    </div>
  )
}

function AiContent({ content }) {
  // Simple markdown-like rendering without external deps
  const lines = content.split('\n')
  const elements = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]

    if (line.startsWith('### ')) {
      elements.push(<h3 key={i} style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-primary)', margin: '12px 0 4px', lineHeight: 1.4 }}>{line.slice(4)}</h3>)
    } else if (line.startsWith('## ')) {
      elements.push(<h2 key={i} style={{ fontSize: 15, fontWeight: 600, color: 'var(--text-primary)', margin: '16px 0 6px', lineHeight: 1.4 }}>{line.slice(3)}</h2>)
    } else if (line.startsWith('# ')) {
      elements.push(<h1 key={i} style={{ fontSize: 16, fontWeight: 600, color: 'var(--text-primary)', margin: '16px 0 8px', lineHeight: 1.4 }}>{line.slice(2)}</h1>)
    } else if (line.startsWith('- ') || line.startsWith('* ')) {
      const listItems = []
      while (i < lines.length && (lines[i].startsWith('- ') || lines[i].startsWith('* '))) {
        listItems.push(<li key={i} style={{ margin: '2px 0', color: 'var(--text-primary)' }}>{renderInline(lines[i].slice(2))}</li>)
        i++
      }
      elements.push(<ul key={`ul-${i}`} style={{ paddingLeft: 20, margin: '6px 0' }}>{listItems}</ul>)
      continue
    } else if (/^\d+\. /.test(line)) {
      const listItems = []
      while (i < lines.length && /^\d+\. /.test(lines[i])) {
        listItems.push(<li key={i} style={{ margin: '2px 0', color: 'var(--text-primary)' }}>{renderInline(lines[i].replace(/^\d+\. /, ''))}</li>)
        i++
      }
      elements.push(<ol key={`ol-${i}`} style={{ paddingLeft: 20, margin: '6px 0' }}>{listItems}</ol>)
      continue
    } else if (line.startsWith('```')) {
      const codeLines = []
      i++
      while (i < lines.length && !lines[i].startsWith('```')) {
        codeLines.push(lines[i])
        i++
      }
      elements.push(
        <pre key={i} style={{
          background: 'var(--bg-base)',
          border: '1px solid var(--border-subtle)',
          borderRadius: 'var(--radius-md)',
          padding: '12px 14px',
          margin: '8px 0',
          overflowX: 'auto',
          fontSize: 13,
          lineHeight: 1.5,
          color: 'var(--text-secondary)',
          fontFamily: 'ui-monospace, monospace',
        }}>
          <code>{codeLines.join('\n')}</code>
        </pre>
      )
    } else if (line.trim() === '') {
      if (elements.length > 0) {
        elements.push(<div key={`sp-${i}`} style={{ height: 6 }} />)
      }
    } else {
      elements.push(<p key={i} style={{ margin: '2px 0', color: 'var(--text-primary)', lineHeight: 1.65 }}>{renderInline(line)}</p>)
    }
    i++
  }

  return <div style={{ all: 'unset', display: 'block' }}>{elements}</div>
}

function renderInline(text) {
  // Bold: **text**
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={i} style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{part.slice(2, -2)}</strong>
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={i} style={{
        fontFamily: 'ui-monospace, monospace',
        fontSize: '0.9em',
        padding: '1px 5px',
        borderRadius: 4,
        background: 'var(--bg-active)',
        color: 'var(--accent-text)',
      }}>{part.slice(1, -1)}</code>
    }
    return part
  })
}

function ThinkingIndicator() {
  return (
    <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10, padding: '6px 0' }}>
      <div style={{
        width: 28, height: 28, borderRadius: 8,
        background: 'var(--accent-soft)',
        border: '1px solid var(--accent-border)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        flexShrink: 0,
      }}>
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none">
          <path d="M12 2L4 6v6c0 5.5 3.5 10.7 8 12 4.5-1.3 8-6.5 8-12V6L12 2z" stroke="var(--accent-text)" strokeWidth="2" strokeLinejoin="round" />
        </svg>
      </div>
      <div style={{
        padding: '12px 16px',
        borderRadius: '4px 14px 14px 14px',
        background: 'var(--bg-surface)',
        border: '1px solid var(--border-subtle)',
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
      <style>{`
        @keyframes bounce {
          0%, 80%, 100% { transform: translateY(0); opacity: 0.4; }
          40% { transform: translateY(-5px); opacity: 1; }
        }
      `}</style>
    </div>
  )
}
