import { useEffect } from 'react'

import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react'
import { useToast } from '../hooks/useToast'
import { cn } from '../lib/utils'

function ToastItem({ toast, onDismiss }) {
  useEffect(() => {
    if (toast.duration && toast.duration > 0) {
      const timer = setTimeout(() => {
        onDismiss(toast.id)
      }, toast.duration)
      return () => clearTimeout(timer)
    }
  }, [toast, onDismiss])

  const icons = {
    success: <CheckCircle2 className="size-4 shrink-0 text-emerald-500" aria-hidden="true" />,
    error: <AlertCircle className="size-4 shrink-0 text-destructive" aria-hidden="true" />,
    info: <Info className="size-4 shrink-0 text-primary" aria-hidden="true" />,
  }

  const borderClasses = {
    success: 'border-emerald-500/30',
    error: 'border-destructive/40',
    info: 'border-border',
  }

  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        'pointer-events-auto flex items-start gap-3 rounded-lg border bg-card/95 px-4 py-3 shadow-lg backdrop-blur transition-all duration-200 animate-in fade-in slide-in-from-bottom-2',
        borderClasses[toast.type] || 'border-border'
      )}
    >
      <div className="mt-0.5">{icons[toast.type] || icons.info}</div>
      <div className="min-w-0 flex-1 text-sm font-medium text-foreground">
        {toast.message}
      </div>
      <button
        type="button"
        onClick={() => onDismiss(toast.id)}
        className="ml-2 inline-flex size-5 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
        aria-label="Close notification"
      >
        <X className="size-3.5" aria-hidden="true" />
      </button>
    </div>
  )
}

export function ToastContainer() {
  const { toasts, removeToast } = useToast()

  if (!toasts.length) return null

  return (
    <aside
      aria-label="Notifications"
      className="fixed bottom-4 right-4 z-50 flex w-full max-w-sm flex-col gap-2 pointer-events-none px-4 sm:px-0"
    >
      {toasts.map((item) => (
        <ToastItem key={item.id} toast={item} onDismiss={removeToast} />
      ))}
    </aside>
  )
}

export default ToastContainer
