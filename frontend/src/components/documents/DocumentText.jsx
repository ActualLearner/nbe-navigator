import { useEffect, useState } from 'react'
import { Loader2 } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import { Button } from '@/components/ui/button'
import { api, getErrorMessage } from '../../lib/api'

/** The text read from the file. It can be long, so it loads when its tab opens; `onLoaded` keeps it. */
export default function DocumentText({ doc, onLoaded }) {
  const text = doc.extracted_markdown
  const [state, setState] = useState(text === undefined ? 'loading' : 'loaded')
  const [error, setError] = useState('')

  useEffect(() => {
    if (state !== 'loading') return undefined
    let alive = true
    api.documents.get(doc.id, { includeMarkdown: true })
      .then(data => { if (alive) { onLoaded(data); setState('loaded') } })
      .catch(err => { if (alive) { setError(getErrorMessage(err, 'Could not load the extracted text.')); setState('failed') } })
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one request per opening or retry
  }, [state])

  if (state === 'loading') {
    return (
      <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground" role="status">
        <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
        Loading extracted text…
      </div>
    )
  }
  if (state === 'failed') {
    return (
      <div className="publication-text-error">
        <p role="alert">{error}</p>
        <Button variant="secondary" size="sm" onClick={() => setState('loading')}>Try again</Button>
      </div>
    )
  }
  if (!text) {
    return (
      <div className="publication-unavailable">
        <p>Extracted text is not available for this document yet.</p>
        <p>The official publication remains the reference.</p>
      </div>
    )
  }
  return (
    <div className="publication-extracted prose prose-sm max-w-none dark:prose-invert prose-headings:font-display prose-a:text-primary">
      {doc.text_from_scan && (
        <p className="publication-scan-note">
          This publication is a scan. Its text was read automatically and may contain mistakes, so check numbers and dates in the official PDF.
        </p>
      )}
      <ReactMarkdown>{text}</ReactMarkdown>
    </div>
  )
}
