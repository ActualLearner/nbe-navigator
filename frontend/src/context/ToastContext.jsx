import { createContext, useContext, useMemo } from 'react'
import { toast as sonnerToast, useSonner } from 'sonner'

const ToastContext = createContext(null)

// Keep the app's existing facade; Sonner owns rendering, timing and dismissal.
export const toast = (message, options = {}) => {
  const { type = 'info', duration, ...rest } = options
  const lifetime = type === 'error'
    ? Infinity
    : duration === undefined ? 4000 : duration > 0 ? duration : Infinity
  const show = type === 'success' ? sonnerToast.success : type === 'error' ? sonnerToast.error : sonnerToast.info
  return show(message, { ...rest, duration: lifetime })
}

toast.success = (message, options = {}) => toast(message, { ...options, type: 'success' })
toast.error = (message, options = {}) => toast(message, { ...options, type: 'error' })
toast.info = (message, options = {}) => toast(message, { ...options, type: 'info' })
toast.dismiss = (id) => sonnerToast.dismiss(id)

const addToast = ({ message, ...options }) => toast(message, options)

export function ToastProvider({ children }) {
  const { toasts } = useSonner()
  const value = useMemo(() => ({
    toasts: toasts.map(item => ({ ...item, message: item.title })),
    addToast,
    removeToast: toast.dismiss,
    toast,
  }), [toasts])

  return <ToastContext.Provider value={value}>{children}</ToastContext.Provider>
}

export function useToastContext() {
  const context = useContext(ToastContext)
  if (!context) throw new Error('useToastContext must be used within a ToastProvider')
  return context
}
