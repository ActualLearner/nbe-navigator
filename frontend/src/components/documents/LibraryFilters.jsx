import { useEffect, useState } from 'react'
import { Check, ChevronDown, Search } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { useAuth } from '../../hooks/useAuth'
import { useSignIn } from '../../hooks/useSignIn'

export const RECENT = { week: 'Last 7 days', month: 'Last 30 days', quarter: 'This quarter' }

// With more categories than this, there is a field to find one.
const MANY_CATEGORIES = 12

/** A checkbox with a count. One that would show nothing can't be ticked. */
function Facet({ label, count = undefined, checked, empty = false, onToggle }) {
  const disabled = empty && !checked
  return (
    <button type="button" role="checkbox" aria-checked={checked} aria-disabled={disabled} disabled={disabled} onClick={onToggle} className="index-facet">
      <span aria-hidden="true" className={cn('index-checkbox', checked && 'is-checked')}>
        {checked && <Check size={12} strokeWidth={2} />}
      </span>
      <span className="index-facet-label">{label}</span>
      {count !== undefined && <span className="index-facet-count">{count.toLocaleString()}</span>}
    </button>
  )
}

function Section({ label, open = true, children }) {
  // Only how it starts: from then on the reader opens and closes it.
  const [startsOpen] = useState(open)
  return (
    <details className="index-filter-section" open={startsOpen}>
      <summary>{label}<ChevronDown size={16} aria-hidden="true" /></summary>
      <div className="index-filter-content">{children}</div>
    </details>
  )
}

const documentsIn = group => group.categories.reduce((sum, { count }) => sum + count, 0)

/** Categories under their institution. The largest group starts open, or those of the picked institutions. */
function Categories({ idPrefix, groups, sources, picked, counts, onToggle }) {
  const [search, setSearch] = useState('')
  const [opened, setOpened] = useState({})
  const words = search.trim().toLowerCase()
  const largest = Math.max(...groups.map(documentsIn))

  const visible = groups
    .filter(({ slug }) => !sources.length || sources.includes(slug))
    .map(group => ({ ...group, categories: group.categories.filter(({ name }) => name.toLowerCase().includes(words)) }))
    .filter(({ categories }) => categories.length)
    .sort((a, b) => documentsIn(b) - documentsIn(a))

  function isOpen({ slug, categories }) {
    if (words) return true
    return opened[slug] ?? (sources.length > 0 || categories.some(({ name }) => picked.includes(name)) || documentsIn({ categories }) === largest)
  }

  return (
    <>
      {groups.flatMap(({ categories }) => categories).length > MANY_CATEGORIES && (
        <div className="index-category-search">
          <Search size={14} aria-hidden="true" />
          <Input type="search" value={search} onChange={event => setSearch(event.target.value)} placeholder="Find a category" aria-label="Find a category" />
        </div>
      )}
      {visible.map(group => {
        const { slug, name, categories } = group
        const open = isOpen(group)
        const id = `${idPrefix}-categories-${slug}`
        return (
          <div key={slug}>
            <button type="button" onClick={() => setOpened(prev => ({ ...prev, [slug]: !open }))} aria-expanded={open} aria-controls={id} className="index-category-group">
              <span>{name}</span>
              <span className="index-facet-count">{documentsIn(group).toLocaleString()}</span>
              <ChevronDown size={14} className={cn(!open && '-rotate-90')} aria-hidden="true" />
            </button>
            {open && (
              <div id={id} role="group" aria-label={`${name} categories`} className="index-category-options">
                {categories.map(category => (
                  <Facet
                    key={category.name}
                    label={category.name}
                    count={category.count}
                    checked={picked.includes(category.name)}
                    empty={(counts[category.name] ?? 0) === 0}
                    onToggle={() => onToggle(category.name)}
                  />
                ))}
              </div>
            )}
          </div>
        )
      })}
      {visible.length === 0 && <p className="index-filter-help">No matching categories.</p>}
    </>
  )
}

const isYear = value => !value || /^[1-9]\d{3}$/.test(value)

function rangeProblem(from, to) {
  if (!isYear(from) || !isYear(to)) return 'Enter a four-digit year.'
  return from && to && Number(from) > Number(to) ? 'From year must be before or equal to To year.' : ''
}

