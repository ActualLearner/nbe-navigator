import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  ArrowDownToLine, Check, ChevronDown, ChevronLeft, ChevronRight, FileText, Bookmark, RotateCcw, Search,
  SlidersHorizontal, X,
} from 'lucide-react'

import AppTopbar from '../components/AppTopbar'
import Seo from '../components/Seo'
import { useAuth } from '../hooks/useAuth'
import { api, getErrorMessage } from '../lib/api'
import { allDocuments } from '../data/documents'
import { escapeRegExp, formatPublicationLabel, urlHost } from '../lib/format'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from '@/components/ui/select'
import {
  Tooltip, TooltipContent, TooltipProvider, TooltipTrigger,
} from '@/components/ui/tooltip'

import LibraryFreshness from '../components/documents/LibraryFreshness'
import '../components/documents/document-index.css'

const PAGE_SIZE = 24
const SORT_OPTIONS = [
  { value: '-upload_year', label: 'Newest published' },
  { value: 'upload_year', label: 'Oldest published' },
  { value: '-created_at', label: 'Recently added' },
  { value: 'title', label: 'Title A–Z' },
  { value: 'category', label: 'Category' },
]
const BEST_MATCH = { value: 'relevance', label: 'Best match' }
const DEFAULT_SORT = '-upload_year'
const LAW_STATUS_LABELS = { draft: 'Draft', replaced: 'Replaced', amended: 'Amended' }
const RECENT_OPTIONS = [
  { value: 'week', label: 'Last 7 days' },
  { value: 'month', label: 'Last 30 days' },
  { value: 'quarter', label: 'This quarter' },
]

// Snapshot-backed initial results so the prerendered /documents HTML lists real
// documents (newest first). The client refetches live data (filters, per-user
// saved state, category counts) on mount.
const SEED_DATA = {
  results: allDocuments.slice(0, PAGE_SIZE),
  count: allDocuments.length,
  total_pages: Math.max(1, Math.ceil(allDocuments.length / PAGE_SIZE)),
  categories: [...new Set(allDocuments.map((d) => d.category).filter(Boolean))].sort(),
  category_counts: allDocuments.reduce((acc, d) => {
    if (d.category) acc[d.category] = (acc[d.category] || 0) + 1
    return acc
  }, {}),
}

function useDebounce(value, delay) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(timer)
  }, [delay, value])
  return debounced
}


// Query-term highlighting: split on a single capture group so odd indices are
// the matched terms.
function Highlight({ text, query }) {
  const terms = (query || '').trim().split(/\s+/).filter(Boolean).map(escapeRegExp)
  if (!terms.length) return text
  const parts = String(text).split(new RegExp(`(${terms.join('|')})`, 'gi'))
  return parts.map((part, i) => (
    i % 2 === 1
      ? <mark key={i} className="rounded-[3px] bg-accent px-0.5 text-accent-foreground">{part}</mark>
      : part
  ))
}

function Facet({ label, count = undefined, checked, dimmed = false, onToggle }) {
  const disabled = Boolean(dimmed && !checked)
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={checked}
      aria-disabled={disabled}
      disabled={disabled}
      onClick={onToggle}
      className="index-facet"
    >
      <span aria-hidden="true" className={cn('index-checkbox', checked && 'is-checked')}>
        {checked && <Check size={12} strokeWidth={2} />}
      </span>
      <span className="index-facet-label">{label}</span>
      {count !== undefined && <span className="index-facet-count">{count.toLocaleString()}</span>}
    </button>
  )
}

function FilterSection({ label, children, initiallyOpen = false }) {
  return (
    <details className="index-filter-section" open={initiallyOpen}>
      <summary>{label}<ChevronDown size={16} aria-hidden="true" /></summary>
      <div className="index-filter-content">{children}</div>
    </details>
  )
}

function SourceGroupHeading({ name, docCount, expanded, onToggle, controlsId }) {
  return (
    <button type="button" onClick={onToggle} aria-expanded={expanded} aria-controls={controlsId} className="index-category-group">
      <span>{name}</span>
      <span className="index-facet-count">{docCount.toLocaleString()}</span>
      <ChevronDown size={14} className={cn(!expanded && '-rotate-90')} aria-hidden="true" />
    </button>
  )
}

