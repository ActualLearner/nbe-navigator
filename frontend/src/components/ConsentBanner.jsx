import { useEffect, useRef, useState } from 'react'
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

  Every page shell is h-dvh with its own scrolling, so a fixed bar would sit on
  top of whatever is at the bottom: the chat composer's send button, the end of
  a list. While it's open, the shells give up the bar's height instead.
*/
export default function ConsentBanner() {
  const [visible, setVisible] = useState(false)
  const [height, setHeight] = useState(0)
  const bar = useRef(null)

  useEffect(() => {
    if (analyticsConfigured && analyticsConsent() === null) setVisible(true)
  }, [])

  useEffect(() => {
    const node = bar.current
    if (!visible || !node) return undefined
    const measure = () => setHeight(Math.ceil(node.getBoundingClientRect().height))
    measure()
    if (typeof ResizeObserver === 'undefined') return undefined
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    return () => observer.disconnect()
  }, [visible])

  if (!visible) return null

  return (
    <div
      ref={bar}
      role="dialog"
      aria-label="Analytics consent"
      className="border-border/60 fixed inset-x-0 bottom-0 z-50 border-t bg-background/95 backdrop-blur"
    >
      {height > 0 && <style>{`.h-dvh { height: calc(100dvh - ${height}px); }`}</style>}
      <div className="container flex flex-col gap-3 py-4 sm:flex-row sm:items-center">
        <p className="flex-1 text-sm leading-relaxed text-muted-foreground">
          We use privacy-friendly analytics (EU-hosted — no ads, no data selling) to improve
          Birr AI. See the{' '}
          <Link to="/privacy" className="text-primary hover:underline">privacy policy</Link>.
        </p>
        <div className="flex shrink-0 gap-2">
          <Button
            variant="secondary"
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
