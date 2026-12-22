import { ArrowDownToLine, Bookmark } from 'lucide-react'
import { Link } from 'react-router-dom'
import { cn } from '@/lib/utils'
import { useSaveDocument } from '../../hooks/useSaveDocument'
import { escapeRegExp, fileTypeLabel, formatPublicationLabel, urlHost } from '../../lib/format'

const LAW_STATUS = { draft: 'Draft', replaced: 'Replaced', amended: 'Amended' }

/** The text with the words of the search marked. */
function Highlight({ text, query }) {
  const words = query.split(/\s+/).filter(Boolean).map(escapeRegExp)
  if (!words.length) return text
  // Splitting on a group keeps the matches, at the odd places.
  return text.split(new RegExp(`(${words.join('|')})`, 'gi')).map((part, i) => (
    i % 2 ? <mark key={i} className="rounded-[3px] bg-accent px-0.5 text-accent-foreground">{part}</mark> : part
  ))
}

/** One document of the library. `onChange` gets what changed about it. */
export default function DocumentRow({ doc, query, onChange, onSaved }) {
  const { saving, error, toggle } = useSaveDocument(doc, onChange, onSaved)
  const title = doc.display_title || doc.title
  const saved = Boolean(doc.saved_by_current_user)
  const fileType = fileTypeLabel(doc.file_type)

  return (
    <article className="publication-row">
      <div className="publication-row-content">
        <h2>
          <Link to={`/documents/${doc.id}`} state={{ document: doc }}><Highlight text={title} query={query} /></Link>
        </h2>
        <div className="publication-row-meta">
          <span>{doc.source_name || urlHost(doc.source_url)}</span>
          {doc.category && <span>{doc.category}</span>}
          <span>{formatPublicationLabel(doc.publication_date)}</span>
          {LAW_STATUS[doc.status] && (
            <span className="publication-row-status" data-status={doc.status}>{LAW_STATUS[doc.status]}</span>
          )}
          {query && doc.found_in_text && <span>Found in the text</span>}
        </div>
        {error && <p role="alert" className="publication-row-error">{error}</p>}
      </div>
      <div className="publication-row-actions">
        <button
          type="button"
          disabled={saving}
          onClick={toggle}
          aria-label={saved ? `Remove ${title} from saved documents` : `Save ${title}`}
          aria-pressed={saved}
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
