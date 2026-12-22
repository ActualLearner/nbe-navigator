import { ExternalLink, FileText } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { citationHref, citationTitle, pageLabel } from '../../lib/citations'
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

/** Where the answer comes from: one row for each number in it. Older answers have no numbers. */
export function AnswerSources({ sources }) {
  return (
    <section aria-label="Sources">
      <h3 className="mb-1 font-sans text-xs tracking-normal text-muted-foreground">Sources</h3>
      <ol className="-mx-2">
        {sources.map(source => <li key={source.n ?? source.source_url}><SourceRow source={source} /></li>)}
      </ol>
    </section>
  )
}

function SourceRow({ source }) {
  const href = citationHref(source)
  const external = Boolean(href) && !href.startsWith('/')
  const where = [pageLabel(source, { long: true }), source.source_url ? urlHost(source.source_url) : 'Birr AI library']
  const row = 'flex items-start gap-2.5 rounded-lg px-2 py-2'
  const body = (
    <>
      {source.n
        ? <span className={cn(CITATION_CHIP, 'mt-px shrink-0')}>{source.n}</span>
        : <FileText className="mt-px h-[18px] w-[18px] shrink-0 text-muted-foreground" aria-hidden="true" />}
      <span className="min-w-0">
        <span className="line-clamp-2 text-[13px] leading-snug [overflow-wrap:anywhere]">{citationTitle(source)}</span>
        <span className="mt-0.5 flex items-center gap-1.5 text-xs text-muted-foreground">
          {where.filter(Boolean).join(' · ')}
          {external && <ExternalLink className="h-3 w-3" aria-hidden="true" />}
        </span>
      </span>
    </>
  )
  if (!href) return <div className={row}>{body}</div>
  return (
    <AnswerLink href={href} className={cn(row, 'transition-colors hover:bg-secondary/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring')}>
      {body}
    </AnswerLink>
  )
}
