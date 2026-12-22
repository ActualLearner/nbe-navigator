import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { FileText, RotateCcw, SlidersHorizontal } from 'lucide-react'

import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import AppTopbar from '../components/AppTopbar'
import AppliedFilters from '../components/documents/AppliedFilters'
import DocumentRow from '../components/documents/DocumentRow'
import LibraryFilters from '../components/documents/LibraryFilters'
import LibraryFreshness from '../components/documents/LibraryFreshness'
import LibraryPages from '../components/documents/LibraryPages'
import LibrarySearch from '../components/documents/LibrarySearch'
import Seo from '../components/Seo'
import { useAuth } from '../hooks/useAuth'
import { PAGE_SIZE, useLibraryDocuments } from '../hooks/useLibraryDocuments'
import { BEST_MATCH, NEWEST, useLibraryFilters } from '../hooks/useLibraryFilters'
import { useScrollMemory } from '../hooks/useScrollMemory'
import { api } from '../lib/api'
import built from 'library:library'
import '../components/documents/document-index.css'

const ORDERS = {
  [NEWEST]: 'Newest published',
  upload_year: 'Oldest published',
  '-created_at': 'Recently added',
  title: 'Title A–Z',
  category: 'Category',
}

/** Every category with its institution, as the build knew them until the API answers. */
function useCategoryGroups() {
  const [groups, setGroups] = useState(built.groups)
  useEffect(() => {
    let alive = true
    api.documents.categoriesGrouped().then(live => { if (alive) setGroups(live) }).catch(console.error)
    return () => { alive = false }
  }, [])
  return groups
}

const countOf = documents => `${documents.toLocaleString()} ${documents === 1 ? 'document' : 'documents'}`

function OrderSelect({ library }) {
  const orders = library.filters.q ? { [BEST_MATCH]: 'Best match', ...ORDERS } : ORDERS
  return (
    <div className="index-sort">
      <label htmlFor="document-sort">Sort by</label>
      <Select value={library.sort} onValueChange={library.setSort}>
        <SelectTrigger id="document-sort" aria-label="Sort documents"><SelectValue /></SelectTrigger>
        <SelectContent>
          {Object.entries(orders).map(([value, label]) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
        </SelectContent>
      </Select>
    </div>
  )
}

function LoadingRows() {
  return (
    <div aria-hidden="true">
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="index-skeleton-row">
          <Skeleton className="h-5 w-4/5" />
          <Skeleton className="mt-3 h-3 w-2/3" />
        </div>
      ))}
    </div>
  )
}

function NothingFound({ query, onClear }) {
  return (
    <div className="index-empty">
      <FileText size={28} strokeWidth={1.3} aria-hidden="true" />
      <h2>{query ? `No documents found for “${query}”` : 'No documents matched'}</h2>
      <p>Try fewer words or remove a filter to see more publications.</p>
      <Button onClick={onClear}><RotateCcw size={16} aria-hidden="true" />Clear filters</Button>
    </div>
  )
}

/** A first question about what the list shows. */
function questionAbout({ filters, categories }) {
  if (filters.q) return `What do these documents say about ${filters.q}?`
  if (categories.length) return `What changed recently in ${categories.join(' and ').toLowerCase()}?`
  return 'What are the key requirements across these documents?'
}

