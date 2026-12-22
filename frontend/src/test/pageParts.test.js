import { describe, expect, it } from 'vitest'
import { pageParts } from '../data/pageParts'

const document = (id, fields) => ({
  id, title: `Document ${id}`, category: 'Directives', publication_date: '2026-01', upload_year: 2026,
  source_slug: 'nbe', source_name: 'National Bank of Ethiopia', source_url: `https://nbe.gov.et/${id}.pdf`,
  created_at: '2026-01-01T00:00:00Z', summary: 'A long summary', ...fields,
})
const covered = 'https://nbe.gov.et/wp-content/uploads/2026/04/Draft-Insurance-Proclamation-.pdf'

describe('what each page shows before the API answers', () => {
  it('orders like the API: by publication date, then by when it was found', () => {
    const { newest } = pageParts([
      document(1, { publication_date: '2026-03' }),
      document(2, { publication_date: null }),
      document(3, { publication_date: '2026-05', created_at: '2026-05-01T00:00:00Z' }),
      document(4, { publication_date: '2026-05', created_at: '2026-05-02T00:00:00Z' }),
    ])
    expect(newest.map(({ id }) => id)).toEqual([4, 3, 1, 2])
  })

  it('starts the library with the answers of the API', () => {
    const { library } = pageParts([
      ...Array.from({ length: 30 }, (_, i) => document(i + 1, {})),
      document(31, { category: 'Brochures', source_slug: 'mor', source_name: 'Ministry of Revenue' }),
    ])
    expect(library.documents).toMatchObject({
      count: 31, total_pages: 2,
      categories: ['Brochures', 'Directives'], category_counts: { Brochures: 1, Directives: 30 },
      sources: [{ slug: 'mor', name: 'Ministry of Revenue', count: 1 }, { slug: 'nbe', name: 'National Bank of Ethiopia', count: 30 }],
    })
    expect(library.documents.results).toHaveLength(24)
    expect(library.documents.results[0]).not.toHaveProperty('summary')
    expect(library.groups).toEqual([
      { slug: 'mor', name: 'Ministry of Revenue', categories: [{ name: 'Brochures', count: 1 }] },
      { slug: 'nbe', name: 'National Bank of Ethiopia', categories: [{ name: 'Directives', count: 30 }] },
    ])
  })

  it('draws documents with a cover first on the landing page, then the newest', () => {
    const { landing } = pageParts([document(1, { source_url: covered }), document(2, { publication_date: '2099-01' })])
    expect(landing.featured.map(({ id, cover }) => [id, Boolean(cover)])).toEqual([[1, true], [2, false]])
    expect(landing.recent.map(({ id }) => id)).toEqual([2, 1])
    expect(landing.stats).toEqual({ documents: 2, directives: 2, categories: 1, yearsCovered: 1 })
  })

  it('gives a document page the newest others of its kind', () => {
    const { documents } = pageParts([
      document(1), document(2, { publication_date: '2026-04' }), document(3, { category: 'Brochures' }), document(4, { source_slug: 'mor' }),
    ])
    expect(documents[1].document.summary).toBe('A long summary')
    expect(documents[1].related.map(({ id }) => id)).toEqual([2])
    expect(documents[3].related).toEqual([])
  })

  it('works without any documents', () => {
    const { landing, library, newest } = pageParts([])
    expect(landing.featured).toEqual([])
    expect(library.documents).toMatchObject({ count: 0, total_pages: 1 })
    expect(newest).toEqual([])
  })
})
