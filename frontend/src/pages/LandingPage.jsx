import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, ArrowUpRight, Download } from 'lucide-react'
import AppTopbar from '../components/AppTopbar'
import BrandLockup from '../components/brand/BrandLockup'
import Guilloche from '../components/brand/Guilloche'
import Seo from '../components/Seo'
import { useAuth } from '../hooks/useAuth'
import { useCountUp, useScramble } from '../hooks/useAnimatedNumber'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

/* Page-scoped keyframes/classes (index.css is owned elsewhere). */
const LANDING_CSS = `
@keyframes birr-marquee { to { transform: translateX(-100%); } }
.landing-marquee-track { animation: birr-marquee 55s linear infinite; }
.landing-marquee:hover .landing-marquee-track { animation-play-state: paused; }
@keyframes birr-think { 40% { transform: translateY(-4px); opacity: .5; } }
.landing-think i { animation: birr-think 1.2s ease-in-out infinite; }
.landing-think i:nth-child(2) { animation-delay: .15s; }
.landing-think i:nth-child(3) { animation-delay: .3s; }
@keyframes birr-fade { from { opacity: 0; transform: translateY(6px); } }
.landing-fade { animation: birr-fade .5s ease both; }
.landing-reveal { opacity: 0; transform: translateY(12px); transition: opacity .55s ease, transform .55s ease; }
.landing-reveal.is-revealed { opacity: 1; transform: none; }
`

const prefersReducedMotion = () =>
  typeof window !== 'undefined' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

/*
  Scroll-reveal wrapper. SSG-safe: content renders fully visible; the hidden
  state is applied only after mount, then removed as the block enters view.
*/
function Reveal({ className, children }) {
  const ref = useRef(null)

  useEffect(() => {
    const el = ref.current
    if (!el || prefersReducedMotion()) return undefined
    el.classList.add('landing-reveal')
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-revealed')
            io.unobserve(entry.target)
          }
        })
      },
      { threshold: 0.12 }
    )
    io.observe(el)
    return () => io.disconnect()
  }, [])

  return (
    <div ref={ref} className={className}>
      {children}
    </div>
  )
}

/* ---------- Autotyping demo ---------- */

function CiteChip({ children }) {
  return (
    <span className="inline-flex cursor-default items-center gap-1 rounded-md border px-2 py-1.5 font-mono text-[11px] text-primary transition-colors hover:border-primary/50">
      {children}
    </span>
  )
}

function DemoDocRow({ category, title, date }) {
  return (
    <div className="flex items-baseline gap-2.5 px-3 py-2 text-[13px]">
      <span className="flex-none rounded bg-primary/10 px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wide text-primary">
        {category}
      </span>
      <span className="min-w-0 truncate">{title}</span>
      <span className="ml-auto flex-none font-mono text-[11px] uppercase text-muted-foreground">{date}</span>
    </div>
  )
}

