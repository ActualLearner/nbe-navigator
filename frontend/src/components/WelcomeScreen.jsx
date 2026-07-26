import { useState } from 'react'
import { Loader2 } from 'lucide-react'
import Guilloche from './brand/Guilloche'

const PROMPTS = [
  { kind: 'Document content', text: 'What are the minimum capital requirements for payment instrument issuers?' },
  { kind: 'Document content', text: 'Summarize the latest directive about foreign exchange.' },
  { kind: 'Collection', text: 'How many documents did NBE release last month?' },
  { kind: 'Navigation', text: 'Show me the most recent public notices.' },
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
    <div className="relative mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center gap-7 py-10">
      <div className="relative text-center">
        <Guilloche className="left-1/2 top-1/2 h-56 w-56 -translate-x-1/2 -translate-y-1/2 opacity-[0.07] dark:opacity-[0.1]" />
        <h1 className="font-display relative text-[26px] sm:text-3xl">
          {firstName ? `Welcome back, ${firstName}` : 'What would you like to know?'}
        </h1>
        <p className="relative mt-2.5 text-sm text-muted-foreground">
          Ask about a document&apos;s contents, or about the collection as a whole.
        </p>
      </div>

      <div className="grid gap-2.5 sm:grid-cols-2">
        {PROMPTS.map(({ kind, text }) => {
          const isPending = pending === text
          return (
            <button
              key={text}
              onClick={() => handlePrompt(text)}
              disabled={promptPending}
              aria-busy={isPending}
              className="group flex flex-col gap-1.5 rounded-lg border bg-card px-3.5 py-3 text-left transition-all hover:border-primary/40 hover:bg-accent/40 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:border-border disabled:hover:bg-card"
            >
              <span className="flex items-center gap-2 font-mono text-[10px] font-medium uppercase tracking-widest text-primary">
                {isPending && <Loader2 className="h-3 w-3 animate-spin" />}
                {kind}
              </span>
              <span className="text-[13px] font-medium leading-snug">{text}</span>
            </button>
          )
        })}
      </div>

      <p className="rounded-lg border bg-muted/30 px-4 py-2.5 text-center text-xs text-muted-foreground">
        Birr AI helps navigate public NBE materials. It is not legal advice or an official NBE interpretation.
      </p>
    </div>
  )
}
