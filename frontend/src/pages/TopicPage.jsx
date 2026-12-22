import { Link, Navigate, useParams } from 'react-router-dom'
import AppTopbar from '../components/AppTopbar'
import Footer from '../components/Footer'
import Seo from '../components/Seo'
import { Button } from '@/components/ui/button'
import { allDocuments, byNewest } from '../data/documents'
import { topics } from '../data/topics'
import { useAuth } from '../hooks/useAuth'
import { formatPublicationLabel } from '../lib/format'
import '../components/documents/document-index.css'

const NEWEST_SHOWN = 5
// "Newest" goes back to the year before the library's latest document.
const NEWEST_SINCE = String(Math.max(...allDocuments.map(doc => Number(doc.publication_date?.slice(0, 4) || 0))) - 1)

/** Some files are published twice, once with the date added to the title. */
const isSameDocument = (a, b) => a.title.startsWith(b.title) || b.title.startsWith(a.title)

/** A topic with its documents as the last site build knew them. */
function readTopic(topic) {
  const start = topic.documents.flatMap(entry => {
    const document = allDocuments.find(({ id }) => id === entry.id)
    return document ? [{ ...entry, document }] : []
  })
  const newest = []
  const recent = allDocuments.filter(doc =>
    doc.publication_date >= NEWEST_SINCE && doc.status !== 'replaced' && topic.includes(doc))
  for (const doc of recent.sort(byNewest)) {
    const shown = [...start.map(({ document }) => document), ...newest]
    if (!shown.some(other => isSameDocument(doc, other))) newest.push(doc)
  }
  return { start, newest: newest.slice(0, NEWEST_SHOWN) }
}

function TopicPage() {
  const { user } = useAuth()
  const { slug } = useParams()
  const topic = topics.find(candidate => candidate.slug === slug)
  if (!topic) return <Navigate to="/documents" replace />

  const { start, newest } = readTopic(topic)
  const questions = start.filter(({ question, document }) => question && document.embedded)

  return (
    <div className="grain flex h-dvh flex-col overflow-hidden bg-background">
      <Seo
        title={`${topic.name} in Ethiopia: the rules and official documents · Birr AI`}
        description={`${topic.intro} The documents to read first, in plain words, with links to the official files.`}
        path={`/topics/${topic.slug}`}
      />
      <AppTopbar user={user} />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <main className="document-index topic-page">
          <header className="index-page-heading">
            <h1>{topic.name}</h1>
            <p>{topic.intro}</p>
          </header>

          <section aria-labelledby="topic-start">
            <div className="index-results-band"><h2 id="topic-start" className="text-lg">Read these first</h2></div>
            <ul className="index-publications">
              {start.map(({ id, name, what, document }) => (
                <li key={id} className="publication-row">
                  <div className="publication-row-content">
                    <h3><Link to={`/documents/${id}`}>{name}</Link></h3>
                    <p className="topic-what">{what}</p>
                    <p className="publication-row-meta">
                      {document.source_name && <span>{document.source_name}</span>}
                      {document.status === 'replaced' && <span className="publication-row-status" data-status="replaced">Replaced</span>}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          </section>

          {questions.length > 0 && (
            <section aria-labelledby="topic-ask">
              <h2 id="topic-ask" className="text-lg">Ask about it</h2>
              <ul className="topic-questions">
                {questions.map(({ id, question }) => (
                  <li key={id}>
                    <Button variant="secondary" asChild>
                      <Link to={`/chat?q=${encodeURIComponent(question)}`}>{question}</Link>
                    </Button>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {newest.length > 0 && (
            <section aria-labelledby="topic-newest">
              <div className="index-results-band"><h2 id="topic-newest" className="text-lg">Newest</h2></div>
              <ul className="index-publications">
                {newest.map(document => (
                  <li key={document.id} className="publication-row">
                    <div className="publication-row-content">
                      <h3><Link to={`/documents/${document.id}`}>{document.title}</Link></h3>
                      <p className="publication-row-meta">
                        {document.source_name && <span>{document.source_name}</span>}
                        <span>{formatPublicationLabel(document.publication_date)}</span>
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <nav className="topic-more" aria-label="More">
            <Link to={topic.library}>All documents on this topic</Link>
            {topics.filter(other => other !== topic).map(other => (
              <Link key={other.slug} to={`/topics/${other.slug}`}>{other.name}</Link>
            ))}
          </nav>
        </main>
        <Footer />
      </div>
    </div>
  )
}

export { TopicPage as Component }