function YearRange({ idPrefix, from, to, onApply }) {
  const [open, setOpen] = useState(Boolean(from || to))
  const [draft, setDraft] = useState({ from, to })
  useEffect(() => { setDraft({ from, to }) }, [from, to])

  const problem = rangeProblem(draft.from, draft.to)
  const problemId = `${idPrefix}-years-problem`
  const field = (name, label, placeholder) => (
    <label>
      {label}
      <Input
        inputMode="numeric"
        maxLength={4}
        value={draft[name]}
        onChange={event => setDraft({ ...draft, [name]: event.target.value.trim() })}
        placeholder={placeholder}
        aria-invalid={Boolean(problem)}
        aria-describedby={problem ? problemId : undefined}
      />
    </label>
  )

  return (
    <>
      <button type="button" className="index-custom-toggle" onClick={() => setOpen(!open)} aria-expanded={open} aria-controls={`${idPrefix}-years`}>
        Choose years<ChevronDown size={14} aria-hidden="true" />
      </button>
      {open && (
        <form
          id={`${idPrefix}-years`}
          className="index-year-range"
          onSubmit={event => { event.preventDefault(); onApply(draft) }}
        >
          <div className="index-year-fields">
            {field('from', 'From year', 'e.g. 2020')}
            {field('to', 'To year', 'e.g. 2026')}
          </div>
          {problem && <p id={problemId} role="alert" className="index-range-error">{problem}</p>}
          <Button type="submit" size="sm" variant="secondary" disabled={Boolean(problem) || !(draft.from || draft.to)}>Apply years</Button>
        </form>
      )}
    </>
  )
}

function SavedFacet({ checked, onToggle }) {
  const { user } = useAuth()
  const signIn = useSignIn()
  if (user) return <Facet label="Saved by me" checked={checked} onToggle={onToggle} />
  return (
    <TooltipProvider delayDuration={200}>
      <Tooltip>
        <TooltipTrigger asChild><div><Facet label="Saved by me" checked={false} onToggle={signIn} /></div></TooltipTrigger>
        <TooltipContent side="right">Sign in to filter your saved documents</TooltipContent>
      </Tooltip>
    </TooltipProvider>
  )
}

/**
 * The filters beside the list, and on a phone in a drawer.
 * @param {object} props
 * @param {string} props.idPrefix the two can be in the page at once
 * @param {ReturnType<typeof import('../../hooks/useLibraryFilters').useLibraryFilters>} props.library
 * @param {{ slug: string, name: string, count: number }[]} props.sources with the counts of the current search
 * @param {{ slug: string, name: string, categories: { name: string, count: number }[] }[]} props.groups
 * @param {Record<string, number>} props.categoryCounts how many documents of a category match now
 */
export default function LibraryFilters({ idPrefix, library, sources, groups, categoryCounts }) {
  const { filters, change, toggle, clear } = library
  const flip = name => change({ [name]: filters[name] ? '' : 'true' })

  return (
    <div className="index-filters">
      <div className="index-filters-heading">
        <h2>Refine results</h2>
        {Object.values(filters).some(Boolean) && <button type="button" onClick={clear}>Reset all</button>}
      </div>

      <Section label="Institution">
        <div role="group" aria-label="Filter by source">
          {sources.map(({ slug, name, count }) => (
            <Facet key={slug} label={name} count={count} checked={library.sources.includes(slug)} empty={count === 0} onToggle={() => toggle('source', slug)} />
          ))}
        </div>
      </Section>

      <Section label="Category">
        <Categories
          idPrefix={idPrefix}
          groups={groups}
          sources={library.sources}
          picked={library.categories}
          counts={categoryCounts}
          onToggle={name => toggle('category', name)}
        />
      </Section>

      <Section label="Published" open={Boolean(filters.recent || filters.year_from || filters.year_to)}>
        <div role="group" aria-label="Filter by publication date">
          {Object.entries(RECENT).map(([value, label]) => (
            <Facet
              key={value}
              label={label}
              checked={filters.recent === value}
              onToggle={() => change({ recent: filters.recent === value ? '' : value, year_from: '', year_to: '' })}
            />
          ))}
        </div>
        <YearRange
          idPrefix={idPrefix}
          from={filters.year_from}
          to={filters.year_to}
          onApply={({ from, to }) => change({ recent: '', year_from: from, year_to: to })}
        />
      </Section>

      <Section label="Availability" open={Boolean(filters.saved || filters.has_summary)}>
        <SavedFacet checked={filters.saved === 'true'} onToggle={() => flip('saved')} />
        <Facet label="Has summary" checked={filters.has_summary === 'true'} onToggle={() => flip('has_summary')} />
      </Section>
    </div>
  )
}
