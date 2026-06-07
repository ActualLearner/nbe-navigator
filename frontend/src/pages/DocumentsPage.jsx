import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Bookmark, BookmarkCheck, Bot, CalendarClock, ChevronLeft, ChevronRight, Database, Download, FileText, Filter, RotateCcw, Search, ShieldCheck, SlidersHorizontal, X } from 'lucide-react'
import AppTopbar from '../components/AppTopbar'
import { useAuth } from '../hooks/useAuth'
import { api, getErrorMessage } from '../lib/api'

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
  { label: 'All years', from: '', to: '', recent: '' },
  { label: 'Week', from: '', to: '', recent: 'week' },
  { label: 'Month', from: '', to: '', recent: 'month' },
  { label: 'Quarter', from: '', to: '', recent: 'quarter' },
  { label: '2026', from: '2026', to: '2026', recent: '' },
  { label: '2025+', from: '2025', to: '', recent: '' },
  { label: '2024+', from: '2024', to: '', recent: '' },
]

const FILE_TYPE_OPTIONS = [
  { value: '', label: 'All file types' },
  { value: 'pdf', label: 'PDF' },
  { value: 'docx', label: 'DOCX' },
  { value: 'doc', label: 'DOC' },
  { value: 'xlsx', label: 'XLSX' },
  { value: 'xls', label: 'XLS' },
  { value: 'csv', label: 'CSV' },
  { value: 'zip', label: 'ZIP' },
  { value: 'other', label: 'Other' },
]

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

function fileType(type) {
  return (type || 'file').toUpperCase()
}

function SkeletonRows() {
  return (
    <div className="result-list" aria-label="Loading documents">
      {Array.from({ length: 8 }).map((_, index) => (
        <div key={index} className="card doc-row" style={{ animation: 'pulse 1.4s var(--ease-smooth) infinite' }}>
          <div className="doc-icon" />
          <div className="stack" style={{ gap: 8 }}>
            <div style={{ height: 16, width: '72%', background: 'var(--surface-subtle)', borderRadius: 4 }} />
            <div style={{ height: 12, width: '90%', background: 'var(--surface-subtle)', borderRadius: 4 }} />
            <div style={{ height: 12, width: '54%', background: 'var(--surface-subtle)', borderRadius: 4 }} />
          </div>
        </div>
      ))}
    </div>
  )
}

function Pagination({ page, totalPages, onChange }) {
  if (!totalPages || totalPages <= 1) return null
  return (
    <div className="pagination">
      <button className="btn icon-btn" disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="Previous page"><ChevronLeft size={16} /></button>
      <span className="badge">Page {page} of {totalPages}</span>
      <button className="btn icon-btn" disabled={page >= totalPages} onClick={() => onChange(page + 1)} aria-label="Next page"><ChevronRight size={16} /></button>
    </div>
  )
}

function DocumentRow({ doc, onSaveToggle }) {
  const navigate = useNavigate()
  const title = doc.display_title || doc.title || doc.filename || 'Untitled document'

  function askAbout(event) {
    event.preventDefault()
    event.stopPropagation()
    navigate('/chat', { state: { prompt: `Summarize the NBE document "${title}" and include official source references.` } })
  }

  async function toggleSave(event) {
    event.preventDefault()
    event.stopPropagation()
    onSaveToggle(doc)
  }

  return (
    <article className="card card-hover doc-row">
      <Link className="doc-icon" to={`/documents/${doc.id}`} aria-label={`Open ${title}`}><FileText size={20} /></Link>
      <div className="doc-row-main">
        <div className="cluster doc-badges">
          {doc.category && <span className="badge badge-accent">{doc.category}</span>}
          <span className="badge"><CalendarClock size={14} />{formatDate(doc.publication_date)}</span>
          <span className="badge">{fileType(doc.file_type)}</span>
          {doc.saved_by_current_user && <span className="badge badge-green"><BookmarkCheck size={14} />Saved</span>}
          {doc.embedded ? <span className="badge badge-blue"><Bot size={14} />AI indexed</span> : <span className="badge badge-amber">Pending AI</span>}
        </div>
        <h2 className="doc-title"><Link className="doc-title-link" to={`/documents/${doc.id}`}>{title}</Link></h2>
        {doc.summary ? <p className="doc-summary">{doc.summary}</p> : <p className="doc-summary muted">No generated summary yet. The official file is still available.</p>}
        <p className="helper-text" style={{ marginTop: 8 }}>{doc.source_host || host(doc.source_url)} / {doc.filename || 'download'}</p>
      </div>
      <div className="doc-actions cluster">
        <button className={doc.saved_by_current_user ? 'btn btn-primary' : 'btn'} onClick={toggleSave} aria-label={doc.saved_by_current_user ? 'Remove saved document' : 'Save document'}>
          {doc.saved_by_current_user ? <BookmarkCheck size={16} /> : <Bookmark size={16} />}
          {doc.saved_by_current_user ? 'Saved' : 'Save'}
        </button>
        <button className="btn" onClick={askAbout}><Bot size={16} />Ask</button>
        <a className="btn btn-primary" href={doc.source_url} target="_blank" rel="noopener noreferrer">
          <Download size={16} />Official file
        </a>
      </div>
    </article>
  )
}

