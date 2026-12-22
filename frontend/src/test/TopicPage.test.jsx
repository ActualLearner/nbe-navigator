import { render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { topics } from '../data/topics'
import { Component as TopicPage } from '../pages/TopicPage'

const { built } = vi.hoisted(() => ({
  built: [
    { id: 98, title: 'FXD/01/2024 FOREIGN EXCHANGE', source_slug: 'nbe', source_name: 'NBE', embedded: true, status: 'amended', publication_date: '2024-07-29' },
    { id: 70, title: 'FVD/01/2026 – IMPORT ON FRANCO VALUTA', source_slug: 'nbe', embedded: false, status: 'replaced', publication_date: '2026-05-25' },
    { id: 501, title: 'FXD/06/2026 – NEW RULE', source_slug: 'nbe', status: '', publication_date: '2026-12-01' },
    { id: 502, title: 'FXD/03/2025 – OLDER RULE', source_slug: 'nbe', status: '', publication_date: '2025-05' },
    // The same file again, and one that is no longer news.
    { id: 505, title: 'FXD/06/2026 – NEW RULE December 1, 2026', source_slug: 'nbe', status: '', publication_date: '2026-12-01' },
    { id: 506, title: 'FXD/01/2024 FOREIGN EXCHANGE July 29, 2024', source_slug: 'nbe', status: '', publication_date: '2026-01-01' },
    { id: 507, title: 'FXD/84/2023 – RETENTION', source_slug: 'nbe', status: '', publication_date: '2023-09' },
    { id: 503, title: 'FXD/81/2022 – OLD LIMITS', source_slug: 'nbe', status: 'replaced', publication_date: '2023-04' },
    { id: 504, title: 'Foreign exchange news', source_slug: 'mor', status: '', publication_date: '2026-12-02' },
  ],
}))
vi.mock('library:topics', async () => {
  const { pageParts } = await import('../data/pageParts')
  return { default: pageParts(built).topics }
})
vi.mock('../hooks/useAuth', () => ({ useAuth: () => ({ user: null }) }))
vi.mock('../components/AppTopbar', () => ({ default: () => null }))
vi.mock('../components/Footer', () => ({ default: () => null }))
vi.mock('../components/Seo', () => ({ default: () => null }))

const show = slug => render(
  <MemoryRouter initialEntries={[`/topics/${slug}`]}>
    <Routes>
      <Route path="/topics/:slug" element={<TopicPage />} />
      <Route path="/documents" element={<p>Library</p>} />
    </Routes>
  </MemoryRouter>,
)

describe('Topic page', () => {
  it('lists the documents to read first, in plain words', () => {
    show('forex-and-trade')
    const start = screen.getByRole('region', { name: 'Read these first' })
    expect(within(start).getByRole('link', { name: 'Foreign exchange directive' })).toHaveAttribute('href', '/documents/98')
    // Documents 23 and 68 are not in this library, so they are left out.
    expect(within(start).getAllByRole('link')).toHaveLength(2)
    expect(within(start).getAllByText('Replaced')).toHaveLength(1)
  })

  it('offers only questions the chat can answer from the library', () => {
    show('forex-and-trade')
    const ask = screen.getByRole('region', { name: 'Ask about it' })
    const [question, ...others] = within(ask).getAllByRole('link')
    expect(others).toEqual([])
    expect(new URL(question.href).searchParams.get('q')).toBe('How much birr can I carry when I travel out of Ethiopia?')
  })

  it('shows recent documents once, unless a later law replaced them', () => {
    show('forex-and-trade')
    const newest = screen.getByRole('region', { name: 'Newest' })
    expect(within(newest).getAllByRole('link').map(link => link.textContent)).toEqual(['FXD/06/2026 – NEW RULE', 'FXD/03/2025 – OLDER RULE'])
  })

  it('leaves out empty sections and links to the other topics', () => {
    show('tax')
    expect(screen.queryByRole('region', { name: 'Ask about it' })).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Newest' })).not.toBeInTheDocument()
    expect(within(screen.getByRole('navigation', { name: 'More' })).getAllByRole('link')).toHaveLength(topics.length)
  })

  it('sends an unknown topic to the library', () => {
    show('nothing')
    expect(screen.getByText('Library')).toBeInTheDocument()
  })
})

it('every topic has its own address and names each document once', () => {
  expect(new Set(topics.map(({ slug }) => slug)).size).toBe(topics.length)
  const ids = topics.flatMap(({ documents }) => documents.map(({ id }) => id))
  expect(new Set(ids).size).toBe(ids.length)
})
