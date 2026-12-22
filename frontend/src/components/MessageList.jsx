import { Check, ChevronDown, Copy, ExternalLink, FileText, Library, ThumbsDown, ThumbsUp, Trash2 } from 'lucide-react'
import { createContext, useContext, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import BrandMark from './brand/BrandMark'
import { urlFileName, urlHost } from '../lib/format'
import {
  citationAriaLabel,
  citationHref,
  citationMap,
  citationTitle,
  pageLabel,
  remarkCitations,
} from '../lib/citations'

// D21: the answer LLM marks where a document-list UI belongs with
// <<documents:id1,id2>>. The backend strips it before persisting, but raw
// streaming tokens can still carry it mid-flight — never render it.
const DOCUMENT_TAG_RE = /<<documents:[^>]*>>/g

function stripDocumentTags(content) {
  return String(content || '').replace(DOCUMENT_TAG_RE, '')
}

export default function MessageList({ messages, loading, sending, onDeleteMessage, onFeedback }) {
  if (loading) {
    return (
      <div className="mx-auto w-full max-w-3xl space-y-5">
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className={cn('flex', i % 2 ? 'justify-end' : 'justify-start')}>
            <div
              className={cn('shimmer h-16 rounded-xl bg-muted', i % 2 ? 'w-1/2' : 'w-3/4')}
            />
          </div>
        ))}
      </div>
    )
  }

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-5">
      {messages.map((message) => (
        <Message
          key={message.id}
          message={message}
          onDelete={() => onDeleteMessage?.(message)}
          onFeedback={onFeedback}
        />
      ))}
      {sending && !messages.some((m) => m.streaming) && <ThinkingIndicator />}
    </div>
  )
}

