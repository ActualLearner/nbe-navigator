import { Link } from 'react-router-dom'
import BrandLockup from './brand/BrandLockup'

// Company-standard marketing footer: brand + blurb on the left, link columns
// on the right, bottom bar with copyright and the non-affiliation disclaimer.
// Only links that exist as routes — no dead ends.
const COLUMNS = [
  {
    overline: 'Product',
    links: [
      { label: 'Ask Birr AI', to: '/chat' },
      { label: 'Document index', to: '/documents' },
      { label: 'Account & alerts', to: '/account' },
    ],
  },
  {
    overline: 'Legal',
    links: [
      { label: 'Privacy policy', to: '/privacy' },
      { label: 'Terms of service', to: '/terms' },
    ],
  },
]

export default function Footer() {
  return (
    <footer className="border-t">
      <div className="container grid gap-10 py-12 md:grid-cols-[minmax(0,1fr)_auto_auto] md:gap-24">
        <div className="max-w-sm">
          <BrandLockup size="sm" to="/" />
          <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
            Navigate the public documents of Ethiopia&apos;s financial institutions —
            directives, proclamations, notices, and tax law — with answers linked
            to the official source.
          </p>
          <a
            href="mailto:support@birrai.tech"
            className="mt-3 inline-block text-xs font-medium text-primary hover:underline"
          >
            support@birrai.tech
          </a>
        </div>
        {COLUMNS.map(({ overline, links }) => (
          <nav key={overline} aria-label={overline}>
            <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted-foreground">
              {overline}
            </p>
            <ul className="mt-3 space-y-2">
              {links.map(({ label, to }) => (
                <li key={label}>
                  <Link
                    to={to}
                    className="text-xs text-muted-foreground transition-colors hover:text-foreground"
                  >
                    {label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        ))}
      </div>
      <div className="border-t">
        <div className="container flex flex-col gap-2 py-5 text-xs leading-relaxed text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
          <p>© {new Date().getFullYear()} Birr AI. All rights reserved.</p>
          <p className="max-w-xl">
            Birr AI is an independent tool and not an official product of any of the listed
            institutions. It does not provide legal or compliance advice — always verify
            against the official source documents.
          </p>
        </div>
      </div>
    </footer>
  )
}
