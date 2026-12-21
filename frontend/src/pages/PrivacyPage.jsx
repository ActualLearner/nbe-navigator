import { useAuth } from '../hooks/useAuth'
import AppTopbar from '../components/AppTopbar'
import Footer from '../components/Footer'
import Seo from '../components/Seo'

const UPDATED = 'December 2026'

/*
  Shared shell + prose primitives for the legal pages. Same app-shell scroll
  containment as the other full-height routes (chat/documents/account).
*/
function Legal({ overline, title, children }) {
  const { user } = useAuth()
  return (
    <div className="grain flex h-dvh flex-col overflow-hidden bg-background">
      <AppTopbar user={user} />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <main className="container max-w-3xl py-10 pb-16">
          <p className="text-[11px] text-primary">{overline}</p>
          <h1 className="font-display mt-2 text-3xl">{title}</h1>
          <p className="mt-2 text-xs text-muted-foreground">Last updated: {UPDATED}</p>
          <div className="mt-8 space-y-8">{children}</div>
        </main>
        <Footer />
      </div>
    </div>
  )
}

function Section({ title, children }) {
  return (
    <section>
      <h2 className="font-display text-xl">{title}</h2>
      <div className="mt-3 space-y-3 text-sm leading-relaxed text-muted-foreground">{children}</div>
    </section>
  )
}

function PrivacyPage() {
  return (
    <>
      <Seo
        title="Privacy policy · Birr AI"
        description="How Birr AI handles your data: account details, chat content, AI processing, analytics consent, and your rights."
        path="/privacy"
      />
      <Legal overline="Legal" title="Privacy policy">
        <Section title="Who we are">
          <p>
            Birr AI (&quot;we&quot;, &quot;us&quot;; birrai.tech) is an independent tool for navigating the
            public documents of Ethiopia&apos;s financial institutions. It is not affiliated with, and not
            an official product of, the National Bank of Ethiopia or any other listed institution.
          </p>
          <p>
            Questions, requests, or complaints about this policy: <a className="text-primary hover:underline" href="mailto:support@birrai.tech">support@birrai.tech</a>.
          </p>
        </Section>
        <Section title="Data we process">
          <ul className="list-disc space-y-2 pl-5">
            <li><b className="text-foreground">Account data</b> — your email address and, if you set them, a display name and a password (stored only as a one-way hash). We use them to create and secure your account, and send sign-in codes through the email provider Resend.</li>
            <li><b className="text-foreground">Chat content</b> — your questions and the assistant&apos;s answers, stored so your chat history survives across sessions and devices. You can delete individual messages and sessions at any time in the app.</li>
            <li><b className="text-foreground">Saved documents &amp; alert subscriptions</b> — the documents you save and the email address used for &quot;new document&quot; alerts (sent via the email provider Resend).</li>
            <li><b className="text-foreground">Analytics events</b> — page views, questions asked, and documents opened, captured only after you accept analytics in the consent banner. Events go to PostHog, hosted in the EU. If you decline, no analytics are collected at all.</li>
            <li><b className="text-foreground">Error reports</b> — when something fails on our server, a report goes to Sentry, hosted in the EU: what broke, where in the code, and which part of the service was being used. Reports leave out what you typed, your email address, your IP address and your cookies.</li>
          </ul>
        </Section>
        <Section title="AI processing of your questions">
          <p>
            To generate an answer, your question text and short excerpts of the relevant official
            documents are sent to third-party AI providers — Groq, Inc. and Google Cloud — which
            process the request and return generated text. We do not send your account details,
            chat history, or analytics to them.
          </p>
          <p>
            Please don&apos;t include personal or confidential information in questions you don&apos;t
            want processed for answer generation.
          </p>
        </Section>
        <Section title="What we never do">
          <ul className="list-disc space-y-2 pl-5">
            <li>We do not sell your data or run advertising.</li>
            <li>We do not re-host regulator documents — every citation links to the official source file.</li>
            <li>We do not require an account to use the core product; guest sessions work without any personal data.</li>
          </ul>
        </Section>
        <Section title="Storage &amp; retention">
          <p>
            Data is stored in a PostgreSQL database run by Heroku (Salesforce) in the EU. Chat history is kept until you delete it
            (message by message, or session by session). Account data is kept until you ask us to
            delete your account. Alert-subscription data is kept until you unsubscribe or ask us to
            remove it.
          </p>
        </Section>
        <Section title="Your rights">
          <p>
            You can access, correct, export, or delete your personal data by emailing
            support@birrai.tech. We honour GDPR-style requests regardless of where you live, and
            handle data in line with Ethiopia&apos;s Personal Data Protection Proclamation No. 1181/2019.
          </p>
        </Section>
        <Section title="Changes to this policy">
          <p>
            We may update this policy as the product changes. Material changes will be announced in
            the app. The &quot;last updated&quot; date above always reflects the current version.
          </p>
        </Section>
      </Legal>
    </>
  )
}

export { PrivacyPage as Component }
export default PrivacyPage
