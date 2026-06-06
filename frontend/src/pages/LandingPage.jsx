import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, Bot, CalendarClock, CheckCircle2, Download, FileSearch, FileText, Link as LinkIcon, MessageSquare, Search, ShieldCheck } from 'lucide-react'
import BrandLockup from '../components/brand/BrandLockup'

const SAMPLE_DOCS = [
  { title: 'Payment instrument issuer requirements', category: 'Directives', date: 'Recent', status: 'AI indexed' },
  { title: 'Foreign exchange public notices', category: 'Public notices', date: 'Recent', status: 'Source linked' },
  { title: 'Microfinance institution supervision', category: 'Regulations', date: 'Archive', status: 'Summary ready' },
]

const FLOWS = [
  {
    icon: MessageSquare,
    title: 'Ask collection-level questions',
    text: 'Find recent activity, categories, matching documents, and source links without manually counting pages.',
  },
  {
    icon: FileSearch,
    title: 'Search the document index',
    text: 'Filter by category, year range, summary availability, and AI indexing status before opening official files.',
  },
  {
    icon: LinkIcon,
    title: 'Verify against NBE sources',
    text: 'Answers and document records keep official NBE source links visible so users can verify important claims.',
  },
]

const PROMPTS = [
  'Show me the most recent public notices.',
  'Which documents mention mobile money?',
  'Summarize the latest directive about foreign exchange.',
  'How many documents were published in 2024?',
]

export default function LandingPage() {
  const navigate = useNavigate()

  return (
    <div className="app-page">
      <header className="topbar">
        <div className="page-grid topbar-inner">
          <BrandLockup size="md" to="/" />
          <nav className="nav-actions" aria-label="Primary navigation">
            <Link className="btn btn-ghost" to="/documents"><FileText size={16} />Documents</Link>
            <Link className="btn btn-ghost" to="/auth">Sign in</Link>
            <Link className="btn btn-primary" to="/auth"><Bot size={16} />Open workspace</Link>
          </nav>
        </div>
      </header>

      <main>
        <section className="hero page-grid">
          <div className="hero-layout">
            <div className="hero-copy">
              <div className="cluster">
                <span className="badge badge-accent"><ShieldCheck size={14} />Official-source first</span>
                <span className="badge"><CalendarClock size={14} />Recent-document discovery</span>
              </div>
              <div className="stack" style={{ gap: 24 }}>
                <h1 className="hero-title">Navigate NBE documents without losing the source.</h1>
                <p className="hero-subtitle">
                  Birr-AI helps founders, compliance teams, engineers, and researchers search public National Bank of Ethiopia documents, ask plain-language questions, and open official files for verification.
                </p>
              </div>
              <div className="cluster">
                <button className="btn btn-primary" onClick={() => navigate('/auth')}><MessageSquare size={16} />Start asking</button>
                <button className="btn" onClick={() => navigate('/documents')}><Search size={16} />Browse index</button>
              </div>
              <p className="helper-text" style={{ maxWidth: 680 }}>
                Birr-AI is not an official NBE product and does not provide legal or compliance advice. Use the source links for verification.
              </p>
            </div>

            <div className="product-frame" aria-label="Birr-AI product preview">
              <div className="frame-bar">
                <span className="badge badge-accent"><Bot size={14} />Birr-AI answer</span>
                <span className="helper-text">Sources visible</span>
              </div>
              <div className="frame-body stack" style={{ gap: 16 }}>
                <div className="surface" style={{ padding: 16 }}>
                  <p className="helper-text" style={{ marginBottom: 8 }}>Question</p>
                  <p style={{ color: 'var(--text-primary)', fontWeight: 600 }}>Show me the most recent public notices and link the official files.</p>
                </div>
                <div className="surface" style={{ padding: 16, background: 'var(--bg-surface)' }}>
                  <div className="cluster" style={{ marginBottom: 12 }}>
                    <span className="badge badge-accent"><CheckCircle2 size={14} />Answer</span>
                    <span className="badge"><LinkIcon size={14} />3 sources</span>
                  </div>
                  <p className="secondary">
                    I found recent NBE public notice entries in the document index. Review the linked official files before relying on any interpretation, especially for operational or compliance decisions.
                  </p>
                  <div className="source-list">
                    {SAMPLE_DOCS.map((doc) => (
                      <div className="source-link" key={doc.title}>
                        <FileText size={16} />
                        <span style={{ minWidth: 0 }}>
                          <strong style={{ display: 'block', color: 'var(--text-primary)' }}>{doc.title}</strong>
                          <span className="helper-text">{doc.category} · {doc.date} · {doc.status}</span>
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
        </section>

        <section className="page-grid" style={{ padding: '0 0 64px' }}>
          <div className="split" style={{ alignItems: 'flex-end', marginBottom: 24 }}>
            <div>
              <p className="section-kicker">Product workflows</p>
              <h2 className="section-title">Built around document discovery, not chatbot theater.</h2>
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

        <section style={{ borderTop: '1px solid var(--border-subtle)', borderBottom: '1px solid var(--border-subtle)', background: 'var(--bg-raised)' }}>
          <div className="page-grid" style={{ padding: '48px 0' }}>
            <div className="split" style={{ alignItems: 'flex-start' }}>
              <div className="stack" style={{ maxWidth: 560 }}>
                <p className="section-kicker">Example prompts</p>
                <h2 className="section-title" style={{ fontSize: 32 }}>Start with lookup, then drill into the source.</h2>
                <p className="section-copy">The assistant should answer broad navigation questions and document-level questions, then expose the sources it used.</p>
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
                <h2 style={{ fontSize: 28 }}>Keep the original document one click away.</h2>
                <p className="section-copy" style={{ fontSize: 15 }}>Every serious answer should point back to official NBE material. The product helps users find and understand documents, but it does not replace professional advice or official interpretation.</p>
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
