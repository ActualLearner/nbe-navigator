import { FileText } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { citationHref, citationTitle, pageLabel } from '../../lib/citations'
import { AnswerLink, CITATION_CHIP } from './AnswerText'
import IconAction from './IconAction'

const SHOWN_FIRST = 5

/** Every document behind an answer, once: what it cites, or what it lists. */
export default function AnswerSources({ sources }) {
  const [all, setAll] = useState(false)
  const shown = all ? sources : sources.slice(0, SHOWN_FIRST)
  const cited = sources.some(source => source.citations.length > 0)
  return (
    <section aria-label={cited ? 'Sources' : 'Documents'}>
      {cited && <h3 className="mb-2 font-sans text-xs tracking-normal text-muted-foreground">Sources</h3>}
      <div className="overflow-hidden rounded-xl border bg-card">
        <ul className="divide-y">
          {shown.map(source => <SourceRow key={source.key} source={source} />)}
        </ul>
        {sources.length > shown.length && (
          <div className="border-t p-1.5">
            <Button variant="ghost" size="sm" className="w-full text-muted-foreground" onClick={() => setAll(true)}>
              Show all {sources.length}
            </Button>
          </div>
        )}
      </div>
    </section>
  )
}

function SourceRow({ source }) {
  const { title, href, file, detail, citations } = source
  return (
    <li className="flex items-center gap-2 py-3 pl-4 pr-2">
      <div className="min-w-0 flex-1">
        <AnswerLink href={href} className="text-sm leading-relaxed transition-colors [overflow-wrap:anywhere] hover:text-primary">{title}</AnswerLink>
        <div className="mt-0.5 flex flex-wrap items-center gap-x-3 text-xs leading-relaxed text-muted-foreground">
          <span>{detail}</span>
          {citations.map(citation => <CitedPage key={citation.n} citation={citation} />)}
        </div>
      </div>
      {file && (
        <IconAction label={`Open the official file of ${title}`} tooltip="Open the official file" href={file}>
          <FileText />
        </IconAction>
      )}
    </li>
  )
}

/** A number from the text and the page it stands for. */
function CitedPage({ citation }) {
  const page = pageLabel(citation, { long: true })
  return (
    <AnswerLink
      href={citationHref(citation)}
      aria-label={`Open source ${citation.n}, ${page || citationTitle(citation)}`}
      className="flex h-7 items-center gap-1.5 rounded-lg transition-colors hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <span className={CITATION_CHIP}>{citation.n}</span> {page || 'open'}
    </AnswerLink>
  )
}
