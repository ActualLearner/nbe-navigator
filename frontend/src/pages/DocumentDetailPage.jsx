import { useEffect, useMemo, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft, Bookmark, BookmarkCheck, Bot, Calendar, Download, ExternalLink,
  FileText, Link as LinkIcon, MessageSquare, ShieldCheck,
} from 'lucide-react'
import { toast } from 'sonner'
import AppTopbar from '../components/AppTopbar'
import Seo from '../components/Seo'
import { useAuth } from '../hooks/useAuth'
import { api, getErrorMessage } from '../lib/api'
import { getDocumentById, documentDescription } from '../data/documents'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'

function formatDate(value) {
  if (!value) return 'Unknown date'
  const [year, month] = value.split('-')
  if (!month) return year
  return new Date(Number(year), Number(month) - 1).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
}
function host(url, fallback = 'NBE source') {
  try { return new URL(url).hostname.replace('www.', '') } catch { return fallback }
}
function fileLabel(type) { return (type || 'file').toUpperCase() }

function MetadataItem({ label, value }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="font-mono text-[11px] uppercase tracking-wide text-muted-foreground">{label}</dt>
      <dd className="break-words text-sm text-foreground">{value || 'Unknown'}</dd>
    </div>
  )
}

export default function DocumentDetailPage() {
  const { user } = useAuth()
  const { documentId } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  // Seed from the build-time snapshot so the prerendered HTML (and the first
  // client render) shows real content; the client effect then loads full
  // detail (extracted text, per-user saved state) and merges it in.
  const seed = getDocumentById(documentId)
  const [doc, setDoc] = useState(seed)
  const [loading, setLoading] = useState(!seed)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let alive = true
    if (!seed) setLoading(true)
    setError('')
    api.documents.get(documentId, { includeMarkdown: true })
      .then(data => { if (alive) setDoc(prev => ({ ...prev, ...data })) })
      .catch(err => {
        // Keep the snapshot content visible if we have it; only surface a hard
        // error when there is nothing to show.
        if (alive && !seed) setError(getErrorMessage(err, 'Could not load this document.'))
      })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [documentId, seed])

  const markdownPreview = useMemo(() => {
    const text = doc?.extracted_markdown?.trim() || ''
    if (!text) return ''
    return text.length > 1800 ? `${text.slice(0, 1800)}…` : text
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

  const title = doc?.display_title || doc?.title || doc?.filename || 'Untitled document'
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
    <div className="min-h-dvh bg-background">
      <Seo
        title={`${title} · Birr AI`}
        description={documentDescription(doc)}
        path={`/documents/${documentId}`}
        type="article"
        jsonLd={jsonLd}
      />
      <AppTopbar user={user} />
      <main className="container py-8">
        <Button variant="ghost" className="mb-5 -ml-2" onClick={() => navigate('/documents')}>
          <ArrowLeft className="h-4 w-4" />Back to index
        </Button>

        {loading && !doc && (
          <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
            <div className="space-y-4">
              <Skeleton className="h-48 w-full rounded-lg" />
              <Skeleton className="h-32 w-full rounded-lg" />
            </div>
            <Skeleton className="h-64 w-full rounded-lg" />
          </div>
        )}

        {error && !doc && (
          <p className="rounded-md border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">{error}</p>
        )}

        {doc && (
          <div className="grid gap-6 lg:grid-cols-[1fr_340px] lg:items-start">
            <div className="space-y-6">
              <Card>
                <CardContent className="pt-6">
                  <div className="mb-4 flex flex-wrap items-center gap-1.5">
                    {doc.category && <Badge variant="secondary">{doc.category}</Badge>}
                    <Badge variant="outline" className="gap-1 font-mono font-normal"><FileText className="h-3 w-3" />{fileLabel(doc.file_type)}</Badge>
                    <Badge variant="outline" className="gap-1 font-mono font-normal"><Calendar className="h-3 w-3" />{formatDate(doc.publication_date)}</Badge>
                    {doc.saved_by_current_user && <Badge className="gap-1 bg-[hsl(var(--success))] text-[hsl(var(--success-foreground))] hover:bg-[hsl(var(--success))]"><BookmarkCheck className="h-3 w-3" />Saved</Badge>}
                    {doc.embedded
                      ? <Badge variant="outline" className="gap-1 font-mono font-normal text-primary"><Bot className="h-3 w-3" />AI indexed</Badge>
                      : <Badge variant="outline" className="font-mono font-normal text-muted-foreground">Pending AI index</Badge>}
                  </div>

                  <h1 className="font-display text-3xl leading-tight sm:text-4xl">{title}</h1>
                  <p className="mt-4 max-w-prose text-muted-foreground">
                    Inspect the metadata, open the official NBE file, or ask Birr AI to summarize it with source references.
                  </p>

                  <div className="mt-6 flex flex-wrap gap-2">
                    <Button asChild>
                      <a href={doc.source_url} target="_blank" rel="noopener noreferrer"><Download className="h-4 w-4" />Open official file</a>
                    </Button>
                    <Button variant={doc.saved_by_current_user ? 'default' : 'outline'} onClick={toggleSave} disabled={saving}>
                      {doc.saved_by_current_user ? <BookmarkCheck className="h-4 w-4" /> : <Bookmark className="h-4 w-4" />}
                      {saving ? 'Updating…' : doc.saved_by_current_user ? 'Saved' : 'Save'}
                    </Button>
                    {doc.source_page && (
                      <Button variant="outline" asChild>
                        <a href={doc.source_page} target="_blank" rel="noopener noreferrer"><ExternalLink className="h-4 w-4" />Source page</a>
                      </Button>
                    )}
                    <Button variant="outline" onClick={() => askAboutDoc('summary')}><Bot className="h-4 w-4" />Summarize in chat</Button>
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="flex-row items-start justify-between space-y-0">
                  <div>
                    <p className="font-mono text-[11px] uppercase tracking-wide text-primary">Document summary</p>
                    <CardTitle className="mt-1 text-xl">What the index knows</CardTitle>
                  </div>
                  <ShieldCheck className="h-5 w-5 text-primary" />
                </CardHeader>
                <CardContent>
                  {doc.summary
                    ? <p className="leading-relaxed text-foreground/90">{doc.summary}</p>
                    : <p className="text-muted-foreground">No generated summary is available yet. The direct NBE file remains the reference.</p>}
                </CardContent>
              </Card>

              {markdownPreview && (
                <Card>
                  <CardHeader>
                    <p className="font-mono text-[11px] uppercase tracking-wide text-primary">Extracted text preview</p>
                  </CardHeader>
                  <CardContent>
                    <pre className="max-h-[26rem] overflow-auto whitespace-pre-wrap rounded-md border bg-muted/40 p-4 text-sm leading-relaxed text-foreground/90">{markdownPreview}</pre>
                  </CardContent>
                </Card>
              )}
            </div>

            <aside className="space-y-6">
              <Card>
                <CardHeader><p className="font-mono text-[11px] uppercase tracking-wide text-primary">Verification</p></CardHeader>
                <CardContent className="grid gap-2">
                  <a className="flex items-center gap-3 rounded-md border bg-muted/30 p-3 transition-colors hover:bg-accent/40" href={doc.source_url} target="_blank" rel="noopener noreferrer">
                    <LinkIcon className="h-4 w-4 shrink-0 text-muted-foreground" />
                    <span className="min-w-0">
                      <span className="block text-sm font-medium">Official file</span>
                      <span className="block truncate font-mono text-[11px] text-muted-foreground">{doc.source_host || host(doc.source_url)}</span>
                    </span>
                  </a>
                  {doc.source_page && (
                    <a className="flex items-center gap-3 rounded-md border bg-muted/30 p-3 transition-colors hover:bg-accent/40" href={doc.source_page} target="_blank" rel="noopener noreferrer">
                      <ExternalLink className="h-4 w-4 shrink-0 text-muted-foreground" />
                      <span className="min-w-0">
                        <span className="block text-sm font-medium">Source page</span>
                        <span className="block truncate font-mono text-[11px] text-muted-foreground">{doc.source_page_host || host(doc.source_page)}</span>
                      </span>
                    </a>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader><p className="font-mono text-[11px] uppercase tracking-wide text-primary">Ask Birr AI</p></CardHeader>
                <CardContent className="grid gap-2">
                  <Button variant="outline" className="justify-start" onClick={() => askAboutDoc('summary')}><MessageSquare className="h-4 w-4" />Summarize this document</Button>
                  <Button variant="outline" className="justify-start" onClick={() => askAboutDoc('compare')}><Bot className="h-4 w-4" />Find related documents</Button>
                </CardContent>
              </Card>

              <Card>
                <CardHeader><p className="font-mono text-[11px] uppercase tracking-wide text-primary">Metadata</p></CardHeader>
                <CardContent>
                  <dl className="grid gap-3">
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
                </CardContent>
              </Card>
            </aside>
          </div>
        )}
      </main>
    </div>
  )
}
