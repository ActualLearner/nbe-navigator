import { Bot, Check, Copy, ExternalLink, Trash2 } from 'lucide-react'
import { useState } from 'react'
import BrandMark from './brand/BrandMark'

export default function MessageList({ messages, loading, sending, onDeleteMessage }) {
  if (loading) {
    return (
      <div className="message-stack">
        {Array.from({ length: 3 }).map((_, index) => (
          <div key={index} className="message-row" style={{ justifyContent: index % 2 ? 'flex-end' : 'flex-start' }}>
            <div className="message-bubble" style={{ width: index % 2 ? '56%' : '76%', height: 72, animation: 'pulse 1.4s var(--ease-smooth) infinite' }} />
          </div>
        ))}
      </div>
    )
  }

  return (
    <div className="message-stack">
      {messages.map(message => (
        <Message key={message.id} message={message} onDelete={() => onDeleteMessage?.(message)} />
      ))}
      {sending && !messages.some(message => message.streaming) && <ThinkingIndicator />}
    </div>
  )
}

function Message({ message, onDelete }) {
  const isHuman = message.role === 'human'
  const [copied, setCopied] = useState(false)
  const urls = message.source_urls || []

  async function copyMessage() {
    await navigator.clipboard.writeText(message.content || '')
    setCopied(true)
    setTimeout(() => setCopied(false), 1400)
  }

  return (
    <div className={isHuman ? 'message-row message-row-human' : 'message-row'}>
      {!isHuman && <BrandMark size="sm" />}
      <div style={{ display: 'grid', gap: 8, justifyItems: isHuman ? 'end' : 'start', maxWidth: '100%' }}>
        <article className="message-bubble" style={message.error ? { borderColor: 'hsl(2, 24%, 28%)', color: 'hsl(2, 42%, 74%)' } : null}>
          {isHuman ? <p style={{ whiteSpace: 'pre-wrap' }}>{message.content}</p> : message.streaming && !message.content ? <TypingDots /> : <AiContent content={message.content || ''} />}
          {!isHuman && urls.length > 0 && (
            <div className="source-list">
              {urls.map((url, index) => (
                <a className="source-link" key={`${url}-${index}`} href={url} target="_blank" rel="noopener noreferrer">
                  <span className="badge badge-accent" style={{ minWidth: 28, justifyContent: 'center', padding: 0 }}>{index + 1}</span>
                  <span style={{ minWidth: 0, flex: 1 }}>
                    <strong style={{ display: 'block', color: 'var(--text-primary)' }}>Official source</strong>
                    <span className="helper-text" style={{ display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{sourceHost(url)}</span>
                  </span>
                  <ExternalLink size={14} />
                </a>
              ))}
            </div>
          )}
        </article>
        {!message.streaming && (
          <div className="cluster" style={{ gap: 4 }}>
            <button className="btn btn-ghost" onClick={copyMessage} style={{ minHeight: 32, padding: '0 8px' }}>
              {copied ? <Check size={14} /> : <Copy size={14} />}{copied ? 'Copied' : 'Copy'}
            </button>
            <button className="btn btn-ghost btn-danger" onClick={onDelete} style={{ minHeight: 32, padding: '0 8px' }}>
              <Trash2 size={14} />Delete
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

function sourceHost(url) {
  try { return new URL(url).hostname.replace('www.', '') } catch { return url }
}

function AiContent({ content }) {
  const lines = content.split('\n')
  const nodes = []
  let index = 0

  while (index < lines.length) {
    const line = lines[index]
    if (line.startsWith('### ')) {
      nodes.push(<h3 key={index} style={{ fontSize: 16, margin: '16px 0 8px' }}>{line.slice(4)}</h3>)
    } else if (line.startsWith('## ')) {
      nodes.push(<h2 key={index} style={{ fontSize: 18, margin: '20px 0 8px' }}>{line.slice(3)}</h2>)
    } else if (line.startsWith('- ') || line.startsWith('* ')) {
      const items = []
      while (index < lines.length && (lines[index].startsWith('- ') || lines[index].startsWith('* '))) {
        items.push(<li key={index}>{renderInline(lines[index].slice(2))}</li>)
        index += 1
      }
      nodes.push(<ul key={`ul-${index}`} style={{ paddingLeft: 20, margin: '8px 0' }}>{items}</ul>)
      continue
    } else if (/^\d+\. /.test(line)) {
      const items = []
      while (index < lines.length && /^\d+\. /.test(lines[index])) {
        items.push(<li key={index}>{renderInline(lines[index].replace(/^\d+\. /, ''))}</li>)
        index += 1
      }
      nodes.push(<ol key={`ol-${index}`} style={{ paddingLeft: 20, margin: '8px 0' }}>{items}</ol>)
      continue
    } else if (line.startsWith('```')) {
      const code = []
      index += 1
      while (index < lines.length && !lines[index].startsWith('```')) {
        code.push(lines[index])
        index += 1
      }
      nodes.push(<pre key={index} style={{ whiteSpace: 'pre-wrap', overflow: 'auto', padding: 12, border: '1px solid var(--border-subtle)', borderRadius: 8, background: 'var(--bg-base)', color: 'var(--text-secondary)' }}>{code.join('\n')}</pre>)
    } else if (line.trim()) {
      nodes.push(<p key={index} style={{ margin: '4px 0', lineHeight: 1.7 }}>{renderInline(line)}</p>)
    } else if (nodes.length) {
      nodes.push(<div key={`space-${index}`} style={{ height: 4 }} />)
    }
    index += 1
  }

  return <div>{nodes}</div>
}

function renderInline(text) {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={index}>{part.slice(2, -2)}</strong>
    if (part.startsWith('`') && part.endsWith('`')) return <code key={index} style={{ padding: '2px 4px', borderRadius: 4, background: 'var(--bg-muted)', color: 'var(--accent-text)' }}>{part.slice(1, -1)}</code>
    return part
  })
}

function ThinkingIndicator() {
  return (
    <div className="message-row">
      <BrandMark size="sm" />
      <div className="message-bubble"><TypingDots /></div>
    </div>
  )
}

function TypingDots() {
  return (
    <span className="cluster" style={{ gap: 4, minHeight: 24 }}>
      {[0, 1, 2].map(i => <span key={i} style={{ width: 6, height: 6, borderRadius: 999, background: 'var(--text-tertiary)', animation: `pulse 1.2s var(--ease-smooth) ${i * 160}ms infinite` }} />)}
    </span>
  )
}
