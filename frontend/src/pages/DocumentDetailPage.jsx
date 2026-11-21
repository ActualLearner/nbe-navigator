import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import {
  ArrowUpRight, Copy, Download, Heart, Loader2,
} from 'lucide-react'
import { toast } from '@/hooks/useToast'

import AppTopbar from '../components/AppTopbar'
import Seo from '../components/Seo'
import Guilloche from '../components/brand/Guilloche'
import { useAuth } from '../hooks/useAuth'
import { api, getErrorMessage } from '../lib/api'
import { trackDocumentOpened } from '../lib/posthog'
import { allDocuments, getDocumentById, documentDescription } from '../data/documents'
import { formatPublicationLabel, urlWithoutProtocol } from '../lib/format'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

function formatTimestamp(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleDateString('en-US', { day: 'numeric', month: 'long', year: 'numeric' })
}

const SUGGESTED_QUESTIONS = [
  'What does this document require?',
  'Who does this apply to?',
  'What are the key obligations?',
  'When did this take effect?',
]

function Overline({ children, className }) {
  return (
    <p className={cn('font-mono text-[10.5px] font-medium uppercase tracking-[0.1em] text-muted-foreground', className)}>
      {children}
    </p>
  )
}

function MetaCell({ label, value, mono }) {
  return (
    <div className="bg-card px-4 py-3">
      <dt className="font-mono text-[10.5px] uppercase tracking-[0.08em] text-muted-foreground">{label}</dt>
      <dd className={cn('mt-1.5 text-sm text-foreground', mono && 'truncate font-mono text-[11.5px]')}>
        {value || '—'}
      </dd>
    </div>
  )
}

export default function DocumentDetailPage() {
  const { documentId } = useParams()
  return <DocumentDetail key={documentId} documentId={documentId} />
}

