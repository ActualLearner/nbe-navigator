import { Link } from 'react-router-dom'
import { Mail } from 'lucide-react'
import BrandLockup from './brand/BrandLockup'
import { Button } from '@/components/ui/button'

/*
  Company-standard marketing footer. Four zones on desktop: brand + blurb,
  Product links, Legal links, and a conversion card promoting document alerts
  (the retention feature). Every link resolves to a real route — no dead ends.
*/
const PRODUCT_LINKS = [
  { label: 'Ask Birr AI', to: '/chat' },
  { label: 'Document index', to: '/documents' },
  { label: 'Account & alerts', to: '/account' },
]

const LEGAL_LINKS = [
  { label: 'Privacy policy', to: '/privacy' },
  { label: 'Terms of service', to: '/terms' },
]

function LinkColumn({ overline, links }) {
  return (
    <nav aria-label={overline}>
      <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted-foreground">
        {overline}
      </p>
      <ul className="mt-3.5 space-y-2.5">
        {links.map(({ label, to }) => (
          <li key={label}>
            <Link
              to={to}
              className="text-[13px] text-muted-foreground transition-colors hover:text-foreground"
            >
              {label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  )
}

export default function Footer() {
  return (
    <footer className="border-border/40 border-t bg-muted/20">
      <div className="container grid gap-10 py-14 md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1.3fr)] md:gap-10">
        {/* Brand + blurb + contact */}
        <div className="max-w-xs">
          <BrandLockup size="sm" to="/" />
          <p className="mt-3 text-[13px] leading-relaxed text-muted-foreground">
            Navigate directives, proclamations, notices, and tax law from Ethiopia&apos;s
            financial institutions, with answers linked to the official source.
          </p>
          <a
            href="mailto:support@birrai.tech"
            className="mt-4 inline-flex items-center gap-1.5 text-[13px] font-medium text-primary transition-colors hover:underline"
          >
            <Mail className="h-3.5 w-3.5" aria-hidden="true" />
            support@birrai.tech
          </a>
        </div>

        <LinkColumn overline="Product" links={PRODUCT_LINKS} />
        <LinkColumn overline="Legal" links={LEGAL_LINKS} />

        {/* Retention CTA — alerts are the feature that keeps users current */}
        <div className="bg-card h-fit rounded-xl border p-5">
          <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-primary">
            Stay current
          </p>
          <p className="mt-2.5 text-[13px] leading-relaxed text-muted-foreground">
            Regulators publish weekly. Get an email the same day a new directive
            or notice lands in the index.
          </p>
          <Button size="sm" variant="outline" className="mt-4 w-full" asChild>
            <Link to="/account">Set up alerts</Link>
          </Button>
        </div>
      </div>

      <div className="border-border/40 border-t">
        <div className="container flex flex-col gap-2.5 py-5 text-xs leading-relaxed text-muted-foreground sm:flex-row sm:items-start sm:justify-between">
          <p className="shrink-0">© {new Date().getFullYear()} Birr AI. All rights reserved.</p>
          <p className="max-w-2xl sm:text-right">
            Independent and unaffiliated. Not legal advice, so always verify against official sources.
          </p>
        </div>
      </div>
    </footer>
  )
}
