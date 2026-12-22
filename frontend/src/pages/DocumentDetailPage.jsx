import { useEffect, useState } from 'react'
import { Link, useLoaderData, useLocation, useParams } from 'react-router-dom'
import { ArrowUpRight, Bookmark } from 'lucide-react'

import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import AppTopbar from '../components/AppTopbar'
import AskAboutDocument from '../components/documents/AskAboutDocument'
import CopyLinkButton from '../components/documents/CopyLinkButton'
import DocumentDetails from '../components/documents/DocumentDetails'
import DocumentText from '../components/documents/DocumentText'
import FollowButton from '../components/documents/FollowButton'
import { LawStatus } from '../components/documents/LawStatus'
import Seo from '../components/Seo'
import { useAuth } from '../hooks/useAuth'
import { useSaveDocument } from '../hooks/useSaveDocument'
import { api, getErrorMessage } from '../lib/api'
import { urlHost } from '../lib/format'
import { trackDocumentOpened } from '../lib/posthog'
import { documentDescription } from '../lib/seo'
import '../components/documents/document-detail.css'

const RELATED = 3

/**
 * A document, and others of its kind. Before the API answers it is what the page's
 * own HTML brought along (App.jsx), or the list the reader clicked in.
 */
function useDocument(id) {
  const { state } = useLocation()
  const [built] = useState(/** @type {any} */ (useLoaderData()))
  const [doc, setDoc] = useState(/** @type {any} */ (built?.document || state?.document || null))
  const [related, setRelated] = useState(built?.related || [])
  const [error, setError] = useState('')
  const update = changes => setDoc(prev => ({ ...prev, ...changes }))

  useEffect(() => {
    let alive = true
    api.documents.get(id)
      .then(data => {
        if (!alive) return
        update(data)
        trackDocumentOpened({ id: data.id, category: data.category })
      })
      .catch(err => { if (alive) setError(getErrorMessage(err, 'Could not load this document.')) })
    return () => { alive = false }
  }, [id])

  const { category, source_slug: source } = doc || {}
  useEffect(() => {
    if (built || !category || !source) return undefined
    let alive = true
    api.documents.list({ category, source, sort: '-upload_year', page_size: RELATED + 1 })
      .then(({ results }) => {
        if (alive) setRelated(results.filter(other => String(other.id) !== id).slice(0, RELATED))
      })
      .catch(console.error)
    return () => { alive = false }
  }, [built, id, category, source])

  return { doc, related, error, update }
}

function LoadingDocument() {
  return (
    <main className="publication-page" aria-label="Loading publication">
      <Skeleton className="h-5 w-36" />
      <Skeleton className="mt-10 h-12 w-4/5" />
      <Skeleton className="mt-3 h-12 w-3/5" />
      <div className="mt-12 grid gap-10 min-[880px]:grid-cols-[1fr_250px]">
        <Skeleton className="h-64 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    </main>
  )
}

function DocumentMissing({ error }) {
  return (
    <main className="publication-page">
      <Link to="/documents" className="publication-back">Document index</Link>
      <h1 className="mt-10 font-display text-3xl">This document could not be loaded</h1>
      <p className="mt-4 text-sm text-destructive" role="alert">{error}</p>
      <Button asChild className="mt-6"><Link to="/documents">Return to the index</Link></Button>
    </main>
  )
}

function Summary({ text }) {
  if (text) return <p className="publication-summary">{text}</p>
  return (
    <div className="publication-unavailable">
      <p>A summary is not available for this document yet.</p>
      <p>You can read the official publication or ask a question below.</p>
    </div>
  )
}

function Header({ doc, title, onChange }) {
  const { user } = useAuth()
  const { saving, error, toggle } = useSaveDocument(doc, onChange)
  const saved = Boolean(doc.saved_by_current_user)
  return (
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
              Open on {urlHost(doc.source_url, 'the official site')}<ArrowUpRight aria-hidden="true" />
            </a>
          </Button>
        )}
        <Button variant="secondary" onClick={toggle} disabled={saving} aria-pressed={saved} className="min-w-[100px]">
          <Bookmark aria-hidden="true" className={cn(saved && 'fill-current')} />
          {saved ? 'Saved' : 'Save'}
        </Button>
        {doc.can_follow && (
          <FollowButton documentId={doc.id} followId={doc.follow_id} user={user} onChange={follow_id => onChange({ follow_id })} />
        )}
        <CopyLinkButton path={`/documents/${doc.id}`} />
      </div>
      {error && (
        <div className="publication-action-error">
          <p role="alert">{error}</p>
          <Button variant="secondary" size="sm" onClick={toggle} disabled={saving}>Try again</Button>
        </div>
      )}
    </header>
  )
}

function Document({ doc, related, onChange }) {
  const title = doc.display_title || doc.title
  const jsonLd = {
    '@context': 'https://schema.org',
    '@type': 'CreativeWork',
    name: title,
    genre: doc.category || undefined,
    datePublished: doc.publication_date || undefined,
    url: doc.source_url || undefined,
    publisher: { '@type': 'Organization', name: doc.source_name || urlHost(doc.source_url, 'Official source') },
  }

  return (
    <main className="publication-page">
      <Seo title={`${title} · Birr AI`} description={documentDescription(doc)} path={`/documents/${doc.id}`} type="article" jsonLd={jsonLd} />
      <nav aria-label="Breadcrumb" className="publication-breadcrumb">
        <Link to="/documents">Document index</Link>
        {doc.category && (
          <>
            <span aria-hidden="true">/</span>
            <Link to={`/documents?category=${encodeURIComponent(doc.category)}`}>{doc.category}</Link>
          </>
        )}
      </nav>

      <Header doc={doc} title={title} onChange={onChange} />

      <div className="publication-layout">
        <div className="publication-content">
          <Tabs defaultValue="summary">
            <TabsList className="publication-tabs" aria-label="Document content">
              <TabsTrigger value="summary">AI summary</TabsTrigger>
              <TabsTrigger value="text">Extracted text</TabsTrigger>
            </TabsList>
            <TabsContent value="summary" className="publication-tab-content">
              <h2 className="sr-only">Summary</h2>
              <Summary text={doc.summary} />
            </TabsContent>
            <TabsContent value="text" className="publication-tab-content">
              <DocumentText doc={doc} onLoaded={onChange} />
            </TabsContent>
          </Tabs>
          <AskAboutDocument id={doc.id} title={title} />
        </div>
        <DocumentDetails doc={doc} related={related} />
      </div>
    </main>
  )
}

function DocumentPage({ id }) {
  const { user } = useAuth()
  const { doc, related, error, update } = useDocument(id)
  return (
    <div className="grain relative flex h-dvh flex-col overflow-hidden bg-background">
      <AppTopbar user={user} />
      <div className="min-h-0 flex-1 overflow-y-auto">
        {doc && <Document doc={doc} related={related} onChange={update} />}
        {!doc && (error ? <DocumentMissing error={error} /> : <LoadingDocument />)}
      </div>
    </div>
  )
}

function DocumentDetailPage() {
  const { documentId } = useParams()
  return <DocumentPage key={documentId} id={documentId} />
}

export { DocumentDetailPage as Component }
export default DocumentDetailPage
