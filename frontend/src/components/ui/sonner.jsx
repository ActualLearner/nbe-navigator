import { ToastContainer } from '../ToastContainer'
import { toast } from '../../hooks/useToast'

const Toaster = (props) => {
  return <ToastContainer {...props} />
}

export { Toaster, toast }
