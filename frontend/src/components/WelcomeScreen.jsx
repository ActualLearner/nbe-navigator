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
    <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col justify-center gap-8 py-10">
      <div className="text-center">
        <h1 className="font-serif text-4xl tracking-tight sm:text-5xl">
          {firstName ? `Welcome back, ${firstName}` : 'Welcome back'}
        </h1>
        <p className="mt-3 text-muted-foreground">What do you want to look up today?</p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        {PROMPTS.map(({ Icon, text }) => (
          <button
            key={text}
            onClick={() => onSend(text)}
            className="group flex items-start gap-3 rounded-lg border bg-card p-4 text-left transition-all hover:border-primary/40 hover:bg-accent/40"
          >
            <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent text-accent-foreground">
              <Icon className="h-4 w-4" />
            </span>
            <span className="text-sm font-medium leading-relaxed">{text}</span>
          </button>
        ))}
      </div>

      <p className="rounded-lg border bg-muted/30 px-4 py-3 text-center text-sm text-muted-foreground">
        Birr AI helps navigate public NBE materials. It is not legal advice or an official NBE interpretation.
      </p>
    </div>
  )
}
