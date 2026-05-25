import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { useEffect, useState } from 'react'
import BrandLockup from '../components/brand/BrandLockup'

const FEATURES = [
  {
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
        <path d="M9 3H5a2 2 0 00-2 2v4m6-6h10a2 2 0 012 2v4M9 3v18m0 0h10a2 2 0 002-2v-4M9 21H5a2 2 0 01-2-2v-4m0 0h18" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    ),
    title: 'Every NBE Directive',
    desc: 'Access the full corpus of National Bank of Ethiopia directives, instantly searchable and always up to date.',
  },
  {
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
        <path d="M8 12h8M8 8h5M12 21a9 9 0 110-18 9 9 0 010 18z" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    ),
    title: 'Plain-English Answers',
    desc: 'Ask complex compliance questions in plain language. Birr AI cites its sources so you can verify every answer.',
  },
  {
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
        <path d="M12 2L4 6v6c0 5.5 3.5 10.7 8 12 4.5-1.3 8-6.5 8-12V6L12 2z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
        <path d="M9 12l2 2 4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    ),
    title: 'Built for Ethiopian FinTech',
    desc: 'Designed for founders, compliance officers, and engineers navigating the Ethiopian financial services landscape.',
  },
  {
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
        <path d="M13 10V3L4 14h7v7l9-11h-7z" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    ),
    title: 'Instant. Free.',
    desc: 'No waiting, no paywalls. Powered by a 100% free AI stack — Groq and Google Gemini under the hood.',
  },
]

const EXAMPLE_QA = [
  { q: 'What is the minimum capital requirement for a payment institution?', a: 'According to NBE Directive No. ONPS/01/2020, a payment institution must maintain minimum paid-up capital of ETB 50 million at the time of licensing…' },
  { q: 'Can a foreign investor own a fintech company in Ethiopia?', a: 'Foreign investment in financial services is currently restricted. However, under the new Investment Proclamation No. 1180/2020, certain technology-enabled…' },
]

