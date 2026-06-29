import { Link, useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  ArrowUpRight,
  CheckCircle2,
  FileText,
  Library,
  Link as LinkIcon,
  Menu,
  MessageSquare,
  Search,
} from 'lucide-react'
import BrandLockup from '../components/brand/BrandLockup'
import ThemeToggle from '../components/ThemeToggle'
import Seo from '../components/Seo'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

const FEATURES = [
  {
    icon: MessageSquare,
    title: 'Ask with context',
    text: 'Query the collection for rules, summaries, counts, and recent releases — with follow-ups that remember the thread.',
  },
  {
    icon: Search,
    title: 'Search the index',
    text: 'Filter direct NBE downloads by category, file type, saved state, and publication year in one fast view.',
  },
  {
    icon: LinkIcon,
    title: 'Keep citations close',
    text: 'Every serious answer points back to the official file or source page before you rely on it.',
  },
]

const PROMPTS = [
  'Show me the most recent public notices.',
  'How many directives were published in 2024?',
  'Which documents mention mobile money?',
  'Summarize the latest directive on foreign exchange.',
]

const PREVIEW_DOCS = [
  { title: 'Payment instrument issuer requirements', meta: 'Directive · 2024' },
  { title: 'Foreign exchange public notice', meta: 'Public Notice · 2024' },
  { title: 'Mobile money interoperability guideline', meta: 'Guideline · 2023' },
]

