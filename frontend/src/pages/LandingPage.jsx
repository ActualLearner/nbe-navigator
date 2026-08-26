import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  Check,
  Download,
  Languages,
  Library,
  Lock,
  MessageCircle,
  Paperclip,
  Pin,
  Plus,
  RefreshCw,
  Scale,
} from 'lucide-react'
import AppTopbar from '../components/AppTopbar'
import BrandLockup from '../components/brand/BrandLockup'
import Guilloche from '../components/brand/Guilloche'
import Seo from '../components/Seo'
import { useAuth } from '../hooks/useAuth'
import { useCountUp, useScramble } from '../hooks/useAnimatedNumber'
import { corpusStats, formatPublicationDate, recentDocuments } from '../data/documents'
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
@keyframes birr-fade-up {
  from { opacity: 0; transform: translateY(24px); }
  to { opacity: 1; transform: translateY(0); }
}
.landing-fade-up.is-revealed {
  animation: birr-fade-up .6s cubic-bezier(.16, 1, .3, 1) both;
  animation-delay: var(--reveal-delay, 0ms);
}
`

const prefersReducedMotion = () =>
  typeof window !== 'undefined' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

/*
  Scroll-reveal wrapper (GoRouter-style fade-up). SSG-safe: content renders
  fully visible; the hidden state is applied only after mount, then the
  fade-up animation runs as the block enters view. `delay` staggers siblings.
*/
function Reveal({ className, delay = 0, children }) {
  const ref = useRef(null)

  useEffect(() => {
    const el = ref.current
    if (!el || prefersReducedMotion()) return undefined
    el.classList.add('landing-fade-up')
    if (delay) el.style.setProperty('--reveal-delay', `${delay}ms`)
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
  }, [delay])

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
    pinned: 'ONPS/01/2020 · Payment Instrument Issuers',
    sources: [
      { title: 'Licensing of Payment Instrument Issuers', meta: 'Directive ONPS/01/2020' },
      { title: 'Amendment Directive', meta: '2023' },
    ],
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
    pinned: null,
    sources: [],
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
    pinned: null,
    sources: [{ title: 'Foreign Exchange Directive FXD/81/2024', meta: 'Amendment No. 2 · March 2024' }],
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

  const qa = DEMO_QA[qIndex]
  const statusLabel =
    phase === 'typing' ? 'composing' : phase === 'thinking' ? 'searching corpus' : 'cited'

  return (
    <div ref={frameRef} className="mx-auto mt-12 w-full max-w-[760px] text-left">
      <div className="border-border/60 overflow-hidden rounded-2xl border bg-card/95 shadow-[0_20px_50px_-25px_rgba(15,23,42,0.25)] backdrop-blur-sm dark:shadow-[0_20px_60px_-25px_rgba(0,0,0,0.7)]">
        {/* Browser chrome */}
        <div className="flex items-center gap-2 border-b border-border/50 px-3 py-2.5 sm:px-4">
          <span className="flex gap-1.5">
            <i className="block size-2 rounded-full bg-border" />
            <i className="block size-2 rounded-full bg-border" />
            <i className="block size-2 rounded-full bg-border" />
          </span>
          <span className="flex items-center gap-1.5 rounded-md bg-secondary/60 px-2.5 py-1 font-mono text-[10.5px] text-muted-foreground">
            <Lock className="size-3" aria-hidden="true" />
            birrai.tech/chat
          </span>
          <span className="ml-auto flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
            <span
              className={cn(
                'inline-block size-1.5 rounded-full',
                phase === 'answer'
                  ? 'bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.45)]'
                  : 'animate-pulse bg-primary'
              )}
            />
            {statusLabel}
          </span>
        </div>

        <div className="flex h-[430px]">
          {/* Sessions rail */}
          <aside className="hidden w-[176px] shrink-0 flex-col border-r border-border/50 bg-secondary/30 p-2 sm:flex">
            <button
              type="button"
              tabIndex={-1}
              className="flex items-center gap-2 rounded-lg border border-dashed px-2.5 py-2 text-left text-xs text-muted-foreground"
              aria-hidden="true"
            >
              <Plus className="size-3.5" aria-hidden="true" /> New session
            </button>
            <p className="mb-1.5 mt-4 font-mono text-[9.5px] uppercase tracking-wider text-muted-foreground/70">
              Today
            </p>
            {['Payment issuer capital', 'Directive count · 2026'].map((t, i) => (
              <span
                key={t}
                className={cn(
                  'truncate rounded-md px-2.5 py-1.5 text-[11.5px]',
                  i === qIndex % 2
                    ? 'bg-primary/10 font-medium text-foreground'
                    : 'text-muted-foreground'
                )}
              >
                {t}
              </span>
            ))}
            <p className="mb-1.5 mt-4 font-mono text-[9.5px] uppercase tracking-wider text-muted-foreground/70">
              Earlier
            </p>
            <span className="truncate rounded-md px-2.5 py-1.5 text-[11.5px] text-muted-foreground">
              FX availability check
            </span>
            <span className="truncate rounded-md px-2.5 py-1.5 text-[11.5px] text-muted-foreground">
              Bulletin recap · Q1
            </span>
            <span className="mt-auto px-2.5 pt-3 font-mono text-[9.5px] uppercase tracking-wider text-muted-foreground/70">
              12 sessions
            </span>
          </aside>

          {/* Conversation column */}
          <div className="flex min-w-0 flex-1 flex-col">
            {/* Context bar */}
            <div className="flex items-center gap-2 border-b border-border/50 px-3.5 py-2 sm:px-4">
              <span className="inline-flex min-w-0 items-center gap-1.5 rounded-md border border-primary/25 bg-primary/10 px-2 py-1 text-[10.5px] font-medium text-primary">
                <Pin className="size-3 shrink-0" aria-hidden="true" />
                <span className="truncate">{qa.pinned || 'Whole corpus'}</span>
              </span>
              <span className="ml-auto hidden flex-none font-mono text-[10px] uppercase tracking-wider text-muted-foreground/70 sm:inline">
                Birr AI · NBE corpus
              </span>
            </div>

            {/* Messages */}
            <div className="min-h-0 flex-1 space-y-4 overflow-hidden px-3.5 py-4 sm:px-4" aria-live="off">
              <div className="mb-2 flex justify-end">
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

              {phase === 'answer' && (
                <div className="landing-fade">
                  <div className="rounded-2xl rounded-bl-sm border bg-background px-3.5 py-3">
                    {qa.answer}
                    {qa.sources.length > 0 && (
                      <div className="mt-3 border-t pt-2.5">
                        <p className="mb-1.5 font-mono text-[9.5px] uppercase tracking-wider text-muted-foreground/70">
                          Sources
                        </p>
                        {qa.sources.map(({ title, meta }) => (
                          <div key={title} className="flex items-center gap-2 py-1 text-[12px]">
                            <Check className="size-3.5 shrink-0 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
                            <span className="min-w-0 truncate">{title}</span>
                            <span className="ml-auto flex-none font-mono text-[10px] uppercase text-muted-foreground">
                              {meta}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Composer */}
            <div className="border-t border-border/50 px-3 py-2.5 sm:px-4">
              <div className="flex items-center gap-2.5 rounded-xl border bg-background px-3 py-2 shadow-sm">
                <Paperclip className="size-3.5 text-muted-foreground/60" aria-hidden="true" />
                <span className="flex-1 truncate text-sm text-muted-foreground/70">
                  Ask about the collection…
                </span>
                <span className="hidden rounded border px-1.5 py-0.5 font-mono text-[9.5px] uppercase tracking-wide text-muted-foreground sm:inline">
                  NBE corpus
                </span>
                <span className="grid size-7 place-items-center rounded-lg bg-primary text-primary-foreground">
                  <ArrowUp className="size-3.5" aria-hidden="true" />
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

    </div>
  )
}

/* ---------- Corpus facts wall ---------- */

function FactsWall() {
  const docsValue = corpusStats.documents.toLocaleString('en')
  const docsRef = useScramble(docsValue)
  const directivesRef = useCountUp(corpusStats.directives, { delay: 120 })
  const yearsRef = useCountUp(corpusStats.yearsCovered, { delay: 240 })
  const categoriesRef = useCountUp(corpusStats.categories, { delay: 360 })

  const facts = [
    { ref: docsRef, fallback: docsValue, label: 'Official documents indexed' },
    { ref: directivesRef, fallback: String(corpusStats.directives), label: 'Directives' },
    { ref: yearsRef, fallback: String(corpusStats.yearsCovered), label: 'Years covered' },
    { ref: categoriesRef, fallback: String(corpusStats.categories), label: 'Categories harvested' },
  ]

  return (
    <div className="border-border/40 bg-muted/10 border-y">
      <div className="container grid grid-cols-2 gap-8 py-10 md:grid-cols-4 md:gap-12 md:py-12">
        {facts.map(({ ref, fallback, label }) => (
          <div key={label} className="flex flex-col items-center text-center">
            <span ref={ref} className="stat-digits text-2xl font-bold tracking-tight tabular-nums sm:text-3xl">
              {fallback}
            </span>
            <span className="mt-1.5 text-xs text-muted-foreground">{label}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

/* ---------- Marquee ticker (real snapshot titles) ---------- */

const TICKER_ITEMS = recentDocuments
  .concat([...recentDocuments].reverse())
  .slice(0, 6)
  .map((doc) => [
    formatPublicationDate(doc.publication_date) || 'NBE',
    (doc.title || '').replace(/\.pdf$/i, '').slice(0, 60),
  ])

function TickerList({ hidden }) {
  return (
    <ul
      className="landing-marquee-track flex min-w-max flex-none items-center gap-10 pr-10"
      aria-hidden={hidden || undefined}
    >
      {TICKER_ITEMS.map(([ref, title], index) => (
        <li key={`${ref}-${index}`} className="whitespace-nowrap font-mono text-xs text-muted-foreground">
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
      aria-label="Recently indexed documents"
    >
      <TickerList />
      <TickerList hidden />
    </div>
  )
}

/* ---------- Numbered editorial sections ---------- */

function SectionHead({ overline, title, text, center = false, className = '' }) {
  return (
    <div className={cn(center && 'text-center', 'mb-14 max-w-lg md:mb-20', center && 'mx-auto', className)}>
      <p className="mb-3 text-xs font-medium uppercase tracking-widest text-muted-foreground">{overline}</p>
      <h2 className="text-2xl font-bold leading-tight tracking-tight sm:text-3xl">{title}</h2>
      {text && (
        <p className={cn('mt-4 text-sm leading-relaxed text-muted-foreground md:text-base', !center && 'max-w-xl')}>
          {text}
        </p>
      )}
    </div>
  )
}

const CORE_FEATURES = [
  {
    number: '01',
    title: 'Grounded answers',
    wide: true,
    icon: BookOpen,
    text: 'Every substantive claim carries its citation, separated visually from the prose — and each citation links straight to the official file on its source website. We never re-host or proxy the documents.',
    chips: ['Source-linked', 'Official PDFs', 'One click to verify', 'No re-hosting'],
  },
  {
    number: '02',
    title: 'Exact counts',
    text: '"How many directives this year?" hits the database directly — a COUNT(*), not an estimate from retrieved text.',
    chips: ['Counts', 'Availability', 'Comparisons'],
  },
  {
    number: '03',
    title: 'Context carries',
    text: 'Follow-ups resolve like conversation: "summarize it", "compare them" — or pin one document and stay scoped to it.',
    chips: ['Follow-ups', 'Pin a document', 'Scoped chat'],
  },
  {
    number: '04',
    title: 'Honest misses',
    text: 'If a document is not in the collection, Birr AI says so plainly instead of improvising around the gap.',
    chips: ['Fail closed', 'No vibes'],
  },
]

const SECONDARY_FEATURES = [
  {
    icon: RefreshCw,
    title: 'Fresh by construction',
    text: 'The index re-harvests hourly from official source websites, with publication dates parsed from the documents themselves.',
  },
  {
    icon: Languages,
    title: 'English-only extraction',
    text: 'Amharic-script pages are filtered deterministically before indexing, so answers stay in clean English.',
  },
  {
    icon: Library,
    title: 'Multi-source by design',
    text: 'National Bank of Ethiopia, Ethiopian Securities Exchange, Capital Market Authority, and Ministry of Revenue — one index, more sources on the way.',
  },
  {
    icon: Scale,
    title: 'Independent by design',
    text: 'Not an official product of any listed institution. Sources sit beside answers so verification is always one click away.',
  },
]

const STEPS = [
  {
    icon: BookOpen,
    title: 'Browse',
    text: 'Search and filter the full index of official documents — directives, proclamations, notices, reports.',
  },
  {
    icon: MessageCircle,
    title: 'Ask',
    text: 'Question the collection in plain language, from a quick availability check to a cross-document comparison.',
  },
  {
    icon: Scale,
    title: 'Verify',
    text: 'Every answer cites the exact source file on its official website, so checking the original is always one click.',
  },
]

const FRESH_ROWS = recentDocuments.map((doc) => ({
  id: doc.id,
  date: doc.publication_date || '—',
  title: (doc.title || '').replace(/\.pdf$/i, ''),
  category: doc.category || 'Document',
  accent: doc.category === 'Directives',
}))

export default function LandingPage() {
  const { user } = useAuth()

  return (
    <div className="grain flex h-dvh flex-col overflow-hidden bg-background">
      <style>{LANDING_CSS}</style>
      <Seo
        title="Birr AI"
        description="Ask the public documents of Ethiopia's financial institutions — National Bank of Ethiopia directives, Ethiopian Securities Exchange rules, Capital Market Authority proclamations, and Ministry of Revenue tax law — or browse the full index, every answer linked back to the official source."
        path="/"
        jsonLd={{
          '@context': 'https://schema.org',
          '@type': 'WebSite',
          name: 'Birr AI',
          description:
            "Search and explore the public documents of Ethiopia's financial institutions — National Bank of Ethiopia, Ethiopian Securities Exchange, Capital Market Authority, and Ministry of Revenue.",
        }}
      />

      <AppTopbar user={user} />

      {/* App-shell scroll containment (same as chat/documents): the page
          scrolls inside this region only, so the navbar never shifts between
          pages due to the body scrollbar appearing/disappearing. */}
      <div className="min-h-0 flex-1 overflow-y-auto">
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
              Built on public documents of Ethiopia&apos;s financial institutions
            </span>
            <h1 className="mt-5 max-w-3xl text-balance font-display text-4xl leading-[1.05] sm:text-5xl md:text-6xl">
              Every regulator&apos;s document.
              <br />
              One <em className="not-italic text-primary">conversation</em> away.
            </h1>
            <p className="mt-6 max-w-xl text-pretty text-base leading-relaxed text-muted-foreground sm:text-lg">
              Ask the public documents of the National Bank of Ethiopia, the Ethiopian
              Securities Exchange, the Capital Market Authority, and the Ministry of Revenue —
              every answer linked back to the official source.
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

        {/* Corpus facts band */}
        <Reveal className="mt-16">
          <FactsWall />
        </Reveal>

        {/* Document ticker */}
        <Ticker />

        {/* Core features — GoRouter-style numbered grid */}
        <section className="relative z-10 px-6 py-24 md:py-32">
          <div className="mx-auto max-w-6xl">
            <Reveal>
              <SectionHead
                overline="Core features"
                title={
                  <>
                    Built for hard questions,
                    <br />
                    designed for honest answers.
                  </>
                }
                text="A chatbot that treats the corpus as data first: retrieval for prose, deterministic queries for facts, citations for everything."
              />
            </Reveal>
            <div className="border-border/40 bg-border/40 grid gap-px overflow-hidden rounded-xl border md:grid-cols-3">
              {CORE_FEATURES.map(({ number, title, text, chips, wide }, index) => (
                <Reveal
                  key={number}
                  delay={index * 100}
                  className={cn(
                    'group bg-background p-7 transition-colors duration-300 hover:bg-muted/20 md:p-8',
                    wide && 'md:col-span-2'
                  )}
                >
                  <div className="mb-3 flex items-center gap-3">
                    <span className="border-border/40 bg-muted text-muted-foreground flex size-7 items-center justify-center rounded-md border text-[10px] font-semibold tabular-nums">
                      {number}
                    </span>
                    <h3 className="text-sm font-semibold">{title}</h3>
                  </div>
                  <p className="text-sm leading-relaxed text-muted-foreground">{text}</p>
                  <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1.5">
                    {chips.map((chip, i) => (
                      <span key={chip} className="flex items-center gap-3 text-xs text-muted-foreground">
                        {i > 0 && (
                          <i aria-hidden="true" className="size-1 rounded-full bg-primary/40" />
                        )}
                        {chip}
                      </span>
                    ))}
                  </div>
                </Reveal>
              ))}
            </div>

            {/* Secondary feature columns with icons — its own band so the
                numbered grid above gets clear separation */}
            <section className="border-border/40 mt-20 border-t pt-16 md:pt-20">
              <div className="grid grid-cols-2 gap-x-8 gap-y-12 md:grid-cols-4 md:gap-12">
                {SECONDARY_FEATURES.map(({ icon: Icon, title, text }, index) => (
                  <Reveal key={title} delay={index * 100} className="flex flex-col items-center text-center">
                    <div className="border-border/50 bg-muted/30 mb-3 flex size-12 items-center justify-center rounded-xl border transition-colors hover:text-foreground">
                      <Icon className="size-5 text-muted-foreground" strokeWidth={1.5} aria-hidden="true" />
                    </div>
                    <h3 className="mb-1.5 text-sm font-semibold">{title}</h3>
                    <p className="max-w-[220px] text-xs leading-relaxed text-muted-foreground">{text}</p>
                  </Reveal>
                ))}
              </div>
            </section>
          </div>
        </section>

        {/* How it works — three centered steps */}
        <section className="border-border/40 relative z-10 border-t px-6 py-24 md:py-32">
          <div className="mx-auto max-w-6xl">
            <Reveal>
              <SectionHead center overline="How it works" title="Three steps to your answer" />
            </Reveal>
            <div className="grid gap-8 md:grid-cols-3 md:gap-12">
              {STEPS.map(({ icon: Icon, title, text }, index) => (
                <Reveal
                  key={title}
                  delay={index * 150}
                  className="relative flex flex-col items-center text-center"
                >
                  <div className="relative mb-6">
                    <div className="border-border/50 bg-muted/30 text-muted-foreground flex size-16 items-center justify-center rounded-2xl border transition-colors hover:text-foreground">
                      <Icon className="size-6" strokeWidth={1.5} aria-hidden="true" />
                    </div>
                    <div className="bg-foreground text-background absolute -top-2 -right-2 flex size-6 items-center justify-center rounded-full text-xs font-bold">
                      {index + 1}
                    </div>
                  </div>
                  <h3 className="mb-2 text-base font-semibold">{title}</h3>
                  <p className="max-w-[240px] text-sm leading-relaxed text-muted-foreground">{text}</p>
                </Reveal>
              ))}
            </div>
          </div>
        </section>

        {/* Index preview — the real product surface */}
        <section className="relative z-10 px-6 pb-24 md:pb-32">
          <div className="mx-auto max-w-6xl">
            <Reveal>
              <SectionHead
                overline="The index"
                title={
                  <>
                    Every document,
                    <br />
                    one click from the source.
                  </>
                }
                text="Search, filter by category and date, sort by newest — and jump straight to the download page on each document's official source website."
              />
            </Reveal>
            <Reveal delay={150}>
              <div className="overflow-hidden rounded-xl border bg-card">
                {FRESH_ROWS.map(({ id, date, title, category, accent }) => (
                  <Link
                    key={id}
                    to={`/documents/${id}`}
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
            </Reveal>
          </div>
        </section>

        {/* Final CTA */}
        <section className="relative z-10 mt-8 overflow-hidden border-t px-6 py-24 md:py-32">
          <div
            aria-hidden="true"
            className="absolute inset-0 -z-10 opacity-20 dark:opacity-[0.08]"
            style={{
              background:
                'radial-gradient(50% 50% at 30% 50%, rgba(180, 83, 9, 0.7) 0%, transparent 70%), radial-gradient(40% 40% at 70% 40%, rgba(234, 138, 60, 0.55) 0%, transparent 70%)',
            }}
          />
          <span
            aria-hidden="true"
            className="pointer-events-none absolute select-none font-display leading-none text-foreground/[0.04] dark:text-foreground/[0.06]"
            style={{ fontSize: 'clamp(220px, 30vw, 460px)', right: '-4vw', bottom: '-0.18em' }}
          >
            ብር
          </span>
          <Reveal className="relative z-10 mx-auto max-w-2xl text-center">
            <h2 className="text-2xl font-bold leading-tight tracking-tight sm:text-3xl md:text-4xl">
              Ready to explore the corpus?
              <br />
              <span className="bg-gradient-to-r from-primary via-[#e0821b] to-amber-400 bg-clip-text text-transparent">
                Start with a question.
              </span>
            </h2>
            <p className="mx-auto mt-5 max-w-md text-sm leading-relaxed text-muted-foreground/80 md:text-base">
              Free during beta. Start as a guest — no account needed to ask your first question.
            </p>
            <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
              <Button
                size="lg"
                className="w-full transition-transform hover:scale-[1.02] active:scale-[0.98] sm:w-auto"
                asChild
              >
                <Link to="/chat">
                  Open Birr AI <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
              <Button size="lg" variant="outline" className="w-full sm:w-auto" asChild>
                <Link to="/documents">Browse the index</Link>
              </Button>
            </div>
          </Reveal>
        </section>
      </main>

      <footer className="border-t">
        <div className="container flex flex-col items-center justify-between gap-3 py-8 text-center text-xs leading-relaxed text-muted-foreground sm:flex-row sm:text-left">
          <BrandLockup size="sm" to="/" showSubtitle={false} />
          <p className="max-w-xl">
            Birr AI is an independent tool and not an official product of any of the listed
            institutions. It does not provide legal or compliance advice — always verify
            against the official source documents.
          </p>
        </div>
      </footer>
      </div>
    </div>
  )
}
