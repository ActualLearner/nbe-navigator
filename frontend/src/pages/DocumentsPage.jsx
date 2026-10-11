import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  Check, ChevronDown, ChevronLeft, ChevronRight, FileText, Heart, RotateCcw, Search,
  SlidersHorizontal, X,
} from 'lucide-react'
import { toast } from '@/hooks/useToast'

import AppTopbar from '../components/AppTopbar'
import Seo from '../components/Seo'
import BrandMark from '../components/brand/BrandMark'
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

const PAGE_SIZE = 24
const SORT_OPTIONS = [
  { value: '-upload_year', label: 'Newest published' },
  { value: 'upload_year', label: 'Oldest published' },
  { value: '-created_at', label: 'Recently added' },
  { value: 'title', label: 'Title A–Z' },
  { value: 'category', label: 'Category' },
]
const DEFAULT_SORT = '-upload_year'
const RECENT_OPTIONS = [
  { value: 'week', label: 'Last 7 days' },
  { value: 'month', label: 'Last 30 days' },
  { value: 'quarter', label: 'This quarter' },
]
const NEW_WINDOW_MS = 14 * 24 * 60 * 60 * 1000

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

function Facet({ label, count, checked, dimmed, onToggle }) {
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={checked}
      onClick={onToggle}
      className={cn(
        'group flex w-full items-center gap-2.5 py-[5px] text-left text-[13.5px] leading-tight text-foreground',
        checked && 'font-medium',
        dimmed && !checked && 'text-muted-foreground'
      )}
    >
      <span
        aria-hidden="true"
        className={cn(
          'grid h-4 w-4 shrink-0 place-items-center rounded-[5px] border-[1.5px] transition-colors',
          checked
            ? 'border-primary bg-primary text-primary-foreground'
            : 'border-border bg-card group-hover:border-primary'
        )}
      >
        {checked && <Check className="h-3 w-3" strokeWidth={3} />}
      </span>
      <span className="min-w-0 truncate">{label}</span>
      {count !== undefined && (
        <span className={cn('ml-auto pl-2 font-mono text-[11.5px] text-muted-foreground', dimmed && 'opacity-60')}>
          {count.toLocaleString()}
        </span>
      )}
    </button>
  )
}

function RailHeading({ children }) {
  return <h5 className="mb-2 mt-[18px] text-[12.5px] font-medium">{children}</h5>
}

// Checkbox-style row for the Source facet (multi-select, #76).
function SourceOption({ label, count, checked, onToggle }) {
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={checked}
      onClick={onToggle}
      className={cn(
        'group flex w-full items-center gap-2.5 py-[5px] text-left text-[13.5px] leading-tight text-foreground',
        checked && 'font-medium'
      )}
    >
      <span
        aria-hidden="true"
        className={cn(
          'grid h-4 w-4 shrink-0 place-items-center rounded-[5px] border-[1.5px] transition-colors',
          checked
            ? 'border-primary bg-primary text-primary-foreground'
            : 'border-border bg-card group-hover:border-primary'
        )}
      >
        {checked && <Check className="h-3 w-3" strokeWidth={3} />}
      </span>
      <span className="min-w-0 truncate">{label}</span>
      {count !== undefined && (
        <span className="ml-auto pl-2 font-mono text-[11.5px] text-muted-foreground">
          {count.toLocaleString()}
        </span>
      )}
    </button>
  )
}

// Collapsible source-group header for grouped categories (#151). Full-strength
// muted token (no opacity) keeps the label above WCAG text contrast.
function SourceGroupHeading({ name, docCount, expanded, onToggle, controlsId }) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={expanded}
      aria-controls={controlsId}
      className="mt-3 flex w-full items-center gap-1.5 text-left"
    >
      <ChevronDown
        aria-hidden="true"
        className={cn(
          'h-3.5 w-3.5 shrink-0 text-muted-foreground transition-transform',
          !expanded && '-rotate-90'
        )}
      />
      <span className="min-w-0 truncate font-mono text-[11.5px] font-medium uppercase tracking-[0.1em] text-muted-foreground">
        {name}
      </span>
      <span
        className="ml-auto shrink-0 pl-2 font-mono text-[11px] tabular-nums text-muted-foreground"
        title={`${docCount.toLocaleString()} categorised documents`}
      >
        {docCount.toLocaleString()}
      </span>
    </button>
  )
}

