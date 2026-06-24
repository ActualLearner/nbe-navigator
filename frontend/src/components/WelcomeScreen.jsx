import { useState } from 'react'
import { CalendarClock, FileSearch, Link as LinkIcon, Loader2, MessageSquare } from 'lucide-react'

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

export default function WelcomeScreen({ onSend, user, profileName = '', sending = false }) {
  const firstName = firstNameFromProfile(profileName, user)
  const [pending, setPending] = useState(null)

  function handlePrompt(text) {
    if (sending || pending) return
    setPending(text)
    onSend(text)
  }

  const promptPending = sending || Boolean(pending)

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col justify-center gap-8 py-10">
      <div className="text-center">
        <h1 className="font-display text-4xl sm:text-5xl">
          {firstName ? `Welcome back, ${firstName}` : 'Welcome back'}
        </h1>
        <p className="mt-3 text-muted-foreground">What do you want to look up today?</p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        {PROMPTS.map(({ Icon, text }) => {
          const isPending = pending === text
          return (
            <button
              key={text}
              onClick={() => handlePrompt(text)}
              disabled={promptPending}
              aria-busy={isPending}
              className="group flex items-start gap-3 rounded-lg border bg-card p-4 text-left transition-all hover:border-primary/40 hover:bg-accent/40 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:border-border disabled:hover:bg-card"
            >
              <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent text-accent-foreground">
                {isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Icon className="h-4 w-4" />}
              </span>
              <span className="text-sm font-medium leading-relaxed">{text}</span>
            </button>
          )
        })}
      </div>

      <p className="rounded-lg border bg-muted/30 px-4 py-3 text-center text-sm text-muted-foreground">
        Birr AI helps navigate public NBE materials. It is not legal advice or an official NBE interpretation.
      </p>
    </div>
  )
}
