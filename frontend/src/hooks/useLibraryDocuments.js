import { useEffect, useState } from 'react'
import { api, getErrorMessage } from '../lib/api'
import library from 'library:library'
import { BEST_MATCH, NEWEST } from './useLibraryFilters'

export const PAGE_SIZE = 24

// The latest answers, so going back to a list shows it at once.
const REMEMBERED = 20
const answers = new Map()

function remember(request, data) {
  answers.delete(request)
  answers.set(request, data)
  if (answers.size > REMEMBERED) answers.delete(answers.keys().next().value)
}

/**
 * The documents that match the filters. While another list is on its way,
 * `outdated` says that `data` still answers the previous one; `data` is null
 * when there is nothing to show yet.
 */
export function useLibraryDocuments({ filters, sort, page }) {
  // The API ranks a search by best match when no order is given.
  const request = JSON.stringify({ ...filters, sort: sort === BEST_MATCH ? '' : sort, page, page_size: PAGE_SIZE })
  const [shown, setShown] = useState(() => {
    const everything = sort === NEWEST && page === 1 && !Object.values(filters).some(Boolean)
    // The build knows the plain first page (see pageParts.js).
    return { request, data: /** @type {any} */ (answers.get(request) || (everything ? library.documents : null)) }
  })
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let alive = true
    setError('')
    if (answers.has(request)) setShown({ request, data: answers.get(request) })
    api.documents.list(JSON.parse(request))
      .then(data => {
        remember(request, data)
        if (alive) setShown({ request, data })
      })
      .catch(err => { if (alive) setError(getErrorMessage(err, 'Could not load documents.')) })
    return () => { alive = false }
  }, [request, attempt])

  return {
    data: shown.data,
    outdated: shown.request !== request,
    error,
    reload: () => setAttempt(count => count + 1),
    update: (id, changes) => setShown(({ data, ...rest }) => ({
      ...rest,
      data: { ...data, results: data.results.map(doc => (doc.id === id ? { ...doc, ...changes } : doc)) },
    })),
  }
}
