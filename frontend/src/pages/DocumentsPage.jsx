import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  Bookmark, BookmarkCheck, Bot, CalendarClock, ChevronLeft, ChevronRight,
  Download, FileText, Filter, RotateCcw, Search, SlidersHorizontal, X,
} from 'lucide-react'
import { toast } from 'sonner'
import AppTopbar from '../components/AppTopbar'
import Seo from '../components/Seo'
import { useAuth } from '../hooks/useAuth'
import { api, getErrorMessage } from '../lib/api'
import { allDocuments } from '../data/documents'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { Separator } from '@/components/ui/separator'
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from '@/components/ui/select'

const SORT_OPTIONS = [
  { value: '-created_at', label: 'Newest added' },
  { value: 'created_at', label: 'Oldest added' },
  { value: '-upload_year', label: 'Publication year, newest' },
  { value: 'upload_year', label: 'Publication year, oldest' },
  { value: 'title', label: 'Title A-Z' },
  { value: '-title', label: 'Title Z-A' },
  { value: 'category', label: 'Category A-Z' },
]
const RECENT_RANGES = [
  { label: 'All', from: '', to: '', recent: '' },
  { label: 'Week', from: '', to: '', recent: 'week' },
  { label: 'Month', from: '', to: '', recent: 'month' },
  { label: 'Quarter', from: '', to: '', recent: 'quarter' },
  { label: '2026', from: '2026', to: '2026', recent: '' },
  { label: '2025+', from: '2025', to: '', recent: '' },
  { label: '2024+', from: '2024', to: '', recent: '' },
]
const FILE_TYPE_OPTIONS = [
  { value: 'all', label: 'All file types' },
  { value: 'pdf', label: 'PDF' }, { value: 'docx', label: 'DOCX' }, { value: 'doc', label: 'DOC' },
  { value: 'xlsx', label: 'XLSX' }, { value: 'xls', label: 'XLS' }, { value: 'csv', label: 'CSV' },
  { value: 'zip', label: 'ZIP' }, { value: 'other', label: 'Other' },
]

const SEED_PAGE_SIZE = 24
// Snapshot-backed initial results so the prerendered /documents HTML lists real
// documents (newest first). The client refetches live data (filters, per-user
// saved state, AI-index flags) on mount.
const SEED_DATA = {
  results: allDocuments.slice(0, SEED_PAGE_SIZE),
  count: allDocuments.length,
  total_pages: Math.max(1, Math.ceil(allDocuments.length / SEED_PAGE_SIZE)),
  categories: [...new Set(allDocuments.map((d) => d.category).filter(Boolean))].sort(),
}

function useDebounce(value, delay) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(timer)
  }, [delay, value])
  return debounced
}

function formatDate(value) {
  if (!value) return 'Unknown date'
  const [year, month] = value.split('-')
  if (!month) return year
  return new Date(Number(year), Number(month) - 1).toLocaleDateString('en-US', { month: 'short', year: 'numeric' })
}
function host(url, fallback = 'NBE source') {
  try { return new URL(url).hostname.replace('www.', '') } catch { return fallback }
}
function fileType(type) { return (type || 'file').toUpperCase() }

function SkeletonRows() {
  return (
    <div className="space-y-3" aria-label="Loading documents">
      {Array.from({ length: 6 }).map((_, i) => (
        <Card key={i} className="flex gap-4 p-4">
          <Skeleton className="h-10 w-10 shrink-0 rounded-md" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-3 w-full" />
            <Skeleton className="h-3 w-1/2" />
          </div>
        </Card>
      ))}
    </div>
  )
}

function Pagination({ page, totalPages, onChange }) {
  if (!totalPages || totalPages <= 1) return null
  return (
    <div className="mt-6 flex items-center justify-center gap-2">
      <Button variant="outline" size="icon" disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="Previous page">
        <ChevronLeft className="h-4 w-4" />
      </Button>
      <span className="font-mono text-xs text-muted-foreground">Page {page} of {totalPages}</span>
      <Button variant="outline" size="icon" disabled={page >= totalPages} onClick={() => onChange(page + 1)} aria-label="Next page">
        <ChevronRight className="h-4 w-4" />
      </Button>
    </div>
  )
}

