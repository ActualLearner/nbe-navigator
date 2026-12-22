import { createContext, useContext, useMemo } from 'react'
import { Link } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { cn } from '@/lib/utils'
import { citationAriaLabel, citationHref, remarkCitations } from '../../lib/citations'
import './answer-text.css'

// Raised with a relative offset rather than vertical-align, so a marker never
// changes the line height of the sentence it sits in.
export const CITATION_CHIP =
  'inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-md bg-accent px-1 text-[11px] leading-none tabular-nums text-accent-foreground no-underline'

/**
 * What the reader may see of the model's text. The server cleans the final
 * answer; while it streams, the document marker (<<documents:1,2>>) and the
 * chat's title (<n>…</n>) still arrive, sometimes half finished.
 */
export function visibleText(content, streaming = false) {
  const text = String(content || '')
    .replace(/<<documents:[^>]*>>/g, '')
    .replace(/<br\s*\/?>/gi, '; ')
  return streaming ? text.replace(/<n>[\s\S]*$|<<?[a-z]*(:[\d,\s]*>?)?$/i, '') : text
}

const AnswerContext = createContext({ citations: new Map(), streaming: false })

// An inline [n]. While the answer streams, the numbers are still the model's
// raw ones, so they render as inert chips of the same shape; the final
// message swaps in the corrected text and real links without reflowing.
function CitationMarker({ 'data-citation': marker }) {
  const { citations, streaming } = useContext(AnswerContext)
  const n = Number(marker)
  const citation = citations.get(n)
  const className = cn(CITATION_CHIP, 'relative -top-[0.35em] ml-0.5 align-baseline')
  if (streaming) return <span className={className}>{n}</span>
  if (!citation) return `[${n}]`
  const href = citationHref(citation)
  const label = citationAriaLabel(citation)
  if (!href) return <span className={className} aria-label={label}>{n}</span>
  return (
    <AnswerLink
      href={href}
      data-citation-link=""
      aria-label={label}
      className={cn(className, 'transition-colors hover:bg-primary hover:text-primary-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring')}
    >
      {n}
    </AnswerLink>
  )
}

/**
 * A document's page opens here, everything else in a new tab. The address can
 * come from the model's text, and React Router 6 follows paths like `/\host`
 * off the site (CVE-2025-68470), so only the exact shape goes to the router.
 */
export function AnswerLink({ href, children, node: _node = undefined, ...props }) {
  if (/^\/documents\/\d+$/.test(href || '')) return <Link to={href} {...props}>{children}</Link>
  return <a href={href} target="_blank" rel="noopener noreferrer" {...props}>{children}</a>
}

function AnswerTable({ children }) {
  return <div className="answer-table"><table>{children}</table></div>
}

const PLUGINS = [remarkGfm]
const PLUGINS_WITH_CITATIONS = [remarkGfm, remarkCitations]
/** @type {import('react-markdown').Components} */
const COMPONENTS = { a: AnswerLink, table: AnswerTable, sup: /** @type {any} */ (CitationMarker) } // data-citation is ours, not HTML's

export default function AnswerText({ content, citations, streaming = false }) {
  const context = useMemo(() => ({ citations, streaming }), [citations, streaming])
  return (
    <div className={cn('answer-text', streaming && 'is-streaming')}>
      <AnswerContext.Provider value={context}>
        {/* An old answer has no citations to link: its brackets stay text. */}
        <ReactMarkdown
          skipHtml
          remarkPlugins={streaming || citations.size > 0 ? PLUGINS_WITH_CITATIONS : PLUGINS}
          components={COMPONENTS}
        >
          {visibleText(content, streaming)}
        </ReactMarkdown>
      </AnswerContext.Provider>
    </div>
  )
}
