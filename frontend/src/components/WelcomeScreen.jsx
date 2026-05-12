const PROMPTS = [
  { icon: '📋', text: 'What are the capital requirements for a payment institution?' },
  { icon: '💱', text: 'What FX limits apply to fintech companies in Ethiopia?' },
  { icon: '🏦', text: 'How do I obtain a mobile money operator license from NBE?' },
  { icon: '📑', text: 'What are the key compliance obligations for microfinance institutions?' },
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
      gap: 40,
      overflowY: 'auto',
    }}>
      {/* Hero */}
      <div style={{ textAlign: 'center', maxWidth: 480 }}>
        <div style={{
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
          width: 60,
          height: 60,
          borderRadius: 18,
          background: 'var(--accent-soft)',
          border: '1px solid var(--accent-border)',
          marginBottom: 20,
        }}>
          <svg width="28" height="28" viewBox="0 0 24 24" fill="none">
            <path d="M12 2L4 6v6c0 5.5 3.5 10.7 8 12 4.5-1.3 8-6.5 8-12V6L12 2z" stroke="var(--accent-text)" strokeWidth="1.6" strokeLinejoin="round" />
            <path d="M9 12l2 2 4-4" stroke="var(--accent-text)" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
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
        gap: 10,
        width: '100%',
        maxWidth: 640,
      }}>
        {PROMPTS.map((p, i) => (
          <button
            key={i}
            onClick={() => onSend(p.text)}
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              gap: 10,
              padding: '14px 16px',
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
              borderRadius: 'var(--radius-lg)',
              cursor: 'pointer',
              textAlign: 'left',
              fontFamily: 'inherit',
              color: 'var(--text-secondary)',
              fontSize: 13,
              lineHeight: 1.5,
              transition: 'all 0.15s var(--ease-smooth)',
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
            <span style={{ fontSize: 16, flexShrink: 0, marginTop: 1 }}>{p.icon}</span>
            <span>{p.text}</span>
          </button>
        ))}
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