function DocumentsPage() {
  const { user } = useAuth()
  const library = useLibraryFilters()
  const { filters, page } = library
  const { data, outdated, error, reload, update } = useLibraryDocuments(library)
  const groups = useCategoryGroups()
  const [drawerOpen, setDrawerOpen] = useState(false)
  const scrollerRef = useRef(null)
  useScrollMemory(scrollerRef)

  const documents = data?.results || []
  const applied = Object.values(filters).filter(Boolean).length
  const first = (page - 1) * PAGE_SIZE + 1
  const filterProps = {
    library,
    groups,
    sources: data?.sources || built.documents.sources,
    categoryCounts: data?.category_counts || built.documents.category_counts,
  }

  function turnTo(next) {
    library.setPage(next)
    scrollerRef.current.scrollTop = 0
  }

  function announcement() {
    if (error) return 'Documents could not be updated.'
    if (outdated || !data) return 'Updating documents…'
    return `${countOf(data.count)} found${filters.q ? ` for “${filters.q}”` : ''}.`
  }

  return (
    <div className="grain flex h-dvh flex-col overflow-hidden bg-background">
      <Seo
        title="Documents · Birr AI"
        description="Browse and search the public documents of Ethiopia's financial and tax regulators: directives, proclamations, regulations and notices, with direct links to the official files."
        path="/documents"
      />
      <AppTopbar user={user} />

      <div ref={scrollerRef} className="min-h-0 flex-1 overflow-y-auto">
        <main className="document-index">
          <header className="index-page-heading">
            <h1>Document index</h1>
            <p>Explore publications from Ethiopia’s financial institutions.</p>
            <LibraryFreshness className="mt-1" />
          </header>

          <div className="index-workspace">
            <aside className="index-desktop-filters" aria-label="Document filters">
              <LibraryFilters idPrefix="side" {...filterProps} />
            </aside>

            <section className="index-results" aria-label="Document results">
              {/* The first search is a step to go back from; the letters typed after it are not. */}
              <LibrarySearch value={filters.q} onSearch={q => library.change({ q }, { replace: Boolean(filters.q) })} />

              <div className="index-results-band">
                <div className="index-results-topline">
                  {data
                    ? <h2>{data.count.toLocaleString()} <span>{data.count === 1 ? 'document' : 'documents'}</span></h2>
                    : <Skeleton className="h-7 w-36" />}
                  <Sheet open={drawerOpen} onOpenChange={setDrawerOpen}>
                    <SheetTrigger asChild>
                      <Button variant="secondary" size="sm" className="index-mobile-filters">
                        <SlidersHorizontal size={15} aria-hidden="true" />Filters
                        {applied > 0 && <span className="index-filter-count">{applied}</span>}
                      </Button>
                    </SheetTrigger>
                    <SheetContent side="left" className="w-[min(340px,90vw)] overflow-y-auto">
                      <SheetHeader className="mb-5"><SheetTitle>Filter documents</SheetTitle></SheetHeader>
                      <LibraryFilters idPrefix="drawer" {...filterProps} />
                      <Button className="mt-6 w-full" onClick={() => setDrawerOpen(false)}>Show results</Button>
                    </SheetContent>
                  </Sheet>
                  <OrderSelect library={library} />
                </div>
                <p role="status" aria-live="polite" aria-atomic="true" className="sr-only">{announcement()}</p>
                <AppliedFilters library={library} sourceName={slug => groups.find(group => group.slug === slug)?.name || slug} />
              </div>

              {error && (
                <div role="alert" className="index-error">
                  <p>{error}</p>
                  <Button size="sm" variant="secondary" onClick={reload}>Try again</Button>
                </div>
              )}
              {!data && !error && <LoadingRows />}
              {data && !outdated && documents.length === 0 && <NothingFound query={filters.q} onClear={library.clear} />}
              {documents.length > 0 && (
                <>
                  <div className={cn('index-publications', outdated && 'is-updating')} aria-busy={outdated}>
                    {documents.map(doc => (
                      <DocumentRow
                        key={doc.id}
                        doc={doc}
                        query={filters.q}
                        onChange={changes => update(doc.id, changes)}
                        onSaved={filters.saved ? reload : undefined}
                      />
                    ))}
                  </div>
                  <footer className="index-results-footer">
                    <span>Showing {first.toLocaleString()}–{(first + documents.length - 1).toLocaleString()} of {data.count.toLocaleString()}</span>
                    <LibraryPages page={page} total={data.total_pages} onChange={turnTo} />
                  </footer>
                  {applied > 0 && <Link to={`/chat?q=${encodeURIComponent(questionAbout(library))}`} className="index-ask">Ask Birr AI about these results</Link>}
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
