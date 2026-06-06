import { CalendarClock, FileSearch, Link as LinkIcon, MessageSquare } from 'lucide-react'

const PROMPTS = [
  { Icon: CalendarClock, text: 'Show me the most recent public notices.' },
  { Icon: FileSearch, text: 'Which documents mention mobile money?' },
  { Icon: MessageSquare, text: 'Summarize the latest directive about foreign exchange.' },
  { Icon: LinkIcon, text: 'Find documents about payment instrument issuers and include official links.' },
]

function firstNameFromProfile(profileName, user) {
  const metadata = user?.user_metadata || {}
  const candidate = profileName || metadata.given_name || metadata.first_name || metadata.full_name || metadata.name || ''
  return String(candidate).trim().split(/\s+/)[0]
}

export default function WelcomeScreen({ onSend, user, profileName = '' }) {
  const firstName = firstNameFromProfile(profileName, user)

  return (
    <div className="message-stack welcome-chat">
      <div className="welcome-heading">
        <h1 className="welcome-title">{firstName ? 'Welcome back, ' + firstName : 'Welcome back'}</h1>
        <p className="welcome-copy">What do you want to look up today?</p>
      </div>

      <div className="welcome-prompts">
        {PROMPTS.map(({ Icon, text }) => (
          <button key={text} className="card card-hover welcome-prompt" onClick={() => onSend(text)}>
            <span className="feature-icon" style={{ width: 36, height: 36, marginBottom: 12 }}><Icon size={18} /></span>
            <span style={{ display: 'block', color: 'var(--text)', fontWeight: 700 }}>{text}</span>
          </button>
        ))}
      </div>

      <div className="alert" style={{ color: 'var(--text-muted)' }}>
        Birr-AI helps navigate public NBE materials. It is not legal advice or an official NBE interpretation.
      </div>
    </div>
  )
}
