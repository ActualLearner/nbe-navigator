import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, Bot, CalendarClock, CheckCircle2, Download, FileSearch, FileText, Link as LinkIcon, MessageSquare, Search, ShieldCheck } from 'lucide-react'
import BrandLockup from '../components/brand/BrandLockup'
import ThemeToggle from '../components/ThemeToggle'
import MobileNavMenu from '../components/MobileNavMenu'

const SAMPLE_DOCS = [
  { title: 'Payment instrument issuer requirements', category: 'Directive', date: 'Recent', state: 'Cited' },
  { title: 'Foreign exchange public notices', category: 'Notice', date: 'Recent', state: 'Official file' },
  { title: 'Microfinance supervision material', category: 'Regulation', date: 'Archive', state: 'Indexed' },
]

const FLOWS = [
  {
    icon: MessageSquare,
    title: 'Ask with context',
    text: 'Query the collection for rules, summaries, counts, recent releases, and follow-up questions.',
  },
  {
    icon: FileSearch,
    title: 'Search the index',
    text: 'Filter direct NBE downloads by category, type, saved state, AI index state, and publication year.',
  },
  {
    icon: LinkIcon,
    title: 'Keep citations close',
    text: 'Every serious path points back to the official file or source page before you rely on the answer.',
  },
]

const PROMPTS = [
  'Show me the most recent public notices.',
  'Which documents mention mobile money?',
  'Summarize the latest directive about foreign exchange.',
  'How many NBE documents were published in 2024?',
]

