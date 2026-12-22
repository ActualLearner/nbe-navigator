import { X } from 'lucide-react'
import { RECENT } from './LibraryFilters'

function yearsLabel(from, to) {
  if (from && to) return from === to ? from : `${from}–${to}`
  return from ? `Since ${from}` : `Until ${to}`
}

/** What narrows the list now, each with a button to take it away. */
export default function AppliedFilters({ library, sourceName }) {
  const { filters, sources, categories, change, toggle, clear } = library
  const { q, recent, year_from: from, year_to: to, saved, has_summary: summary } = filters
  const applied = [
    q && { label: `“${q}”`, remove: () => change({ q: '' }) },
    ...sources.map(slug => ({ label: sourceName(slug), remove: () => toggle('source', slug) })),
    ...categories.map(name => ({ label: name, remove: () => toggle('category', name) })),
    recent && { label: RECENT[recent] || recent, remove: () => change({ recent: '' }) },
    (from || to) && { label: yearsLabel(from, to), remove: () => change({ year_from: '', year_to: '' }) },
    saved && { label: 'Saved by me', remove: () => change({ saved: '' }) },
    summary && { label: 'Has summary', remove: () => change({ has_summary: '' }) },
  ].filter(Boolean)
  if (!applied.length) return null

  return (
    <div className="index-applied-filters" role="group" aria-label="Applied filters">
      {applied.map(({ label, remove }) => (
        <span key={label} className="index-applied-chip">
          <span>{label}</span>
          <button type="button" onClick={remove} aria-label={`Remove filter ${label}`}><X size={13} aria-hidden="true" /></button>
        </span>
      ))}
      <button type="button" className="index-clear-filters" onClick={clear}>Clear filters</button>
    </div>
  )
}