function Message({ message, onDelete, onFeedback }) {
  const isHuman = message.role === 'human'
  const [copied, setCopied] = useState(false)
  const documents = (!isHuman && Array.isArray(message.documents) ? message.documents : []).filter((d) => d && d.id)
  // When the answer tagged specific documents inline, the "Matching
  // documents" UI shows exactly those (in tag order) instead of the full
  // matched set — no duplication of what the prose already references.
  const tagIds = Array.isArray(message.document_tag_ids) ? message.document_tag_ids : []
  const displayDocuments = tagIds.length > 0
    ? tagIds.map((id) => documents.find((d) => d.id === id)).filter(Boolean)
    : documents
  // Documents shown as answer rows already carry their official link — don't
  // repeat them in the grounding-sources footer (two species, no overlap).
  const documentUrls = new Set(displayDocuments.map((d) => d.source_url).filter(Boolean))
  const urls = (message.source_urls || []).filter((url) => !documentUrls.has(url))
  // #270: answers with numbered citations list exactly the cited sources.
  // Older answers (and ones that cited nothing) keep the plain URL footer.
  const citations = useMemo(() => (isHuman ? new Map() : citationMap(message.citations)), [isHuman, message.citations])
  const feedbackable = !isHuman && !message.streaming && !message.error

  function rate(value) {
    onFeedback?.(message, value)
  }

  async function copyMessage() {
    await navigator.clipboard.writeText(stripDocumentTags(message.content) || '')
    setCopied(true)
    setTimeout(() => setCopied(false), 1400)
  }

  return (
    <div className={cn('group flex items-start gap-3', isHuman && 'justify-end')}>
      {!isHuman && <BrandMark size="sm" className="mt-0.5" />}
      <div className={cn('flex min-w-0 flex-col gap-2', isHuman ? 'items-end' : 'items-start')}>
        <div
          className={cn(
            'w-fit max-w-full rounded-xl px-4 py-3 text-sm',
            isHuman
              ? 'rounded-br-sm bg-primary text-primary-foreground'
              : message.error
                ? 'rounded-bl-sm border border-destructive/30 bg-destructive/10 text-destructive'
                : 'rounded-bl-sm border bg-card text-card-foreground'
          )}
        >
          {isHuman ? (
            <p className="whitespace-pre-wrap leading-relaxed">{message.content}</p>
          ) : message.streaming && !message.content ? (
            <TypingDots />
          ) : (
            <>
              <AiContent
                content={stripDocumentTags(message.content) || ''}
                citations={citations}
                streaming={Boolean(message.streaming)}
              />
              {message.streaming && <span className="type-caret text-primary" aria-hidden="true" />}
            </>
          )}
        </div>

        {!message.streaming && displayDocuments.length > 0 && <MatchedDocuments documents={displayDocuments} />}
        {!message.streaming && !isHuman && citations.size > 0 && <CitationList citations={[...citations.values()].sort((a, b) => a.n - b.n)} />}
        {!message.streaming && !isHuman && citations.size === 0 && urls.length > 0 && <SourcesFooter urls={urls} />}

        {feedbackable && (
          <div className="flex items-center gap-1" role="group" aria-label="Rate this answer">
            <FeedbackButton
              active={message.feedback === 'up'}
              label="Good answer"
              onClick={() => rate('up')}
            >
              <ThumbsUp className="h-3.5 w-3.5" />
            </FeedbackButton>
            <FeedbackButton
              active={message.feedback === 'down'}
              label="Bad answer"
              onClick={() => rate('down')}
            >
              <ThumbsDown className="h-3.5 w-3.5" />
            </FeedbackButton>
          </div>
        )}

        {/* Always in the layout (invisible until hover / while streaming) so the
            row appearing never pushes the conversation down. */}
        <div
          className={cn(
            'flex flex-wrap items-center gap-1 opacity-0 transition-opacity',
            !message.streaming && 'focus-within:opacity-100 group-hover:opacity-100'
          )}
          aria-hidden={message.streaming || undefined}
        >
          <Button
            variant="ghost"
            size="sm"
            className="h-7 min-w-[72px] gap-1.5 px-2 text-xs text-muted-foreground"
            tabIndex={message.streaming ? -1 : 0}
            onClick={copyMessage}
          >
            {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            {copied ? 'Copied' : 'Copy'}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="h-7 gap-1.5 px-2 text-xs text-muted-foreground hover:text-destructive"
            tabIndex={message.streaming ? -1 : 0}
            onClick={onDelete}
          >
            <Trash2 className="h-3.5 w-3.5" /> Delete
          </Button>
        </div>
      </div>
    </div>
  )
}

// Subtle 👍/👎 toggle: muted until hovered, primary once selected. Clicking
// the active value clears it (the API treats null as "no feedback").
function FeedbackButton({ active, label, onClick, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      aria-pressed={active}
      title={label}
      className={cn(
        'grid h-6 w-6 place-items-center rounded-md text-muted-foreground transition-colors hover:bg-secondary/60 hover:text-primary focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary',
        active && 'text-primary'
      )}
    >
      {children}
    </button>
  )
}

// Species 2: documents that ARE the answer — index-styled rows, deep-linking
// into the in-app detail pages, with the official file one hop away.
function MatchedDocuments({ documents }) {
  return (
    <section className="w-full max-w-[min(36rem,100%)] overflow-hidden rounded-lg border bg-card" aria-label="Matching documents">
      <header className="flex items-center justify-between border-b bg-muted/40 px-3 py-2">
        <span className="inline-flex items-center gap-2 font-mono text-[10px] font-medium uppercase tracking-widest text-muted-foreground">
          <Library className="h-3.5 w-3.5" /> Matching documents
        </span>
        <span className="rounded bg-secondary px-1.5 font-mono text-[10px] text-muted-foreground">{documents.length}</span>
      </header>
      <div className="divide-y">
        {documents.map((doc) => (
          <div key={doc.id} className="flex items-center gap-3 px-3 py-2.5 transition-colors hover:bg-secondary/40">
            {doc.category && (
              <span className="shrink-0 rounded bg-accent px-1.5 py-1 font-mono text-[10px] font-medium uppercase tracking-wide text-accent-foreground">
                {doc.category}
              </span>
            )}
            <span className="min-w-0 flex-1">
              <Link to={`/documents/${doc.id}`} title={doc.title} className="block truncate text-[13px] font-medium hover:text-primary">
                {doc.title || 'Untitled document'}
              </Link>
            </span>
            {doc.publication_date && (
              <span className="shrink-0 font-mono text-[11px] text-muted-foreground">{doc.publication_date}</span>
            )}
            {doc.source_url && (
              <a
                href={doc.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="grid h-7 w-7 shrink-0 place-items-center rounded-md text-muted-foreground transition-colors hover:bg-background hover:text-primary"
                aria-label={`Open official file for ${doc.title || 'document'}`}
              >
                <FileText className="h-3.5 w-3.5" />
              </a>
            )}
          </div>
        ))}
      </div>
    </section>
  )
}

// Species 1: grounding sources — compact numbered chips that expand in place
// to reveal full names and complete URLs.
function SourcesFooter({ urls }) {
  const [expanded, setExpanded] = useState(false)

  return (
    <div className="w-full max-w-[min(36rem,100%)] border-t pt-2">
      <button
        onClick={() => setExpanded((prev) => !prev)}
        className="mb-1.5 inline-flex items-center gap-1.5 font-mono text-[10px] font-medium uppercase tracking-widest text-muted-foreground transition-colors hover:text-foreground"
        aria-expanded={expanded}
      >
        Sources · {urls.length}
        <ChevronDown className={cn('h-3 w-3 transition-transform', expanded && 'rotate-180')} />
      </button>

      {expanded ? (
        <div className="grid gap-1.5">
          {urls.map((url, index) => (
            <a
              key={`${url}-${index}`}
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="grid grid-cols-[auto_1fr_auto] items-center gap-2.5 rounded-md border bg-card px-2.5 py-2 transition-colors hover:border-primary/50"
            >
              <span className="grid h-5 w-5 place-items-center rounded bg-accent font-mono text-[10px] text-accent-foreground">{index + 1}</span>
              <span className="min-w-0">
                <span className="block truncate text-xs font-medium">{urlFileName(url)}</span>
                <span className="block break-all font-mono text-[10px] leading-relaxed text-muted-foreground">{url}</span>
              </span>
              <ExternalLink className="h-3.5 w-3.5 text-muted-foreground" />
            </a>
          ))}
        </div>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {urls.map((url, index) => (
            <a
              key={`${url}-${index}`}
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              title={url}
              className="inline-flex max-w-[240px] items-center gap-1.5 rounded-md border px-2 py-1 font-mono text-[11px] text-foreground transition-colors hover:border-primary/50 hover:text-primary"
            >
              <span className="font-medium text-primary">{index + 1}</span>
              <span className="truncate">{urlFileName(url)}</span>
            </a>
          ))}
        </div>
      )}
    </div>
  )
}

// Shared chip shape for inline markers and list numbers. Raised with a
// relative offset rather than vertical-align, so a marker never changes the
// line height of the sentence it sits in.
const CITATION_CHIP =
  'not-prose inline-flex h-4 min-w-4 items-center justify-center rounded bg-accent px-1 text-[10px] leading-none tabular-nums text-accent-foreground no-underline'

// An inline [n]. While the answer streams, the numbers are still the model's
// raw ones, so they render as inert chips of the same shape; the final
// message swaps in the corrected text and real links without reflowing.
function CitationMarker({ n, citation, pending }) {
  const className = cn(CITATION_CHIP, 'relative -top-[0.4em] ml-0.5 align-baseline')
  if (pending) return <span className={className}>{n}</span>
  if (!citation) return `[${n}]`
  const href = citationHref(citation)
  const label = citationAriaLabel(citation)
  const linkClass = cn(
    className,
    'transition-colors hover:bg-primary hover:text-primary-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary'
  )
  if (!href) return <span className={className} aria-label={label}>{n}</span>
  if (href.startsWith('/')) {
    return <Link to={href} className={linkClass} aria-label={label}>{n}</Link>
  }
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={linkClass} aria-label={label}>
      {n}
    </a>
  )
}

// The numbered list under an answer: one row per marker, same targets.
function CitationList({ citations }) {
  return (
    <section className="w-full max-w-[min(36rem,100%)] border-t pt-2" aria-label="Sources">
      <h3 className="mb-1 px-2 text-xs text-muted-foreground">Sources</h3>
      <ol className="grid gap-0.5">
        {citations.map((citation) => (
          <li key={citation.n}>
            <CitationRow citation={citation} />
          </li>
        ))}
      </ol>
    </section>
  )
}

function CitationRow({ citation }) {
  const href = citationHref(citation)
  const external = Boolean(href) && !href.startsWith('/')
  const meta = [pageLabel(citation), citation.source_url ? urlHost(citation.source_url) : 'Birr AI library']
    .filter(Boolean)
    .join(' · ')
  const body = (
    <>
      <span className={CITATION_CHIP}>{citation.n}</span>
      <span className="line-clamp-2 min-w-0 text-xs text-foreground">{citationTitle(citation)}</span>
      <span className="inline-flex shrink-0 items-center gap-1 text-[11px] text-muted-foreground">
        {meta}
        {external && <ExternalLink className="h-3 w-3" aria-hidden="true" />}
      </span>
    </>
  )
  const className = 'grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-2 rounded-md px-2 py-1.5'
  const linkClass = cn(className, 'transition-colors hover:bg-secondary/60 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary')
  if (!href) return <div className={className}>{body}</div>
  if (!external) return <Link to={href} className={linkClass}>{body}</Link>
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={linkClass}>
      {body}
    </a>
  )
}

