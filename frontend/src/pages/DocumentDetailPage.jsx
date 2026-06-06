import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Bookmark, BookmarkCheck, Bot, Calendar, Download, ExternalLink, FileText, Link as LinkIcon, MessageSquare, ShieldCheck } from 'lucide-react'
import BrandLockup from '../components/brand/BrandLockup'
import { useAuth } from '../hooks/useAuth'
import { api, getErrorMessage } from '../lib/api'

function formatDate(value) {
  if (!value) return 'Unknown date'
  const [year, month] = value.split('-')
  if (!month) return year
  return new Date(Number(year), Number(month) - 1).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
}

function host(url, fallback = 'NBE source') {
  try { return new URL(url).hostname.replace('www.', '') } catch { return fallback }
}

function fileLabel(type) {
  return (type || 'file').toUpperCase()
}

function MetadataItem({ label, value }) {
  return (
    <div>
      <dt className="helper-text">{label}</dt>
      <dd className="metadata-value">{value || 'Unknown'}</dd>
    </div>
  )
}

export default function DocumentDetailPage() {
  const { user } = useAuth()
  const { documentId } = useParams()
  const navigate = useNavigate()
  const [doc, setDoc] = useState(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError('')
    api.documents.get(documentId, { includeMarkdown: true })
      .then(data => { if (alive) setDoc(data) })
      .catch(err => { if (alive) setError(getErrorMessage(err, 'Could not load this document.')) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [documentId])

  const markdownPreview = useMemo(() => {
    const text = doc?.extracted_markdown?.trim() || ''
    if (!text) return ''
    return text.length > 1800 ? `${text.slice(0, 1800)}...` : text
  }, [doc])

  function askAboutDoc(kind = 'summary') {
    if (!doc) return
    const title = doc.display_title || doc.title || doc.filename
    const prompt = kind === 'compare'
      ? `Find documents related to "${title}" and explain how they compare. Prioritize official NBE source links.`
      : `Summarize the NBE document "${title}" and list the key source points I should verify.`
    navigate('/chat', { state: { prompt } })
  }

  async function toggleSave() {
    if (!doc || saving) return
    setSaving(true)
    setError('')
    setNotice('')
    const wasSaved = doc.saved_by_current_user
    setDoc(prev => ({ ...prev, saved_by_current_user: !wasSaved }))
    try {
      const updated = wasSaved ? await api.documents.unsave(doc.id) : await api.documents.save(doc.id)
      setDoc(prev => ({ ...prev, ...updated, extracted_markdown: prev.extracted_markdown }))
      setNotice(wasSaved ? 'Document removed from saved documents.' : 'Document saved.')
    } catch (err) {
      setDoc(prev => ({ ...prev, saved_by_current_user: wasSaved }))
      setError(getErrorMessage(err, 'Could not update saved document.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="app-page">
      <header className="topbar">
        <div className="page-grid topbar-inner">
          <BrandLockup size="md" to="/" />
          <nav className="nav-actions" aria-label="Primary navigation">
            <Link className="btn btn-ghost" to="/documents"><FileText size={16} />Documents</Link>
            <Link className="btn" to="/chat"><MessageSquare size={16} />Chat</Link>
            <Link className="account-nav-link" to="/account" aria-label="Open account settings">
              {user?.email || 'Account'}
            </Link>
          </nav>
        </div>
      </header>

      <main className="page-grid detail-page">
        <button className="btn btn-ghost" onClick={() => navigate('/documents')} style={{ marginBottom: 24 }}>
          <ArrowLeft size={16} />Back to index
        </button>

        {notice && <div className="alert alert-success" style={{ marginBottom: 16 }}>{notice}</div>}

        {loading && (
          <div className="surface" style={{ padding: 24 }}>
            <p className="secondary">Loading document metadata...</p>
          </div>
        )}

        {error && !loading && <div className="alert alert-error">{error}</div>}

        {doc && !loading && (
          <div className="detail-grid">
            <section className="stack">
              <div className="surface detail-hero-card">
                <div className="cluster" style={{ marginBottom: 16 }}>
                  {doc.category && <span className="badge badge-accent">{doc.category}</span>}
                  <span className="badge"><FileText size={14} />{fileLabel(doc.file_type)}</span>
                  <span className="badge"><Calendar size={14} />{formatDate(doc.publication_date)}</span>
                  {doc.saved_by_current_user && <span className="badge badge-amber"><BookmarkCheck size={14} />Saved</span>}
                  {doc.embedded ? <span className="badge badge-amber"><Bot size={14} />AI indexed</span> : <span className="badge">Pending AI index</span>}
                </div>

                <h1 className="section-title detail-title">{doc.display_title || doc.title || doc.filename}</h1>
                <p className="section-copy" style={{ marginTop: 16 }}>
                  This view keeps the official NBE source visible before you use the assistant. Birr-AI can help summarize and navigate, but the source document remains the reference.
                </p>

                <div className="cluster detail-actions" style={{ marginTop: 24 }}>
                  <a className="btn btn-primary" href={doc.source_url} target="_blank" rel="noopener noreferrer">
                    <Download size={16} />Open official file
                  </a>
                  <button className={doc.saved_by_current_user ? 'btn btn-primary' : 'btn'} onClick={toggleSave} disabled={saving}>
                    {doc.saved_by_current_user ? <BookmarkCheck size={16} /> : <Bookmark size={16} />}
                    {saving ? 'Updating...' : doc.saved_by_current_user ? 'Saved' : 'Save'}
                  </button>
                  {doc.source_page && (
                    <a className="btn" href={doc.source_page} target="_blank" rel="noopener noreferrer">
                      <ExternalLink size={16} />Source page
                    </a>
                  )}
                  <button className="btn" onClick={() => askAboutDoc('summary')}>
                    <Bot size={16} />Summarize in chat
                  </button>
                </div>
              </div>

              <div className="surface detail-section">
                <div className="split" style={{ alignItems: 'flex-start', marginBottom: 16 }}>
                  <div>
                    <p className="section-kicker">Document Summary</p>
                    <h2 className="panel-title">What the index knows</h2>
                  </div>
                  <ShieldCheck size={20} color="var(--accent-text)" />
                </div>
                {doc.summary ? (
                  <p className="section-copy" style={{ fontSize: 15 }}>{doc.summary}</p>
                ) : (
                  <p className="secondary">No generated summary is available yet. Open the official file or ask Birr-AI to inspect available indexed content.</p>
                )}
              </div>

              {markdownPreview && (
                <div className="surface detail-section">
                  <p className="section-kicker">Extracted Text Preview</p>
                  <pre className="markdown-preview">{markdownPreview}</pre>
                </div>
              )}
            </section>

            <aside className="stack">
              <div className="surface detail-side-card">
                <p className="section-kicker">Verification</p>
                <div className="source-list">
                  <a className="source-link" href={doc.source_url} target="_blank" rel="noopener noreferrer">
                    <LinkIcon size={16} />
                    <span style={{ minWidth: 0 }}>
                      <strong style={{ display: 'block', color: 'var(--text-primary)' }}>Official file</strong>
                      <span className="helper-text truncate">{doc.source_host || host(doc.source_url)}</span>
                    </span>
                  </a>
                  {doc.source_page && (
                    <a className="source-link" href={doc.source_page} target="_blank" rel="noopener noreferrer">
                      <ExternalLink size={16} />
                      <span style={{ minWidth: 0 }}>
                        <strong style={{ display: 'block', color: 'var(--text-primary)' }}>Source page</strong>
                        <span className="helper-text truncate">{doc.source_page_host || host(doc.source_page)}</span>
                      </span>
                    </a>
                  )}
                </div>
              </div>

              <div className="surface detail-side-card">
                <p className="section-kicker">Ask Birr-AI</p>
                <div className="stack" style={{ gap: 8 }}>
                  <button className="btn" onClick={() => askAboutDoc('summary')} style={{ justifyContent: 'flex-start' }}>
                    <MessageSquare size={16} />Summarize this document
                  </button>
                  <button className="btn" onClick={() => askAboutDoc('compare')} style={{ justifyContent: 'flex-start' }}>
                    <Bot size={16} />Find related documents
                  </button>
                </div>
              </div>

              <div className="surface detail-side-card">
                <p className="section-kicker">Metadata</p>
                <dl className="stack metadata-list">
                  <MetadataItem label="Filename" value={doc.filename} />
                  <MetadataItem label="Category" value={doc.category || 'Uncategorized'} />
                  <MetadataItem label="Publication date" value={formatDate(doc.publication_date)} />
                  <MetadataItem label="File type" value={fileLabel(doc.file_type)} />
                  <MetadataItem label="Source host" value={doc.source_host || host(doc.source_url)} />
                  <MetadataItem label="AI indexed" value={doc.embedded ? 'Yes' : 'Pending'} />
                  <MetadataItem label="Summary" value={doc.has_summary ? 'Available' : 'Not available'} />
                  <MetadataItem label="Extracted text" value={doc.has_extracted_text ? 'Available' : 'Not available'} />
                  <MetadataItem label="Updated" value={doc.updated_at ? new Date(doc.updated_at).toLocaleString() : 'Unknown'} />
                </dl>
              </div>
            </aside>
          </div>
        )}
      </main>
    </div>
  )
}