function DocumentRow({ doc, onSaveToggle }) {
  const navigate = useNavigate()
  const title = doc.display_title || doc.title || doc.filename || 'Untitled document'

  function askAbout(event) {
    event.preventDefault(); event.stopPropagation()
    navigate('/chat', { state: { prompt: `Summarize the NBE document "${title}" and include official source references.` } })
  }
  function toggleSave(event) {
    event.preventDefault(); event.stopPropagation()
    onSaveToggle(doc)
  }

  return (
    <Card className="grid grid-cols-[auto_1fr] gap-4 p-4 transition-colors hover:border-primary/30 sm:grid-cols-[auto_1fr_auto]">
      <Link to={`/documents/${doc.id}`} aria-label={`Open ${title}`} className="grid h-10 w-10 place-items-center rounded-md bg-accent text-accent-foreground">
        <FileText className="h-5 w-5" />
      </Link>
      <div className="min-w-0">
        <div className="mb-2 flex flex-wrap items-center gap-1.5">
          {doc.category && <Badge variant="secondary">{doc.category}</Badge>}
          <Badge variant="outline" className="gap-1 font-mono font-normal"><CalendarClock className="h-3 w-3" />{formatDate(doc.publication_date)}</Badge>
          <Badge variant="outline" className="font-mono font-normal">{fileType(doc.file_type)}</Badge>
          {doc.saved_by_current_user && <Badge className="gap-1 bg-[hsl(var(--success))] text-[hsl(var(--success-foreground))] hover:bg-[hsl(var(--success))]"><BookmarkCheck className="h-3 w-3" />Saved</Badge>}
          {doc.embedded
            ? <Badge variant="outline" className="gap-1 font-mono font-normal text-primary"><Bot className="h-3 w-3" />AI indexed</Badge>
            : <Badge variant="outline" className="font-mono font-normal text-muted-foreground">Pending AI</Badge>}
        </div>
        <h2 className="text-[15px] font-semibold leading-snug">
          <Link to={`/documents/${doc.id}`} className="hover:underline">{title}</Link>
        </h2>
        {doc.summary
          ? <p className="mt-1.5 line-clamp-2 text-sm leading-relaxed text-muted-foreground">{doc.summary}</p>
          : <p className="mt-1.5 text-sm italic text-muted-foreground">No generated summary yet. The official file is still available.</p>}
        <p className="mt-2 font-mono text-xs text-muted-foreground">{doc.source_host || host(doc.source_url)} / {doc.filename || 'download'}</p>
      </div>
      <div className="col-span-2 flex flex-wrap gap-2 sm:col-span-1 sm:flex-col sm:items-end">
        <Button variant={doc.saved_by_current_user ? 'default' : 'outline'} size="sm" onClick={toggleSave}>
          {doc.saved_by_current_user ? <BookmarkCheck className="h-4 w-4" /> : <Bookmark className="h-4 w-4" />}
          {doc.saved_by_current_user ? 'Saved' : 'Save'}
        </Button>
        <Button variant="outline" size="sm" onClick={askAbout}><Bot className="h-4 w-4" />Ask</Button>
        <Button size="sm" asChild>
          <a href={doc.source_url} target="_blank" rel="noopener noreferrer"><Download className="h-4 w-4" />File</a>
        </Button>
      </div>
    </Card>
  )
}