function AppliedChip({ label, onRemove }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-transparent bg-accent py-1 pl-2.5 pr-1.5 font-mono text-[11px] font-medium text-primary">
      {label}
      <button type="button" onClick={onRemove} aria-label={`Remove filter ${label}`} className="opacity-70 transition-opacity hover:opacity-100">
        <X className="h-3 w-3" />
      </button>
    </span>
  )
}

function SkeletonRows() {
  return (
    <div className="overflow-hidden rounded-xl border bg-card" aria-label="Loading documents">
      {Array.from({ length: 8 }).map((_, i) => (
        <div key={i} className="flex items-center gap-4 border-t px-4 py-4 first:border-t-0">
          <div className="min-w-0 flex-1 space-y-2">
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-3 w-1/3" />
          </div>
          <Skeleton className="hidden h-6 w-24 md:block" />
          <Skeleton className="hidden h-4 w-16 md:block" />
          <Skeleton className="h-8 w-24" />
        </div>
      ))}
    </div>
  )
}

function DocumentRow({ doc, query, selectedCategories, saving, onSaveToggle }) {
  const navigate = useNavigate()
  const title = doc.display_title || doc.title || doc.filename || 'Untitled document'
  const isNew = doc.created_at && Date.now() - new Date(doc.created_at).getTime() < NEW_WINDOW_MS
  const categoryActive = doc.category && selectedCategories.includes(doc.category)
  const saved = doc.saved_by_current_user

  function open() { navigate(`/documents/${doc.id}`) }

  return (
    <div
      role="link"
      tabIndex={0}
      aria-label={`Open ${title}`}
      onClick={open}
      onKeyDown={(e) => { if (e.key === 'Enter') open() }}
      className="cursor-pointer border-t px-4 py-3.5 transition-colors first:border-t-0 hover:bg-muted/50 md:grid md:grid-cols-[minmax(0,1fr)_150px_96px_110px] md:items-center md:gap-x-3.5"
    >
      {/* Mobile layout */}
      <div className="md:hidden">
        <div className="flex items-start justify-between gap-2">
          <h2 className="min-w-0 flex-1 text-sm font-medium leading-[1.4]">
            <Highlight text={title} query={query} />
          </h2>
          <button
            type="button"
            disabled={saving}
            onClick={(e) => { e.stopPropagation(); onSaveToggle(doc) }}
            aria-label={saved ? `Remove ${title} from saved documents` : `Save ${title}`}
            aria-pressed={Boolean(saved)}
            className={cn(
              'mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-md transition-colors disabled:opacity-50',
              saved ? 'text-verdigris' : 'text-muted-foreground hover:text-verdigris'
            )}
          >
            <Heart className={cn('h-3.5 w-3.5', saved && 'fill-current')} />
          </button>
        </div>
        <div className="mt-1.5 flex items-center justify-between gap-2">
          <div className="flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-1 font-mono text-[11px] text-muted-foreground">
            {isNew && (
              <span className="rounded-[5px] bg-accent px-1.5 py-[2px] text-[9px] font-medium uppercase tracking-[0.08em] text-primary">
                New
              </span>
            )}
            {doc.category && (
              <span
                className={cn(
                  'rounded-[5px] border px-1.5 py-[2px] text-[10px] font-medium',
                  categoryActive
                    ? 'border-transparent bg-accent text-primary'
                    : 'border-border bg-muted/60 text-foreground'
                )}
              >
                {doc.category}
              </span>
            )}
            <span>{formatPublicationLabel(doc.publication_date, { fallbackYear: doc.upload_year })}</span>
          </div>
          <a
            href={doc.source_url}
            target="_blank"
            rel="noopener noreferrer"
            onClick={(e) => e.stopPropagation()}
            className="shrink-0 font-mono text-[11px] font-medium text-primary hover:underline"
          >
            PDF ↓
          </a>
        </div>
      </div>

      {/* Desktop layout — hidden on mobile */}
      <div className="hidden min-w-0 md:block">
        <h2 className="text-sm font-medium leading-[1.4]">
          <Highlight text={title} query={query} />
        </h2>
        <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 font-mono text-[11.5px] text-muted-foreground">
          {isNew && (
            <span className="rounded-[5px] bg-accent px-1.5 py-[3px] text-[9.5px] font-medium uppercase tracking-[0.08em] text-primary">
              New
            </span>
          )}
          <span>{doc.source_name || doc.source_host || urlHost(doc.source_url)}</span>
        </div>
      </div>
      <div className="hidden min-w-0 md:block">
        {doc.category && (
          <span
            title={doc.category}
            className={cn(
              'inline-block max-w-full truncate whitespace-nowrap rounded-[7px] border px-2 py-[5px] font-mono text-[11px] font-medium',
              categoryActive
                ? 'border-transparent bg-accent text-primary'
                : 'border-border bg-muted/60 text-foreground'
            )}
          >
            {doc.category}
          </span>
        )}
      </div>
      <div className="hidden font-mono text-xs text-muted-foreground md:block">
        {formatPublicationLabel(doc.publication_date, { fallbackYear: doc.upload_year })}
      </div>
      <div className="hidden items-center justify-end gap-1.5 md:flex">
        <button
          type="button"
          disabled={saving}
          onClick={(e) => { e.stopPropagation(); onSaveToggle(doc) }}
          aria-label={saved ? `Remove ${title} from saved documents` : `Save ${title}`}
          aria-pressed={Boolean(saved)}
          className={cn(
            'grid h-8 w-8 shrink-0 place-items-center rounded-md transition-colors disabled:opacity-50',
            saved ? 'text-verdigris' : 'text-muted-foreground hover:text-verdigris'
          )}
        >
          <Heart className={cn('h-4 w-4', saved && 'fill-current')} />
        </button>
        <a
          href={doc.source_url}
          target="_blank"
          rel="noopener noreferrer"
          onClick={(e) => e.stopPropagation()}
          className="whitespace-nowrap rounded-lg border px-2.5 py-[7px] text-xs font-medium text-primary transition-colors hover:border-primary"
        >
          Download ↓
        </a>
      </div>
    </div>
  )
}

