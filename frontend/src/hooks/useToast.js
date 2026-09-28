import { toast, useToastContext } from '../context/ToastContext'

export { toast }

export function useToast() {
  const { toasts, addToast, removeToast } = useToastContext()
  return {
    toasts,
    addToast,
    removeToast,
    toast,
  }
}

export default useToast
