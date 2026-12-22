import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  BookOpen,
  Languages,
  Library,
  MessageCircle,
  RefreshCw,
  Scale,
} from 'lucide-react'
import AppTopbar from '../components/AppTopbar'
import LandingHero from '../components/landing/LandingHero'
import Seo from '../components/Seo'
import Footer from '../components/Footer'
import { useAuth } from '../hooks/useAuth'
import { useCountUp, useScramble } from '../hooks/useAnimatedNumber'
import { corpusStats, formatPublicationDate, recentDocuments } from '../data/documents'
import { topics } from '../data/topics'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

/* Page-scoped keyframes/classes (index.css is owned elsewhere). */
const LANDING_CSS = `
@keyframes birr-marquee { to { transform: translateX(-100%); } }
.landing-marquee-track { animation: birr-marquee 55s linear infinite; }
.landing-marquee:hover .landing-marquee-track { animation-play-state: paused; }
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
function Reveal({ className = '', delay = 0, children }) {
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
            <span ref={ref} className="stat-digits text-2xl font-normal tracking-tight tabular-nums sm:text-3xl">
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

function TickerList({ hidden = false }) {
  return (
    <ul
      className="landing-marquee-track flex min-w-max flex-none items-center gap-10 pr-10"
      aria-hidden={hidden || undefined}
    >
      {TICKER_ITEMS.map(([ref, title], index) => (
        <li key={`${ref}-${index}`} className="whitespace-nowrap text-xs text-muted-foreground">
          <b className="font-normal text-primary">{ref}</b> {title}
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

function SectionHead({ overline, title, text = '', center = false, className = '' }) {
  return (
    <div className={cn(center && 'text-center', 'mb-14 max-w-lg md:mb-20', center && 'mx-auto', className)}>
      <p className="mb-3 text-xs font-normal text-muted-foreground">{overline}</p>
      <h2 className="text-2xl font-normal leading-tight tracking-tight sm:text-3xl">{title}</h2>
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

function LandingPage() {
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
        <LandingHero />

        {/* Corpus facts band */}
        <Reveal className="mt-16">
          <FactsWall />
        </Reveal>

        {/* Document ticker */}
        <Ticker />

        {/* Topics: the quickest way in for someone with a subject, not a document */}
        <section className="relative z-10 px-6 pt-24 md:pt-32">
          <div className="mx-auto max-w-6xl">
            <Reveal>
              <SectionHead
                overline="Topics"
                title="Start with your subject"
                text="The documents to read first, in plain words."
              />
            </Reveal>
            <ul className="border-border/40 border-b">
              {topics.map(({ slug, name, intro }) => (
                <li key={slug} className="border-border/40 border-t">
                  <Link
                    to={`/topics/${slug}`}
                    className="grid items-center gap-x-8 gap-y-1 px-1 py-5 transition-colors hover:text-primary md:grid-cols-[260px_1fr_auto]"
                  >
                    <span>{name}</span>
                    <span className="text-sm leading-relaxed text-muted-foreground">{intro}</span>
                    <ArrowRight className="hidden size-4 text-muted-foreground md:block" aria-hidden="true" />
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        </section>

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
                    <span className="border-border/40 bg-muted text-muted-foreground flex size-7 items-center justify-center rounded-md border text-[10px] font-normal tabular-nums">
                      {number}
                    </span>
                    <h3 className="text-sm font-normal">{title}</h3>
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
                    <h3 className="mb-1.5 text-sm font-normal">{title}</h3>
                    <p className="max-w-[220px] text-xs leading-relaxed text-muted-foreground">{text}</p>
                  </Reveal>
                ))}
              </div>
            </section>
          </div>
        </section>

        {/* How it works — three centered steps */}
        <section id="how-birr-works" className="border-border/40 relative z-10 border-t px-6 py-24 md:py-32">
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
                    <div className="bg-foreground text-background absolute -top-2 -right-2 flex size-6 items-center justify-center rounded-full text-xs font-normal">
                      {index + 1}
                    </div>
                  </div>
                  <h3 className="mb-2 text-base font-normal">{title}</h3>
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
                    <span className="text-xs text-muted-foreground">{date}</span>
                    <span className="col-span-2 truncate text-sm sm:col-span-1">{title}</span>
                    <span
                      className={cn(
                        'hidden rounded border px-2 py-0.5 text-[10px] sm:inline-flex',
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
                  className="flex items-center gap-1.5 border-t px-5 py-3 text-[11px] text-primary transition-colors hover:bg-secondary"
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
            <h2 className="text-2xl font-normal leading-tight tracking-tight sm:text-3xl md:text-4xl">
              Ready to explore the corpus?
              <br />
              <span className="bg-gradient-to-r from-primary via-[#e0821b] to-amber-400 bg-clip-text text-transparent">
                Start with a question.
              </span>
            </h2>
            <p className="mx-auto mt-5 max-w-md text-sm leading-relaxed text-muted-foreground/80 md:text-base">
              Free during beta. No account needed to ask your first question.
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

      <Footer />
      </div>
    </div>
  )
}

export { LandingPage as Component }
export default LandingPage
