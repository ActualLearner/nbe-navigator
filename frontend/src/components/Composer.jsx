import { Hash, Loader2, Send, X } from 'lucide-react'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'

// The prerender has no layout to measure, and React warns about trying.
const useMeasureEffect = typeof window === 'undefined' ? useEffect : useLayoutEffect

export default function Composer({ onSend, sending, initialValue = '', scope = null, onClearScope }) {
  const [value, setValue] = useState(initialValue)
  const textareaRef = useRef(null)

  useMeasureEffect(() => {
    if (initialValue) setValue(initialValue)
  }, [initialValue])

  useMeasureEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = '0px'
    const maxHeight = Math.floor(window.innerHeight * 0.36)
    el.style.height = `${Math.min(el.scrollHeight, maxHeight)}px`
    el.style.overflowY = el.scrollHeight > maxHeight ? 'auto' : 'hidden'
  }, [value])

  function submit() {
    const trimmed = value.trim()
    if (!trimmed || sending) return
    onSend(trimmed)
    setValue('')
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }

  const canSend = Boolean(value.trim()) && !sending

  return (
    <div className="mx-auto w-full max-w-3xl">
      {scope && (
        <div className="mb-2 flex">
          <span className="inline-flex max-w-full items-center gap-1.5 rounded-full bg-accent py-1.5 pl-3 pr-1.5 text-xs font-medium text-accent-foreground">
            <Hash className="h-3 w-3 shrink-0" />
            <span className="truncate">Scoped to: {scope.title}</span>
            <button
              onClick={onClearScope}
              className="grid h-5 w-5 shrink-0 place-items-center rounded-full transition-colors hover:bg-background/60"
              aria-label="Remove document scope"
            >
              <X className="h-3 w-3" />
            </button>
          </span>
        </div>
      )}
      <div className="flex items-end gap-2 rounded-xl border bg-card p-2 transition-colors focus-within:border-primary/50 focus-within:ring-1 focus-within:ring-ring">
        <textarea
          ref={textareaRef}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={scope ? `Ask about ${scope.title}…` : 'Ask about NBE documents, recent releases, source links, summaries…'}
          rows={1}
          disabled={sending}
          className="max-h-[36vh] min-h-[28px] flex-1 resize-none bg-transparent px-2 py-1.5 text-sm leading-relaxed outline-none placeholder:text-muted-foreground disabled:opacity-60"
        />
        <Button size="icon" onClick={submit} disabled={!canSend} aria-label="Send message" className="shrink-0">
          {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
        </Button>
      </div>
      <p className="mt-2 text-center text-xs text-muted-foreground">
        Not legal or compliance advice — verify against linked sources.
      </p>
    </div>
  )
}
