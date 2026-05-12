import { Link } from 'react-router-dom'
import BrandMark from '../components/brand/BrandMark'
import './Landing.css'

const features = [
  {
    label: 'NBE Directives',
    desc: 'Instantly search and interpret National Bank of Ethiopia directives across all categories — FX, licensing, capital requirements, and more.',
  },
  {
    label: 'Context-aware answers',
    desc: 'Responses grounded strictly in source documents. No hallucinations, no guesses — every answer traces back to a directive.',
  },
  {
    label: 'Conversation memory',
    desc: 'Ask follow-up questions naturally. Birr AI remembers the thread and builds context across your entire session.',
  },
]

const examples = [
  'What is the minimum capital requirement for a payment institution?',
  'Summarize the FX exposure limits for microfinance banks.',
  'What are the KYC requirements under Directive KYC/01?',
  'Can a foreign national be a director of an Ethiopian bank?',
]

export default function Landing() {
  return (
    <div className="landing">
      <nav className="l-nav">
        <div className="l-nav-logo">
          <BrandMark />
          <span className="l-nav-name">NBE <span>Navigator</span></span>
        </div>
        <div className="l-nav-actions">
          <Link to="/auth" className="btn btn-ghost">Sign in</Link>
          <Link to="/auth?signup=1" className="btn btn-gold">Get started</Link>
        </div>
      </nav>

      <section className="l-hero">
        <div className="l-hero-eyebrow">
          <span className="l-badge">Beta</span>
          <span>Ethiopian FinTech Legal Intelligence</span>
        </div>
        <h1 className="l-hero-title">
          Navigate NBE regulations<br />
          <em>with source-backed clarity.</em>
        </h1>
        <p className="l-hero-sub">
          Birr AI reads, indexes, and reasons over National Bank of Ethiopia directives so your
          team can ask in plain language and still verify every answer against the source.
        </p>
        <div className="l-hero-cta">
          <Link to="/auth?signup=1" className="btn btn-gold l-cta-main">
            Start for free
            <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><path d="M2 7h10M7 2l5 5-5 5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
          </Link>
          <Link to="/auth" className="btn btn-ghost">Sign in</Link>
        </div>

        <div className="l-examples">
          <p className="l-examples-label">Try asking</p>
          <div className="l-examples-list">
            {examples.map((ex, i) => (
              <div key={i} className="l-example-chip">
                <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M1 6h10M6 1l5 5-5 5" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round" opacity="0.5" /></svg>
                {ex}
              </div>
            ))}
          </div>
        </div>
      </section>

      <div className="l-rule">
        <span>What’s inside</span>
      </div>

      <section className="l-features">
        {features.map((f, i) => (
          <div key={i} className="l-feature">
            <div className="l-feature-num">0{i + 1}</div>
            <div>
              <h3 className="l-feature-title">{f.label}</h3>
              <p className="l-feature-desc">{f.desc}</p>
            </div>
          </div>
        ))}
      </section>

      <section className="l-cta-strip">
        <h2 className="l-cta-strip-title">
          Your compliance team<br /><em>just got a new member.</em>
        </h2>
        <Link to="/auth?signup=1" className="btn btn-gold">
          Get started free
        </Link>
      </section>

        <footer className="l-footer">
        <div className="l-footer-logo">
          <BrandMark size="sm" />
          <span>NBE Navigator</span>
        </div>
        <p className="l-footer-note">
          Responses are AI-generated and should not substitute formal legal advice.
          Always verify with qualified counsel.
        </p>
      </footer>
    </div>
  )
}
