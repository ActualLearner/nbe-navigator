import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bookmark } from 'lucide-react'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '../../lib/api'

const SHOWN = 3

/** The latest saved documents, and a way to all of them. */
export default function SavedDocuments() {
  const [saved, setSaved] = useState(/** @type {{ count: number, results: any[] } | null} */ (null))
  useEffect(() => {
    let alive = true
    api.documents.saved({ page_size: SHOWN })
      .catch(() => ({ count: 0, results: [] }))
      .then(data => { if (alive) setSaved(data) })
    return () => { alive = false }
  }, [])

  if (!saved) return <div className="space-y-2"><Skeleton className="h-5 w-full" /><Skeleton className="h-5 w-4/5" /></div>
  if (saved.results.length === 0) return <p className="text-[13px] text-muted-foreground">Save a document to keep it here.</p>
  return (
    <>
      <ul className="-mt-2.5 divide-y">
        {saved.results.slice(0, SHOWN).map(doc => (
          <li key={doc.id}>
            <Link to={`/documents/${doc.id}`} state={{ document: doc }} className="flex items-start gap-2 py-2.5 text-[13px] leading-snug transition-colors hover:text-primary">
              <Bookmark aria-hidden="true" className="mt-0.5 size-3.5 shrink-0 fill-verdigris text-verdigris" />
              <span className="min-w-0">{doc.display_title || doc.title}</span>
            </Link>
          </li>
        ))}
      </ul>
      {saved.count > SHOWN && (
        <Link to="/documents?saved=true" className="mt-3 inline-block text-[13px] text-primary hover:underline">All {saved.count} saved documents</Link>
      )}
    </>
  )
}
