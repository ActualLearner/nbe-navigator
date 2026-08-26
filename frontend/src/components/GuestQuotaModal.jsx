import { useNavigate } from 'react-router-dom'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'

// Shown when a guest hits their lifetime free-message quota (429
// guest_quota_exhausted). Signing in converts the anonymous account in place,
// so the conversation carries over (#133).
export default function GuestQuotaModal({ open, onOpenChange }) {
  const navigate = useNavigate()

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>You&apos;ve used your 5 free messages</DialogTitle>
          <DialogDescription>
            Sign in to keep your chat — your conversation carries over.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Close
          </Button>
          <Button onClick={() => navigate('/auth')}>Sign in — keep your chat</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
