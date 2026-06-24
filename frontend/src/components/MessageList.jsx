import { Check, Copy, ExternalLink, FileText, Library, Link as LinkIcon, PanelRightOpen, Trash2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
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
  const [sourcesOpen, setSourcesOpen] = useState(false)
  const urls = message.source_urls || []
  const documents = (!isHuman && Array.isArray(message.documents) ? message.documents : []).filter(doc => doc && doc.id)

  async function copyMessage() {
    await navigator.clipboard.writeText(message.content || '')
    setCopied(true)
    setTimeout(() => setCopied(false), 1400)
  }

  return (
    <div className={isHuman ? 'message-row message-row-human' : 'message-row'}>
      {!isHuman && <BrandMark size="sm" />}
      <div style={{ display: 'grid', gap: 8, justifyItems: isHuman ? 'end' : 'start', maxWidth: '100%' }}>
        <article className="message-bubble" style={message.error ? { borderColor: 'var(--red-border)', background: 'var(--red-soft)', color: 'var(--red)' } : null}>
          {isHuman ? <p style={{ whiteSpace: 'pre-wrap' }}>{message.content}</p> : message.streaming && !message.content ? <TypingDots /> : <AiContent content={message.content || ''} />}
        </article>
        {!message.streaming && documents.length > 0 && <MatchedDocuments documents={documents} />}
        {!message.streaming && (
          <div className="message-actions">
            <button className="btn btn-ghost compact-action" onClick={copyMessage}>
              {copied ? <Check size={14} /> : <Copy size={14} />}{copied ? 'Copied' : 'Copy'}
            </button>
            {!isHuman && urls.length > 0 && (
              <button className="btn btn-ghost compact-action" onClick={() => setSourcesOpen(true)}>
                <PanelRightOpen size={14} />Sources <span className="badge action-count">{urls.length}</span>
              </button>
            )}
            <button className="btn btn-ghost btn-danger compact-action" onClick={onDelete}>
              <Trash2 size={14} />Delete
            </button>
          </div>
        )}
      </div>
      {sourcesOpen && <SourceDrawer urls={urls} onClose={() => setSourcesOpen(false)} />}
    </div>
  )
}

function MatchedDocuments({ documents }) {
  return (
    <section className="message-docs" aria-label="Matching documents">
      <header className="message-docs-header">
        <span className="message-docs-label"><Library size={14} />Matching documents</span>
        <span className="badge">{documents.length}</span>
      </header>
      {documents.map((doc, index) => (
        <div className="message-doc" key={doc.id}>
          <span className="badge badge-accent message-doc-index">{index + 1}</span>
          <span className="message-doc-main">
            <Link className="message-doc-title" to={`/documents/${doc.id}`} title={doc.title}>
              {doc.title || 'Untitled document'}
            </Link>
            <span className="message-doc-meta">
              {doc.category && <span>{doc.category}</span>}
              {doc.category && doc.publication_date && <span className="dot" />}
              {doc.publication_date && <span>{doc.publication_date}</span>}
            </span>
          </span>
          {doc.source_url && (
            <a
              className="btn btn-ghost icon-btn message-doc-open"
              href={doc.source_url}
              target="_blank"
              rel="noopener noreferrer"
              aria-label={`Open official file for ${doc.title || 'document'}`}
            >
              <FileText size={16} />
            </a>
          )}
        </div>
      ))}
    </section>
  )
}

function sourceHost(url) {
  try { return new URL(url).hostname.replace('www.', '') } catch { return url }
}

function sourcePath(url) {
  try {
    const parsed = new URL(url)
    return `${parsed.pathname}${parsed.search}` || parsed.hostname
  } catch {
    return url
  }
}

function SourceDrawer({ urls, onClose }) {
  useEffect(() => {
    const closeOnEscape = event => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [onClose])

  return (
    <div className="source-drawer-shell" role="dialog" aria-modal="true" aria-label="Message sources">
      <button className="source-drawer-backdrop" type="button" aria-label="Close sources" onClick={onClose} />
      <aside className="source-drawer">
        <header className="source-drawer-header">
          <div className="cluster" style={{ gap: 8 }}>
            <span className="source-drawer-icon"><LinkIcon size={16} /></span>
            <div>
              <h2 className="source-drawer-title">Sources</h2>
              <p className="helper-text">{urls.length} official {urls.length === 1 ? 'link' : 'links'}</p>
            </div>
          </div>
          <button className="btn btn-ghost icon-btn" type="button" onClick={onClose} aria-label="Close sources">
            <X size={18} />
          </button>
        </header>

        <div className="source-drawer-list">
          {urls.map((url, index) => (
            <a className="source-drawer-link" key={`${url}-${index}`} href={url} target="_blank" rel="noopener noreferrer">
              <span className="badge badge-accent source-number">{index + 1}</span>
              <span className="source-drawer-link-body">
                <strong>Official source</strong>
                <span>{sourceHost(url)}</span>
                <code>{sourcePath(url)}</code>
              </span>
              <ExternalLink size={16} />
            </a>
          ))}
        </div>
      </aside>
    </div>
  )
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
      nodes.push(<pre key={index} style={{ whiteSpace: 'pre-wrap', overflow: 'auto', padding: 12, border: '1px solid var(--border-subtle)', borderRadius: 8, background: 'var(--code-preview-bg)', color: 'var(--code-preview-text)' }}>{code.join('\n')}</pre>)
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
    if (part.startsWith('`') && part.endsWith('`')) return <code key={index} style={{ padding: '2px 4px', borderRadius: 4, background: 'var(--accent-soft)', color: 'var(--accent-text)' }}>{part.slice(1, -1)}</code>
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
      {[0, 1, 2].map(i => <span key={i} style={{ width: 6, height: 6, borderRadius: 999, background: 'var(--text-subtle)', animation: `pulse 1.2s var(--ease-smooth) ${i * 160}ms infinite` }} />)}
    </span>
  )
}
