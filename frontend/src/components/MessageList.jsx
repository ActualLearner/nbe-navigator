import { Check, Copy, RotateCcw, ThumbsDown, ThumbsUp, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { TooltipProvider } from '@/components/ui/tooltip'
import { citationMap } from '../lib/citations'
import BrandMark from './brand/BrandMark'
import { AnswerDocuments, AnswerSources } from './chat/AnswerSources'
import AnswerText, { visibleText } from './chat/AnswerText'
import IconAction from './chat/IconAction'

export default function MessageList({ messages, loading, onDeleteMessage, onFeedback, onRetry }) {
  if (loading) return <MessagesSkeleton />

  return (
    <TooltipProvider delayDuration={300}>
      <div className="flex w-full flex-col gap-7">
        {messages.map(message => message.role === 'human'
          ? <Question key={message.id} message={message} onDelete={() => onDeleteMessage?.(message)} />
          : message.error
            ? <FailedAnswer key={message.id} message={message} onRetry={onRetry} />
            : <Answer key={message.id} message={message} onDelete={() => onDeleteMessage?.(message)} onFeedback={value => onFeedback?.(message, value)} />
        )}
      </div>
    </TooltipProvider>
  )
}

function Question({ message, onDelete }) {
  return (
    <div data-question className="group flex items-center justify-end gap-1">
      <div className="flex shrink-0 opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100 max-sm:hidden">
        <CopyAction text={message.content} label="Copy question" />
        <IconAction label="Delete question" onClick={onDelete}><Trash2 /></IconAction>
      </div>
      <p className="min-w-0 max-w-[88%] whitespace-pre-wrap rounded-xl bg-secondary px-4 py-2.5 text-[15px] leading-relaxed text-secondary-foreground [overflow-wrap:anywhere] sm:max-w-[75%]">
        {message.content}
      </p>
    </div>
  )
}

function Answer({ message, onDelete, onFeedback }) {
  const { content, streaming } = message
  const citations = useMemo(() => citationMap(message.citations), [message.citations])
  const documents = shownDocuments(message)
  const sources = answerSources(message, citations)

  return (
    <AnswerFrame>
      {streaming && !visibleText(content, true).trim()
        ? <Searching />
        : <AnswerText content={content} citations={citations} streaming={Boolean(streaming)} />}
      {!streaming && (
        <>
          {documents.length > 0 && <AnswerDocuments documents={documents} />}
          {sources.length > 0 && <AnswerSources sources={sources} />}
          <div className="-ml-2 flex items-center gap-0.5" role="group" aria-label="Answer actions">
            <CopyAction text={visibleText(content)} label="Copy answer" />
            <IconAction label="Good answer" active={message.feedback === 'up'} aria-pressed={message.feedback === 'up'} onClick={() => onFeedback('up')}><ThumbsUp /></IconAction>
            <IconAction label="Bad answer" active={message.feedback === 'down'} aria-pressed={message.feedback === 'down'} onClick={() => onFeedback('down')}><ThumbsDown /></IconAction>
            <IconAction label="Delete answer" onClick={onDelete}><Trash2 /></IconAction>
          </div>
        </>
      )}
    </AnswerFrame>
  )
}

/** The documents to list: the ones the model picked, else all that matched. */
function shownDocuments(message) {
  const documents = (message.documents || []).filter(doc => doc?.id)
  const picked = (message.document_tag_ids || []).map(id => documents.find(doc => doc.id === id)).filter(Boolean)
  // Answers from before December 2026 link the documents in their text.
  return (picked.length > 0 ? picked : documents).filter(doc => !doc.source_url || !message.content?.includes(`](${doc.source_url})`))
}

/** Numbered citations; answers from before them only have the addresses. */
function answerSources(message, citations) {
  if (citations.size > 0) return [...citations.values()].sort((a, b) => a.n - b.n)
  const listed = new Set((message.documents || []).map(doc => doc?.source_url))
  return (message.source_urls || []).filter(url => !listed.has(url)).map(url => ({ source_url: url }))
}

function AnswerFrame({ children }) {
  return (
    <div className="flex items-start gap-3">
      <BrandMark size="sm" className="-mt-0.5 max-sm:hidden" />
      <div className="flex min-w-0 flex-1 flex-col gap-4">{children}</div>
    </div>
  )
}

function FailedAnswer({ message, onRetry }) {
  return (
    <AnswerFrame>
      <div role="alert" className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl bg-destructive/10 px-4 py-3 text-sm leading-relaxed">
        <p className="min-w-0 flex-1 basis-56">{message.content}</p>
        {onRetry && <Button variant="secondary" size="sm" onClick={() => onRetry(message)}><RotateCcw /> Try again</Button>}
      </div>
    </AnswerFrame>
  )
}

function CopyAction({ text, label }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1400)
  }
  return <IconAction label={copied ? 'Copied' : label} onClick={copy}>{copied ? <Check /> : <Copy />}</IconAction>
}

function Searching() {
  return (
    <p role="status" className="flex min-h-[26px] items-center gap-2.5 text-[15px] text-muted-foreground">
      <span className="flex gap-1" aria-hidden="true">
        {[0, 1, 2].map(i => (
          <span key={i} className="h-1.5 w-1.5 animate-pulse rounded-full bg-primary/70" style={{ animationDelay: `${i * 160}ms`, animationDuration: '1.1s' }} />
        ))}
      </span>
      Searching the documents
    </p>
  )
}

// A question and its answer, in the shapes they load into.
function MessagesSkeleton() {
  return (
    <div className="flex w-full flex-col gap-7" aria-label="Loading the chat" role="status">
      {[0, 1].map(turn => (
        <div key={turn} className="contents">
          <div className="shimmer ml-auto h-[45px] w-3/5 rounded-xl bg-secondary sm:w-2/5" />
          <AnswerFrame>
            <div className="space-y-3 pt-1.5">
              {['w-full', 'w-11/12', 'w-2/3'].map(width => <div key={width} className={cn('shimmer h-3.5 rounded bg-secondary', width)} />)}
            </div>
          </AnswerFrame>
        </div>
      ))}
    </div>
  )
}