export default function DocumentsPage() {
  const { user } = useAuth()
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
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [savingIds, setSavingIds] = useState(new Set())
  const [filtersOpen, setFiltersOpen] = useState(false)
  const debouncedQuery = useDebounce(query, 280)

  const fetchDocuments = useCallback(() => {
    let alive = true
    setLoading(true)
    setError('')
    api.documents.list({
      q: debouncedQuery,
      category,
      sort,
      embedded,
      has_summary: hasSummary,
      saved,
      file_type: fileTypeFilter,
      recent,
      year_from: yearFrom,
      year_to: yearTo,
      page,
      page_size: 24,
    })
      .then(result => { if (alive) setData(result) })
      .catch(err => { if (alive) setError(getErrorMessage(err, 'Could not load documents.')) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [category, debouncedQuery, embedded, fileTypeFilter, hasSummary, page, recent, saved, sort, yearFrom, yearTo])

  useEffect(() => fetchDocuments(), [fetchDocuments])

  useEffect(() => {
    setPage(1)
  }, [category, debouncedQuery, embedded, fileTypeFilter, hasSummary, recent, saved, sort, yearFrom, yearTo])

  useEffect(() => {
    if (!notice) return undefined
    const timer = window.setTimeout(() => setNotice(''), 3200)
    return () => window.clearTimeout(timer)
  }, [notice])

  useEffect(() => {
    const next = new URLSearchParams()
    const values = {
      q: debouncedQuery,
      category,
      sort: sort === '-created_at' ? '' : sort,
      embedded,
      has_summary: hasSummary,
      saved,
      file_type: fileTypeFilter,
      recent,
      year_from: yearFrom,
      year_to: yearTo,
      page: page > 1 ? String(page) : '',
    }
    Object.entries(values).forEach(([key, value]) => { if (value) next.set(key, value) })
    setSearchParams(next, { replace: true })
  }, [category, debouncedQuery, embedded, fileTypeFilter, hasSummary, page, recent, saved, setSearchParams, sort, yearFrom, yearTo])

  const activeFilters = useMemo(() => [debouncedQuery, category, embedded, hasSummary, saved, fileTypeFilter, recent, yearFrom, yearTo].filter(Boolean).length, [category, debouncedQuery, embedded, fileTypeFilter, hasSummary, recent, saved, yearFrom, yearTo])

  function clearFilters() {
    setQuery('')
    setCategory('')
    setSort('-created_at')
    setEmbedded('')
    setHasSummary('')
    setSaved('')
    setFileTypeFilter('')
    setRecent('')
    setYearFrom('')
    setYearTo('')
    setPage(1)
    setNotice('')
  }

  function applyRecent(range) {
    setRecent(range.recent)
    setYearFrom(range.from)
    setYearTo(range.to)
  }

  async function toggleSave(doc) {
    if (savingIds.has(doc.id)) return
    setSavingIds(prev => new Set(prev).add(doc.id))
    setError('')
    setNotice('')
    const nextSaved = !doc.saved_by_current_user
    setData(prev => prev ? {
      ...prev,
      results: prev.results.map(item => item.id === doc.id ? { ...item, saved_by_current_user: nextSaved } : item),
    } : prev)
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
      setNotice(nextSaved ? 'Document saved.' : 'Document removed from saved documents.')
    } catch (err) {
      setData(prev => prev ? {
        ...prev,
        results: prev.results.map(item => item.id === doc.id ? { ...item, saved_by_current_user: doc.saved_by_current_user } : item),
      } : prev)
      setError(getErrorMessage(err, 'Could not update saved document.'))
    } finally {
      setSavingIds(prev => {
        const next = new Set(prev)
        next.delete(doc.id)
        return next
      })
    }
  }

  const stats = data?.document_stats
  const embeddedStats = data?.embedded_stats
  const shown = data?.results?.length || 0

  return (
    <div className="app-page">
      <AppTopbar user={user} />

      <main className="page-grid">
        <section className="workspace-hero">
          <div className="workspace-title-row">
            <div className="stack" style={{ gap: 12 }}>
              <div className="cluster">
                <span className="badge badge-accent"><Database size={14} />Documents</span>
                <span className="badge"><ShieldCheck size={14} />Official-source first</span>
              </div>
              <h1 className="section-title">Search our corpus</h1>
              <p className="section-copy">Find NBE documents by title, source, category, file type, and year.</p>
            </div>
            <div className="metric-row workspace-metrics">
              <div className="metric"><div className="metric-value">{data?.count?.toLocaleString?.() || '...'}</div><div className="metric-label">matching</div></div>
              <div className="metric"><div className="metric-value">{stats?.with_summary?.toLocaleString?.() || '...'}</div><div className="metric-label">with summaries</div></div>
              <div className="metric"><div className="metric-value">{embeddedStats?.indexed?.toLocaleString?.() || '...'}</div><div className="metric-label">AI indexed</div></div>
              <div className="metric"><div className="metric-value">{data?.categories?.length?.toLocaleString?.() || '...'}</div><div className="metric-label">categories</div></div>
            </div>
          </div>
        </section>

        <button
          type="button"
          className="btn filters-toggle"
          aria-expanded={filtersOpen}
          aria-controls="document-filters"
          onClick={() => setFiltersOpen(value => !value)}
        >
          <SlidersHorizontal size={16} />
          {filtersOpen ? 'Hide filters' : 'Show filters'}
          {activeFilters > 0 && <span className="badge badge-accent">{activeFilters}</span>}
        </button>

        <section className="document-layout">
          <aside id="document-filters" className={filtersOpen ? 'surface filter-panel stack filter-panel-open' : 'surface filter-panel stack'} aria-label="Document filters">
            <div className="split">
              <div className="cluster"><Filter size={16} /><strong>Filters</strong></div>
              {activeFilters > 0 && <span className="badge badge-accent">{activeFilters} active</span>}
            </div>

            <label>
              <span className="label">Search</span>
              <span style={{ position: 'relative', display: 'block' }}>
                <Search size={16} style={{ position: 'absolute', left: 12, top: 13, color: 'var(--text-subtle)' }} />
                <input className="input" value={query} onChange={event => setQuery(event.target.value)} placeholder="Title, source, summary..." style={{ paddingLeft: 40, paddingRight: query ? 40 : 12 }} />
                {query && <button className="btn btn-ghost icon-btn" onClick={() => setQuery('')} style={{ position: 'absolute', right: 4, top: 4, width: 34, minWidth: 34, minHeight: 34 }} aria-label="Clear search"><X size={16} /></button>}
              </span>
            </label>

            <div className="filter-section">
              <label>
                <span className="label">Saved</span>
                <select className="select" value={saved} onChange={event => setSaved(event.target.value)}>
                  <option value="">All documents</option>
                  <option value="true">Saved documents</option>
                  <option value="false">Not saved</option>
                </select>
              </label>

              <label>
                <span className="label">Sort</span>
                <select className="select" value={sort} onChange={event => setSort(event.target.value)}>
                  {SORT_OPTIONS.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
                </select>
              </label>
            </div>

            <div className="filter-section">
              <span className="label">Recent ranges</span>
              <div className="cluster">
                {RECENT_RANGES.map(range => (
                  <button key={range.label} className={(recent === range.recent && yearFrom === range.from && yearTo === range.to) ? 'btn btn-primary compact-btn' : 'btn compact-btn'} onClick={() => applyRecent(range)}>
                    {range.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="filter-section">
              <label>
                <span className="label">Category</span>
                <select className="select" value={category} onChange={event => setCategory(event.target.value)}>
                  <option value="">All categories</option>
                  {(data?.categories || []).map(item => <option key={item} value={item}>{item}</option>)}
                </select>
              </label>

              <label>
                <span className="label">File type</span>
                <select className="select" value={fileTypeFilter} onChange={event => setFileTypeFilter(event.target.value)}>
                  {FILE_TYPE_OPTIONS.map(option => <option key={option.value || 'all'} value={option.value}>{option.label}</option>)}
                </select>
              </label>

              <div className="year-grid">
                <label>
                  <span className="label">From</span>
                  <input className="input" type="number" value={yearFrom} onChange={event => { setRecent(''); setYearFrom(event.target.value) }} placeholder={data?.year_range?.min || 'Year'} />
                </label>
                <label>
                  <span className="label">To</span>
                  <input className="input" type="number" value={yearTo} onChange={event => { setRecent(''); setYearTo(event.target.value) }} placeholder={data?.year_range?.max || 'Year'} />
                </label>
              </div>
            </div>

            <div className="filter-section">
              <label>
                <span className="label">AI indexing</span>
                <select className="select" value={embedded} onChange={event => setEmbedded(event.target.value)}>
                  <option value="">All documents</option>
                  <option value="true">AI indexed</option>
                  <option value="false">Pending AI index</option>
                </select>
              </label>

              <label>
                <span className="label">Summary</span>
                <select className="select" value={hasSummary} onChange={event => setHasSummary(event.target.value)}>
                  <option value="">All documents</option>
                  <option value="true">With summary</option>
                  <option value="false">Without summary</option>
                </select>
              </label>

              {stats && (
                <div className="surface surface-muted" style={{ padding: 12 }}>
                  <p className="helper-text">Indexed: {stats.ai_indexed.toLocaleString()} / Pending: {stats.pending_ai_index.toLocaleString()}</p>
                </div>
              )}
            </div>

            <button className="btn" onClick={clearFilters}><RotateCcw size={16} />Reset filters</button>
          </aside>

          <section className="stack">
            <div className="split surface results-header">
              <div>
                <strong>Document results</strong>
                <p className="helper-text">Open metadata, save records, ask about a document, or go straight to the official file.</p>
              </div>
              <span className="badge"><FileText size={14} />{loading ? 'Loading' : `${shown} shown`}</span>
            </div>

            {notice && (
              <div className="alert alert-success notice-alert" role="status">
                <span>{notice}</span>
                <button className="btn btn-ghost icon-btn notice-close" type="button" onClick={() => setNotice('')} aria-label="Dismiss notice"><X size={16} /></button>
              </div>
            )}
            {error && <div className="alert alert-error">{error}</div>}
            {loading && <SkeletonRows />}
            {!loading && !error && data?.results?.length === 0 && (
              <div className="surface empty-state">
                <FileText size={32} color="var(--text-subtle)" />
                <h2 style={{ marginTop: 16 }}>No documents matched</h2>
                <p className="secondary" style={{ marginTop: 8 }}>Try a broader search term, clear a range, or reset the filters.</p>
                <button className="btn" onClick={clearFilters} style={{ marginTop: 16 }}><RotateCcw size={16} />Clear filters</button>
              </div>
            )}
            {!loading && !error && data?.results?.length > 0 && (
              <>
                <div className="result-list">
                  {data.results.map(doc => <DocumentRow doc={doc} key={doc.id} onSaveToggle={toggleSave} />)}
                </div>
                <Pagination page={page} totalPages={data.total_pages} onChange={setPage} />
              </>
            )}
          </section>
        </section>
      </main>
    </div>
  )
}
