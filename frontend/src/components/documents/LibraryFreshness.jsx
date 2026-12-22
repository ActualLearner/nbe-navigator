import { useEffect, useState } from 'react'
import { api } from '../../lib/api'
import { formatTimeAgo } from '../../lib/format'

/**
 * When the sources were last checked and how much of the library can be asked
 * about. Always live (docs/product.md, principle 3), so it stays empty while
 * loading and when the API does not answer.
 */
export default function LibraryFreshness({ className = '' }) {
  const [status, setStatus] = useState(null)

  useEffect(() => {
    let current = true
    api.documents.status().then(data => { if (current) setStatus(data) }, () => {})
    return () => { current = false }
  }, [])

  return (
    // The height is reserved so that nothing moves when the line arrives.
    <p className={`min-h-[1.7em] text-[13px] leading-[1.7] text-muted-foreground tabular-nums ${className}`}>
      {status?.last_checked_at && [
        `Sources checked ${formatTimeAgo(status.last_checked_at)}`,
        `${status.documents.toLocaleString('en')} documents`,
        `${status.searchable.toLocaleString('en')} ready for questions`,
      ].join(' · ')}
    </p>
  )
}
