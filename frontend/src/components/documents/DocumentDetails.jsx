import { Link } from 'react-router-dom'
import { ArrowUpRight } from 'lucide-react'
import { fileTypeLabel, formatDay, formatPublicationLabel, urlHost, urlWithoutProtocol } from '../../lib/format'
import { LawLinks } from './LawStatus'

function Fact({ label, children }) {
  if (!children) return null
  return (
    <div className="publication-fact">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

/** What is known about a document, beside its text, and others of its kind. */
export default function DocumentDetails({ doc, related }) {
  const { replaces = [], amends = [] } = doc.law || {}
  return (
    <aside className="publication-sidebar" aria-label="Publication information">
      <section aria-labelledby="publication-details-title">
        <h2 id="publication-details-title">Publication details</h2>
        <dl>
          <Fact label="Institution">{doc.source_name || urlHost(doc.source_url, 'Not available')}</Fact>
          <Fact label="Date">{formatPublicationLabel(doc.publication_date, { style: 'long' })}</Fact>
          <Fact label="Category">{doc.category || 'Uncategorized'}</Fact>
          <Fact label="Replaces">{replaces.length > 0 && <LawLinks laws={replaces} />}</Fact>
          <Fact label="Amends">{amends.length > 0 && <LawLinks laws={amends} />}</Fact>
          <Fact label="First indexed">{formatDay(doc.created_at, { day: 'numeric', month: 'long', year: 'numeric' })}</Fact>
          <Fact label="File type">{fileTypeLabel(doc.file_type)}</Fact>
          <Fact label="File name">{doc.filename}</Fact>
          <Fact label="Source">
            {doc.source_url && (
              <a href={doc.source_url} target="_blank" rel="noopener noreferrer">{urlWithoutProtocol(doc.source_url)}</a>
            )}
          </Fact>
        </dl>
        {doc.source_page && (
          <a className="publication-source-page" href={doc.source_page} target="_blank" rel="noopener noreferrer">
            View source page<ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
        )}
      </section>

      {related.length > 0 && (
        <section className="publication-related" aria-labelledby="publication-related-title">
          <h2 id="publication-related-title">Related documents</h2>
          <ul>
            {related.map(other => (
              <li key={other.id}>
                <Link to={`/documents/${other.id}`} state={{ document: other }}>{other.display_title || other.title}</Link>
                <p>{formatPublicationLabel(other.publication_date, { style: 'long' })}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </aside>
  )
}
