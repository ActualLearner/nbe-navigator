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

// Shown when a guest is out of free answers for today (429
// guest_quota_exhausted): their own daily allowance, or their network's.
// Signing in brings the guest's chats into the account.
export default function GuestQuotaModal({ open, onOpenChange, message }) {
  const navigate = useNavigate()

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Free answers are used up for today</DialogTitle>
          <DialogDescription>
            {message || 'Sign in to keep going. Your chats come with you.'}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            Not now
          </Button>
          <Button onClick={() => navigate('/auth')}>Sign in</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