export default function LandingPage() {
  const navigate = useNavigate()

  return (
    <div className="min-h-dvh bg-background">
      <Seo
        title="Birr AI · Navigate NBE documents by talking to them"
        description="Birr AI is a workspace for public National Bank of Ethiopia documents. Search direct downloads, ask cited questions, and keep the official source one click away."
        path="/"
        jsonLd={{
          '@context': 'https://schema.org',
          '@type': 'WebSite',
          name: 'Birr AI',
          description: 'Search and explore public National Bank of Ethiopia documents.',
        }}
      />
      {/* Topbar */}
      <header className="sticky top-0 z-40 border-b bg-background/80 backdrop-blur">
        <div className="flex h-14 items-center justify-between gap-4 px-4">
          <BrandLockup size="md" to="/" />
          <nav className="hidden items-center gap-1 sm:flex" aria-label="Primary">
            <Button variant="ghost" asChild>
              <Link to="/documents">Documents</Link>
            </Button>
            <Button variant="ghost" asChild>
              <Link to="/auth">Sign in</Link>
            </Button>
            <Button asChild>
              <Link to="/auth">Open workspace</Link>
            </Button>
            <ThemeToggle className="ml-1" />
          </nav>
          <div className="flex items-center gap-1 sm:hidden">
            <ThemeToggle />
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="icon" aria-label="Open navigation">
                  <Menu className="h-4 w-4" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-48">
                <DropdownMenuItem asChild><Link to="/documents">Documents</Link></DropdownMenuItem>
                <DropdownMenuItem asChild><Link to="/auth">Sign in</Link></DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem asChild><Link to="/auth">Open workspace</Link></DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
      </header>

      <main>
        {/* Hero */}
        <section className="container flex flex-col items-center pt-20 pb-14 text-center sm:pt-28">
          <h1 className="max-w-3xl text-balance font-display text-5xl leading-[1.05] sm:text-6xl md:text-7xl">
            Navigate every NBE document by talking to it.
          </h1>

          <p className="mt-6 max-w-xl text-pretty text-base leading-relaxed text-muted-foreground sm:text-lg">
            Birr AI is a workspace for National Bank of Ethiopia documents. Search direct
            downloads, ask cited questions, and keep the official source one click away.
          </p>

          <div className="mt-9 flex flex-col items-center gap-3 sm:flex-row">
            <Button size="lg" className="w-full sm:w-auto" onClick={() => navigate('/auth')}>
              Get started <ArrowRight className="h-4 w-4" />
            </Button>
            <Button size="lg" variant="outline" className="w-full sm:w-auto" onClick={() => navigate('/documents')}>
              <Search className="h-4 w-4" /> Read the index
            </Button>
          </div>

          <p className="mt-5 text-xs text-muted-foreground">
            Not an official NBE product · Not legal advice · Always links to the source
          </p>
        </section>

        {/* Product preview */}
        <section className="container pb-20">
          <Card className="mx-auto max-w-3xl overflow-hidden p-0">
            <div className="flex items-center justify-between border-b bg-muted/40 px-4 py-2.5">
              <span className="inline-flex items-center gap-2 font-mono text-xs text-muted-foreground">
                <span className="h-2 w-2 rounded-full bg-primary/70" /> Birr AI
              </span>
              <span className="font-mono text-xs text-muted-foreground">sources visible</span>
            </div>
            <div className="space-y-4 p-5">
              <div className="ml-auto max-w-[80%] rounded-lg rounded-br-sm bg-primary px-4 py-2.5 text-sm text-primary-foreground">
                Show me the most recent public notices and link the official files.
              </div>
              <div className="max-w-[88%] space-y-3 rounded-lg rounded-bl-sm border bg-muted/30 px-4 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[hsl(var(--success)/0.12)] px-2 py-0.5 font-mono text-[11px] text-[hsl(var(--success))]">
                    <CheckCircle2 className="h-3 w-3" /> Cited answer
                  </span>
                  <span className="inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-mono text-[11px] text-muted-foreground">
                    <Library className="h-3 w-3" /> 3 documents
                  </span>
                </div>
                <p className="text-sm leading-relaxed text-foreground/90">
                  Here are the most recent public notices in the index. Review the official
                  files before relying on any interpretation for operations or compliance.
                </p>
                <div className="space-y-1.5 pt-1">
                  {PREVIEW_DOCS.map((doc) => (
                    <div key={doc.title} className="flex items-center gap-3 rounded-md border bg-card px-3 py-2">
                      <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[13px] font-semibold">{doc.title}</span>
                        <span className="font-mono text-[11px] text-muted-foreground">{doc.meta}</span>
                      </span>
                      <ArrowUpRight className="h-4 w-4 shrink-0 text-muted-foreground" />
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </Card>
        </section>

        {/* Features */}
        <section className="border-t bg-muted/20">
          <div className="container py-20">
            <div className="mb-12 max-w-2xl">
              <p className="mb-3 font-mono text-xs uppercase tracking-wider text-primary">Why Birr AI</p>
              <h2 className="font-display text-3xl sm:text-4xl">
                NBE search is fragmented. This puts it in one calm workspace.
              </h2>
            </div>
            <div className="grid gap-6 sm:grid-cols-3">
              {FEATURES.map(({ icon: Icon, title, text }) => (
                <div key={title} className="rounded-lg border bg-card p-6">
                  <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-md bg-accent text-accent-foreground">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="mb-2 text-lg font-semibold">{title}</h3>
                  <p className="text-sm leading-relaxed text-muted-foreground">{text}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Prompts */}
        <section className="container py-20">
          <div className="grid gap-10 lg:grid-cols-[0.9fr_1.1fr] lg:items-center">
            <div>
              <p className="mb-3 font-mono text-xs uppercase tracking-wider text-primary">Start anywhere</p>
              <h2 className="font-display text-3xl sm:text-4xl">Start broad. Drill down. Verify.</h2>
              <p className="mt-4 max-w-md text-muted-foreground">
                Ask about the whole collection, then jump into the document index or the
                official files when the answer starts to matter.
              </p>
            </div>
            <div className="space-y-2.5">
              {PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  onClick={() => navigate('/auth')}
                  className="flex w-full items-center justify-between gap-3 rounded-lg border bg-card px-4 py-3.5 text-left text-sm transition-all hover:border-primary/40 hover:bg-accent/40"
                >
                  <span>{prompt}</span>
                  <ArrowRight className="h-4 w-4 shrink-0 text-muted-foreground" />
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Closing */}
        <section className="border-t bg-muted/20">
          <div className="container flex flex-col items-start justify-between gap-6 py-16 sm:flex-row sm:items-center">
            <div className="max-w-xl">
              <h2 className="font-display text-2xl sm:text-3xl">
                Cited answers are useful. Official documents still win.
              </h2>
              <p className="mt-3 text-sm text-muted-foreground">
                Birr AI helps people find and understand public NBE materials. It does not
                replace lawyers, compliance officers, or official interpretation.
              </p>
            </div>
            <div className="flex shrink-0 flex-col gap-3 sm:flex-row">
              <Button size="lg" asChild>
                <Link to="/auth">Use Birr AI <ArrowRight className="h-4 w-4" /></Link>
              </Button>
              <Button size="lg" variant="outline" asChild>
                <Link to="/documents">Find official files</Link>
              </Button>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t">
        <div className="container flex flex-col items-center justify-between gap-3 py-8 text-sm text-muted-foreground sm:flex-row">
          <BrandLockup size="sm" to="/" showSubtitle={false} />
          <p>Source-backed retrieval for NBE documents.</p>
        </div>
      </footer>
    </div>
  )
}