const CitationContext = createContext({ citations: new Map(), streaming: false })

// Stands in for the <sup data-citation> that remarkCitations emits.
function CitationSup({ 'data-citation': marker }) {
  const { citations, streaming } = useContext(CitationContext)
  const n = Number(marker)
  return <CitationMarker n={n} citation={citations.get(n)} pending={streaming} />
}

/** @type {import('react-markdown').Components} */
const MARKDOWN_COMPONENTS = { sup: /** @type {any} */ (CitationSup) } // data-citation is ours, not HTML's

function AiContent({ content, citations, streaming }) {
  // Markers become chips while streaming (provisional) and when the answer
  // has citations; an old answer renders exactly as it was stored.
  const withMarkers = streaming || citations.size > 0
  const context = useMemo(() => ({ citations, streaming }), [citations, streaming])
  return (
    <div className="prose prose-sm max-w-none dark:prose-invert prose-headings:font-semibold prose-p:leading-relaxed prose-pre:bg-muted prose-pre:text-foreground prose-code:rounded prose-code:bg-accent prose-code:px-1 prose-code:py-0.5 prose-code:text-accent-foreground prose-code:before:content-[''] prose-code:after:content-[''] prose-a:text-primary">
      <CitationContext.Provider value={context}>
        <ReactMarkdown
          remarkPlugins={withMarkers ? [remarkCitations] : []}
          components={withMarkers ? MARKDOWN_COMPONENTS : undefined}
        >
          {content}
        </ReactMarkdown>
      </CitationContext.Provider>
    </div>
  )
}

function ThinkingIndicator() {
  return (
    <div className="flex items-start gap-3">
      <BrandMark size="sm" className="mt-0.5" />
      <div className="rounded-xl rounded-bl-sm border bg-card px-4 py-3">
        <TypingDots />
      </div>
    </div>
  )
}

function TypingDots() {
  return (
    <span className="flex min-h-5 items-center gap-1">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="h-1.5 w-1.5 animate-pulse rounded-full bg-muted-foreground"
          style={{ animationDelay: `${i * 160}ms`, animationDuration: '1.1s' }}
        />
      ))}
    </span>
  )
}
