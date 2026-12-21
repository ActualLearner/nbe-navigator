import { useAuth } from '../hooks/useAuth'
import AppTopbar from '../components/AppTopbar'
import Footer from '../components/Footer'
import Seo from '../components/Seo'

const UPDATED = 'September 2026'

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

function TermsPage() {
  return (
    <>
      <Seo
        title="Terms of service · Birr AI"
        description="The terms governing your use of Birr AI — the AI navigator for the public documents of Ethiopia's financial institutions."
        path="/terms"
      />
      <Legal overline="Legal" title="Terms of service">
        <Section title="The service">
          <p>
            Birr AI (birrai.tech) is an independent navigation and question-answering tool for the
            public documents of the National Bank of Ethiopia, the Ethiopian Securities Exchange, the
            Capital Market Authority, and the Ministry of Revenue. Answers are AI-generated and cite
            the official source documents, which we link to but never re-host. Birr AI is not
            affiliated with, endorsed by, or an official product of any of these institutions.
          </p>
        </Section>
        <Section title="Not legal or compliance advice">
          <p>
            Answers may be inaccurate, incomplete, or out of date. Nothing in the service is legal,
            compliance, investment, or tax advice, and no professional relationship is created by
            using it. Always verify any conclusion against the cited official document before relying
            on it — especially for regulatory or contractual decisions.
          </p>
        </Section>
        <Section title="Accounts">
          <p>
            You may use the core service without an account as a guest. If you create an account, you
            are responsible for the accuracy of your email address and for keeping your credentials
            safe. Guest workspaces are ephemeral; converting a guest session to an account keeps your
            existing chats.
          </p>
        </Section>
        <Section title="Acceptable use">
          <p>You agree not to:</p>
          <ul className="list-disc space-y-2 pl-5">
            <li>use the service for any unlawful purpose;</li>
            <li>scrape, bulk-download, or resell the service or its outputs;</li>
            <li>attempt to bypass message quotas, rate limits, or access controls;</li>
            <li>interfere with the service&apos;s operation or other users&apos; experience.</li>
          </ul>
        </Section>
        <Section title="Availability and limits">
          <p>
            The service is provided on a best-effort basis with no uptime commitment. Message quotas
            apply (including a limited number of free guest messages) and features may change or be
            discontinued at any time.
          </p>
        </Section>
        <Section title="Content and intellectual property">
          <p>
            The source documents remain the property of their issuing institutions. Your questions
            and inputs remain yours; you grant us a limited licence to process them as needed to
            operate the service (see the privacy policy for how AI providers are involved).
          </p>
        </Section>
        <Section title="Disclaimers and liability">
          <p>
            The service is provided &quot;as is&quot; without warranties of any kind. To the maximum extent
            permitted by law, we are not liable for indirect or consequential damages arising from
            your use of the service, and our total liability is limited to the amount you paid us in
            the twelve months before the claim (which is zero for the free service).
          </p>
        </Section>
        <Section title="Changes, law, and contact">
          <p>
            We may update these terms; continued use after a change means you accept it. These terms
            are governed by the laws of Ethiopia. Contact:
            <a className="ml-1 text-primary hover:underline" href="mailto:support@birrai.tech">support@birrai.tech</a>.
          </p>
        </Section>
      </Legal>
    </>
  )
}

export { TermsPage as Component }
export default TermsPage
