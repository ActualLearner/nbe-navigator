import { useSearchParams } from 'react-router-dom'

const FILTERS = ['q', 'source', 'category', 'recent', 'year_from', 'year_to', 'saved', 'has_summary']

export const NEWEST = '-upload_year'
export const BEST_MATCH = 'relevance'

/**
 * The library's filters, order and page. They live in the address and nowhere
 * else, so a link, a reload and the back button all show the same list.
 */
export function useLibraryFilters() {
  const [params, setParams] = useSearchParams()
  const filters = Object.fromEntries(FILTERS.map(name => [name, params.get(name) || '']))
  const listOf = name => filters[name].split(',').filter(Boolean)

  // Best match for a search and newest first otherwise, until the reader picks one.
  const automaticSort = filters.q ? BEST_MATCH : NEWEST
  const chosen = params.get('sort')
  const sort = chosen && (filters.q || chosen !== BEST_MATCH) ? chosen : automaticSort

  /** Empty values leave the address. Every change but a page turn starts at page 1. */
  function change(changes, options) {
    const next = new URLSearchParams(params)
    next.delete('page')
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value)
      else next.delete(name)
    }
    setParams(next, options)
  }

  return {
    filters,
    sources: listOf('source'),
    categories: listOf('category'),
    sort,
    page: Math.max(1, Math.trunc(Number(params.get('page'))) || 1),
    change,
    toggle(name, value) {
      const values = listOf(name)
      change({ [name]: (values.includes(value) ? values.filter(other => other !== value) : [...values, value]).join(',') })
    },
    setSort: value => change({ sort: value === automaticSort ? '' : value }),
    setPage: page => change({ page: page > 1 ? String(page) : '' }),
    clear: () => setParams({}),
  }
}
