import { Link, Navigate, useParams } from 'react-router-dom'
import AppTopbar from '../components/AppTopbar'
import Footer from '../components/Footer'
import Seo from '../components/Seo'
import { Button } from '@/components/ui/button'
import { topics } from '../data/topics'
import { useAuth } from '../hooks/useAuth'
import { formatPublicationLabel } from '../lib/format'
import '../components/documents/document-index.css'
import library from 'library:topics'

function TopicPage() {
  const { user } = useAuth()
  const { slug } = useParams()
  const topic = topics.find(candidate => candidate.slug === slug)
  if (!topic) return <Navigate to="/documents" replace />

  const { start, newest } = library[slug]
  const questions = start.filter(({ question }) => question)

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
              {start.map(({ id, name, what, source_name, replaced }) => (
                <li key={id} className="publication-row">
                  <div className="publication-row-content">
                    <h3><Link to={`/documents/${id}`}>{name}</Link></h3>
                    <p className="topic-what">{what}</p>
                    <p className="publication-row-meta">
                      {source_name && <span>{source_name}</span>}
                      {replaced && <span className="publication-row-status" data-status="replaced">Replaced</span>}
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