export default function LandingPage() {
  const navigate = useNavigate()
  const { user, loading } = useAuth()
  const [activeQ, setActiveQ] = useState(0)
  const [typedText, setTypedText] = useState('')
  const [isTyping, setIsTyping] = useState(false)

  // Typewriter effect for active Q
  useEffect(() => {
    const answer = EXAMPLE_QA[activeQ].a
    setTypedText('')
    setIsTyping(true)
    let i = 0
    const interval = setInterval(() => {
      if (i < answer.length) {
        setTypedText(answer.slice(0, i + 1))
        i++
      } else {
        setIsTyping(false)
        clearInterval(interval)
      }
    }, 18)
    return () => clearInterval(interval)
  }, [activeQ])

  return (
    <div style={{
      minHeight: '100dvh',
      background: 'var(--bg-base)',
      color: 'var(--text-primary)',
      overflowY: 'auto',
      overflowX: 'hidden',
    }}>
      {/* Nav */}
      <nav style={{
        position: 'sticky', top: 0, zIndex: 50,
        display: 'flex', alignItems: 'center',
        padding: '0 32px',
        height: 60,
        background: 'hsl(220, 8%, 6%, 0.85)',
        backdropFilter: 'blur(12px)',
        borderBottom: '1px solid var(--border-subtle)',
      }}>
        <BrandLockup size="md" to="/" style={{ flex: 1 }} />
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <button
            onClick={() => navigate('/documents')}
            style={{
              padding: '8px 12px',
              borderRadius: 'var(--radius-md)',
              border: '1px solid var(--border-subtle)',
              background: 'transparent',
              color: 'var(--text-secondary)',
              fontSize: 13,
              fontWeight: 500,
              cursor: 'pointer',
              fontFamily: 'inherit',
              transition: 'all 0.16s var(--ease-smooth)',
            }}
            onMouseEnter={e => { e.currentTarget.style.background = 'var(--bg-hover)'; e.currentTarget.style.color = 'var(--text-primary)' }}
            onMouseLeave={e => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.color = 'var(--text-secondary)' }}
          >
            Browse documents
          </button>
          <NavBtn onClick={() => navigate('/auth')}>Sign in</NavBtn>
          <PrimaryBtn onClick={() => navigate('/auth')}>Get started</PrimaryBtn>
        </div>
      </nav>

      {/* Hero */}
      <section style={{
        display: 'flex', flexDirection: 'column', alignItems: 'center',
        textAlign: 'center',
        padding: '96px 24px 80px',
        maxWidth: 720, margin: '0 auto',
      }}>
        <div style={{
          display: 'inline-flex', alignItems: 'center', gap: 6,
          padding: '5px 12px',
          borderRadius: 'var(--radius-full)',
          background: 'var(--accent-soft)',
          border: '1px solid var(--accent-border)',
          color: 'var(--accent-text)',
          fontSize: 12, fontWeight: 500,
          marginBottom: 28,
        }}>
          <div style={{ width: 6, height: 6, borderRadius: '50%', background: 'var(--accent-text)', animation: 'pulse 2s ease-in-out infinite' }} />
          Powered by Groq · Google Gemini · 100% Free
        </div>

        <h1 style={{
          fontSize: 'clamp(32px, 6vw, 56px)',
          fontWeight: 600,
          letterSpacing: '-0.04em',
          lineHeight: 1.1,
          color: 'var(--text-primary)',
          marginBottom: 20,
        }}>
          Ethiopian financial<br />
          <span style={{ color: 'var(--accent-text)' }}>regulation, demystified</span>
        </h1>

        <p style={{
          fontSize: 17, lineHeight: 1.65,
          color: 'var(--text-secondary)',
          maxWidth: 520, marginBottom: 40,
        }}>
          Birr AI answers your questions about NBE directives in plain English — with citations. No more digging through dense PDFs.
        </p>

        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', justifyContent: 'center' }}>
          <button
            onClick={() => navigate('/auth')}
            style={{
              padding: '12px 28px',
              borderRadius: 'var(--radius-lg)',
              border: '1px solid var(--accent-border)',
              background: 'var(--accent-soft)',
              color: 'var(--accent-text)',
              fontSize: 15, fontWeight: 500,
              cursor: 'pointer', fontFamily: 'inherit',
              transition: 'all 0.2s var(--ease-smooth)',
              transform: 'scale(1)',
            }}
            onMouseEnter={e => e.currentTarget.style.background = 'hsl(38, 40%, 18%)'}
            onMouseLeave={e => e.currentTarget.style.background = 'var(--accent-soft)'}
            onMouseDown={e => e.currentTarget.style.transform = 'scale(0.97)'}
            onMouseUp={e => e.currentTarget.style.transform = 'scale(1)'}
          >
            Start asking — it's free
          </button>
          <button
            onClick={() => navigate('/documents')}
            style={{
              padding: '12px 24px',
              borderRadius: 'var(--radius-lg)',
              border: '1px solid var(--border-default)',
              background: 'transparent',
              color: 'var(--text-secondary)',
              fontSize: 15, fontWeight: 500,
              cursor: 'pointer', fontFamily: 'inherit',
              transition: 'all 0.2s var(--ease-smooth)',
            }}
            onMouseEnter={e => { e.currentTarget.style.background = 'var(--bg-hover)'; e.currentTarget.style.color = 'var(--text-primary)' }}
            onMouseLeave={e => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.color = 'var(--text-secondary)' }}
          >
            Browse documents
          </button>
          <a
            href="https://www.nbe.gov.et"
            target="_blank"
            rel="noopener noreferrer"
            style={{
              padding: '12px 24px',
              borderRadius: 'var(--radius-lg)',
              border: '1px solid var(--border-default)',
              background: 'transparent',
              color: 'var(--text-secondary)',
              fontSize: 15, fontWeight: 500,
              cursor: 'pointer', fontFamily: 'inherit',
              textDecoration: 'none',
              transition: 'all 0.2s var(--ease-smooth)',
            }}
            onMouseEnter={e => { e.currentTarget.style.background = 'var(--bg-hover)'; e.currentTarget.style.color = 'var(--text-primary)' }}
            onMouseLeave={e => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.color = 'var(--text-secondary)' }}
          >
            Visit NBE →
          </a>
        </div>
      </section>

      {/* Live demo / typewriter */}
      <section style={{ padding: '0 24px 96px', maxWidth: 760, margin: '0 auto' }}>
        <div style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          borderRadius: 'var(--radius-xl)',
          overflow: 'hidden',
        }}>
          {/* Window chrome */}
          <div style={{
            display: 'flex', alignItems: 'center', gap: 6,
            padding: '12px 16px',
            borderBottom: '1px solid var(--border-subtle)',
            background: 'var(--bg-elevated)',
          }}>
            {['hsl(0,50%,55%)', 'hsl(40,55%,55%)', 'hsl(140,40%,45%)'].map((c, i) => (
              <div key={i} style={{ width: 10, height: 10, borderRadius: '50%', background: c, opacity: 0.7 }} />
            ))}
            <span style={{ fontSize: 12, color: 'var(--text-tertiary)', marginLeft: 8 }}>Birr AI — NBE Navigator</span>
          </div>

          {/* Questions tabs */}
          <div style={{ display: 'flex', gap: 0, borderBottom: '1px solid var(--border-subtle)' }}>
            {EXAMPLE_QA.map((qa, i) => (
              <button
                key={i}
                onClick={() => setActiveQ(i)}
                style={{
                  flex: 1, padding: '10px 16px',
                  background: activeQ === i ? 'var(--bg-surface)' : 'var(--bg-elevated)',
                  border: 'none',
                  borderBottom: activeQ === i ? '2px solid var(--accent-border)' : '2px solid transparent',
                  color: activeQ === i ? 'var(--text-primary)' : 'var(--text-tertiary)',
                  fontSize: 12, fontWeight: 500,
                  cursor: 'pointer', fontFamily: 'inherit',
                  textAlign: 'left',
                  transition: 'all 0.15s',
                  lineHeight: 1.4,
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                Q{i + 1}: {qa.q.slice(0, 45)}…
              </button>
            ))}
          </div>

          <div style={{ padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: 16 }}>
            {/* User question */}
            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <div style={{
                padding: '10px 14px',
                background: 'var(--bg-elevated)',
                border: '1px solid var(--border-subtle)',
                borderRadius: '14px 14px 4px 14px',
                maxWidth: '75%', fontSize: 14, color: 'var(--text-primary)',
                lineHeight: 1.5,
              }}>
                {EXAMPLE_QA[activeQ].q}
              </div>
            </div>

            {/* AI answer */}
            <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start' }}>
              <div style={{
                width: 28, height: 28, borderRadius: 8, flexShrink: 0,
                background: 'var(--accent-soft)', border: '1px solid var(--accent-border)',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
              }}>
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none">
                  <path d="M12 2L4 6v6c0 5.5 3.5 10.7 8 12 4.5-1.3 8-6.5 8-12V6L12 2z" stroke="var(--accent-text)" strokeWidth="2" strokeLinejoin="round" />
                </svg>
              </div>
              <div style={{
                padding: '12px 16px',
                background: 'var(--bg-elevated)',
                border: '1px solid var(--border-subtle)',
                borderRadius: '4px 14px 14px 14px',
                flex: 1, fontSize: 14, color: 'var(--text-secondary)',
                lineHeight: 1.65, minHeight: 64,
              }}>
                {typedText}
                {isTyping && <span style={{ borderRight: '2px solid var(--accent-text)', marginLeft: 1, animation: 'blink 1s step-end infinite' }} />}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section style={{ padding: '0 24px 96px', maxWidth: 960, margin: '0 auto' }}>
        <div style={{ textAlign: 'center', marginBottom: 48 }}>
          <h2 style={{ fontSize: 28, fontWeight: 600, letterSpacing: '-0.03em', marginBottom: 10 }}>
            Everything you need to stay compliant
          </h2>
          <p style={{ color: 'var(--text-secondary)', fontSize: 15 }}>
            Built specifically for Ethiopian financial services — not a generic AI.
          </p>
        </div>
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
          gap: 16,
        }}>
          {FEATURES.map((f, i) => (
            <div key={i} style={{
              padding: '24px',
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
              borderRadius: 'var(--radius-xl)',
              transition: 'border-color 0.2s var(--ease-smooth), background 0.2s',
            }}
              onMouseEnter={e => { e.currentTarget.style.borderColor = 'var(--border-default)'; e.currentTarget.style.background = 'var(--bg-elevated)' }}
              onMouseLeave={e => { e.currentTarget.style.borderColor = 'var(--border-subtle)'; e.currentTarget.style.background = 'var(--bg-surface)' }}
            >
              <div style={{
                width: 40, height: 40, borderRadius: 12,
                background: 'var(--accent-soft)', border: '1px solid var(--accent-border)',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                color: 'var(--accent-text)', marginBottom: 16,
              }}>
                {f.icon}
              </div>
              <h3 style={{ fontSize: 15, fontWeight: 600, marginBottom: 8, letterSpacing: '-0.01em' }}>{f.title}</h3>
              <p style={{ fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.6 }}>{f.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* CTA */}
      <section style={{
        padding: '0 24px 96px',
        maxWidth: 600, margin: '0 auto',
        textAlign: 'center',
      }}>
        <div style={{
          padding: '48px 40px',
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-default)',
          borderRadius: 'var(--radius-xl)',
        }}>
          <h2 style={{ fontSize: 24, fontWeight: 600, letterSpacing: '-0.03em', marginBottom: 10 }}>
            Ready to simplify compliance?
          </h2>
          <p style={{ color: 'var(--text-secondary)', fontSize: 14, marginBottom: 28, lineHeight: 1.6 }}>
            Join founders and compliance officers who use Birr AI to navigate Ethiopian financial regulation with confidence.
          </p>
          <button
            onClick={() => navigate('/auth')}
            style={{
              padding: '12px 32px',
              borderRadius: 'var(--radius-lg)',
              border: '1px solid var(--accent-border)',
              background: 'var(--accent-soft)',
              color: 'var(--accent-text)',
              fontSize: 15, fontWeight: 500,
              cursor: 'pointer', fontFamily: 'inherit',
              transition: 'all 0.2s var(--ease-smooth)',
              transform: 'scale(1)',
            }}
            onMouseEnter={e => e.currentTarget.style.background = 'hsl(38,40%,18%)'}
            onMouseLeave={e => e.currentTarget.style.background = 'var(--accent-soft)'}
            onMouseDown={e => e.currentTarget.style.transform = 'scale(0.97)'}
            onMouseUp={e => e.currentTarget.style.transform = 'scale(1)'}
          >
            Get started free →
          </button>
        </div>
      </section>

      {/* Footer */}
      <footer style={{
        borderTop: '1px solid var(--border-subtle)',
        padding: '24px 32px',
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        flexWrap: 'wrap', gap: 12,
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <div style={{
            width: 24, height: 24, borderRadius: 7,
            background: 'var(--accent-soft)', border: '1px solid var(--accent-border)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none">
              <path d="M12 2L4 6v6c0 5.5 3.5 10.7 8 12 4.5-1.3 8-6.5 8-12V6L12 2z" stroke="var(--accent-text)" strokeWidth="2" strokeLinejoin="round" />
            </svg>
          </div>
          <span style={{ fontSize: 13, color: 'var(--text-tertiary)' }}>NBE Navigator · MIT License</span>
        </div>
        <span style={{ fontSize: 12, color: 'var(--text-disabled)' }}>
          Not legal advice. Always verify with a qualified professional.
        </span>
      </footer>

      <style>{`
        @keyframes pulse { 0%,100%{opacity:0.5} 50%{opacity:1} }
        @keyframes blink { 0%,100%{opacity:1} 50%{opacity:0} }
      `}</style>
    </div>
  )
}

function NavBtn({ onClick, children }) {
  const [hover, setHover] = useState(false)
  return (
    <button onClick={onClick}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      style={{
        padding: '7px 16px', borderRadius: 'var(--radius-md)',
        border: '1px solid transparent',
        background: hover ? 'var(--bg-hover)' : 'transparent',
        color: hover ? 'var(--text-primary)' : 'var(--text-secondary)',
        fontSize: 13, fontWeight: 500,
        cursor: 'pointer', fontFamily: 'inherit',
        transition: 'all 0.15s var(--ease-smooth)',
      }}>
      {children}
    </button>
  )
}

function PrimaryBtn({ onClick, children }) {
  const [hover, setHover] = useState(false)
  return (
    <button onClick={onClick}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      style={{
        padding: '7px 16px', borderRadius: 'var(--radius-md)',
        border: '1px solid var(--accent-border)',
        background: hover ? 'hsl(38,40%,18%)' : 'var(--accent-soft)',
        color: 'var(--accent-text)',
        fontSize: 13, fontWeight: 500,
        cursor: 'pointer', fontFamily: 'inherit',
        transition: 'all 0.15s var(--ease-smooth)',
      }}>
      {children}
    </button>
  )
}
