import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  analyticsConfigured,
  analyticsConsent,
  grantAnalyticsConsent,
  declineAnalyticsConsent,
} from '@/lib/posthog'
import { Button } from '@/components/ui/button'

/*
  Analytics consent banner. Client-only (state flips in an effect, so the
  prerendered HTML matches) and shown only while the choice is undecided and
  analytics is actually configured. Dismissal persists via the consent module.
*/
export default function ConsentBanner() {
  const [visible, setVisible] = useState(false)

  useEffect(() => {
    if (analyticsConfigured && analyticsConsent() === null) setVisible(true)
  }, [])

  if (!visible) return null

  return (
    <div
      role="dialog"
      aria-label="Analytics consent"
      className="border-border/60 fixed inset-x-0 bottom-0 z-50 border-t bg-background/95 backdrop-blur"
    >
      <div className="container flex flex-col gap-3 py-4 sm:flex-row sm:items-center">
        <p className="flex-1 text-sm leading-relaxed text-muted-foreground">
          We use privacy-friendly analytics (EU-hosted — no ads, no data selling) to improve
          Birr AI. See the{' '}
          <Link to="/privacy" className="text-primary hover:underline">privacy policy</Link>.
        </p>
        <div className="flex shrink-0 gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              declineAnalyticsConsent()
              setVisible(false)
            }}
          >
            Decline
          </Button>
          <Button
            size="sm"
            onClick={() => {
              grantAnalyticsConsent()
              setVisible(false)
            }}
          >
            Accept
          </Button>
        </div>
      </div>
    </div>
  )
}
