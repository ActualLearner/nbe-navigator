import { Link } from 'react-router-dom'
import BrandMark from '../components/brand/BrandMark'

const features = [
  {
    title: 'Source-backed answers',
    body: 'Ask in plain language and get answers grounded in NBE directives, circulars, and compliance guidance.',
  },
  {
    title: 'Clean conversation flow',
    body: 'A focused interface for follow-ups, session switching, and quick reuse of earlier prompts.',
  },
  {
    title: 'Guest preview available',
    body: 'Open the app without signing in to inspect the full layout before connecting your account.',
  },
]

const prompts = [
  'What is the minimum capital requirement for a payment institution?',
  'Summarize the FX exposure limits for microfinance banks.',
  'What are the KYC requirements under the latest directive?',
  'Can a foreign national be a director of an Ethiopian bank?',
]

export default function Landing() {
  return (
    <div style={{ minHeight: '100dvh', background: 'var(--bg-base)', color: 'var(--text-primary)', overflow: 'auto' }}>
      <div style={{ maxWidth: 1180, margin: '0 auto', padding: '20px 20px 40px' }}>
        <header style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 16, padding: '8px 0 24px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <BrandMark size="md" />
            <div>
              <div style={{ fontSize: 14, fontWeight: 600, letterSpacing: '-0.01em' }}>NBE Navigator</div>
              <div style={{ fontSize: 12, color: 'var(--text-tertiary)' }}>Birr AI, without the clutter</div>
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
            <Link className="btn btn-ghost" to="/auth">Sign in</Link>
            <Link className="btn btn-gold" to="/chat">Open demo</Link>
          </div>
        </header>

        <main style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1.2fr) minmax(320px, 0.8fr)', gap: 24, alignItems: 'start' }}>
          <section style={{ padding: '20px 0 0' }}>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: 8, padding: '6px 10px', borderRadius: 'var(--radius-full)', border: '1px solid var(--border-default)', background: 'var(--bg-surface)', color: 'var(--text-secondary)', fontSize: 12, marginBottom: 20 }}>
              <span style={{ width: 7, height: 7, borderRadius: '50%', background: 'var(--accent)' }} />
              Public preview enabled
            </div>

            <h1 style={{ fontSize: 'clamp(42px, 7vw, 72px)', lineHeight: 0.95, letterSpacing: '-0.05em', maxWidth: 11, marginBottom: 20 }}>
              Navigate NBE
              <span style={{ display: 'block', color: 'var(--text-secondary)', fontStyle: 'italic', fontFamily: 'var(--serif)' }}>with clarity.</span>
            </h1>

            <p style={{ maxWidth: 640, fontSize: 16, lineHeight: 1.75, color: 'var(--text-secondary)', marginBottom: 24 }}>
              A calm, source-backed interface for exploring Ethiopian financial regulations. The app now opens publicly, and the chat can be previewed without auth while still keeping the same production-ready flow.
            </p>

            <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginBottom: 28 }}>
              <Link className="btn btn-gold" to="/chat">Try the demo chat</Link>
              <Link className="btn btn-ghost" to="/auth">Connect account</Link>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 12 }}>
              {prompts.map((prompt) => (
                <div key={prompt} style={{ padding: 16, borderRadius: 'var(--radius-lg)', border: '1px solid var(--border-subtle)', background: 'var(--bg-surface)', color: 'var(--text-secondary)', fontSize: 13, lineHeight: 1.6 }}>
                  {prompt}
                </div>
              ))}
            </div>
          </section>

          <aside style={{ borderRadius: 20, border: '1px solid var(--border-subtle)', background: 'linear-gradient(180deg, var(--bg-surface), var(--bg-elevated))', padding: 16 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
              <span style={{ fontSize: 12, letterSpacing: '0.08em', textTransform: 'uppercase', color: 'var(--text-tertiary)' }}>What you get</span>
              <span style={{ fontSize: 12, color: 'var(--accent-text)' }}>New frontend base</span>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {features.map((feature) => (
                <article key={feature.title} style={{ padding: 16, borderRadius: 'var(--radius-lg)', border: '1px solid var(--border-default)', background: 'var(--bg-base)' }}>
                  <h2 style={{ fontSize: 14, fontWeight: 600, marginBottom: 6 }}>{feature.title}</h2>
                  <p style={{ fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.65 }}>{feature.body}</p>
                </article>
              ))}
            </div>
          </aside>
        </main>
      </div>
    </div>
  )
}
