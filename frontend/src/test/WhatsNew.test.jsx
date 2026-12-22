import { render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import LibraryFreshness from '../components/documents/LibraryFreshness'
import { api } from '../lib/api'
import { formatTimeAgo } from '../lib/format'
import { Component as NewPage } from '../pages/NewPage'

const { built } = vi.hoisted(() => ({
  built: [{ id: 1, title: 'From the last build', publication_date: '2026-11-01', source_name: 'NBE', created_at: '2026-11-03T08:00:00Z' }],
}))
vi.mock('../lib/api', () => ({ api: { documents: { list: vi.fn(), status: vi.fn() } } }))
vi.mock('../data/documents', () => ({ newestDocuments: built }))
vi.mock('../hooks/useAuth', () => ({ useAuth: () => ({ user: null }) }))
vi.mock('../components/AppTopbar', () => ({ default: () => null }))
vi.mock('../components/Footer', () => ({ default: () => null }))
vi.mock('../components/Seo', () => ({ default: () => null }))

const minutesAgo = minutes => new Date(Date.now() - minutes * 60_000).toISOString()

beforeEach(() => {
  api.documents.list.mockRejectedValue(new Error('down'))
  api.documents.status.mockRejectedValue(new Error('down'))
})
afterEach(() => vi.clearAllMocks())

describe('LibraryFreshness', () => {
  it('shows live numbers', async () => {
    api.documents.status.mockResolvedValue({ last_checked_at: minutesAgo(12), documents: 1985, searchable: 164 })
    render(<LibraryFreshness />)
    expect(await screen.findByText('Sources checked 12 minutes ago · 1,985 documents · 164 ready for questions')).toBeInTheDocument()
  })

  it('shows nothing when the API does not answer', async () => {
    const { container } = render(<LibraryFreshness />)
    await waitFor(() => expect(api.documents.status).toHaveBeenCalled())
    expect(container).toHaveTextContent(/^$/)
  })

  it.each([[0, 'just now'], [1, '1 minute ago'], [59, '59 minutes ago'], [61, '1 hour ago'], [47 * 60, '47 hours ago'], [72 * 60, '3 days ago']])(
    'words %i minutes as "%s"', (minutes, words) => expect(formatTimeAgo(minutesAgo(minutes))).toBe(words),
  )
})

describe("What's new", () => {
  const show = () => render(<MemoryRouter><NewPage /></MemoryRouter>)

  it('groups the newest documents by month and links to the feed', async () => {
    api.documents.list.mockResolvedValue({ results: [
      { id: 9, display_title: 'Capital draft', publication_date: '2026-12-01', source_name: 'NBE', category: 'Public Notice', created_at: '2026-12-17T22:30:00Z' },
      { id: 8, display_title: 'Sandbox directive', publication_date: '2026-11', source_name: 'NBE', created_at: '2026-11-17T08:00:00Z' },
    ] })
    show()
    const december = await screen.findByRole('region', { name: 'December 2026' })
    expect(within(december).getByRole('link', { name: 'Capital draft' })).toHaveAttribute('href', '/documents/9')
    expect(within(december).getByText('Added Dec 18, 2026')).toBeInTheDocument()
    expect(within(december).queryByText('Sandbox directive')).not.toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'November 2026' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'RSS feed' })).toHaveAttribute('href', '/feed.xml')
  })

  it('keeps the prerendered list when the API does not answer', async () => {
    show()
    await waitFor(() => expect(api.documents.list).toHaveBeenCalled())
    expect(screen.getByRole('link', { name: 'From the last build' })).toBeInTheDocument()
  })
})
