import { useEffect, useRef, useState } from 'react'
import { Search, X } from 'lucide-react'
import { Input } from '@/components/ui/input'
import { useStableCallback } from '../../hooks/useStableCallback'

const PAUSE_MS = 280

/** Searches when the typing pauses, and follows the address when that changes. */
export default function LibrarySearch({ value, onSearch }) {
  const [text, setText] = useState(value)
  const searched = useRef(value)
  const search = useStableCallback(query => {
    searched.current = query
    onSearch(query)
  })

  useEffect(() => {
    if (value === searched.current) return
    searched.current = value
    setText(value)
  }, [value])

  useEffect(() => {
    const query = text.trim()
    if (query === searched.current) return undefined
    const timer = setTimeout(() => search(query), PAUSE_MS)
    return () => clearTimeout(timer)
  }, [text, search])

  return (
    <div className="index-search">
      <label htmlFor="document-search" className="sr-only">Search documents</label>
      <div>
        <Search size={18} aria-hidden="true" />
        <Input id="document-search" type="search" value={text} onChange={event => setText(event.target.value)} placeholder="Search documents…" />
        {text && (
          <button type="button" onClick={() => { setText(''); search('') }} aria-label="Clear search">
            <X size={16} aria-hidden="true" />
          </button>
        )}
      </div>
    </div>
  )
}
