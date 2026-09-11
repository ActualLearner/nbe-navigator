import { useNavigate } from 'react-router-dom'
import { Check } from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'

const BENEFITS = [
  'Higher message limits',
  'Chat history kept across devices',
  'Email alerts when regulators publish new documents',
]

// Proactive sign-in nudge for guests (the ChatGPT-style logged-out upgrade
// prompt): shown once per browser session after the first successful reply.
// Unlike GuestQuotaModal this is not a block — the chat keeps working; the
// modal only points at the free upgrade path.
export default function SignInNudgeModal({ open, onOpenChange }) {
  const navigate = useNavigate()

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>You&apos;re on the free plan</DialogTitle>
          <DialogDescription>
            Sign in to get more from Birr AI — it&apos;s free, and your current
            conversation carries over.
          </DialogDescription>
        </DialogHeader>
        <ul className="grid gap-2 text-sm">
          {BENEFITS.map((benefit) => (
            <li key={benefit} className="flex items-start gap-2">
              <Check className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
              <span>{benefit}</span>
            </li>
          ))}
        </ul>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Maybe later
          </Button>
          <Button onClick={() => navigate('/auth')}>Sign in — it&apos;s free</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
