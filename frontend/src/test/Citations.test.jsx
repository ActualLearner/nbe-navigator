import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import MessageList from '../components/MessageList'
import { citationAriaLabel, citationHref, pageLabel } from '../lib/citations'

const PDF = 'https://nbe.gov.et/wp-content/uploads/2024/03/capital.pdf'
const PAGE = 'https://nbe.gov.et/about-us/our-history/'

const citations = [
  { n: 1, document_id: 11, title: 'Capital Directive', source_url: PDF, page: 4, page_end: null },
  { n: 2, document_id: 12, title: 'History of NBE', source_url: PAGE, page: 2, page_end: null },
  { n: 3, document_id: 7, title: 'Forex Directive', source_url: null, page: null, page_end: null },
]

function renderMessages(messages) {
  return render(
    <MemoryRouter>
      <MessageList messages={messages} loading={false} sending={false} />
    </MemoryRouter>
  )
}

function answer(overrides = {}) {
  return { id: 1, role: 'ai', content: 'Capital is 10% [1]. History [2]. Forex [3].', citations, ...overrides }
}

describe('citation helpers', () => {
  it('opens a PDF at the cited page and anything else at its own URL', () => {
    expect(citationHref({ source_url: PDF, page: 4 })).toBe(`${PDF}#page=4`)
    expect(citationHref({ source_url: `${PDF}#top`, page: 4 })).toBe(`${PDF}#page=4`)
    expect(citationHref({ source_url: 'https://x.test/A.PDF?dl=1', page: 2 })).toBe('https://x.test/A.PDF?dl=1#page=2')
    expect(citationHref({ source_url: PDF, page: null })).toBe(PDF)
    expect(citationHref({ source_url: PAGE, page: 2 })).toBe(PAGE)
    expect(citationHref({ source_url: null, document_id: 7 })).toBe('/documents/7')
    expect(citationHref({ source_url: null, document_id: null })).toBeNull()
  })

  it('labels single pages, page ranges and unknown pages', () => {
    expect(pageLabel({ page: 4 })).toBe('p. 4')
    expect(pageLabel({ page: 4, page_end: 5 })).toBe('pp. 4–5')
    expect(pageLabel({ page: null })).toBe('')
    expect(citationAriaLabel({ n: 2, title: 'Capital Directive', page: 4, page_end: 5 })).toBe(
      'Source 2: Capital Directive, pages 4–5'
    )
    expect(citationAriaLabel({ n: 1, title: '', source_url: PDF, page: null })).toBe('Source 1: capital.pdf')
  })
})

describe('numbered citations in answers', () => {
  it('renders each marker as an accessible link to its source', () => {
    renderMessages([answer()])

    const first = screen.getByRole('link', { name: 'Source 1: Capital Directive, page 4' })
    expect(first).toHaveAttribute('href', `${PDF}#page=4`)
    expect(first).toHaveAttribute('target', '_blank')
    expect(first).toHaveTextContent(/^1$/)

    // Not a PDF: the page fragment would mean nothing there.
    expect(screen.getByRole('link', { name: 'Source 2: History of NBE, page 2' })).toHaveAttribute('href', PAGE)
    // No official URL: the in-app document page.
    expect(screen.getByRole('link', { name: 'Source 3: Forex Directive' })).toHaveAttribute('href', '/documents/7')
    expect(screen.queryByText(/\[1\]/)).not.toBeInTheDocument()
  })

  it('links adjacent markers separately', () => {
    renderMessages([answer({ content: 'Both rules apply [1][3].' })])

    expect(screen.getByRole('link', { name: /^Source 1:/ })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^Source 3:/ })).toBeInTheDocument()
  })

  it('lists the citations in marker order instead of the URL footer', () => {
    renderMessages([answer({ source_urls: [PDF, PAGE, 'https://nbe.gov.et/uncited.pdf'] })])

    const list = screen.getByRole('region', { name: 'Sources' })
    const items = within(list).getAllByRole('listitem')
    expect(items).toHaveLength(3)
    expect(items[0]).toHaveTextContent(/^Capital Directivenbe\.gov\.et1 page 4$/)
    expect(within(items[0]).getByRole('link', { name: 'Capital Directive' })).toHaveAttribute('href', '/documents/11')
    expect(within(items[0]).getByRole('link', { name: 'Open source 1, page 4' })).toHaveAttribute('href', `${PDF}#page=4`)
    expect(items[2]).toHaveTextContent('Birr AI library')
    expect(screen.queryByText('uncited.pdf')).not.toBeInTheDocument()
  })

  it('lists a document once, with every page it is cited for', () => {
    const cited = [{ ...citations[0], n: 1 }, { ...citations[1], n: 2 }, { ...citations[0], n: 3, page: 6, page_end: 7 }]
    renderMessages([answer({ citations: cited })])

    const items = within(screen.getByRole('region', { name: 'Sources' })).getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(items[0]).toHaveTextContent(/^Capital Directivenbe\.gov\.et1 page 43 pages 6–7$/)
    expect(within(items[0]).getByRole('link', { name: 'Open source 3, pages 6–7' })).toHaveAttribute('href', `${PDF}#page=6`)
  })

  it('shows a document that is both cited and listed in one place only', () => {
    const documents = [12, 40, 11].map(id => ({ id, title: `Document ${id}`, category: 'Directives', publication_date: 'May 2026', source_url: `https://nbe.gov.et/${id}.pdf` }))
    renderMessages([answer({ documents, source_urls: documents.map(doc => doc.source_url) })])

    const [list, ...others] = screen.getAllByRole('region')
    expect(others).toHaveLength(0)
    expect(within(list).getAllByRole('listitem').map(item => item.textContent)).toEqual([
      'Document 11Directives · May 20261 page 4',
      'Document 12Directives · May 20262 page 2',
      'Forex DirectiveBirr AI library3 open',
      'Document 40Directives · May 2026',
    ])
  })

  it('leaves brackets in code and unknown numbers as plain text', () => {
    renderMessages([answer({ content: 'Use `rates[1]` here, see [1] and [9].' })])

    expect(screen.getByText('rates[1]').tagName).toBe('CODE')
    expect(screen.getAllByRole('link', { name: /^Source/ })).toHaveLength(1)
    expect(screen.getByText(/and \[9\]\./)).toBeInTheDocument()
  })

  it('lists the addresses of an answer stored before citations', () => {
    renderMessages([{ id: 5, role: 'ai', content: 'An old answer [1].', source_urls: [PDF] }])

    expect(screen.getByText('An old answer [1].')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /^Source 1:/ })).not.toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'Documents' })).getByRole('link')).toHaveAttribute('href', PDF)
  })

  it('shows streamed markers as inert chips, then swaps in the corrected links', () => {
    const streaming = { id: 'stream-1', role: 'ai', content: 'Capital is 10% [2][9', streaming: true }
    const { rerender } = renderMessages([streaming])

    expect(screen.getByText('2')).toHaveClass('bg-accent')
    expect(screen.queryByRole('link', { name: /^Source/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Sources' })).not.toBeInTheDocument()

    rerender(
      <MemoryRouter>
        <MessageList
          messages={[answer({ id: 9, content: 'Capital is 10% [1].', citations: citations.slice(0, 1) })]}
          loading={false}
          sending={false}
        />
      </MemoryRouter>
    )

    expect(screen.getByRole('link', { name: 'Source 1: Capital Directive, page 4' })).toBeInTheDocument()
    expect(screen.queryByText(/\[9/)).not.toBeInTheDocument()
  })
})