const DEMO_QA = [
  {
    q: 'What are the minimum capital requirements for payment instrument issuers?',
    answer: (
      <>
        <p className="text-sm leading-relaxed text-foreground/90">
          Under <b className="font-semibold text-foreground">Directive ONPS/01/2020</b>, a payment
          instrument issuer must maintain a minimum paid-up capital of{' '}
          <b className="font-semibold text-foreground">Birr 50 million</b>. Licensed banks and
          microfinance institutions instead apply for authorization, with capital assessed at the
          institutional level.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <CiteChip>[1] ONPS/01/2020 · Licensing of Payment Instrument Issuers</CiteChip>
          <CiteChip>[2] Amendment Directive · 2023</CiteChip>
        </div>
      </>
    ),
  },
  {
    q: 'How many directives did NBE release this year?',
    answer: (
      <>
        <p className="text-sm leading-relaxed text-foreground/90">
          NBE has released <b className="font-semibold text-foreground">14 directives</b> so far in
          2026. The most recent:
        </p>
        <div className="mt-3 divide-y overflow-hidden rounded-lg border">
          <DemoDocRow category="Directive" title="Foreign Exchange Allocation FXD/92/2026" date="Jul 2026" />
          <DemoDocRow category="Directive" title="Reserve Requirement MFA/RR/12/2026" date="Jul 2026" />
          <DemoDocRow category="Directive" title="Franco Valuta Imports Settlement" date="Feb 2026" />
        </div>
      </>
    ),
  },
  {
    q: 'Do you have the FX directive from March 2024?',
    answer: (
      <>
        <p className="text-sm leading-relaxed text-foreground/90">
          Yes — one document matches:{' '}
          <b className="font-semibold text-foreground">
            Foreign Exchange Directive FXD/81/2024, Amendment No. 2
          </b>
          , published March 2024.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <CiteChip>
            Open document <ArrowUpRight className="h-3 w-3" />
          </CiteChip>
          <CiteChip>
            <Download className="h-3 w-3" /> Download official PDF
          </CiteChip>
        </div>
      </>
    ),
  },
]

