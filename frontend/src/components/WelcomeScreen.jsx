import { Banknote, Building2, FileText, ScrollText } from 'lucide-react'
import BrandMark from './brand/BrandMark'

const PROMPTS = [
  { icon: FileText, text: 'What are the capital requirements for a payment institution?' },
  { icon: Banknote, text: 'What FX limits apply to fintech companies in Ethiopia?' },
  { icon: Building2, text: 'How do I obtain a mobile money operator license from NBE?' },
  { icon: ScrollText, text: 'What are the key compliance obligations for microfinance institutions?' },
]

export default function WelcomeScreen({ onSend }) {
  return (
    <div style={{
      flex: 1,
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      padding: '40px 24px',
      gap: 32,
      overflowY: 'auto',
    }}>
      {/* Hero */}
      <div style={{ textAlign: 'center', maxWidth: 480 }}>
        <div style={{
          display: 'inline-flex',
          marginBottom: 20,
        }}>
          <BrandMark size="lg" />
        </div>
        <h1 style={{
          fontSize: 24,
          fontWeight: 600,
          color: 'var(--text-primary)',
          letterSpacing: '-0.03em',
          lineHeight: 1.2,
          marginBottom: 10,
        }}>
          Meet Birr AI
        </h1>
        <p style={{
          fontSize: 15,
          color: 'var(--text-secondary)',
          lineHeight: 1.6,
        }}>
          Your AI-powered guide to Ethiopian financial regulation. Ask anything about NBE directives, licensing, compliance, and more.
        </p>
      </div>

      {/* Prompt suggestions */}
      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(2, 1fr)',
        gap: 8,
        width: '100%',
        maxWidth: 640,
      }} className="welcome-prompts">
        {PROMPTS.map((p, i) => {
          const Icon = p.icon
          return (
          <button
            key={i}
            onClick={() => onSend(p.text)}
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              gap: 12,
              padding: '14px 16px',
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
              borderRadius: 'var(--radius-md)',
              cursor: 'pointer',
              textAlign: 'left',
              fontFamily: 'inherit',
              color: 'var(--text-secondary)',
              fontSize: 13,
              lineHeight: 1.5,
              transition: 'background 0.16s var(--ease-smooth), border-color 0.16s var(--ease-smooth), color 0.16s var(--ease-smooth), transform 0.16s var(--ease-smooth)',
              transform: 'scale(1)',
            }}
            onMouseEnter={e => {
              e.currentTarget.style.background = 'var(--bg-elevated)'
              e.currentTarget.style.borderColor = 'var(--border-default)'
              e.currentTarget.style.color = 'var(--text-primary)'
            }}
            onMouseLeave={e => {
              e.currentTarget.style.background = 'var(--bg-surface)'
              e.currentTarget.style.borderColor = 'var(--border-subtle)'
              e.currentTarget.style.color = 'var(--text-secondary)'
            }}
            onMouseDown={e => e.currentTarget.style.transform = 'scale(0.98)'}
            onMouseUp={e => e.currentTarget.style.transform = 'scale(1)'}
          >
            <span style={{
              width: 28,
              height: 28,
              borderRadius: 'var(--radius-sm)',
              background: 'var(--bg-elevated)',
              border: '1px solid var(--border-subtle)',
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: 'var(--accent-text)',
              flexShrink: 0,
            }}>
              <Icon size={15} strokeWidth={1.8} />
            </span>
            <span>{p.text}</span>
          </button>
        )})}
      </div>

      {/* Badges */}
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: 'center' }}>
        {['NBE Directives', 'Licensing', 'Capital Requirements', 'FX Rules', 'Compliance'].map(tag => (
          <span key={tag} style={{
            padding: '4px 10px',
            borderRadius: 'var(--radius-full)',
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
            color: 'var(--text-tertiary)',
            fontSize: 12,
          }}>
            {tag}
          </span>
        ))}
      </div>
    </div>
  )
}