function pageWindow(page, totalPages, span = 5) {
  let start = Math.max(1, page - Math.floor(span / 2))
  const end = Math.min(totalPages, start + span - 1)
  start = Math.max(1, end - span + 1)
  return Array.from({ length: end - start + 1 }, (_, i) => start + i)
}

export default function DocumentsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const [query, setQuery] = useState(searchParams.get('q') || '')
  const [category, setCategory] = useState(searchParams.get('category') || '')
  const [source, setSource] = useState(searchParams.get('source') || '')
  const [sort, setSort] = useState(searchParams.get('sort') || DEFAULT_SORT)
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
  const [filtersOpen, setFiltersOpen] = useState(false)
  const debouncedQuery = useDebounce(query, 280)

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
      .catch(error => {
        // Silent fallback here makes the grouped rail look exactly like the
        // pre-#151 flat list — surface the failure so it is diagnosable.
        console.error('Grouped categories fetch failed; using flat facets.', error)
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
      q: debouncedQuery, category, source, sort, has_summary: hasSummary, saved,
      recent, year_from: yearFrom, year_to: yearTo, page, page_size: PAGE_SIZE,
    })
      .then(result => { if (alive) setData(result) })
      .catch(err => { if (alive) setError(getErrorMessage(err, 'Could not load documents.')) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [category, debouncedQuery, hasSummary, page, recent, saved, sort, source, yearFrom, yearTo])

  useEffect(() => fetchDocuments(), [fetchDocuments])
  useEffect(() => { setPage(1) }, [category, debouncedQuery, hasSummary, recent, saved, sort, source, yearFrom, yearTo])

  useEffect(() => {
    const next = new URLSearchParams()
    const values = {
      q: debouncedQuery, category, source, sort: sort === DEFAULT_SORT ? '' : sort,
      has_summary: hasSummary, saved, recent,
      year_from: yearFrom, year_to: yearTo, page: page > 1 ? String(page) : '',
    }
    Object.entries(values).forEach(([key, value]) => { if (value) next.set(key, value) })
    setSearchParams(next, { replace: true })
  }, [category, debouncedQuery, hasSummary, page, recent, saved, setSearchParams, sort, source, yearFrom, yearTo])

  const activeFilters = selectedCategories.length
    + [debouncedQuery, recent, yearFrom || yearTo, saved, hasSummary, source].filter(Boolean).length

  function clearFilters() {
    setQuery(''); setCategory(''); setSource(''); setSort(DEFAULT_SORT); setHasSummary(''); setSaved('')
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
  function applyCustomRange() {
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

  const shown = data?.results?.length || 0
  const count = data?.count || 0
  const totalPages = data?.total_pages || 1
  const rangeFrom = shown ? (page - 1) * PAGE_SIZE + 1 : 0
  const rangeTo = (page - 1) * PAGE_SIZE + shown
  const categoryCounts = data?.category_counts || {}
  const sourceOptions = data?.sources || []
  const totalSourceCount = sourceOptions.reduce((sum, s) => sum + s.count, 0)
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

  const railBody = (
    <div>
      <div className="flex items-baseline justify-between">
        <span className="font-mono text-[11px] font-medium uppercase tracking-[0.1em] text-muted-foreground">Filters</span>
        {/* Always rendered so the rail header never changes height. */}
        <button
          type="button"
          onClick={clearFilters}
          className={cn(
            'text-xs font-medium text-muted-foreground transition-opacity hover:text-primary',
            activeFilters > 0 ? 'opacity-100' : 'pointer-events-none opacity-0'
          )}
          aria-hidden={activeFilters === 0}
          tabIndex={activeFilters > 0 ? 0 : -1}
        >
          Reset all
        </button>
      </div>

      <RailHeading>Source</RailHeading>
      {/* Multi-select (#76): counts come from the API's sources facet, which
          is computed excluding the source filter itself so toggling never
          hides other options. */}
      <div role="group" aria-label="Filter by source">
        {sourceOptions.length > 0 && (
          <SourceOption
            label="All Sources"
            count={totalSourceCount}
            checked={selectedSources.length === 0}
            onToggle={() => setSource('')}
          />
        )}
        {sourceOptions.map(option => (
          <SourceOption
            key={option.slug}
            label={option.name}
            count={option.count}
            checked={selectedSources.includes(option.slug)}
            onToggle={() => toggleSource(option.slug)}
          />
        ))}
      </div>

      <div className="mt-[18px] h-px bg-border" />
      <RailHeading>Category</RailHeading>
      {sourceGroups.length > 0 ? (
        // Grouped under collapsible source headers (#151): with nothing
        // selected only the largest group starts expanded, so ~35 categories
        // across 4 sources don't overwhelm the rail (Hick's Law). Selecting
        // a source auto-expands its group; headers stay toggleable. A filter
        // input appears only when the unselected rail is genuinely long.
        <>
          {totalCategoryCount > 12 && (
            <div className="relative mt-1">
              <Search
                aria-hidden="true"
                className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground"
              />
              <Input
                type="search"
                value={categoryQuery}
                onChange={e => setCategoryQuery(e.target.value)}
                placeholder="Filter categories…"
                aria-label="Filter categories"
                className="h-8 pl-8 text-[13px]"
              />
            </div>
          )}
          {visibleGroups.map(group => {
            // Force-expand when searching (all matches visible) or when the
            // group holds a checked category — a checked facet must never
            // be hidden by a collapse (recognition over recall).
            const holdsCheckedCategory = group.categories.some(c =>
              selectedCategories.includes(c.name)
            )
            const expanded =
              searchingCategories ||
              holdsCheckedCategory ||
              !collapsedGroups?.has(group.slug)
            const bodyId = `category-group-${group.slug}`
            const groupDocTotal = group.categories.reduce((s, c) => s + c.count, 0)
            return (
              <div key={group.slug}>
                <SourceGroupHeading
                  name={group.name}
                  docCount={groupDocTotal}
                  expanded={expanded}
                  onToggle={() => toggleCategoryGroup(group.slug)}
                  controlsId={bodyId}
                />
                {expanded && (
                  <div
                    id={bodyId}
                    role="region"
                    aria-label={`${group.name} categories`}
                    className="max-h-[220px] overflow-y-auto"
                  >
                    {group.categories.map(cat => (
                      <Facet
                        key={`${group.slug}:${cat.name}`}
                        label={cat.name}
                        count={cat.count}
                        checked={selectedCategories.includes(cat.name)}
                        dimmed={(categoryCounts[cat.name] ?? cat.count) === 0}
                        onToggle={() => toggleCategory(cat.name)}
                      />
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </>
      ) : (
        // Fallback: flat facets from the index response (grouped request
        // failed or is still loading).
        <div className="max-h-[300px] overflow-y-auto">
          {(data?.categories || []).map(name => {
            const facetCount = categoryCounts[name] ?? 0
            return (
              <Facet
                key={name}
                label={name}
                count={facetCount}
                checked={selectedCategories.includes(name)}
                dimmed={facetCount === 0}
                onToggle={() => toggleCategory(name)}
              />
            )
          })}
        </div>
      )}

      <div className="mt-[18px] h-px bg-border" />
      <RailHeading>Published</RailHeading>
      <div>
        {RECENT_OPTIONS.map(option => (
          <Facet
            key={option.value}
            label={option.label}
            checked={recent === option.value}
            onToggle={() => toggleRecent(option.value)}
          />
        ))}
        <Facet
          label="Custom range…"
          checked={Boolean(yearFrom || yearTo)}
          onToggle={() => setCustomOpen(open => !open)}
        />
        {customOpen && (
          <div className="mt-1.5 space-y-2 rounded-lg border bg-card p-2.5">
            <div className="grid grid-cols-2 gap-2">
              <Input
                type="number"
                inputMode="numeric"
                aria-label="From year"
                value={draftFrom}
                onChange={e => setDraftFrom(e.target.value)}
                placeholder={String(data?.year_range?.min || 'From')}
                className="h-8 font-mono text-xs"
              />
              <Input
                type="number"
                inputMode="numeric"
                aria-label="To year"
                value={draftTo}
                onChange={e => setDraftTo(e.target.value)}
                placeholder={String(data?.year_range?.max || 'To')}
                className="h-8 font-mono text-xs"
              />
            </div>
            <Button size="sm" variant="outline" className="h-7 w-full text-xs" onClick={applyCustomRange}>
              Apply
            </Button>
          </div>
        )}
      </div>

      <div className="mt-[18px] h-px bg-border" />
      <RailHeading>Only show</RailHeading>
      <div>
        {user ? (
          <Facet
            label="Saved by me"
            checked={saved === 'true'}
            onToggle={() => setSaved(saved === 'true' ? '' : 'true')}
          />
        ) : (
          <TooltipProvider delayDuration={200}>
            <Tooltip>
              <TooltipTrigger asChild>
                <div>
                  <Facet
                    label="Saved by me"
                    checked={false}
                    dimmed
                    onToggle={() => navigate('/auth', { state: { from: '/documents' } })}
                  />
                </div>
              </TooltipTrigger>
              <TooltipContent side="right">Sign in to filter your saved documents</TooltipContent>
            </Tooltip>
          </TooltipProvider>
        )}
        <Facet
          label="Has summary"
          checked={hasSummary === 'true'}
          onToggle={() => setHasSummary(hasSummary === 'true' ? '' : 'true')}
        />
      </div>
    </div>
  )

  return (
    <div className="grain flex h-dvh flex-col overflow-hidden bg-background">
      <Seo
        title="Documents · Birr AI"
        description="Browse and search the public National Bank of Ethiopia document corpus — directives, proclamations, regulations and notices — with direct links to the official source files."
        path="/documents"
      />
      <AppTopbar user={user} />

      {/* Two independent scroll areas below the navbar: the rail and the list
          each own a scrollbar, so scrolling one never moves the other and no
          whole-page scrollbar exists. */}
      <div className="flex min-h-0 flex-1">
        <aside className="hidden w-[240px] shrink-0 overflow-y-auto border-r border-border md:block">
          <div className="pl-6 pr-4 pt-8">{railBody}</div>
        </aside>

        <main className="min-w-0 flex-1 overflow-y-auto">
          <div className="mx-auto max-w-[1180px] px-4 pb-20 pt-8 sm:px-6">
            <section className="min-w-0">
              <div className="mb-4 flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h1 className="font-display text-[26px]">Documents</h1>
                  <p className="mt-1 text-[13px] text-muted-foreground">
                    {allDocuments.length.toLocaleString()} files from official NBE sources
                  </p>
                </div>
                {/* Mobile filter trigger — compact, inline with heading */}
                <Sheet open={filtersOpen} onOpenChange={setFiltersOpen}>
                  <SheetTrigger asChild>
                    <Button variant="outline" size="sm" className="mt-1 shrink-0 md:hidden">
                      <SlidersHorizontal className="h-3.5 w-3.5" />
                      <span className="ml-1.5">Filters</span>
                      {activeFilters > 0 && (
                        <span className="ml-1.5 flex h-4 w-4 items-center justify-center rounded-full bg-primary text-[10px] font-semibold text-primary-foreground">
                          {activeFilters}
                        </span>
                      )}
                    </Button>
                  </SheetTrigger>
                  <SheetContent side="left" className="w-[300px] overflow-y-auto">
                    <SheetHeader className="mb-2"><SheetTitle>Filters</SheetTitle></SheetHeader>
                    {railBody}
                  </SheetContent>
                </Sheet>
              </div>

              <div className="mb-3 flex gap-2.5">
                <div className="relative flex-1">
                  <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                  <Input
                    value={query}
                    onChange={e => setQuery(e.target.value)}
                    placeholder="Search titles, sources, summaries…"
                    aria-label="Search documents"
                    className="pl-9 pr-9"
                  />
                  {query && (
                    <button
                      type="button"
                      onClick={() => setQuery('')}
                      aria-label="Clear search"
                      className="absolute right-1 top-1/2 grid h-7 w-7 -translate-y-1/2 place-items-center rounded text-muted-foreground hover:text-foreground"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  )}
                </div>
                <Select value={sort} onValueChange={setSort}>
                  <SelectTrigger className="w-[176px] shrink-0" aria-label="Sort documents">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {SORT_OPTIONS.map(o => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>

              {/* min-height keeps the row from collapsing when no chips are active,
                  so toggling the first filter never shifts the table below. */}
              <div className="mb-4 flex min-h-[26px] flex-wrap items-center gap-2">
                {activeFilters > 0 && <span className="text-xs text-muted-foreground">Filtered by</span>}
                {debouncedQuery && <AppliedChip label={`“${debouncedQuery}”`} onRemove={() => setQuery('')} />}
                {selectedSources.map(slug => (
                  <AppliedChip
                    key={slug}
                    label={sourceNameBySlug[slug] || slug}
                    onRemove={() => toggleSource(slug)}
                  />
                ))}
                {selectedCategories.map(name => (
                  <AppliedChip key={name} label={name} onRemove={() => toggleCategory(name)} />
                ))}
                {recent && (
                  <AppliedChip
                    label={RECENT_OPTIONS.find(o => o.value === recent)?.label || recent}
                    onRemove={() => setRecent('')}
                  />
                )}
                {yearRangeLabel && <AppliedChip label={yearRangeLabel} onRemove={clearYearRange} />}
                {saved === 'true' && <AppliedChip label="Saved by me" onRemove={() => setSaved('')} />}
                {hasSummary === 'true' && <AppliedChip label="Has summary" onRemove={() => setHasSummary('')} />}
                {activeFilters > 0 && (
                  <button type="button" onClick={clearFilters} className="text-xs font-medium text-muted-foreground transition-colors hover:text-foreground">
                    Clear
                  </button>
                )}
                <span className="ml-auto text-xs text-muted-foreground">
                  <b className="font-mono font-semibold text-foreground">{count.toLocaleString()}</b> results
                </span>
              </div>

              {error && (
                <p className="mb-4 rounded-md border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">{error}</p>
              )}
              {loading && !shown && <SkeletonRows />}

              {!loading && !error && shown === 0 && (
                <div className="flex flex-col items-center rounded-xl border bg-card py-16 text-center">
                  <FileText className="h-8 w-8 text-muted-foreground" />
                  <h2 className="mt-4 font-display text-lg">No documents matched</h2>
                  <p className="mt-1 text-sm text-muted-foreground">Try a broader search term, clear a range, or reset the filters.</p>
                  <Button variant="outline" className="mt-4" onClick={clearFilters}><RotateCcw className="h-4 w-4" />Clear filters</Button>
                </div>
              )}

              {shown > 0 && (
                <>
                  <div className="hidden gap-3.5 px-4 pb-2 font-mono text-[10.5px] font-medium uppercase tracking-[0.1em] text-muted-foreground md:grid md:grid-cols-[minmax(0,1fr)_150px_96px_110px]">
                    <div>Document</div>
                    <div>Category</div>
                    <div>Published</div>
                    <div className="text-right">Actions</div>
                  </div>
                  <div className={cn('overflow-hidden rounded-xl border bg-card', loading && 'opacity-70')}>
                    {data.results.map(doc => (
                      <DocumentRow
                        key={doc.id}
                        doc={doc}
                        query={debouncedQuery}
                        selectedCategories={selectedCategories}
                        saving={savingIds.has(doc.id)}
                        onSaveToggle={toggleSave}
                      />
                    ))}
                  </div>

                  {user && activeFilters > 0 && (
                    <div className="mt-4 flex flex-col gap-3 rounded-xl bg-accent px-[18px] py-4 sm:flex-row sm:items-center">
                      <BrandMark size="md" className="shrink-0" />
                      <div className="min-w-0 flex-1">
                        <p className="text-[13.5px] font-medium text-accent-foreground">
                          Ask about these {count.toLocaleString()} documents
                        </p>
                        <p className="mt-0.5 truncate text-xs text-muted-foreground">“{exampleQuestion}”</p>
                      </div>
                      <Button
                        size="sm"
                        className="shrink-0 transition-transform hover:scale-[1.02] active:scale-[0.98]"
                        onClick={() => navigate('/chat', { state: { prompt: exampleQuestion } })}
                      >
                        Open in chat →
                      </Button>
                    </div>
                  )}

                  {/* Pagination centered under the table; range readout beneath. */}
                  <div className="mt-5 flex flex-col items-center gap-2.5">
                    <div className="flex gap-1.5">
                      <button
                        type="button"
                        disabled={page <= 1}
                        onClick={() => setPage(page - 1)}
                        aria-label="Previous page"
                        className="grid h-8 min-w-8 place-items-center rounded-lg border bg-card text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground disabled:pointer-events-none disabled:opacity-40"
                      >
                        <ChevronLeft className="h-4 w-4" />
                      </button>
                      {pageWindow(page, totalPages).map(p => (
                        <button
                          key={p}
                          type="button"
                          onClick={() => setPage(p)}
                          aria-label={`Page ${p}`}
                          aria-current={p === page ? 'page' : undefined}
                          className={cn(
                            'grid h-8 min-w-8 place-items-center rounded-lg border px-1 text-[13px] font-medium transition-colors',
                            p === page
                              ? 'border-primary bg-primary text-primary-foreground'
                              : 'bg-card text-muted-foreground hover:border-primary/40 hover:text-foreground'
                          )}
                        >
                          {p}
                        </button>
                      ))}
                      <button
                        type="button"
                        disabled={page >= totalPages}
                        onClick={() => setPage(page + 1)}
                        aria-label="Next page"
                        className="grid h-8 min-w-8 place-items-center rounded-lg border bg-card text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground disabled:pointer-events-none disabled:opacity-40"
                      >
                        <ChevronRight className="h-4 w-4" />
                      </button>
                    </div>
                    <span className="font-mono text-xs text-muted-foreground">
                      Showing {rangeFrom.toLocaleString()}–{rangeTo.toLocaleString()} of {count.toLocaleString()}
                    </span>
                  </div>
                </>
              )}
          </section>
          </div>
        </main>
      </div>
    </div>
  )
}