/*
  Browser-framed chat that types three questions in a loop. SSG renders the
  final state of Q1 (initial state below); the animation loop only starts after
  mount, only while on screen, and never under prefers-reduced-motion.
*/
function DemoFrame() {
  const [animating, setAnimating] = useState(false)
  const [inView, setInView] = useState(false)
  const [qIndex, setQIndex] = useState(0)
  const [typed, setTyped] = useState(DEMO_QA[0].q)
  const [phase, setPhase] = useState('answer') // typing | thinking | answer
  const frameRef = useRef(null)
  const nextRef = useRef(0)

  useEffect(() => {
    if (prefersReducedMotion()) return undefined
    setAnimating(true)
    const el = frameRef.current
    if (!el) return undefined
    const io = new IntersectionObserver(
      ([entry]) => setInView(entry.isIntersecting),
      { threshold: 0.35 }
    )
    io.observe(el)
    return () => io.disconnect()
  }, [])

  useEffect(() => {
    if (!animating || !inView) return undefined
    let cancelled = false
    let timer
    const wait = (ms) =>
      new Promise((resolve) => {
        timer = setTimeout(resolve, ms)
      })

    async function run() {
      let i = nextRef.current
      while (!cancelled) {
        const question = DEMO_QA[i].q
        setQIndex(i)
        setPhase('typing')
        setTyped('')
        for (let c = 1; c <= question.length; c += 1) {
          await wait(28 + Math.random() * 40)
          if (cancelled) return
          setTyped(question.slice(0, c))
        }
        setPhase('thinking')
        await wait(900)
        if (cancelled) return
        setPhase('answer')
        await wait(4600)
        if (cancelled) return
        i = (i + 1) % DEMO_QA.length
        nextRef.current = i
      }
    }
    run()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [animating, inView])

  return (
    <div ref={frameRef} className="mx-auto mt-12 w-full max-w-[720px] text-left">
      <div className="flex items-center gap-2 rounded-t-xl border border-b-0 bg-secondary/60 px-3.5 py-2.5">
        <i className="h-2 w-2 rounded-full bg-border" />
        <i className="h-2 w-2 rounded-full bg-border" />
        <i className="h-2 w-2 rounded-full bg-border" />
        <span className="ml-1.5 font-mono text-[11px] text-muted-foreground">birr-ai.et/chat</span>
      </div>
      <div className="min-h-[280px] rounded-b-xl border bg-card p-5 sm:p-6" aria-live="off">
        <div className="mb-4 flex justify-end">
          <div className="min-h-[38px] max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-3.5 py-2.5 text-sm text-primary-foreground">
            <span className={cn(phase === 'typing' && 'type-caret')}>{typed}</span>
          </div>
        </div>

        {phase === 'thinking' && (
          <div className="landing-think inline-flex gap-1 py-1" aria-hidden="true">
            <i className="h-1.5 w-1.5 rounded-full bg-muted-foreground" />
            <i className="h-1.5 w-1.5 rounded-full bg-muted-foreground" />
            <i className="h-1.5 w-1.5 rounded-full bg-muted-foreground" />
          </div>
        )}

        {phase === 'answer' && <div className="landing-fade">{DEMO_QA[qIndex].answer}</div>}
      </div>
    </div>
  )
}

/* ---------- Corpus facts wall ---------- */

function FactsWall() {
  const docsRef = useScramble('1,247')
  const directivesRef = useCountUp(207, { delay: 120 })
  const yearsRef = useCountUp(32, { delay: 240 })
  const categoriesRef = useCountUp(11, { delay: 360 })

  const facts = [
    { ref: docsRef, fallback: '1,247', label: 'Documents indexed' },
    { ref: directivesRef, fallback: '207', label: 'Directives' },
    { ref: yearsRef, fallback: '32', label: 'Years covered' },
    { ref: categoriesRef, fallback: '11', label: 'Categories harvested' },
  ]

  return (
    <div className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border lg:grid-cols-4">
      {facts.map(({ ref, fallback, label }) => (
        <div key={label} className="bg-card p-6">
          <span ref={ref} className="stat-digits block text-3xl text-foreground sm:text-[32px]">
            {fallback}
          </span>
          <span className="mt-2.5 block font-mono text-[11px] uppercase tracking-wider text-muted-foreground">
            {label}
          </span>
        </div>
      ))}
    </div>
  )
}

/* ---------- Marquee ticker ---------- */

const TICKER_ITEMS = [
  ['FXD/92/2026', 'Foreign Exchange Allocation & Utilisation'],
  ['MFA/RR/12/2026', 'Reserve Requirement Directive'],
  ['ONPS/01/2020', 'Payment Instrument Issuers Licensing'],
  ['1360/2025', 'Banking Business Proclamation'],
  ['Q3 2025/26', 'Quarterly Bulletin'],
  ['FIS/01/2024', 'Financial Stability Report'],
]

function TickerList({ hidden }) {
  return (
    <ul
      className="landing-marquee-track flex min-w-max flex-none items-center gap-10 pr-10"
      aria-hidden={hidden || undefined}
    >
      {TICKER_ITEMS.map(([ref, title]) => (
        <li key={ref} className="whitespace-nowrap font-mono text-xs text-muted-foreground">
          <b className="font-medium text-primary">{ref}</b> {title}
        </li>
      ))}
    </ul>
  )
}

function Ticker() {
  return (
    <div
      className="landing-marquee mt-16 flex overflow-hidden border-y py-3.5"
      aria-label="Recently indexed NBE documents"
    >
      <TickerList />
      <TickerList hidden />
    </div>
  )
}

/* ---------- Numbered editorial sections ---------- */

function SectionHead({ number, title, text }) {
  return (
    <div className="border-t pt-8">
      <span className="font-mono text-xs text-primary">{number}</span>
      <h2 className="mt-4 max-w-xl font-display text-2xl sm:text-3xl">{title}</h2>
      {text && <p className="mt-3 max-w-xl text-[15px] leading-relaxed text-muted-foreground">{text}</p>}
    </div>
  )
}

const FEATURE_CELLS = [
  {
    overline: 'Grounded answers',
    title: 'Citations, not vibes',
    text: "Answers separate prose from evidence. Counts come from the database, never estimated from retrieved text — when we say 14 directives, it's a COUNT(*), not a guess.",
    span: 'sm:col-span-4',
  },
  {
    overline: 'Follow-ups',
    title: 'Context carries',
    text: '"Summarize it." "Compare them." Pronouns resolve against your conversation.',
    span: 'sm:col-span-2',
  },
  {
    overline: 'Scoped chat',
    title: 'Pin a document',
    text: 'Open any document and ask questions scoped to just that file.',
    span: 'sm:col-span-2',
  },
  {
    overline: 'Availability',
    title: 'Honest misses',
    text: "If a document isn't in the collection, Birr AI says so instead of improvising.",
    span: 'sm:col-span-2',
  },
  {
    overline: 'Recency',
    title: "What's new",
    text: '"What did NBE release last quarter?" resolves against real publication dates.',
    span: 'sm:col-span-2',
  },
]

const FRESH_ROWS = [
  {
    date: '2026-07-21',
    title: 'Directive on Foreign Exchange Allocation and Utilisation No. FXD/92/2026',
    category: 'Directive',
    accent: true,
  },
  {
    date: '2026-07-18',
    title: 'Public Notice on Interest Rate Corridor Adjustment',
    category: 'Notice',
  },
  {
    date: '2026-07-11',
    title: 'Quarterly Macroeconomic and Financial Sector Report — Q3 2025/26',
    category: 'Report',
  },
  {
    date: '2026-07-02',
    title: 'Reserve Requirement Directive No. MFA/RR/12/2026',
    category: 'Directive',
    accent: true,
  },
]

export default function LandingPage() {
  const { user } = useAuth()

  return (
    <div className="grain min-h-dvh bg-background">
      <style>{LANDING_CSS}</style>
      <Seo
        title="Birr AI · Every NBE document. One conversation away."
        description="Ask the public documents of the National Bank of Ethiopia in plain language, or browse the full index of directives, proclamations, notices, and reports — every answer linked back to the official source."
        path="/"
        jsonLd={{
          '@context': 'https://schema.org',
          '@type': 'WebSite',
          name: 'Birr AI',
          description: 'Search and explore public National Bank of Ethiopia documents.',
        }}
      />

      <AppTopbar user={user} />

      <main>
        {/* Hero */}
        <section className="relative overflow-hidden">
          <div className="hero-glow" />
          <div className="bg-dots" />
          <Guilloche
            className="-top-40 -right-44 h-[680px] w-[680px] opacity-[0.08] dark:opacity-[0.11]"
            style={{
              maskImage: 'linear-gradient(to bottom, #000 55%, transparent)',
              WebkitMaskImage: 'linear-gradient(to bottom, #000 55%, transparent)',
            }}
          />

          <div className="container relative z-10 flex flex-col items-center pb-16 pt-20 text-center sm:pt-24">
            <span className="font-mono text-[11px] uppercase tracking-[0.1em] text-muted-foreground">
              Built on public documents of the National Bank of Ethiopia
            </span>
            <h1 className="mt-5 max-w-3xl text-balance font-display text-4xl leading-[1.05] sm:text-5xl md:text-6xl">
              Every NBE document.
              <br />
              One <em className="not-italic text-primary">conversation</em> away.
            </h1>
            <p className="mt-6 max-w-xl text-pretty text-base leading-relaxed text-muted-foreground sm:text-lg">
              Ask in plain language, or browse the full index of directives, proclamations,
              notices, and reports — every answer linked back to the official source.
            </p>
            <div className="mt-8 flex flex-col items-center gap-3 sm:flex-row">
              <Button
                size="lg"
                className="w-full transition-transform hover:scale-[1.02] active:scale-[0.98] sm:w-auto"
                asChild
              >
                <Link to="/chat">
                  Ask Birr AI <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
              <Button size="lg" variant="outline" className="w-full sm:w-auto" asChild>
                <Link to="/documents">Browse the index</Link>
              </Button>
            </div>

            <DemoFrame />
          </div>
        </section>

        {/* Corpus facts wall */}
        <Reveal className="container mt-16">
          <FactsWall />
        </Reveal>

        {/* Document ticker */}
        <Ticker />

        <div className="container mt-20 space-y-20 pb-4">
          {/* 01 — Ask */}
          <Reveal>
            <section>
              <SectionHead
                number="01"
                title="Ask like you'd ask a colleague."
                text="Content questions, exact counts, availability checks, comparisons — the collection answers in plain language, and every substantive claim carries its source."
              />
              <div className="mt-8 grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-6">
                {FEATURE_CELLS.map(({ overline, title, text, span }) => (
                  <div key={title} className={cn('bg-card p-6', span)}>
                    <span className="font-mono text-[10.5px] uppercase tracking-[0.1em] text-primary">
                      {overline}
                    </span>
                    <h3 className="mb-2 mt-2.5 font-display text-lg">{title}</h3>
                    <p className="text-[13.5px] leading-relaxed text-muted-foreground">{text}</p>
                  </div>
                ))}
              </div>
            </section>
          </Reveal>

          {/* 02 — Index */}
          <Reveal>
            <section>
              <SectionHead
                number="02"
                title="A real index, synced nightly."
                text="Search, filter by category and date, sort by newest — and jump straight to the official download on nbe.gov.et. We never re-host or proxy files."
              />
              <div className="mt-8 overflow-hidden rounded-xl border bg-card">
                {FRESH_ROWS.map(({ date, title, category, accent }) => (
                  <Link
                    key={title}
                    to="/documents"
                    className="grid grid-cols-[auto_1fr] items-center gap-x-4 gap-y-1 border-t px-5 py-3.5 transition-colors first:border-t-0 hover:bg-secondary sm:grid-cols-[92px_1fr_auto]"
                  >
                    <span className="font-mono text-xs text-muted-foreground">{date}</span>
                    <span className="col-span-2 truncate text-sm sm:col-span-1">{title}</span>
                    <span
                      className={cn(
                        'hidden rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wide sm:inline-flex',
                        accent
                          ? 'border-primary/30 bg-primary/10 text-primary'
                          : 'text-muted-foreground'
                      )}
                    >
                      {category}
                    </span>
                  </Link>
                ))}
                <Link
                  to="/documents"
                  className="flex items-center gap-1.5 border-t px-5 py-3 font-mono text-[11px] uppercase tracking-wide text-primary transition-colors hover:bg-secondary"
                >
                  All documents <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
            </section>
          </Reveal>

          {/* 03 — Verify */}
          <Reveal>
            <section>
              <SectionHead
                number="03"
                title="Verify everything."
                text="Birr AI is an independent tool, not an official NBE product. Sources are separated from answers by design, so checking the original text is always one click."
              />
            </section>
          </Reveal>
        </div>

        {/* Final CTA */}
        <section className="relative mt-20 overflow-hidden border-t">
          <span
            aria-hidden="true"
            className="pointer-events-none absolute select-none font-display leading-none text-foreground/[0.04] dark:text-foreground/[0.06]"
            style={{ fontSize: 'clamp(220px, 30vw, 460px)', right: '-4vw', bottom: '-0.18em' }}
          >
            ብር
          </span>
          <div className="container relative z-10 flex flex-col items-center py-24 text-center sm:py-28">
            <h2 className="font-display text-3xl sm:text-4xl">Start with a question.</h2>
            <p className="mt-3 text-muted-foreground">
              Free during beta. Browsing the index requires no account at all.
            </p>
            <Button
              size="lg"
              className="mt-7 transition-transform hover:scale-[1.02] active:scale-[0.98]"
              asChild
            >
              <Link to="/chat">
                Open Birr AI <ArrowRight className="h-4 w-4" />
              </Link>
            </Button>
          </div>
        </section>
      </main>

      <footer className="border-t">
        <div className="container flex flex-col items-center justify-between gap-3 py-8 text-center text-xs leading-relaxed text-muted-foreground sm:flex-row sm:text-left">
          <BrandLockup size="sm" to="/" showSubtitle={false} />
          <p className="max-w-xl">
            Birr AI is an independent tool and not an official NBE product. It does not provide
            legal or compliance advice — always verify against the official source documents.
          </p>
        </div>
      </footer>
    </div>
  )
}
