import { useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, FileText, Library } from 'lucide-react'
import { allDocuments } from '../../data/documents'
import './document-atlas.css'

// Low-resolution first-page previews, rendered from these official source PDFs.
// Match URLs rather than database IDs so a different snapshot cannot mislabel a cover.
const COVERS = {
  'https://nbe.gov.et/wp-content/uploads/2026/04/Draft-Insurance-Proclamation-.pdf': '/images/publications/draft-insurance.webp',
  'https://nbe.gov.et/wp-content/uploads/2026/03/DIRECTIVE-NO.-SIB-62-2026-LICENSING-OF-INSURANCE-BROKER-.pdf': '/images/publications/insurance-broker.webp',
  'https://nbe.gov.et/wp-content/uploads/2026/03/DIRECTIVE-NO.-SIB-63-2026-REQUIREMENTS-FOR-PERSONS-WITH-SIGNIFICANT-INFLUENCE-IN-AN-INSURANCE-COMPANY-.pdf': '/images/publications/significant-influence.webp',
}

const PLACEMENTS = [
  { x: '70%', y: '22%', angle: '-9deg', path: 'M 57 250 C 171 250 136 110 307 110' },
  { x: '43%', y: '51%', angle: '7deg', path: 'M 57 250 C 125 250 124 255 174 255' },
  { x: '79%', y: '78%', angle: '-6deg', path: 'M 57 250 C 185 250 149 390 350 390' },
]

function readableTitle(document) {
  const title = (document.title || 'Untitled document').trim()
  return /\.pdf$/i.test(title)
    ? title.replace(/\.pdf$/i, '').replace(/[-_]+/g, ' ').trim()
    : title
}

function DocumentCover({ document }) {
  const [failed, setFailed] = useState(false)
  const cover = COVERS[document.source_url]
  if (cover && !failed) {
    return <img className="atlas-paper-image" src={cover} alt="" width="637" height="900" draggable="false" onError={() => setFailed(true)} />
  }
  return (
    <span className="atlas-record-cover">
      <FileText size={22} strokeWidth={1.25} aria-hidden="true" />
      <span>Document record</span>
      <span>{readableTitle(document)}</span>
      <span>{document.category || 'Publication'}</span>
    </span>
  )
}

export default function DocumentAtlas() {
  const documents = useMemo(() => {
    // Keep the reviewed PDF previews when the build fetches newer publications.
    // Resolve current metadata and IDs by source URL rather than snapshot order.
    const covered = Object.keys(COVERS)
      .map(url => allDocuments.find(document => document.source_url === url))
      .filter(Boolean)
    const remaining = allDocuments
      .filter(document => !COVERS[document.source_url])
      .sort((a, b) => String(b.publication_date || '').localeCompare(String(a.publication_date || '')))
    return [...covered, ...remaining].slice(0, PLACEMENTS.length)
  }, [])
  const [selected, setSelected] = useState(0)
  const sceneRef = useRef(null)
  const document = documents[selected]

  function followPointer(event) {
    if (event.pointerType !== 'mouse' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const bounds = event.currentTarget.getBoundingClientRect()
    const x = ((event.clientX - bounds.left) / bounds.width - 0.5) * 10
    const y = ((event.clientY - bounds.top) / bounds.height - 0.5) * 8
    sceneRef.current?.style.setProperty('--look-x', `${x}px`)
    sceneRef.current?.style.setProperty('--look-y', `${y}px`)
  }

  function resetPointer() {
    sceneRef.current?.style.setProperty('--look-x', '0px')
    sceneRef.current?.style.setProperty('--look-y', '0px')
  }

  return (
    <figure className="document-atlas research-enter" style={/** @type {React.CSSProperties} */ ({ '--entry-delay': '90ms' })}>
      {document ? (
        <>
          <div className="atlas-scene" role="group" aria-label="Featured publications" ref={sceneRef} onPointerMove={followPointer} onPointerLeave={resetPointer}>
            <div className="atlas-map">
              <svg className="atlas-paths" viewBox="0 0 500 500" fill="none" aria-hidden="true">
                {documents.map((item, index) => (
                  <g key={item.id}>
                    <path className="atlas-thread" d={PLACEMENTS[index].path} pathLength="1" />
                    <path className={selected === index ? 'atlas-thread atlas-thread-selected' : 'atlas-thread atlas-thread-inactive'} d={PLACEMENTS[index].path} pathLength="1" />
                  </g>
                ))}
              </svg>

              <Link className="atlas-origin" to="/documents" aria-label="Browse all public documents">
                <span><Library size={22} strokeWidth={1.25} aria-hidden="true" /></span>
                Public index
              </Link>

              {documents.map((item, index) => {
                const placement = PLACEMENTS[index]
                return (
                  <Link
                    key={item.source_url}
                    to={`/documents/${item.id}`}
                    className="atlas-paper"
                    aria-label={`Open ${readableTitle(item)}`}
                    data-active={selected === index}
                    onPointerEnter={() => setSelected(index)}
                    onFocus={() => setSelected(index)}
                    style={/** @type {React.CSSProperties} */ ({ '--paper-x': placement.x, '--paper-y': placement.y, '--paper-angle': placement.angle })}
                  >
                    <DocumentCover document={item} />
                    <span className="atlas-paper-tab">{item.category || 'Publication'}</span>
                    <span className="atlas-paper-corner" aria-hidden="true"><ArrowUpRight size={13} /></span>
                  </Link>
                )
              })}
            </div>
          </div>

          <figcaption id="atlas-caption" className="sr-only">
            Official publications. Open a page to read the document.
          </figcaption>
        </>
      ) : (
        <figcaption className="atlas-empty">
          <Library size={28} strokeWidth={1.25} aria-hidden="true" />
          <p>Find your next source in the document index.</p>
          <Link to="/documents" className="research-open-document"><Library size={15} aria-hidden="true" /> Browse documents</Link>
        </figcaption>
      )}
    </figure>
  )
}
