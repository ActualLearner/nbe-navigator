import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Mail, Rss } from 'lucide-react'
import AppTopbar from '../components/AppTopbar'
import Footer from '../components/Footer'
import Seo from '../components/Seo'
import LibraryFreshness from '../components/documents/LibraryFreshness'
import { Button } from '@/components/ui/button'
import { newestDocuments } from '../data/documents'
import { useAuth } from '../hooks/useAuth'
import { api } from '../lib/api'
import { formatPublicationLabel } from '../lib/format'
import '../components/documents/document-index.css'

/** Documents arrive newest first; one group per publication month. */
function groupByMonth(documents) {
  const groups = new Map()
  for (const document of documents) {
    const month = document.publication_date?.slice(0, 7) || ''
    groups.set(month, [...(groups.get(month) || []), document])
  }
  return [...groups]
}

// A fixed time zone: the prerendered page and the browser must agree on the day.
const DAY = new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeZone: 'Africa/Addis_Ababa' })

function NewPage() {
  const { user } = useAuth()
  // The prerendered list from the last site build, until the live one is here.
  const [documents, setDocuments] = useState(newestDocuments)

  useEffect(() => {
    let current = true
    api.documents.list({ sort: '-upload_year', page_size: 48 })
      .then(data => { if (current && data?.results?.length) setDocuments(data.results) }, () => {})
    return () => { current = false }
  }, [])

  return (
    <div className="grain flex h-dvh flex-col overflow-hidden bg-background">
      <Seo
        title="What's new · Birr AI"
        description="The newest directives, notices, reports and tax documents published by Ethiopia's financial and tax regulators, with links to the official files."
        path="/new"
      />
      <AppTopbar user={user} />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <main className="document-index">
          <header className="index-page-heading flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
            <div>
              <h1>What&apos;s new</h1>
              <p>The newest publications from Ethiopia&apos;s financial and tax regulators.</p>
              <LibraryFreshness className="mt-1" />
            </div>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" asChild>
                <Link to="/account"><Mail size={15} aria-hidden="true" />Get these by email</Link>
              </Button>
              <Button variant="secondary" size="sm" asChild>
                <a href="/feed.xml"><Rss size={15} aria-hidden="true" />RSS feed</a>
              </Button>
            </div>
          </header>

          {groupByMonth(documents).map(([month, published]) => (
            <section key={month} className="mb-10" aria-label={month ? formatPublicationLabel(month, { style: 'long' }) : 'No date'}>
              <div className="index-results-band">
                <h2 className="text-lg">{month ? formatPublicationLabel(month, { style: 'long' }) : 'No date'}</h2>
              </div>
              <ul className="index-publications">
                {published.map(document => (
                  <li key={document.id} className="publication-row">
                    <div className="publication-row-content">
                      <h3><Link to={`/documents/${document.id}`}>{document.display_title || document.title}</Link></h3>
                      <p className="publication-row-meta">
                        {document.source_name && <span>{document.source_name}</span>}
                        {document.category && <span>{document.category}</span>}
                        {document.created_at && <span>Added {DAY.format(new Date(document.created_at))}</span>}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          ))}

          <Link to="/documents" className="index-ask">Browse the whole library</Link>
        </main>
        <Footer />
      </div>
    </div>
  )
}

export { NewPage as Component }
