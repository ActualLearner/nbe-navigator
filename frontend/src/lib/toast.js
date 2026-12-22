import { toast as sonner } from 'sonner'

/** Short notices at the top of the page (ToastContainer). */
export const toast = {
  success: message => sonner.success(message),
  // Stays until it is closed.
  error: message => sonner.error(message, { duration: Infinity }),
}
