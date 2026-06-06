import { Bot, CalendarClock, FileSearch, Link as LinkIcon, MessageSquare } from 'lucide-react'

const PROMPTS = [
  { Icon: CalendarClock, text: 'Show me the most recent public notices.' },
  { Icon: FileSearch, text: 'Which documents mention mobile money?' },
  { Icon: MessageSquare, text: 'Summarize the latest directive about foreign exchange.' },
  { Icon: LinkIcon, text: 'Find documents about payment instrument issuers and include official links.' },
]

export default function WelcomeScreen({ onSend }) {
  return (
    <div className="message-stack" style={{ justifyContent: 'center', minHeight: '100%', padding: '40px 0' }}>
      <div className="surface" style={{ padding: 32 }}>
        <div className="cluster" style={{ marginBottom: 16 }}>
          <span className="badge badge-accent"><Bot size={14} />Birr-AI</span>
          <span className="badge">Source-aware assistant</span>
        </div>
        <h1 style={{ fontSize: 32, lineHeight: 1.15 }}>Ask about NBE documents, then verify the sources.</h1>
        <p className="section-copy" style={{ marginTop: 16, fontSize: 15 }}>
          Use chat for broad discovery, document lookup, summaries, comparisons, and follow-up questions. Important answers should include official source links when the collection has matching material.
        </p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 12 }} className="welcome-prompts">
        {PROMPTS.map(({ Icon, text }) => (
          <button key={text} className="card card-hover" onClick={() => onSend(text)} style={{ padding: 16, textAlign: 'left', cursor: 'pointer', color: 'var(--text-secondary)' }}>
            <span className="feature-icon" style={{ width: 36, height: 36, marginBottom: 12 }}><Icon size={18} /></span>
            <span style={{ display: 'block', color: 'var(--text-primary)', fontWeight: 600 }}>{text}</span>
          </button>
        ))}
      </div>

      <div className="alert" style={{ color: 'var(--text-tertiary)' }}>
        Birr-AI helps navigate public NBE materials. It is not legal advice or an official NBE interpretation.
      </div>
    </div>
  )
}
