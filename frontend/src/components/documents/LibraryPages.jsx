import { ChevronLeft, ChevronRight } from 'lucide-react'

const SHOWN = 5

/** Up to five page numbers around the current one. */
function pagesAround(page, total) {
  const end = Math.min(total, Math.max(page + Math.floor(SHOWN / 2), SHOWN))
  const start = Math.max(1, end - SHOWN + 1)
  return Array.from({ length: end - start + 1 }, (_, i) => start + i)
}

export default function LibraryPages({ page, total, onChange }) {
  return (
    <nav aria-label="Document pages">
      <button type="button" disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="Previous page">
        <ChevronLeft size={16} aria-hidden="true" />
      </button>
      {pagesAround(page, total).map(number => (
        <button key={number} type="button" onClick={() => onChange(number)} aria-label={`Page ${number}`} aria-current={number === page ? 'page' : undefined}>
          {number}
        </button>
      ))}
      <button type="button" disabled={page >= total} onClick={() => onChange(page + 1)} aria-label="Next page">
        <ChevronRight size={16} aria-hidden="true" />
      </button>
    </nav>
  )
}
