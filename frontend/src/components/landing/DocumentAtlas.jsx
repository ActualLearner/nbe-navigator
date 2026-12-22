import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, FileText, Library } from 'lucide-react'
import library from 'library:landing'
import './document-atlas.css'

const PLACEMENTS = [
  { x: '70%', y: '22%', angle: '-9deg', path: 'M 57 250 C 171 250 136 110 307 110' },
  { x: '43%', y: '51%', angle: '7deg', path: 'M 57 250 C 125 250 124 255 174 255' },
  { x: '79%', y: '78%', angle: '-6deg', path: 'M 57 250 C 185 250 149 390 350 390' },
]

function DocumentCover({ document }) {
  const [failed, setFailed] = useState(false)
  if (document.cover && !failed) {
    return <img className="atlas-paper-image" src={document.cover} alt="" width="637" height="900" draggable="false" onError={() => setFailed(true)} />
  }
  return (
    <span className="atlas-record-cover">
      <FileText size={22} strokeWidth={1.25} aria-hidden="true" />
      <span>Document record</span>
      <span>{document.title}</span>
      <span>{document.category || 'Publication'}</span>
    </span>
  )
}

const documents = library.featured

export default function DocumentAtlas() {
  const [selected, setSelected] = useState(0)
  const sceneRef = useRef(null)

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
      {documents.length > 0 ? (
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
                    key={item.id}
                    to={`/documents/${item.id}`}
                    className="atlas-paper"
                    aria-label={`Open ${item.title}`}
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
