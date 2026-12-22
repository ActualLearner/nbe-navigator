import { useEffect, useRef, useState } from 'react'
import { Link, useLoaderData, useLocation, useNavigate, useParams } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import {
  ArrowRight, ArrowUpRight, Bookmark, Check, Copy, Loader2,
} from 'lucide-react'

import AppTopbar from '../components/AppTopbar'
import Seo from '../components/Seo'
import { useAuth } from '../hooks/useAuth'
import { api, getErrorMessage } from '../lib/api'
import { trackDocumentOpened } from '../lib/posthog'
import { formatDay, formatPublicationLabel, urlHost, urlWithoutProtocol } from '../lib/format'
import { documentDescription } from '../lib/seo'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import FollowButton from '../components/documents/FollowButton'
import { LawLinks, LawStatus } from '../components/documents/LawStatus'
import '../components/documents/document-detail.css'

const FILE_NAME_EXTENSION = /\.(pdf|docx?|xlsx?|pptx?|csv|txt|odt|ods|odp|rtf)$/i

function publicationTitle(document) {
  if (document?.display_title) return document.display_title
  const title = document?.title || document?.filename || 'Untitled document'
  if (!FILE_NAME_EXTENSION.test(title.trim())) return title
  return title.trim().replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim() || title
}

function publicationDateLabel(document) {
  if (document.publication_date) return formatPublicationLabel(document.publication_date, { style: 'long' })
  return document.upload_year ? `Uploaded ${document.upload_year}` : 'Publication date unavailable'
}

const RELATED = 3
const SUGGESTED_QUESTIONS = [
  'What does this document require?',
  'Who does this apply to?',
]

function PublicationFact({ label, children }) {
  return (
    <div className="publication-fact">
      <dt>{label}</dt>
      <dd>{children || 'Not available'}</dd>
    </div>
  )
}

function DocumentDetailPage() {
  const { documentId } = useParams()
  return <DocumentDetail key={documentId} documentId={documentId} />
}

export { DocumentDetailPage as Component }
export default DocumentDetailPage