function DocumentDetail({ documentId }) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  // Seed from the build-time snapshot so the prerendered HTML (and the first
  // client render) shows real content; the client effect then loads full
  // detail (per-user saved state, created_at) and merges it in. Extracted
  // markdown is lazy-fetched the first time its tab is opened.
  const seed = getDocumentById(documentId)
  const [doc, setDoc] = useState(seed)
  const [loading, setLoading] = useState(!seed)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [question, setQuestion] = useState('')
  const [markdownLoading, setMarkdownLoading] = useState(false)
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
    return () => { alive = false; activeRef.current = false }
  }, [documentId, seed])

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
    api.documents.get(documentId, { includeMarkdown: true })
      .then(data => { if (activeRef.current) setDoc(prev => ({ ...prev, ...data })) })
      .catch(err => {
        if (!activeRef.current) return
        markdownRequested.current = false
        toast.error(getErrorMessage(err, 'Could not load the extracted text.'))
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
    setSaving(true); setError('')
    const wasSaved = doc.saved_by_current_user
    setDoc(prev => ({ ...prev, saved_by_current_user: !wasSaved }))
    try {
      const updated = wasSaved ? await api.documents.unsave(doc.id) : await api.documents.save(doc.id)
      setDoc(prev => ({ ...prev, ...updated, extracted_markdown: prev.extracted_markdown }))
      toast.success(wasSaved ? 'Removed from saved documents.' : 'Document saved.')
    } catch (err) {
      setDoc(prev => ({ ...prev, saved_by_current_user: wasSaved }))
      toast.error(getErrorMessage(err, 'Could not update saved document.'))
    } finally {
      setSaving(false)
    }
  }

  function copyLink() {
    const url = `${window.location.origin}/documents/${documentId}`
    navigator.clipboard.writeText(url)
      .then(() => toast.success('Link copied to clipboard.'))
      .catch(() => toast.error('Could not copy the link.'))
  }

  const title = doc?.display_title || doc?.title || doc?.filename || 'Untitled document'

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

  const related = doc
    ? allDocuments
        .filter(item => String(item.id) !== String(doc.id) && (!doc.category || item.category === doc.category))
        .slice(0, 3)
    : []

  const jsonLd = doc && {
    '@context': 'https://schema.org',
    '@type': 'CreativeWork',
    name: title,
    ...(doc.category ? { genre: doc.category } : {}),
    ...(doc.publication_date ? { datePublished: doc.publication_date } : {}),
    ...(doc.source_url ? { url: doc.source_url } : {}),
    publisher: { '@type': 'Organization', name: 'National Bank of Ethiopia' },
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

      {/* Scroll containment: page content scrolls below the navbar only. */}
      <div className="min-h-0 flex-1 overflow-y-auto">
      {loading && !doc && (
        <main className="container py-10">
          <Skeleton className="h-48 w-full rounded-xl" />
          <div className="mt-6 grid gap-6 min-[880px]:grid-cols-[1fr_300px]">
            <Skeleton className="h-64 w-full rounded-xl" />
            <Skeleton className="h-64 w-full rounded-xl" />
          </div>
        </main>
      )}

      {error && !doc && (
        <main className="container py-10">
          <p className="rounded-md border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">{error}</p>
        </main>
      )}

      {doc && (
        <>
          <section className="relative overflow-hidden border-b bg-card/60">
            <div className="bg-ledger" aria-hidden="true" />
            <div className="container relative z-10 max-w-[1060px] py-8">
              <nav aria-label="Breadcrumb" className="min-w-0 font-mono text-xs text-muted-foreground">
                <Link to="/documents" className="transition-colors hover:text-primary">Documents</Link>
                {doc.category && (
                  <>
                    <span className="mx-1.5">/</span>
                    <Link
                      to={`/documents?category=${encodeURIComponent(doc.category)}`}
                      className="transition-colors hover:text-primary"
                    >
                      {doc.category}
                    </Link>
                  </>
                )}
                <span className="mx-1.5">/</span>
                <span className="text-foreground/70">{doc.filename || `#${doc.id}`}</span>
              </nav>

              <div className="mt-4 flex flex-wrap items-center gap-1.5">
                {doc.category && (
                  <Badge className="font-mono font-medium uppercase tracking-wide">{doc.category}</Badge>
                )}
                <Badge variant="outline" className="font-mono font-normal uppercase">{doc.file_type || 'file'}</Badge>
                <Badge variant="outline" className="font-mono font-normal uppercase">{formatPublicationLabel(doc.publication_date, { style: 'long' })}</Badge>
              </div>

              <h1 className="mt-3 max-w-3xl font-display text-2xl leading-tight sm:text-3xl">{title}</h1>

              <div className="mt-5 flex flex-wrap gap-2.5">
                <Button
                  asChild
                  className="transition-transform hover:scale-[1.02] active:scale-[0.98]"
                >
                  <a href={doc.source_url} target="_blank" rel="noopener noreferrer">
                    <Download className="h-4 w-4" />Download from nbe.gov.et
                  </a>
                </Button>
                {doc.source_page && (
                  <Button variant="outline" asChild>
                    <a href={doc.source_page} target="_blank" rel="noopener noreferrer">
                      <ArrowUpRight className="h-4 w-4" />View source page
                    </a>
                  </Button>
                )}
                <Button
                  variant="outline"
                  onClick={toggleSave}
                  disabled={saving}
                  aria-pressed={Boolean(doc.saved_by_current_user)}
                  className={cn(
                    'min-w-[92px]', // 'Save' ↔ 'Saved' must not resize the row
                    doc.saved_by_current_user && 'border-verdigris/50 text-verdigris hover:text-verdigris'
                  )}
                >
                  <Heart className={cn('h-4 w-4', doc.saved_by_current_user && 'fill-current')} />
                  {doc.saved_by_current_user ? 'Saved' : 'Save'}
                </Button>
                <Button variant="ghost" onClick={copyLink}>
                  <Copy className="h-4 w-4" />Copy link
                </Button>
              </div>

              <dl className="mt-6 grid max-w-[860px] grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border min-[880px]:grid-cols-5">
                <MetaCell label="Published" value={formatPublicationLabel(doc.publication_date, { style: 'long' })} />
                <MetaCell label="Category" value={doc.category || 'Uncategorized'} />
                <MetaCell label="Institution" value={doc.source_name || '—'} />
                <MetaCell label="First indexed" value={formatTimestamp(doc.created_at)} />
                <MetaCell label="Source" value={urlWithoutProtocol(doc.source_url)} mono />
              </dl>
            </div>
          </section>

          <main className="container max-w-[1060px] py-8 pb-20">
            <div className="grid gap-6 min-[880px]:grid-cols-[1fr_300px] min-[880px]:items-start">
              <div className="min-w-0">
                <Tabs defaultValue="summary" onValueChange={handleTabChange}>
                  <TabsList>
                    <TabsTrigger value="summary">AI summary</TabsTrigger>
                    <TabsTrigger value="text">Extracted text</TabsTrigger>
                  </TabsList>

                  <TabsContent value="summary" className="mt-4">
                    <Card className="min-h-[180px]">
                      <CardContent className="pt-6">
                        <div className="mb-3 flex items-center justify-between gap-3">
                          <h2 className="font-display text-lg">Summary</h2>
                          {doc.summary && (
                            <Badge variant="outline" className="shrink-0 font-mono font-normal uppercase tracking-wide">
                              Generated
                            </Badge>
                          )}
                        </div>
                        {doc.summary ? (
                          <p className="whitespace-pre-line text-[15px] leading-relaxed text-foreground/90">{doc.summary}</p>
                        ) : (
                          <p className="text-sm text-muted-foreground">
                            Summary not yet generated — the nightly index run will produce one.
                          </p>
                        )}
                      </CardContent>
                    </Card>
                  </TabsContent>

                  <TabsContent value="text" className="mt-4">
                    <Card className="min-h-[180px]">
                      <CardContent className="pt-6">
                        {markdownLoading && (
                          <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
                            <Loader2 className="h-4 w-4 animate-spin" />Loading extracted text…
                          </div>
                        )}
                        {!markdownLoading && doc.extracted_markdown && (
                          <div className="max-h-[32rem] overflow-y-auto rounded-lg border bg-muted/30 p-5">
                            <div className="prose prose-sm max-w-none dark:prose-invert prose-headings:font-display prose-p:leading-relaxed prose-a:text-primary">
                              <ReactMarkdown>{doc.extracted_markdown}</ReactMarkdown>
                            </div>
                          </div>
                        )}
                        {!markdownLoading && !doc.extracted_markdown && (
                          <p className="py-4 text-sm text-muted-foreground">
                            No extracted text is available for this document yet. The official PDF remains the reference.
                          </p>
                        )}
                      </CardContent>
                    </Card>
                  </TabsContent>
                </Tabs>

                <div className="mt-8">
                  <Overline className="mb-3">Ask about this document</Overline>
                  <div className="mb-3.5 grid gap-2.5 sm:grid-cols-2">
                    {SUGGESTED_QUESTIONS.map(text => (
                      <button
                        key={text}
                        type="button"
                        onClick={() => askAboutDoc(text)}
                        className="rounded-lg border bg-card px-4 py-3 text-left text-[13.5px] text-foreground transition-colors hover:border-primary hover:text-primary"
                      >
                        {text}
                      </button>
                    ))}
                  </div>
                  <form
                    className="flex items-center gap-2.5 rounded-xl border bg-card p-2 transition-colors focus-within:border-primary"
                    onSubmit={event => { event.preventDefault(); askAboutDoc(question) }}
                  >
                    <span className="shrink-0 rounded-full bg-primary/10 px-3 py-1.5 font-mono text-[11px] font-medium text-primary">
                      ⌗ This document
                    </span>
                    <Input
                      value={question}
                      onChange={event => setQuestion(event.target.value)}
                      placeholder={`Ask anything about ${doc.filename || 'this document'}…`}
                      className="border-0 shadow-none focus-visible:ring-0"
                      aria-label="Ask about this document"
                    />
                    <Button
                      type="submit"
                      disabled={!question.trim()}
                      className="shrink-0 transition-transform hover:scale-[1.02] active:scale-[0.98]"
                    >
                      Ask
                    </Button>
                  </form>
                </div>
              </div>

              <aside className="flex flex-col gap-4 min-[880px]:sticky min-[880px]:top-20">
                <Card className="relative overflow-hidden border-primary/60 bg-accent">
                  <Guilloche className="-right-20 -top-20 h-56 w-56 opacity-[0.14] dark:opacity-[0.18]" />
                  <CardContent className="relative z-10 pt-5">
                    <h3 className="font-display text-sm text-primary">Official source</h3>
                    <p className="mt-1.5 break-all font-mono text-xs text-muted-foreground">{urlWithoutProtocol(doc.source_url)}</p>
                    <Button
                      asChild
                      className="mt-4 w-full transition-transform hover:scale-[1.02] active:scale-[0.98]"
                    >
                      <a href={doc.source_url} target="_blank" rel="noopener noreferrer">
                        Open on nbe.gov.et<ArrowUpRight className="h-4 w-4" />
                      </a>
                    </Button>
                  </CardContent>
                </Card>

                {related.length > 0 && (
                  <Card>
                    <CardContent className="pt-5">
                      <h3 className="font-display text-sm">Related documents</h3>
                      {doc.category && (
                        <Overline className="mt-1 text-[10px]">More in {doc.category}</Overline>
                      )}
                      <div className="mt-2 divide-y">
                        {related.map(item => (
                          <Link
                            key={item.id}
                            to={`/documents/${item.id}`}
                            className="block py-2.5 text-[13px] leading-snug text-foreground transition-colors hover:text-primary"
                          >
                            {item.title}
                            <span className="mt-1 block font-mono text-[10.5px] uppercase tracking-wide text-muted-foreground">
                              {[item.category, formatPublicationLabel(item.publication_date, { style: 'long' })].filter(Boolean).join(' · ')}
                            </span>
                          </Link>
                        ))}
                      </div>
                    </CardContent>
                  </Card>
                )}
              </aside>
            </div>
          </main>
        </>
      )}
      </div>
    </div>
  )
}
