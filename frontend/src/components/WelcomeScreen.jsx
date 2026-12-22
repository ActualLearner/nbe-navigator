import Guilloche from './brand/Guilloche'
import LibraryFreshness from './documents/LibraryFreshness'

const QUESTIONS = [
  'How much cash can a company withdraw in a day?',
  'What are the newest directives?',
  'How much of its capital can a bank lend to one customer?',
  'What was inflation in the 2023/24 fiscal year?',
]

function firstNameFromProfile(profileName, user) {
  const metadata = user?.user_metadata || {}
  const candidate = profileName || metadata.given_name || metadata.first_name || metadata.full_name || metadata.name || ''
  return String(candidate).trim().split(/\s+/)[0]
}

export default function WelcomeScreen({ onSend, user, profileName = '', sending = false }) {
  const firstName = firstNameFromProfile(profileName, user)

  return (
    <div className="relative mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center gap-7 py-4">
      <div className="relative text-center">
        <Guilloche className="left-1/2 top-1/2 h-56 w-56 -translate-x-1/2 -translate-y-1/2 opacity-[0.07] dark:opacity-[0.1]" />
        <h1 className="font-display relative text-[26px] sm:text-3xl">
          {firstName ? `Welcome back, ${firstName}` : 'What would you like to know?'}
        </h1>
        <p className="relative mt-2.5 text-sm leading-relaxed text-muted-foreground">
          Answers come from the official documents and link to the page.
        </p>
      </div>

      <div className="grid gap-2.5 sm:grid-cols-2">
        {QUESTIONS.map(question => (
          <button
            key={question}
            type="button"
            onClick={() => onSend(question)}
            disabled={sending}
            className="rounded-xl bg-secondary/70 px-4 py-3 text-left text-sm leading-snug transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60"
          >
            {question}
          </button>
        ))}
      </div>

      <LibraryFreshness className="text-center" />
    </div>
  )
}
