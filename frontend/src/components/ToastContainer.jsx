import { Toaster } from 'sonner'

export default function ToastContainer() {
  return (
    <Toaster
      position="top-center"
      closeButton
      richColors={false}
      duration={4000}
      offset={{ top: 72 }}
      mobileOffset={{ top: 72, left: 16, right: 16 }}
      style={/** @type {React.CSSProperties} */ ({
        // Sonner's theme variables follow the app's light/dark tokens.
        '--normal-bg': 'hsl(var(--popover))',
        '--normal-text': 'hsl(var(--popover-foreground))',
        '--normal-border': 'hsl(var(--border))',
        '--border-radius': 'var(--radius)',
        fontFamily: 'inherit',
      })}
      toastOptions={{
        closeButtonAriaLabel: 'Dismiss notification',
        classNames: {
          toast: 'font-sans',
          title: '!font-normal',
          description: '!text-muted-foreground',
          success: '[&_[data-icon]]:text-success',
          error: '[&_[data-icon]]:text-destructive',
          closeButton: '!border-border !bg-popover !text-muted-foreground hover:!bg-accent',
        },
      }}
    />
  )
}
