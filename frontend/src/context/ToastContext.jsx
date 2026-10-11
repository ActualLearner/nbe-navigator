import { createContext, useContext, useState, useCallback, useEffect } from 'react'


const ToastContext = createContext(null)

// Global event bus for non-hook invocations: `toast.success('...')`
const toastListeners = new Set()

export const toast = (message, options = {}) => {
  const id = options.id || Math.random().toString(36).slice(2, 9)
  const item = {
    id,
    message,
    type: options.type || 'info',
    duration: options.duration !== undefined ? options.duration : 4000,
  }
  toastListeners.forEach((fn) => fn({ action: 'add', toast: item }))
  return id
}

toast.success = (message, options = {}) => toast(message, { ...options, type: 'success' })
toast.error = (message, options = {}) => toast(message, { ...options, type: 'error' })
toast.info = (message, options = {}) => toast(message, { ...options, type: 'info' })
toast.dismiss = (id) => {
  toastListeners.forEach((fn) => fn({ action: 'remove', id }))
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const removeToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  const addToast = useCallback((newToast) => {
    setToasts((prev) => [...prev, newToast])
  }, [])

  useEffect(() => {
    const handleEvent = (event) => {
      if (event.action === 'add') {
        addToast(event.toast)
      } else if (event.action === 'remove') {
        removeToast(event.id)
      }
    }
    toastListeners.add(handleEvent)
    return () => toastListeners.delete(handleEvent)
  }, [addToast, removeToast])

  return (
    <ToastContext.Provider value={{ toasts, addToast, removeToast, toast }}>
      {children}
    </ToastContext.Provider>
  )
}

export function useToastContext() {
  const ctx = useContext(ToastContext)
  if (!ctx) {
    throw new Error('useToastContext must be used within a ToastProvider')
  }
  return ctx
}
