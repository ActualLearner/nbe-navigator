import { Fragment } from 'react'
import { Link } from 'react-router-dom'

const SHOWN = 4

/** Links to laws in one sentence: "A, B and 3 more". */
export function LawLinks({ laws }) {
  const shown = laws.slice(0, SHOWN)
  const hidden = laws.length - shown.length
  return (
    <>
      {shown.map((law, i) => (
        <Fragment key={law.id}>
          {i > 0 && (i === shown.length - 1 && !hidden ? ' and ' : ', ')}
          <Link to={`/documents/${law.id}`}>{law.title}</Link>
        </Fragment>
      ))}
      {hidden > 0 && ` and ${hidden} more`}
    </>
  )
}

/**
 * Whether this is a draft, or a later law replaced or amended it. Says nothing when no later
 * law in the library does, because that is not proof that it still applies.
 */
export function LawStatus({ law }) {
  if (law?.draft) {
    return (
      <div className="law-status" data-status="draft">
        <p>Draft, not in force.</p>
        <p className="law-status-source">It was published for comment, and the final text may differ.</p>
      </div>
    )
  }
  const replaced = law?.replaced_by?.length > 0
  if (!replaced && !law?.amended_by?.length) return null
  return (
    <div className="law-status" data-status={replaced ? 'replaced' : 'amended'}>
      <p>
        {replaced ? 'No longer in force. Replaced by ' : 'Amended by '}
        <LawLinks laws={replaced ? law.replaced_by : law.amended_by} />.
      </p>
      <p className="law-status-source">
        {replaced ? 'The newer law says so in its own text.' : 'Read them together: the newer text changes parts of this one.'}
      </p>
    </div>
  )
}