function DocumentDetail({ documentId }) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  // What we know before the API answers: a prerendered page brings its document
  // along (App.jsx), and so does a click in a list. The text loads with its tab.
  const [built] = useState(/** @type {any} */ (useLoaderData()))
  const seed = built?.document || location.state?.document
  const [doc, setDoc] = useState(seed)
  const [related, setRelated] = useState(built?.related || [])
  const [loading, setLoading] = useState(!seed)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [question, setQuestion] = useState('')
  const [markdownLoading, setMarkdownLoading] = useState(false)
  const [markdownError, setMarkdownError] = useState('')
  const [saveError, setSaveError] = useState('')
  const [copyError, setCopyError] = useState('')
  const [copied, setCopied] = useState(false)
  const copyResetTimer = useRef(null)
  const markdownRequested = useRef(false)
  const activeRef = useRef(true)

  useEffect(() => {
    let alive = true
    activeRef.current = true
    markdownRequested.current = false
    if (!seed) setLoading(true)
    setError('')
    api.documents.get(documentId)
      .then(data => { if (alive) setDoc(prev => ({ ...prev, ...data })) })
      .catch(err => {
        // Keep the snapshot content visible if we have it; only surface a hard
        // error when there is nothing to show.
        if (alive && !seed) setError(getErrorMessage(err, 'Could not load this document.'))
      })
      .finally(() => { if (alive) setLoading(false) })
    return () => {
      alive = false
      activeRef.current = false
      clearTimeout(copyResetTimer.current)
    }
  }, [documentId, seed])

  const { id, category, source_slug: source } = doc || {}
  useEffect(() => {
    if (built || !category) return undefined
    let alive = true
    api.documents.list({ category, source, sort: '-upload_year', page_size: RELATED + 1 })
      .then(({ results }) => { if (alive) setRelated(results.filter(other => other.id !== id).slice(0, RELATED)) })
      .catch(console.error)
    return () => { alive = false }
  }, [built, id, category, source])

  // Funnel analytics: one document_opened event per loaded document. Waits
  // for the full detail (seeded docs already have it; others get it from the
  // fetch above) so the category property is populated.
  const openedTrackedRef = useRef(null)
  useEffect(() => {
    if (loading || !doc?.id || openedTrackedRef.current === String(doc.id)) return
    openedTrackedRef.current = String(doc.id)
    trackDocumentOpened({ id: doc.id, category: doc.category })
  }, [loading, doc?.id, doc?.category])

  function handleTabChange(value) {
    if (value !== 'text' || markdownRequested.current || doc?.extracted_markdown) return
    markdownRequested.current = true
    setMarkdownLoading(true)
    setMarkdownError('')
    api.documents.get(documentId, { includeMarkdown: true })
      .then(data => { if (activeRef.current) setDoc(prev => ({ ...prev, ...data })) })
      .catch(err => {
        if (!activeRef.current) return
        markdownRequested.current = false
        setMarkdownError(getErrorMessage(err, 'Could not load the extracted text.'))
      })
      .finally(() => { if (activeRef.current) setMarkdownLoading(false) })
  }

  async function toggleSave() {
    if (!doc || saving) return
    if (!user) {
      // Saving requires an account — send to auth and return here afterwards.
      navigate('/auth', { state: { from: location.pathname } })
      return
    }
    setSaving(true); setSaveError('')
    const wasSaved = doc.saved_by_current_user
    setDoc(prev => ({ ...prev, saved_by_current_user: !wasSaved }))
    try {
      const updated = wasSaved ? await api.documents.unsave(doc.id) : await api.documents.save(doc.id)
      setDoc(prev => ({ ...prev, ...updated, extracted_markdown: prev.extracted_markdown }))
    } catch (err) {
      setDoc(prev => ({ ...prev, saved_by_current_user: wasSaved }))
      setSaveError(getErrorMessage(err, 'Could not update saved document.'))
    } finally {
      setSaving(false)
    }
  }

  async function copyLink() {
    const url = `${window.location.origin}/documents/${documentId}`
    setCopyError('')
    try {
      await navigator.clipboard.writeText(url)
      if (!activeRef.current) return
      setCopied(true)
      clearTimeout(copyResetTimer.current)
      copyResetTimer.current = setTimeout(() => setCopied(false), 2000)
    } catch {
      if (activeRef.current) setCopyError('Could not copy the link. You can copy the page address from your browser.')
    }
  }

  const title = publicationTitle(doc)
  const originalFileName = doc?.filename || (FILE_NAME_EXTENSION.test((doc?.title || '').trim()) ? doc.title : null)

  function askAboutDoc(text) {
    const content = (text || '').trim()
    if (!content || !doc) return
    const params = new URLSearchParams({ doc: String(doc.id), docTitle: title, q: content })
    // Query params for the scoped-chat pill; location.state keeps the existing
    // ChatPage prefill mechanism working until the pill wiring lands.
    navigate(
      { pathname: '/chat', search: `?${params.toString()}` },
      { state: { prompt: content, documentIds: [doc.id] } }
    )
  }

  const sourceHost = urlHost(doc?.source_url, 'official source')

  const jsonLd = doc && {
    '@context': 'https://schema.org',
    '@type': 'CreativeWork',
    name: title,
    ...(doc.category ? { genre: doc.category } : {}),
    ...(doc.publication_date ? { datePublished: doc.publication_date } : {}),
    ...(doc.source_url ? { url: doc.source_url } : {}),
    publisher: { '@type': 'Organization', name: doc.source_name || sourceHost },
  }

  return (
    <div className="grain relative flex h-dvh flex-col overflow-hidden bg-background">
      <Seo
        title={`${title} · Birr AI`}
        description={documentDescription(doc)}
        path={`/documents/${documentId}`}
        type="article"
        jsonLd={jsonLd}
      />
      <AppTopbar user={user} />

      <div className="min-h-0 flex-1 overflow-y-auto">
        {loading && !doc && (
          <main className="publication-page" aria-label="Loading publication">
            <Skeleton className="h-5 w-36" />
            <Skeleton className="mt-10 h-12 w-4/5" />
            <Skeleton className="mt-3 h-12 w-3/5" />
            <div className="mt-12 grid gap-10 min-[880px]:grid-cols-[1fr_250px]">
              <Skeleton className="h-64 w-full" />
              <Skeleton className="h-64 w-full" />
            </div>
          </main>
        )}

        {error && !doc && (
          <main className="publication-page">
            <Link to="/documents" className="publication-back">Document index</Link>
            <h1 className="mt-10 font-display text-3xl">This document could not be loaded</h1>
            <p className="mt-4 text-sm text-destructive" role="alert">{error}</p>
            <Button asChild className="mt-6"><Link to="/documents">Return to the index</Link></Button>
          </main>
        )}

        {doc && (
          <main className="publication-page">
            <nav aria-label="Breadcrumb" className="publication-breadcrumb">
              <Link to="/documents">Document index</Link>
              {doc.category && (
                <>
                  <span aria-hidden="true">/</span>
                  <Link to={`/documents?category=${encodeURIComponent(doc.category)}`}>
                    {doc.category}
                  </Link>
                </>
              )}
            </nav>

            <header className="publication-header">
              <h1>{title}</h1>
              {doc.original_title && (
                <p className="publication-original-title">
                  Official title: <span lang="am">{doc.original_title}</span>. The English title is an automatic translation.
                </p>
              )}
              <LawStatus law={doc.law} />
              <div className="publication-actions">
                {doc.source_url && (
                  <Button asChild>
                    <a href={doc.source_url} target="_blank" rel="noopener noreferrer">
                      Open on {sourceHost}<ArrowUpRight aria-hidden="true" />
                    </a>
                  </Button>
                )}
                <Button
                  variant="secondary"
                  onClick={toggleSave}
                  disabled={saving}
                  aria-pressed={Boolean(doc.saved_by_current_user)}
                  className="min-w-[100px]"
                >
                  <Bookmark aria-hidden="true" className={cn(doc.saved_by_current_user && 'fill-current')} />
                  {doc.saved_by_current_user ? 'Saved' : 'Save'}
                </Button>
                {doc.can_follow && (
                  <FollowButton
                    documentId={doc.id}
                    followId={doc.follow_id}
                    user={user}
                    onChange={followId => setDoc(prev => ({ ...prev, follow_id: followId }))}
                  />
                )}
                <Button variant="ghost" onClick={copyLink}>
                  {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
                  {copied ? 'Copied' : 'Copy link'}
                </Button>
                <span className="sr-only" role="status">{copied ? 'Link copied' : ''}</span>
              </div>
              {saveError && (
                <div className="publication-action-error">
                  <p role="alert">{saveError}</p>
                  <Button variant="secondary" size="sm" onClick={toggleSave} disabled={saving}>Try again</Button>
                </div>
              )}
              {copyError && <p className="publication-copy-error" role="alert">{copyError}</p>}
            </header>

            <div className="publication-layout">
              <div className="publication-content">
                <Tabs defaultValue="summary" onValueChange={handleTabChange}>
                  <TabsList className="publication-tabs" aria-label="Document content">
                    <TabsTrigger value="summary">AI summary</TabsTrigger>
                    <TabsTrigger value="text">Extracted text</TabsTrigger>
                  </TabsList>

                  <TabsContent value="summary" className="publication-tab-content">
                    <h2 className="sr-only">Summary</h2>
                    {doc.summary ? (
                      <p className="publication-summary">{doc.summary}</p>
                    ) : (
                      <div className="publication-unavailable">
                        <p>A summary is not available for this document yet.</p>
                        <p>You can read the official publication or ask a question below.</p>
                      </div>
                    )}
                  </TabsContent>

                  <TabsContent value="text" className="publication-tab-content">
                    {markdownLoading && (
                      <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground" role="status">
                        <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
                        Loading extracted text…
                      </div>
                    )}
                    {markdownError && !markdownLoading && (
                      <div className="publication-text-error">
                        <p role="alert">{markdownError}</p>
                        <Button variant="secondary" size="sm" onClick={() => handleTabChange('text')}>Try again</Button>
                      </div>
                    )}
                    {!markdownLoading && doc.extracted_markdown && (
                      <div className="publication-extracted prose prose-sm max-w-none dark:prose-invert prose-headings:font-display prose-a:text-primary">
                        {doc.text_from_scan && (
                          <p className="publication-scan-note">
                            This publication is a scan. Its text was read automatically and may contain mistakes, so check numbers and dates in the official PDF.
                          </p>
                        )}
                        <ReactMarkdown>{doc.extracted_markdown}</ReactMarkdown>
                      </div>
                    )}
                    {!markdownLoading && !markdownError && !doc.extracted_markdown && (
                      <div className="publication-unavailable">
                        <p>Extracted text is not available for this document yet.</p>
                        <p>The official publication remains the reference.</p>
                      </div>
                    )}
                  </TabsContent>
                </Tabs>

                <section className="publication-ask" aria-labelledby="publication-ask-title">
                  <h2 id="publication-ask-title">Ask about this document</h2>
                  <form onSubmit={event => { event.preventDefault(); askAboutDoc(question) }}>
                    <label htmlFor="publication-question" className="sr-only">Your question</label>
                    <Input
                      id="publication-question"
                      value={question}
                      onChange={event => setQuestion(event.target.value)}
                      placeholder="What would you like to know?"
                      aria-label="Ask about this document"
                    />
                    <Button type="submit" disabled={!question.trim()}>
                      Ask<ArrowRight aria-hidden="true" />
                    </Button>
                  </form>
                  <div className="publication-question-suggestions">
                    {SUGGESTED_QUESTIONS.map(text => (
                      <button key={text} type="button" onClick={() => askAboutDoc(text)}>
                        {text}<ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    ))}
                  </div>
                </section>
              </div>

              <aside className="publication-sidebar" aria-label="Publication information">
                <section aria-labelledby="publication-details-title">
                  <h2 id="publication-details-title">Publication details</h2>
                  <dl>
                    <PublicationFact label="Institution">{doc.source_name || sourceHost}</PublicationFact>
                    <PublicationFact label="Date">{publicationDateLabel(doc)}</PublicationFact>
                    <PublicationFact label="Category">{doc.category || 'Uncategorized'}</PublicationFact>
                    {doc.law?.replaces?.length > 0 && <PublicationFact label="Replaces"><LawLinks laws={doc.law.replaces} /></PublicationFact>}
                    {doc.law?.amends?.length > 0 && <PublicationFact label="Amends"><LawLinks laws={doc.law.amends} /></PublicationFact>}
                    <PublicationFact label="First indexed">{formatDay(doc.created_at, { day: 'numeric', month: 'long', year: 'numeric' })}</PublicationFact>
                    <PublicationFact label="File type">{doc.file_type || 'Not available'}</PublicationFact>
                    {originalFileName && <PublicationFact label="File name">{originalFileName}</PublicationFact>}
                    {doc.source_url && (
                      <PublicationFact label="Source">
                        <a href={doc.source_url} target="_blank" rel="noopener noreferrer">
                          {urlWithoutProtocol(doc.source_url)}
                        </a>
                      </PublicationFact>
                    )}
                  </dl>
                  {doc.source_page && (
                    <a className="publication-source-page" href={doc.source_page} target="_blank" rel="noopener noreferrer">
                      View source page<ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </a>
                  )}
                </section>

                {related.length > 0 && (
                  <section className="publication-related" aria-labelledby="publication-related-title">
                    <h2 id="publication-related-title">Related documents</h2>
                    <ul>
                      {related.map(item => (
                        <li key={item.id}>
                          <Link to={`/documents/${item.id}`} state={{ document: item }}>
                            {publicationTitle(item)}
                          </Link>
                          <p>{publicationDateLabel(item)}</p>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
              </aside>
            </div>
          </main>
        )}
      </div>
    </div>
  )
}
