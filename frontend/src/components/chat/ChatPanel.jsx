import { cn } from '@/lib/utils'
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet'

/** The frame around the list of chats: resizable beside the chat, a drawer on phones. */
export default function ChatPanel({ panel, children }) {
  const { narrow, open, setOpen, width, dragging, handle } = panel

  if (narrow) {
    return (
      <Sheet open={open} onOpenChange={setOpen}>
        {/* The list has a button of its own to close it. */}
        <SheetContent side="left" className="w-[300px] p-0" showClose={false} aria-describedby={undefined}>
          <SheetTitle className="sr-only">Your chats</SheetTitle>
          {children}
        </SheetContent>
      </Sheet>
    )
  }

  return (
    <div
      className={cn('relative min-h-0 shrink-0 overflow-hidden', !dragging && 'transition-[width] duration-300 ease-out')}
      style={{ width: open ? width : 0 }}
      {...(open ? {} : { inert: '' })}
    >
      {/* Keeps its own width, so the names don't reflow while the frame closes. */}
      <div className="h-full border-r" style={{ width }}>{children}</div>
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label="Resize the list of chats"
        className={cn('absolute right-0 top-0 z-10 h-full w-1.5 cursor-col-resize touch-none transition-colors hover:bg-primary/40', dragging && 'bg-primary/60')}
        {...handle}
      />
    </div>
  )
}