export default function LandingPage() {
  const navigate = useNavigate()

  return (
    <div className="app-page">
      <header className="topbar landing-topbar">
        <div className="page-grid topbar-inner">
          <BrandLockup size="md" to="/" />
          <div className="nav-cluster">
            <nav className="topbar-nav landing-nav nav-desktop" aria-label="Primary navigation">
              <Link className="topbar-nav-link" to="/documents"><FileText size={16} />Documents</Link>
              <Link className="topbar-nav-link" to="/auth">Sign in</Link>
              <Link className="btn btn-primary topbar-primary-action" to="/auth"><Bot size={16} />Open workspace</Link>
              <ThemeToggle />
            </nav>
            <MobileNavMenu className="nav-mobile" label="Open navigation">
              <Link className="mobile-nav-link" to="/documents" role="menuitem"><FileText size={16} />Documents</Link>
              <Link className="mobile-nav-link" to="/auth" role="menuitem">Sign in</Link>
              <div className="mobile-nav-divider" />
              <Link className="btn btn-primary mobile-nav-cta" to="/auth" role="menuitem"><Bot size={16} />Open workspace</Link>
              <div className="mobile-nav-row">
                <span className="helper-text mono">Theme</span>
                <ThemeToggle />
              </div>
            </MobileNavMenu>
          </div>
        </div>
      </header>

      <main>
        <section className="hero page-grid">
          <div className="hero-layout">
            <div className="hero-copy">
              <div className="cluster">
                <span className="badge badge-accent"><ShieldCheck size={14} />Source-backed retrieval</span>
                <span className="badge"><CalendarClock size={14} />NBE documents</span>
              </div>

              <div className="stack" style={{ gap: 20 }}>
                <h1 className="hero-title">Source-backed retrieval for NBE documents.</h1>
                <p className="hero-subtitle">
                  Birr-AI gives you a workspace for National Bank of Ethiopia documents: search direct downloads, ask cited questions, save useful records, and keep the official source one click away.
                </p>
              </div>

              <div className="cluster" aria-label="Product primitives">
                <span className="badge">Documents</span>
                <span className="badge">Categories</span>
                <span className="badge">Summaries</span>
                <span className="badge">Citations</span>
                <span className="badge">Your sessions</span>
              </div>

              <div className="cluster">
                <button className="btn btn-primary" onClick={() => navigate('/auth')}><MessageSquare size={16} />Get started</button>
                <button className="btn" onClick={() => navigate('/documents')}><Search size={16} />Read the index</button>
              </div>

              <p className="helper-text" style={{ maxWidth: 680 }}>
                Not an official NBE product. Not legal advice. The whole point is to get you back to the source faster.
              </p>
            </div>

            <div className="workflow-panel" aria-label="Birr-AI product preview">
              <div className="workflow-panel-header">
                <span className="badge badge-accent"><Bot size={14} />Birr-AI</span>
                <span className="helper-text mono">sources visible</span>
              </div>
              <div className="workflow-grid">
                <aside className="workflow-rail stack" aria-label="Workspace navigation preview">
                  <button className="btn btn-primary" style={{ justifyContent: 'flex-start' }}><MessageSquare size={16} />Ask a question</button>
                  <button className="btn" style={{ justifyContent: 'flex-start' }}><FileText size={16} />Documents</button>
                  <button className="btn" style={{ justifyContent: 'flex-start' }}><Download size={16} />Official files</button>
                  <div className="surface" style={{ padding: 12 }}>
                    <p className="section-kicker">Start with</p>
                    <code className="mono">Show recent public notices</code>
                  </div>
                </aside>

                <div className="workflow-main stack">
                  <div className="surface" style={{ padding: 16 }}>
                    <p className="helper-text" style={{ marginBottom: 8 }}>Question</p>
                    <p style={{ color: 'var(--text)', fontWeight: 760 }}>Show me the most recent public notices and link the official files.</p>
                  </div>

                  <div className="surface surface-muted" style={{ padding: 16 }}>
                    <div className="cluster" style={{ marginBottom: 12 }}>
                      <span className="badge badge-green"><CheckCircle2 size={14} />Cited answer</span>
                      <span className="badge"><LinkIcon size={14} />3 sources</span>
                    </div>
                    <p className="secondary">
                      I found recent NBE public notice entries in the index. Review the official files before using any interpretation for operations, legal, or compliance decisions.
                    </p>
                    <div className="source-list">
                      {SAMPLE_DOCS.map((doc) => (
                        <div className="source-link" key={doc.title}>
                          <FileText size={16} />
                          <span style={{ minWidth: 0 }}>
                            <strong style={{ display: 'block', color: 'var(--text)' }}>{doc.title}</strong>
                            <span className="helper-text">{doc.category} / {doc.date} / {doc.state}</span>
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="metric-grid">
                    <div className="metric"><div className="metric-value">Search</div><div className="metric-label">title, source, summary</div></div>
                    <div className="metric"><div className="metric-value">Filter</div><div className="metric-label">category and year</div></div>
                    <div className="metric"><div className="metric-value">Verify</div><div className="metric-label">official links</div></div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="page-grid" style={{ padding: '0 0 64px' }}>
          <div className="split" style={{ alignItems: 'flex-end', marginBottom: 24 }}>
            <div>
              <p className="section-kicker">fixing document discovery</p>
              <h2 className="section-title">NBE search is fragmented. So we started putting it in one serious workspace.</h2>
            </div>
            <Link className="btn" to="/auth">Open workspace <ArrowRight size={16} /></Link>
          </div>
          <div className="feature-grid">
            {FLOWS.map(({ icon: Icon, title, text }) => (
              <article className="card feature-item card-hover" key={title}>
                <div className="feature-icon"><Icon size={20} /></div>
                <h3 style={{ fontSize: 18, marginBottom: 8 }}>{title}</h3>
                <p className="secondary">{text}</p>
              </article>
            ))}
          </div>
        </section>

        <section style={{ borderTop: '1px solid var(--border)', borderBottom: '1px solid var(--border)', background: 'var(--surface)' }}>
          <div className="page-grid" style={{ padding: '48px 0' }}>
            <div className="split" style={{ alignItems: 'flex-start' }}>
              <div className="stack" style={{ maxWidth: 560 }}>
                <p className="section-kicker">Example prompts</p>
                <h2 className="section-title" style={{ fontSize: 32 }}>Start broad. Drill down. Verify.</h2>
                <p className="section-copy">Ask about the collection, then jump into the document index or official files when the answer gets important.</p>
              </div>
              <div className="stack" style={{ width: 'min(100%, 520px)' }}>
                {PROMPTS.map(prompt => (
                  <button key={prompt} className="btn" style={{ justifyContent: 'space-between', minHeight: 48 }} onClick={() => navigate('/auth')}>
                    <span>{prompt}</span><ArrowRight size={16} />
                  </button>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section className="page-grid" style={{ padding: '64px 0' }}>
          <div className="surface" style={{ padding: 32 }}>
            <div className="split" style={{ alignItems: 'center' }}>
              <div className="stack" style={{ gap: 12 }}>
                <p className="section-kicker">Verification boundary</p>
                <h2 style={{ fontSize: 28 }}>Cited answers are useful. Official documents still win.</h2>
                <p className="section-copy" style={{ fontSize: 15 }}>Birr-AI helps people find and understand public NBE materials. It does not replace lawyers, compliance officers, or official interpretation.</p>
              </div>
              <div className="cluster">
                <Link className="btn btn-primary" to="/auth"><Bot size={16} />Use Birr-AI</Link>
                <Link className="btn" to="/documents"><Download size={16} />Find official files</Link>
              </div>
            </div>
          </div>
        </section>
      </main>
    </div>
  )
}