export default function DocumentsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const [query, setQuery] = useState(searchParams.get('q') || '')
  const [category, setCategory] = useState(searchParams.get('category') || '')
  const [sort, setSort] = useState(searchParams.get('sort') || '-created_at')
  const [embedded, setEmbedded] = useState(searchParams.get('embedded') || '')
  const [hasSummary, setHasSummary] = useState(searchParams.get('has_summary') || '')
  const [saved, setSaved] = useState(searchParams.get('saved') || '')
  const [fileTypeFilter, setFileTypeFilter] = useState(searchParams.get('file_type') || '')
  const [recent, setRecent] = useState(searchParams.get('recent') || '')
  const [yearFrom, setYearFrom] = useState(searchParams.get('year_from') || '')
  const [yearTo, setYearTo] = useState(searchParams.get('year_to') || '')
  const [page, setPage] = useState(Number(searchParams.get('page') || 1))
  const [data, setData] = useState(SEED_DATA)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [savingIds, setSavingIds] = useState(new Set())
  const [filtersOpen, setFiltersOpen] = useState(false)
  const debouncedQuery = useDebounce(query, 280)

  const fetchDocuments = useCallback(() => {
    let alive = true
    setLoading(true)
    setError('')
    api.documents.list({
      q: debouncedQuery, category, sort, embedded, has_summary: hasSummary, saved,
      file_type: fileTypeFilter, recent, year_from: yearFrom, year_to: yearTo, page, page_size: 24,
    })
      .then(result => { if (alive) setData(result) })
      .catch(err => { if (alive) setError(getErrorMessage(err, 'Could not load documents.')) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [category, debouncedQuery, embedded, fileTypeFilter, hasSummary, page, recent, saved, sort, yearFrom, yearTo])

  useEffect(() => fetchDocuments(), [fetchDocuments])
  useEffect(() => { setPage(1) }, [category, debouncedQuery, embedded, fileTypeFilter, hasSummary, recent, saved, sort, yearFrom, yearTo])

  useEffect(() => {
    const next = new URLSearchParams()
    const values = {
      q: debouncedQuery, category, sort: sort === '-created_at' ? '' : sort, embedded,
      has_summary: hasSummary, saved, file_type: fileTypeFilter, recent,
      year_from: yearFrom, year_to: yearTo, page: page > 1 ? String(page) : '',
    }
    Object.entries(values).forEach(([key, value]) => { if (value) next.set(key, value) })
    setSearchParams(next, { replace: true })
  }, [category, debouncedQuery, embedded, fileTypeFilter, hasSummary, page, recent, saved, setSearchParams, sort, yearFrom, yearTo])

  const activeFilters = useMemo(
    () => [debouncedQuery, category, embedded, hasSummary, saved, fileTypeFilter, recent, yearFrom, yearTo].filter(Boolean).length,
    [category, debouncedQuery, embedded, fileTypeFilter, hasSummary, recent, saved, yearFrom, yearTo]
  )

  function clearFilters() {
    setQuery(''); setCategory(''); setSort('-created_at'); setEmbedded(''); setHasSummary('')
    setSaved(''); setFileTypeFilter(''); setRecent(''); setYearFrom(''); setYearTo(''); setPage(1)
  }
  function applyRecent(range) { setRecent(range.recent); setYearFrom(range.from); setYearTo(range.to) }

  async function toggleSave(doc) {
    if (!user) {
      // Saving requires an account — send to auth, returning here afterwards.
      navigate('/auth', { state: { from: '/documents' } })
      return
    }
    if (savingIds.has(doc.id)) return
    setSavingIds(prev => new Set(prev).add(doc.id))
    setError('')
    const nextSaved = !doc.saved_by_current_user
    setData(prev => prev ? { ...prev, results: prev.results.map(item => item.id === doc.id ? { ...item, saved_by_current_user: nextSaved } : item) } : prev)
    try {
      const updated = nextSaved ? await api.documents.save(doc.id) : await api.documents.unsave(doc.id)
      setData(prev => {
        if (!prev) return prev
        const results = prev.results
          .map(item => item.id === doc.id ? { ...item, ...updated } : item)
          .filter(item => !(saved === 'true' && item.id === doc.id && !updated.saved_by_current_user))
        return {
          ...prev,
          count: saved === 'true' && !updated.saved_by_current_user ? Math.max((prev.count || 1) - 1, 0) : prev.count,
          results,
        }
      })
      toast.success(nextSaved ? 'Document saved.' : 'Removed from saved documents.')
    } catch (err) {
      setData(prev => prev ? { ...prev, results: prev.results.map(item => item.id === doc.id ? { ...item, saved_by_current_user: doc.saved_by_current_user } : item) } : prev)
      toast.error(getErrorMessage(err, 'Could not update saved document.'))
    } finally {
      setSavingIds(prev => { const next = new Set(prev); next.delete(doc.id); return next })
    }
  }

  const stats = data?.document_stats
  const embeddedStats = data?.embedded_stats
  const shown = data?.results?.length || 0

  const filtersBody = (
    <div className="space-y-5">
      <div className="space-y-2">
        <Label>Search</Label>
        <div className="relative">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input value={query} onChange={e => setQuery(e.target.value)} placeholder="Title, source, summary…" className="px-9" />
          {query && (
            <button onClick={() => setQuery('')} aria-label="Clear search" className="absolute right-1 top-1/2 grid h-7 w-7 -translate-y-1/2 place-items-center rounded text-muted-foreground hover:text-foreground">
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      <Separator />

      <div className="space-y-2">
        <Label>Saved</Label>
        <Select value={saved || 'all'} onValueChange={v => setSaved(v === 'all' ? '' : v)}>
          <SelectTrigger><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All documents</SelectItem>
            <SelectItem value="true">Saved documents</SelectItem>
            <SelectItem value="false">Not saved</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className="space-y-2">
        <Label>Sort</Label>
        <Select value={sort} onValueChange={setSort}>
          <SelectTrigger><SelectValue /></SelectTrigger>
          <SelectContent>
            {SORT_OPTIONS.map(o => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>

      <Separator />

      <div className="space-y-2">
        <Label>Recent</Label>
        <div className="flex flex-wrap gap-1.5">
          {RECENT_RANGES.map(range => {
            const isActive = recent === range.recent && yearFrom === range.from && yearTo === range.to
            return (
              <Button key={range.label} size="sm" variant={isActive ? 'default' : 'outline'} className="h-7 px-2.5 text-xs" onClick={() => applyRecent(range)}>
                {range.label}
              </Button>
            )
          })}
        </div>
      </div>

      <div className="space-y-2">
        <Label>Category</Label>
        <Select value={category || 'all'} onValueChange={v => setCategory(v === 'all' ? '' : v)}>
          <SelectTrigger><SelectValue placeholder="All categories" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All categories</SelectItem>
            {(data?.categories || []).map(item => <SelectItem key={item} value={item}>{item}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>

      <div className="space-y-2">
        <Label>File type</Label>
        <Select value={fileTypeFilter || 'all'} onValueChange={v => setFileTypeFilter(v === 'all' ? '' : v)}>
          <SelectTrigger><SelectValue /></SelectTrigger>
          <SelectContent>
            {FILE_TYPE_OPTIONS.map(o => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div className="space-y-2">
          <Label>From year</Label>
          <Input type="number" value={yearFrom} onChange={e => { setRecent(''); setYearFrom(e.target.value) }} placeholder={data?.year_range?.min || 'Year'} />
        </div>
        <div className="space-y-2">
          <Label>To year</Label>
          <Input type="number" value={yearTo} onChange={e => { setRecent(''); setYearTo(e.target.value) }} placeholder={data?.year_range?.max || 'Year'} />
        </div>
      </div>

      <Separator />

      <div className="space-y-2">
        <Label>AI indexing</Label>
        <Select value={embedded || 'all'} onValueChange={v => setEmbedded(v === 'all' ? '' : v)}>
          <SelectTrigger><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All documents</SelectItem>
            <SelectItem value="true">AI indexed</SelectItem>
            <SelectItem value="false">Pending AI index</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className="space-y-2">
        <Label>Summary</Label>
        <Select value={hasSummary || 'all'} onValueChange={v => setHasSummary(v === 'all' ? '' : v)}>
          <SelectTrigger><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All documents</SelectItem>
            <SelectItem value="true">With summary</SelectItem>
            <SelectItem value="false">Without summary</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {stats && (
        <p className="rounded-md border bg-muted/40 px-3 py-2 font-mono text-xs text-muted-foreground">
          Indexed {stats.ai_indexed.toLocaleString()} · Pending {stats.pending_ai_index.toLocaleString()}
        </p>
      )}

      <Button variant="outline" className="w-full" onClick={clearFilters}><RotateCcw className="h-4 w-4" />Reset filters</Button>
    </div>
  )

  const metrics = [
    { value: data?.count, label: 'matching' },
    { value: stats?.with_summary, label: 'with summaries' },
    { value: embeddedStats?.indexed, label: 'AI indexed' },
    { value: data?.categories?.length, label: 'categories' },
  ]

  return (
    <div className="min-h-dvh bg-background">
      <Seo
        title="NBE Document Index · Birr AI"
        description="Browse and search the public National Bank of Ethiopia document corpus — directives, proclamations, regulations and notices — with direct links to the official source files."
        path="/documents"
      />
      <AppTopbar user={user} />
      <main className="container py-8">
        <section className="mb-8">
          <h1 className="font-display text-4xl">Search the corpus</h1>
          <p className="mt-2 max-w-xl text-muted-foreground">Find NBE documents by title, source, category, file type, and year.</p>
          <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {metrics.map(m => (
              <Card key={m.label} className="p-4">
                <div className="font-mono text-2xl font-semibold">{m.value?.toLocaleString?.() ?? '…'}</div>
                <div className="mt-0.5 text-xs text-muted-foreground">{m.label}</div>
              </Card>
            ))}
          </div>
        </section>

        {/* Mobile filter trigger */}
        <div className="mb-4 lg:hidden">
          <Sheet open={filtersOpen} onOpenChange={setFiltersOpen}>
            <SheetTrigger asChild>
              <Button variant="outline" className="w-full">
                <SlidersHorizontal className="h-4 w-4" /> Filters
                {activeFilters > 0 && <Badge variant="secondary">{activeFilters}</Badge>}
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-[320px] overflow-y-auto">
              <SheetHeader className="mb-4"><SheetTitle className="flex items-center gap-2"><Filter className="h-4 w-4" />Filters</SheetTitle></SheetHeader>
              {filtersBody}
            </SheetContent>
          </Sheet>
        </div>

        <div className="grid gap-6 lg:grid-cols-[280px_1fr] lg:items-start">
          <aside className="sticky top-20 hidden lg:block">
            <Card className="p-5">
              <div className="mb-4 flex items-center justify-between">
                <span className="flex items-center gap-2 font-medium"><Filter className="h-4 w-4" />Filters</span>
                {activeFilters > 0 && <Badge variant="secondary">{activeFilters} active</Badge>}
              </div>
              {filtersBody}
            </Card>
          </aside>

          <section>
            <Card className="mb-4 flex items-center justify-between p-4">
              <div>
                <p className="font-medium">Document results</p>
                <p className="text-xs text-muted-foreground">Open metadata, save, ask, or go straight to the official file.</p>
              </div>
              <Badge variant="outline" className="gap-1 font-mono font-normal"><FileText className="h-3 w-3" />{loading ? 'Loading' : `${shown} shown`}</Badge>
            </Card>

            {error && <p className="mb-4 rounded-md border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">{error}</p>}
            {loading && !data && <SkeletonRows />}
            {!loading && !error && data?.results?.length === 0 && (
              <Card className="flex flex-col items-center py-16 text-center">
                <FileText className="h-8 w-8 text-muted-foreground" />
                <h2 className="mt-4 text-lg font-semibold">No documents matched</h2>
                <p className="mt-1 text-sm text-muted-foreground">Try a broader search term, clear a range, or reset the filters.</p>
                <Button variant="outline" className="mt-4" onClick={clearFilters}><RotateCcw className="h-4 w-4" />Clear filters</Button>
              </Card>
            )}
            {data?.results?.length > 0 && (
              <>
                <div className="space-y-3">
                  {data.results.map(doc => <DocumentRow key={doc.id} doc={doc} onSaveToggle={toggleSave} />)}
                </div>
                <Pagination page={page} totalPages={data.total_pages} onChange={setPage} />
              </>
            )}
          </section>
        </div>
      </main>
    </div>
  )
}
