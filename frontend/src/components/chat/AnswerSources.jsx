import { FileText } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { citationHref, citationsByDocument, citationTitle, pageLabel } from '../../lib/citations'
import { urlHost } from '../../lib/format'
import { AnswerLink, CITATION_CHIP } from './AnswerText'
import IconAction from './IconAction'

const FIRST_DOCUMENTS = 5

/** Documents that are the answer: "the newest directives". */
export function AnswerDocuments({ documents }) {
  const [all, setAll] = useState(false)
  const shown = all ? documents : documents.slice(0, FIRST_DOCUMENTS)
  return (
    <section className="overflow-hidden rounded-xl border bg-card" aria-label="Documents">
      <ul className="divide-y">
        {shown.map(doc => (
          <li key={doc.id} className="flex items-center gap-2 py-3 pl-4 pr-2">
            <div className="min-w-0 flex-1">
              <Link to={`/documents/${doc.id}`} className="text-sm leading-relaxed [overflow-wrap:anywhere] hover:text-primary">
                {doc.title || 'Untitled document'}
              </Link>
              <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">
                {[doc.category, doc.publication_date].filter(Boolean).join(' · ')}
              </p>
            </div>
            {doc.source_url && (
              <IconAction label={`Open the official file of ${doc.title || 'this document'}`} tooltip="Open the official file" href={doc.source_url}>
                <FileText />
              </IconAction>
            )}
          </li>
        ))}
      </ul>
      {documents.length > shown.length && (
        <div className="border-t p-1.5">
          <Button variant="ghost" size="sm" className="w-full text-muted-foreground" onClick={() => setAll(true)}>
            Show all {documents.length}
          </Button>
        </div>
      )}
    </section>
  )
}

/**
 * Where the answer comes from: one row per document, with a link to the page
 * behind each number. Answers from before December 2026 have no numbers.
 */
export function AnswerSources({ sources }) {
  return (
    <section aria-label="Sources">
      <h3 className="mb-2 font-sans text-xs tracking-normal text-muted-foreground">Sources</h3>
      <ul className="space-y-3">
        {citationsByDocument(sources).map(citations => <SourceRow key={citations[0].n ?? citations[0].source_url} citations={citations} />)}
      </ul>
    </section>
  )
}

function SourceRow({ citations }) {
  const [{ document_id: id, source_url: url }] = citations
  const title = citationTitle(citations[0])
  const titleHref = id ? `/documents/${id}` : url
  return (
    <li className="text-[13px] leading-snug">
      {titleHref
        ? <AnswerLink href={titleHref} className="line-clamp-2 transition-colors [overflow-wrap:anywhere] hover:text-primary">{title}</AnswerLink>
        : <span className="line-clamp-2 [overflow-wrap:anywhere]">{title}</span>}
      <div className="mt-0.5 flex flex-wrap items-center gap-x-3 text-xs text-muted-foreground">
        {citations.map(citation => citation.n && <CitedPage key={citation.n} citation={citation} />)}
        <span>{url ? urlHost(url) : 'Birr AI library'}</span>
      </div>
    </li>
  )
}

function CitedPage({ citation }) {
  const href = citationHref(citation)
  const label = pageLabel(citation, { long: true }) || 'open'
  const chip = <span className={CITATION_CHIP}>{citation.n}</span>
  if (!href) return <span className="flex h-7 items-center">{chip}</span>
  return (
    <AnswerLink
      href={href}
      aria-label={`Open source ${citation.n}, ${label === 'open' ? citationTitle(citation) : label}`}
      className="flex h-7 items-center gap-1.5 rounded-lg transition-colors hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {chip} {label}
    </AnswerLink>
  )
}
