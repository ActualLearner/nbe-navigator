import { Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'

/** Keeps its words while it works, so the button never changes size. */
export default function SubmitButton({ busy, disabled = false, children, ...props }) {
  return (
    <Button type="submit" disabled={busy || disabled} aria-busy={busy} {...props}>
      {busy && <Loader2 className="animate-spin motion-reduce:animate-none" aria-hidden="true" />}
      {children}
    </Button>
  )
}
