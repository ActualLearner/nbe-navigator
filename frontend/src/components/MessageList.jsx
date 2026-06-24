import { Check, Copy, ExternalLink, FileText, Library, Link as LinkIcon, PanelRightOpen, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import BrandMark from './brand/BrandMark'

export default function MessageList({ messages, loading, sending, onDeleteMessage }) {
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
        <Message key={message.id} message={message} onDelete={() => onDeleteMessage?.(message)} />
      ))}
      {sending && !messages.some((m) => m.streaming) && <ThinkingIndicator />}
    </div>
  )
}

function Message({ message, onDelete }) {
  const isHuman = message.role === 'human'
  const [copied, setCopied] = useState(false)
  const [sourcesOpen, setSourcesOpen] = useState(false)
  const urls = message.source_urls || []
  const documents = (!isHuman && Array.isArray(message.documents) ? message.documents : []).filter((d) => d && d.id)

  async function copyMessage() {
    await navigator.clipboard.writeText(message.content || '')
    setCopied(true)
    setTimeout(() => setCopied(false), 1400)
  }

  return (
    <div className={cn('flex items-start gap-3', isHuman && 'justify-end')}>
      {!isHuman && <BrandMark size="sm" className="mt-0.5" />}
      <div className={cn('flex min-w-0 flex-col gap-2', isHuman ? 'items-end' : 'items-start')}>
        <div
          className={cn(
            'max-w-[min(36rem,88%)] rounded-xl px-4 py-3 text-sm',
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
            <AiContent content={message.content || ''} />
          )}
        </div>

        {!message.streaming && documents.length > 0 && <MatchedDocuments documents={documents} />}

        {!message.streaming && (
          <div className="flex flex-wrap items-center gap-1">
            <Button variant="ghost" size="sm" className="h-7 gap-1.5 px-2 text-xs text-muted-foreground" onClick={copyMessage}>
              {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? 'Copied' : 'Copy'}
            </Button>
            {!isHuman && urls.length > 0 && (
              <Button variant="ghost" size="sm" className="h-7 gap-1.5 px-2 text-xs text-muted-foreground" onClick={() => setSourcesOpen(true)}>
                <PanelRightOpen className="h-3.5 w-3.5" /> Sources
                <span className="rounded bg-secondary px-1 font-mono text-[10px]">{urls.length}</span>
              </Button>
            )}
            <Button
              variant="ghost"
              size="sm"
              className="h-7 gap-1.5 px-2 text-xs text-muted-foreground hover:text-destructive"
              onClick={onDelete}
            >
              <Trash2 className="h-3.5 w-3.5" /> Delete
            </Button>
          </div>
        )}
      </div>

      {!isHuman && (
        <SourceDrawer urls={urls} open={sourcesOpen} onOpenChange={setSourcesOpen} />
      )}
    </div>
  )
}

function MatchedDocuments({ documents }) {
  return (
    <section className="w-full max-w-[min(36rem,100%)] overflow-hidden rounded-lg border bg-muted/30" aria-label="Matching documents">
      <header className="flex items-center justify-between border-b px-3 py-2">
        <span className="inline-flex items-center gap-2 font-mono text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
          <Library className="h-3.5 w-3.5" /> Matching documents
        </span>
        <span className="rounded bg-secondary px-1.5 font-mono text-[10px] text-muted-foreground">{documents.length}</span>
      </header>
      <div className="divide-y">
        {documents.map((doc, index) => (
          <div key={doc.id} className="flex items-center gap-3 px-3 py-2.5">
            <span className="grid h-6 w-6 shrink-0 place-items-center rounded bg-accent font-mono text-[11px] text-accent-foreground">
              {index + 1}
            </span>
            <span className="min-w-0 flex-1">
              <Link to={`/documents/${doc.id}`} title={doc.title} className="block truncate text-[13px] font-semibold hover:underline">
                {doc.title || 'Untitled document'}
              </Link>
              <span className="flex items-center gap-1.5 font-mono text-[11px] text-muted-foreground">
                {doc.category && <span>{doc.category}</span>}
                {doc.category && doc.publication_date && <span className="h-0.5 w-0.5 rounded-full bg-muted-foreground" />}
                {doc.publication_date && <span>{doc.publication_date}</span>}
              </span>
            </span>
            {doc.source_url && (
              <a
                href={doc.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="grid h-8 w-8 shrink-0 place-items-center rounded-md text-muted-foreground transition-colors hover:bg-background hover:text-foreground"
                aria-label={`Open official file for ${doc.title || 'document'}`}
              >
                <FileText className="h-4 w-4" />
              </a>
            )}
          </div>
        ))}
      </div>
    </section>
  )
}

function sourceHost(url) {
  try { return new URL(url).hostname.replace('www.', '') } catch { return url }
}
function sourcePath(url) {
  try {
    const parsed = new URL(url)
    return `${parsed.pathname}${parsed.search}` || parsed.hostname
  } catch { return url }
}

function SourceDrawer({ urls, open, onOpenChange }) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full max-w-md">
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2">
            <LinkIcon className="h-4 w-4" /> Sources
          </SheetTitle>
          <SheetDescription>
            {urls.length} official {urls.length === 1 ? 'link' : 'links'} used in this answer.
          </SheetDescription>
        </SheetHeader>
        <div className="mt-5 grid gap-2">
          {urls.map((url, index) => (
            <a
              key={`${url}-${index}`}
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="grid grid-cols-[auto_1fr_auto] items-center gap-3 rounded-md border bg-muted/30 p-3 transition-colors hover:bg-accent/40"
            >
              <span className="grid h-6 w-6 place-items-center rounded bg-accent font-mono text-[11px] text-accent-foreground">{index + 1}</span>
              <span className="min-w-0">
                <span className="block text-sm font-medium">{sourceHost(url)}</span>
                <span className="block truncate font-mono text-[11px] text-muted-foreground">{sourcePath(url)}</span>
              </span>
              <ExternalLink className="h-4 w-4 text-muted-foreground" />
            </a>
          ))}
        </div>
      </SheetContent>
    </Sheet>
  )
}

function AiContent({ content }) {
  return (
    <div className="prose prose-sm max-w-none dark:prose-invert prose-headings:font-semibold prose-headings:tracking-tight prose-p:leading-relaxed prose-pre:bg-muted prose-pre:text-foreground prose-code:rounded prose-code:bg-accent prose-code:px-1 prose-code:py-0.5 prose-code:text-accent-foreground prose-code:before:content-[''] prose-code:after:content-[''] prose-a:text-primary">
      <ReactMarkdown>{content}</ReactMarkdown>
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