function AppliedChip({ label, onRemove }) {
  return (
    <span className="index-applied-chip">
      <span>{label}</span>
      <button type="button" onClick={onRemove} aria-label={`Remove filter ${label}`}><X size={13} aria-hidden="true" /></button>
    </span>
  )
}

function SkeletonRows() {
  return (
    <div aria-label="Loading documents">
      {Array.from({ length: 6 }).map((_, i) => (
        <div key={i} className="index-skeleton-row">
          <Skeleton className="h-5 w-4/5" />
          <Skeleton className="mt-3 h-3 w-2/3" />
        </div>
      ))}
    </div>
  )
}

function fileTypeLabel(doc) {
  const type = String(doc.file_type || '').toLowerCase()
  const mimeTypes = { 'application/pdf': 'PDF', 'application/msword': 'DOC', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'DOCX', 'application/vnd.ms-excel': 'XLS', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'XLSX', 'text/csv': 'CSV', 'application/zip': 'ZIP' }
  if (mimeTypes[type]) return mimeTypes[type]
  if (type && type !== 'file' && /^[a-z0-9]+$/.test(type)) return type.toUpperCase()
  try {
    const extension = new URL(doc.source_url).pathname.match(/\.([a-z0-9]{1,5})$/i)?.[1]
    return extension ? extension.toUpperCase() : 'File'
  } catch {
    return 'File'
  }
}

function DocumentRow({ doc, query, saving, saveError, onSaveToggle }) {
  const rawTitle = doc.title || doc.filename || 'Untitled document'
  const title = doc.display_title || (/\.(?:pdf|docx?|xlsx?|pptx?|csv|txt|odt|ods|rtf)$/i.test(rawTitle)
    ? rawTitle.replace(/\.[^.]+$/, '').replace(/[-_]+/g, ' ').replace(/\s+/g, ' ').trim()
    : rawTitle)
  const saved = doc.saved_by_current_user
  const fileType = fileTypeLabel(doc)
  const publication = doc.publication_date
    ? formatPublicationLabel(doc.publication_date)
    : doc.upload_year ? `Uploaded ${doc.upload_year}` : 'Publication date unavailable'

  return (
    <article className="publication-row">
      <div className="publication-row-content">
        <h2><Link to={`/documents/${doc.id}`}><Highlight text={title} query={query} /></Link></h2>
        <div className="publication-row-meta">
          <span>{doc.source_name || doc.source_host || urlHost(doc.source_url, 'Official source')}</span>
          {doc.category && <span>{doc.category}</span>}
          <span>{publication}</span>
          {LAW_STATUS_LABELS[doc.status] && <span className="publication-row-status" data-status={doc.status}>{LAW_STATUS_LABELS[doc.status]}</span>}
          {query && doc.found_in_text && <span>Found in the text</span>}
        </div>
        {saveError && <p role="alert" className="publication-row-error">{saveError}</p>}
      </div>
      <div className="publication-row-actions">
        <button
          type="button"
          disabled={saving}
          onClick={() => onSaveToggle(doc)}
          aria-label={saved ? `Remove ${title} from saved documents` : `Save ${title}`}
          aria-pressed={Boolean(saved)}
          className={cn('publication-save', saved && 'is-saved')}
        >
          <Bookmark size={16} className={cn(saved && 'fill-current')} aria-hidden="true" />
        </button>
        <a href={doc.source_url} target="_blank" rel="noopener noreferrer" aria-label={`Open official ${fileType} for ${title}`} className="publication-file">
          <span>{fileType}</span><ArrowDownToLine size={14} aria-hidden="true" />
        </a>
      </div>
    </article>
  )
}

function pageWindow(page, totalPages, span = 5) {
  let start = Math.max(1, page - Math.floor(span / 2))
  const end = Math.min(totalPages, start + span - 1)
  start = Math.max(1, end - span + 1)
  return Array.from({ length: end - start + 1 }, (_, i) => start + i)
}

function DocumentsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const [query, setQuery] = useState(searchParams.get('q') || '')
  const [category, setCategory] = useState(searchParams.get('category') || '')
  const [source, setSource] = useState(searchParams.get('source') || '')
  // Empty until the reader picks one: best match for a search, else newest.
  const [chosenSort, setChosenSort] = useState(searchParams.get('sort') || '')
  const [hasSummary, setHasSummary] = useState(searchParams.get('has_summary') || '')
  const [saved, setSaved] = useState(searchParams.get('saved') || '')
  const [recent, setRecent] = useState(searchParams.get('recent') || '')
  const [yearFrom, setYearFrom] = useState(searchParams.get('year_from') || '')
  const [yearTo, setYearTo] = useState(searchParams.get('year_to') || '')
  const [page, setPage] = useState(Number(searchParams.get('page') || 1))
  const [customOpen, setCustomOpen] = useState(Boolean(searchParams.get('year_from') || searchParams.get('year_to')))
  const [draftFrom, setDraftFrom] = useState(searchParams.get('year_from') || '')
  const [draftTo, setDraftTo] = useState(searchParams.get('year_to') || '')
  const [data, setData] = useState(SEED_DATA)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [savingIds, setSavingIds] = useState(new Set())
  const [saveErrors, setSaveErrors] = useState({})
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [requestVersion, setRequestVersion] = useState(0)
  const debouncedQuery = useDebounce(query, 280)
  const searching = Boolean(debouncedQuery.trim())
  const automaticSort = searching ? BEST_MATCH.value : DEFAULT_SORT
  const sort = chosenSort && (searching || chosenSort !== BEST_MATCH.value) ? chosenSort : automaticSort

  const selectedCategories = useMemo(() => (category ? category.split(',') : []), [category])
  const selectedSources = useMemo(
    () => (source ? source.split(',').filter(Boolean) : []),
    [source]
  )

  // Categories grouped by source (#76): the rail renders one muted header
  // per source and narrows to the selected sources. Flat facets from the
  // index response remain the fallback when this request fails.
  const [sourceGroups, setSourceGroups] = useState([])
  useEffect(() => {
    let alive = true
    api.documents.categoriesGrouped()
      .then(groups => { if (alive) setSourceGroups(Array.isArray(groups) ? groups : []) })
      .catch(err => {
        // Silent fallback here makes the grouped rail look exactly like the
        // pre-#151 flat list — surface the failure so it is diagnosable.
        console.error('Grouped categories fetch failed; using flat facets.', err)
        if (alive) setSourceGroups([])
      })
    return () => { alive = false }
  }, [])

  // Category groups collapse by default so the rail stays scannable when
  // nothing narrows them (~35 categories across 4 sources, #151): only the
  // largest group starts expanded, selected sources always auto-expand.
  const [collapsedGroups, setCollapsedGroups] = useState(null)
  const [categoryQuery, setCategoryQuery] = useState('')
  const totalCategoryCount = useMemo(
    () => sourceGroups.reduce((n, g) => n + g.categories.length, 0),
    [sourceGroups]
  )
  const orderedGroups = useMemo(() => {
    const totalDocs = g => g.categories.reduce((s, c) => s + c.count, 0)
    return [...sourceGroups].sort((a, b) => totalDocs(b) - totalDocs(a))
  }, [sourceGroups])
  const searchingCategories = categoryQuery.trim().length > 0
  const visibleGroups = useMemo(() => {
    const narrowed = orderedGroups.filter(
      group => selectedSources.length === 0 || selectedSources.includes(group.slug)
    )
    const q = categoryQuery.trim().toLowerCase()
    if (!q) return narrowed
    return narrowed
      .map(group => ({
        ...group,
        categories: group.categories.filter(c => c.name.toLowerCase().includes(q)),
      }))
      .filter(group => group.categories.length > 0)
  }, [orderedGroups, selectedSources, categoryQuery])
  useEffect(() => {
    if (orderedGroups.length === 0) return
    setCollapsedGroups(prev => {
      // Initial layout: everything collapsed except the biggest group (and
      // any selected sources). Group reloads preserve manual state.
      const keepOpen = new Set(selectedSources)
      if (prev === null && selectedSources.length === 0) {
        // orderedGroups is sorted by document count desc.
        keepOpen.add(orderedGroups[0].slug)
      }
      const collapsed = orderedGroups
        .map(g => g.slug)
        .filter(slug => {
          if (keepOpen.has(slug)) return false
          if (prev === null) return true
          return prev.has(slug)
        })
      return new Set(collapsed)
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orderedGroups])
  useEffect(() => {
    // Selecting a source auto-expands its group (recognition over recall).
    setCollapsedGroups(prev => {
      if (prev === null || selectedSources.length === 0) return prev
      const next = new Set(prev)
      selectedSources.forEach(slug => next.delete(slug))
      return next
    })
  }, [selectedSources])
  function toggleCategoryGroup(slug) {
    setCollapsedGroups(prev => {
      const next = new Set(prev || [])
      if (next.has(slug)) next.delete(slug)
      else next.add(slug)
      return next
    })
  }

  const fetchDocuments = useCallback(() => {
    let alive = true
    setLoading(true)
    setError('')
    api.documents.list({
      // The API ranks a search by best match when no order is given.
      q: debouncedQuery, category, source, sort: sort === BEST_MATCH.value ? '' : sort, has_summary: hasSummary, saved,
      recent, year_from: yearFrom, year_to: yearTo, page, page_size: PAGE_SIZE,
    })
      .then(result => { if (alive) setData(result) })
      .catch(err => { if (alive) setError(getErrorMessage(err, 'Could not load documents.')) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [category, debouncedQuery, hasSummary, page, recent, saved, sort, source, yearFrom, yearTo])

  useEffect(() => fetchDocuments(), [fetchDocuments, requestVersion])
  useEffect(() => { setPage(1) }, [category, debouncedQuery, hasSummary, recent, saved, sort, source, yearFrom, yearTo])

  useEffect(() => {
    const next = new URLSearchParams()
    const values = {
      q: debouncedQuery, category, source, sort: sort === automaticSort ? '' : sort,
      has_summary: hasSummary, saved, recent,
      year_from: yearFrom, year_to: yearTo, page: page > 1 ? String(page) : '',
    }
    Object.entries(values).forEach(([key, value]) => { if (value) next.set(key, value) })
    setSearchParams(next, { replace: true })
  }, [automaticSort, category, debouncedQuery, hasSummary, page, recent, saved, setSearchParams, sort, source, yearFrom, yearTo])

  const activeFilters = selectedCategories.length
    + [debouncedQuery, recent, yearFrom || yearTo, saved, hasSummary, source].filter(Boolean).length

  function clearFilters() {
    setQuery(''); setCategory(''); setSource(''); setChosenSort(''); setHasSummary(''); setSaved('')
    setRecent(''); setYearFrom(''); setYearTo(''); setDraftFrom(''); setDraftTo('')
    setCustomOpen(false); setPage(1)
  }
  function toggleCategory(name) {
    const next = selectedCategories.includes(name)
      ? selectedCategories.filter(c => c !== name)
      : [...selectedCategories, name]
    setCategory(next.join(','))
  }
  function toggleSource(slug) {
    const next = selectedSources.includes(slug)
      ? selectedSources.filter(s => s !== slug)
      : [...selectedSources, slug]
    setSource(next.join(','))
  }
  function toggleRecent(value) {
    setYearFrom(''); setYearTo('')
    setRecent(recent === value ? '' : value)
  }
  const validYear = value => !value || (/^\d{4}$/.test(value) && Number(value) > 0)
  const rangeError = !validYear(draftFrom.trim()) || !validYear(draftTo.trim())
    ? 'Enter a four-digit year.'
    : draftFrom.trim() && draftTo.trim() && Number(draftFrom) > Number(draftTo)
      ? 'From year must be before or equal to To year.'
      : ''
  const canApplyRange = Boolean((draftFrom.trim() || draftTo.trim()) && !rangeError)

  function applyCustomRange() {
    if (!canApplyRange) return
    setRecent('')
    setYearFrom(draftFrom.trim())
    setYearTo(draftTo.trim())
  }
  function clearYearRange() {
    setYearFrom(''); setYearTo(''); setDraftFrom(''); setDraftTo('')
  }

  async function toggleSave(doc) {
    if (!user) {
      // Saving requires an account — send to auth, returning here afterwards.
      navigate('/auth', { state: { from: '/documents' } })
      return
    }
    if (savingIds.has(doc.id)) return
    setSavingIds(prev => new Set(prev).add(doc.id))
    setSaveErrors(prev => ({ ...prev, [doc.id]: '' }))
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
    } catch (err) {
      setData(prev => prev ? { ...prev, results: prev.results.map(item => item.id === doc.id ? { ...item, saved_by_current_user: doc.saved_by_current_user } : item) } : prev)
      setSaveErrors(prev => ({ ...prev, [doc.id]: getErrorMessage(err, 'Could not update saved document.') }))
    } finally {
      setSavingIds(prev => { const next = new Set(prev); next.delete(doc.id); return next })
    }
  }

  const shown = data?.results?.length || 0
  const count = data?.count || 0
  const totalPages = data?.total_pages || 1
  const rangeFrom = shown ? (page - 1) * PAGE_SIZE + 1 : 0
  const rangeTo = (page - 1) * PAGE_SIZE + shown
  const categoryCounts = data?.category_counts || {}
  const sourceOptions = data?.sources || []
  const sourceNameBySlug = Object.fromEntries(
    sourceOptions.map(option => [option.slug, option.name])
  )

  const yearRangeLabel = yearFrom && yearTo
    ? (yearFrom === yearTo ? yearFrom : `${yearFrom}–${yearTo}`)
    : yearFrom ? `Since ${yearFrom}` : yearTo ? `Until ${yearTo}` : ''

  const exampleQuestion = debouncedQuery
    ? `What do these documents say about ${debouncedQuery.trim()}?`
    : selectedCategories.length
      ? `What changed recently in ${selectedCategories.join(' and ').toLowerCase()}?`
      : 'What are the key requirements across these documents?'

  function renderFilters(prefix) {
    return (
      <div className="index-filters">
        <div className="index-filters-heading">
          <h2>Refine results</h2>
          {activeFilters > 0 && <button type="button" onClick={clearFilters}>Reset all</button>}
        </div>
        <FilterSection label="Institution" initiallyOpen>
          <div role="group" aria-label="Filter by source">
            {sourceOptions.map(option => (
              <Facet key={option.slug} label={option.name} count={option.count} checked={selectedSources.includes(option.slug)} dimmed={option.count === 0} onToggle={() => toggleSource(option.slug)} />
            ))}
            {sourceOptions.length === 0 && <p className="index-filter-help">All institutions</p>}
          </div>
        </FilterSection>

        <FilterSection label="Category" initiallyOpen>
          {sourceGroups.length > 0 ? (
            <>
              {totalCategoryCount > 12 && (
                <label className="index-category-search">
                  <span className="sr-only">Filter categories</span>
                  <Search size={14} aria-hidden="true" />
                  <Input type="search" value={categoryQuery} onChange={e => setCategoryQuery(e.target.value)} placeholder="Find a category" aria-label="Filter categories" />
                </label>
              )}
              {visibleGroups.map(group => {
                const holdsCheckedCategory = group.categories.some(c => selectedCategories.includes(c.name))
                const expanded = searchingCategories || holdsCheckedCategory || !collapsedGroups?.has(group.slug)
                const bodyId = `${prefix}-category-group-${group.slug}`
                return (
                  <div key={group.slug}>
                    <SourceGroupHeading name={group.name} docCount={group.categories.reduce((s, c) => s + c.count, 0)} expanded={expanded} onToggle={() => toggleCategoryGroup(group.slug)} controlsId={bodyId} />
                    {expanded && (
                      <div id={bodyId} role="region" aria-label={`${group.name} categories`} className="index-category-options">
                        {group.categories.map(cat => (
                          <Facet key={`${group.slug}:${cat.name}`} label={cat.name} count={cat.count} checked={selectedCategories.includes(cat.name)} dimmed={(categoryCounts[cat.name] ?? cat.count) === 0} onToggle={() => toggleCategory(cat.name)} />
                        ))}
                      </div>
                    )}
                  </div>
                )
              })}
              {searchingCategories && visibleGroups.length === 0 && <p className="index-filter-help">No matching categories.</p>}
            </>
          ) : (
            <div className="index-category-options">
              {(data?.categories || []).map(name => (
                <Facet key={name} label={name} count={categoryCounts[name] ?? 0} checked={selectedCategories.includes(name)} dimmed={(categoryCounts[name] ?? 0) === 0} onToggle={() => toggleCategory(name)} />
              ))}
            </div>
          )}
        </FilterSection>

        <FilterSection label="Published" initiallyOpen={Boolean(recent || yearFrom || yearTo)}>
          <div role="group" aria-label="Filter by publication date">
            {RECENT_OPTIONS.map(option => <Facet key={option.value} label={option.label} checked={recent === option.value} onToggle={() => toggleRecent(option.value)} />)}
          </div>
          <button type="button" className="index-custom-toggle" onClick={() => setCustomOpen(open => !open)} aria-expanded={customOpen} aria-controls={`${prefix}-year-range`}>Choose years<ChevronDown size={14} aria-hidden="true" /></button>
          {customOpen && (
            <div id={`${prefix}-year-range`} className="index-year-range">
              <div className="index-year-fields">
                <label>From year<Input type="text" inputMode="numeric" maxLength={4} value={draftFrom} onChange={e => setDraftFrom(e.target.value)} placeholder="e.g. 2020" aria-invalid={Boolean(rangeError)} aria-describedby={rangeError ? `${prefix}-range-error` : undefined} /></label>
                <label>To year<Input type="text" inputMode="numeric" maxLength={4} value={draftTo} onChange={e => setDraftTo(e.target.value)} placeholder="e.g. 2026" aria-invalid={Boolean(rangeError)} aria-describedby={rangeError ? `${prefix}-range-error` : undefined} /></label>
              </div>
              {rangeError && <p id={`${prefix}-range-error`} role="alert" className="index-range-error">{rangeError}</p>}
              <Button size="sm" variant="secondary" onClick={applyCustomRange} disabled={!canApplyRange}>Apply years</Button>
            </div>
          )}
        </FilterSection>

        <FilterSection label="Availability" initiallyOpen={Boolean(saved || hasSummary)}>
          {user ? <Facet label="Saved by me" checked={saved === 'true'} onToggle={() => setSaved(saved === 'true' ? '' : 'true')} /> : (
            <TooltipProvider delayDuration={200}><Tooltip><TooltipTrigger asChild><div><Facet label="Saved by me" checked={false} onToggle={() => navigate('/auth', { state: { from: '/documents' } })} /></div></TooltipTrigger><TooltipContent side="right">Sign in to filter your saved documents</TooltipContent></Tooltip></TooltipProvider>
          )}
          <Facet label="Has summary" checked={hasSummary === 'true'} onToggle={() => setHasSummary(hasSummary === 'true' ? '' : 'true')} />
        </FilterSection>
      </div>
    )
  }

  return (
    <div className="grain flex h-dvh flex-col overflow-hidden bg-background">
      <Seo
        title="Documents · Birr AI"
        description="Browse and search the public National Bank of Ethiopia document corpus — directives, proclamations, regulations and notices — with direct links to the official source files."
        path="/documents"
      />
      <AppTopbar user={user} />

      <div className="min-h-0 flex-1 overflow-y-auto">
        <main className="document-index">
          <header className="index-page-heading">
            <div>
              <h1>Document index</h1>
              <p>Explore publications from Ethiopia’s financial institutions.</p>
              <LibraryFreshness className="mt-1" />
            </div>

          </header>

          <div className="index-workspace">
            <aside className="index-desktop-filters" aria-label="Document filters">{renderFilters('desktop')}</aside>
            <section className="index-results" aria-label="Document results">
            <div className="index-search">
              <label htmlFor="document-search" className="sr-only">Search documents</label>
              <div>
                <Search size={18} aria-hidden="true" />
                <Input id="document-search" type="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Search documents…" aria-label="Search documents" />
                {query && <button type="button" onClick={() => setQuery('')} aria-label="Clear search"><X size={16} aria-hidden="true" /></button>}
              </div>
            </div>
              <div className="index-results-band">
                <div className="index-results-topline">
                  <h2>{count.toLocaleString()} <span>{count === 1 ? 'document' : 'documents'}</span></h2>
                  <Sheet open={filtersOpen} onOpenChange={setFiltersOpen}>
                    <SheetTrigger asChild><Button variant="secondary" size="sm" className="index-mobile-filters"><SlidersHorizontal size={15} aria-hidden="true" />Filters{activeFilters > 0 && <span className="index-filter-count">{activeFilters}</span>}</Button></SheetTrigger>
                    <SheetContent side="left" className="w-[min(340px,90vw)] overflow-y-auto">
                      <SheetHeader className="mb-5"><SheetTitle>Filter documents</SheetTitle></SheetHeader>
                      {renderFilters('mobile')}
                      <Button className="mt-6 w-full" onClick={() => setFiltersOpen(false)}>Show results</Button>
                    </SheetContent>
                  </Sheet>
                  <div className="index-sort"><label htmlFor="document-sort">Sort by</label><Select value={sort} onValueChange={value => setChosenSort(value === automaticSort ? '' : value)}><SelectTrigger id="document-sort" aria-label="Sort documents"><SelectValue /></SelectTrigger><SelectContent>{(searching ? [BEST_MATCH, ...SORT_OPTIONS] : SORT_OPTIONS).map(o => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}</SelectContent></Select></div>
                </div>
                <p role="status" aria-live="polite" aria-atomic="true" className="sr-only">{loading ? 'Updating documents…' : error ? 'Documents could not be updated.' : `${count.toLocaleString()} ${count === 1 ? 'document' : 'documents'} found${debouncedQuery ? ` for “${debouncedQuery}”` : ''}.`}</p>
                {activeFilters > 0 && (
                  <div className="index-applied-filters" aria-label="Applied filters">
                    {debouncedQuery && <AppliedChip label={`“${debouncedQuery}”`} onRemove={() => setQuery('')} />}
                    {selectedSources.map(slug => <AppliedChip key={slug} label={sourceNameBySlug[slug] || slug} onRemove={() => toggleSource(slug)} />)}
                    {selectedCategories.map(name => <AppliedChip key={name} label={name} onRemove={() => toggleCategory(name)} />)}
                    {recent && <AppliedChip label={RECENT_OPTIONS.find(o => o.value === recent)?.label || recent} onRemove={() => setRecent('')} />}
                    {yearRangeLabel && <AppliedChip label={yearRangeLabel} onRemove={clearYearRange} />}
                    {saved === 'true' && <AppliedChip label="Saved by me" onRemove={() => setSaved('')} />}
                    {hasSummary === 'true' && <AppliedChip label="Has summary" onRemove={() => setHasSummary('')} />}
                    <button type="button" className="index-clear-filters" onClick={clearFilters}>Clear filters</button>
                  </div>
                )}
              </div>

              {error && <div role="alert" className="index-error"><p>{error}</p><Button size="sm" variant="secondary" onClick={() => setRequestVersion(v => v + 1)}>Try again</Button></div>}
              {loading && !shown && <SkeletonRows />}
              {!loading && !error && shown === 0 && (
                <div className="index-empty"><FileText size={28} strokeWidth={1.3} aria-hidden="true" /><h2>{debouncedQuery ? `No documents found for “${debouncedQuery}”` : 'No documents matched'}</h2><p>Try fewer words or remove a filter to see more publications.</p><Button onClick={clearFilters}><RotateCcw size={16} aria-hidden="true" />Clear filters</Button></div>
              )}
              {shown > 0 && (
                <>
                  <div className={cn('index-publications', loading && 'is-updating')} aria-busy={loading}>
                    {data.results.map(doc => <DocumentRow key={doc.id} doc={doc} query={debouncedQuery} saving={savingIds.has(doc.id)} saveError={saveErrors[doc.id]} onSaveToggle={toggleSave} />)}
                  </div>
                  <footer className="index-results-footer">
                    <span>Showing {rangeFrom.toLocaleString()}–{rangeTo.toLocaleString()} of {count.toLocaleString()}</span>
                    <nav aria-label="Document pages">
                      <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page"><ChevronLeft size={16} aria-hidden="true" /></button>
                      {pageWindow(page, totalPages).map(p => <button key={p} type="button" onClick={() => setPage(p)} aria-label={`Page ${p}`} aria-current={p === page ? 'page' : undefined}>{p}</button>)}
                      <button type="button" disabled={page >= totalPages} onClick={() => setPage(page + 1)} aria-label="Next page"><ChevronRight size={16} aria-hidden="true" /></button>
                    </nav>
                  </footer>
                  {user && activeFilters > 0 && <button type="button" className="index-ask" onClick={() => navigate('/chat', { state: { prompt: exampleQuestion } })}>Ask Birr AI about these results →</button>}
                </>
              )}
            </section>
          </div>
        </main>
      </div>
    </div>
  )
}

export { DocumentsPage as Component }
export default DocumentsPage
