import { ArrowUp, FileText, Loader2, X } from 'lucide-react'
import { memo, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'

// The prerender has no layout to measure, and React warns about trying.
const useMeasureEffect = typeof window === 'undefined' ? useEffect : useLayoutEffect

function Composer({ onSend, sending, initialValue = '', scope = null, onClearScope }) {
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
    // Enter also ends a word in input methods such as Amharic keyboards.
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      submit()
    }
  }

  const canSend = Boolean(value.trim()) && !sending

  return (
    <div className="mx-auto w-full max-w-3xl">
      {scope && (
        <div className="mb-2 flex max-w-full items-center gap-2 rounded-xl bg-accent py-1.5 pl-3 pr-1.5 text-[13px] text-accent-foreground">
          <FileText className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span className="min-w-0 flex-1 truncate">Asking about {scope.title}</span>
          <button
            type="button"
            onClick={onClearScope}
            className="grid h-7 w-7 shrink-0 place-items-center rounded-lg transition-colors hover:bg-background/60"
            aria-label="Ask about all documents instead"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}
      <div className="flex items-end gap-2 rounded-xl border border-input bg-card p-2 transition-colors focus-within:border-primary/50 focus-within:ring-1 focus-within:ring-ring">
        {/* 16px on phones: iOS zooms the page into any smaller field. */}
        <textarea
          ref={textareaRef}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          aria-label="Your question"
          placeholder={scope ? 'Ask about this document' : 'Ask about a rule, a report or a figure'}
          rows={1}
          className="max-h-[36vh] min-h-[36px] min-w-0 flex-1 resize-none bg-transparent px-2 py-1.5 text-base leading-6 outline-none placeholder:text-muted-foreground sm:text-[15px]"
        />
        <Button size="icon" onClick={submit} disabled={!canSend} aria-label="Send" className="shrink-0 rounded-lg">
          {sending ? <Loader2 className="animate-spin" /> : <ArrowUp />}
        </Button>
      </div>
    </div>
  )
}

// Memoised: it doesn't change while an answer streams in.
export default memo(Composer)
