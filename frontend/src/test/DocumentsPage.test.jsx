import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createMemoryRouter, Link, Outlet, RouterProvider, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import DocumentsPage from '../pages/DocumentsPage'
import { api } from '../lib/api'

const { authState, documents, groups } = vi.hoisted(() => ({
  authState: { user: null, loading: false },
  groups: [{
    slug: 'nbe', name: 'National Bank of Ethiopia',
    categories: [{ name: 'Directives', count: 1 }, { name: 'Forms', count: 1 }, { name: 'Reports', count: 3 }],
  }],
  documents: [
    {
      id: 7, title: 'Foreign exchange directive', category: 'Directives',
      publication_date: '2026-03', upload_year: 2026, file_type: 'pdf',
      source_name: 'National Bank of Ethiopia', source_slug: 'nbe',
      source_url: 'https://nbe.gov.et/directive.pdf', saved_by_current_user: false,
    },
    {
      id: 8, title: 'Reporting template', category: 'Forms',
      publication_date: null, upload_year: 2025, file_type: 'docx',
      source_name: 'National Bank of Ethiopia', source_slug: 'nbe',
      source_url: 'https://nbe.gov.et/reporting-template.docx', saved_by_current_user: false,
    },
  ],
}))

vi.mock('../lib/api', () => ({
  api: { documents: { list: vi.fn(), categoriesGrouped: vi.fn(), save: vi.fn(), unsave: vi.fn() } },
  getErrorMessage: (error, fallback) => error?.message || fallback,
}))
vi.mock('../hooks/useAuth', () => ({ useAuth: () => authState }))
vi.mock('../lib/toast', () => ({ toast: { error: vi.fn(), success: vi.fn() } }))
vi.mock('library:library', () => ({
  default: { documents: { results: [], count: 0, total_pages: 1, category_counts: {}, sources: [] }, groups },
}))
vi.mock('../components/AppTopbar', () => ({ default: () => null }))
vi.mock('../components/Seo', () => ({ default: () => null }))
vi.mock('../components/documents/LibraryFreshness', () => ({ default: () => null }))

function response(overrides = {}) {
  return {
    results: documents, count: 2, total_pages: 1,
    categories: ['Directives', 'Forms', 'Reports'],
    category_counts: { Directives: 1, Forms: 1, Reports: 0 },
    sources: [{ slug: 'nbe', name: 'National Bank of Ethiopia', count: 2 }],
    year_range: { min: 2025, max: 2026 },
    ...overrides,
  }
}

function Layout() {
  const location = useLocation()
  return <>
    <Link to="/documents">Documents</Link>
    <span data-testid="search-params">{location.search}</span>
    <span data-testid="state">{JSON.stringify(location.state)}</span>
    <Outlet />
  </>
}

let router
async function renderIndex(path = '/documents') {
  router = createMemoryRouter([{
    element: <Layout />,
    children: [
      { path: '/documents', element: <DocumentsPage /> },
      { path: '/documents/:id', element: <p>One document</p> },
      { path: '/auth', element: <p>Sign in</p> },
    ],
  }], { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  await act(async () => {}) // the API's answers
}

function queryParams() {
  return new URLSearchParams(screen.getByTestId('search-params').textContent)
}

function openYears() {
  const toggle = screen.getByRole('button', { name: 'Choose years' })
  fireEvent.click(toggle)
  expect(toggle).toHaveAttribute('aria-expanded', 'true')
  return {
    from: screen.getByLabelText('From year'),
    to: screen.getByLabelText('To year'),
    apply: screen.getByRole('button', { name: 'Apply years' }),
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  authState.user = null
  api.documents.list.mockResolvedValue(response())
  api.documents.categoriesGrouped.mockResolvedValue(groups)
})

describe('document index clarity and filters', () => {
  it('uses native document links and shows the real source file type', async () => {
    await renderIndex()
    expect(screen.getByRole('link', { name: 'Foreign exchange directive' })).toHaveAttribute('href', '/documents/7')
    expect(screen.getByRole('link', { name: 'Reporting template' })).toHaveAttribute('href', '/documents/8')
    expect(screen.getByRole('link', { name: /DOCX/i })).toHaveAttribute('href', documents[1].source_url)
    expect(screen.getByText('No date')).toBeInTheDocument()
  })

  it('announces the current result count politely', async () => {
    await renderIndex()
    const status = screen.getByRole('status')
    expect(status).toHaveAttribute('aria-live', 'polite')
    expect(status).toHaveTextContent(/2\s+(documents|results)/i)
  })

  it('ranks a search by best match until another order is picked', async () => {
    await renderIndex('/documents?q=reserve')
    const order = screen.getByRole('combobox', { name: 'Sort documents' })
    expect(order).toHaveTextContent('Best match')
    // The API's default for a search, so an older API never sees an unknown value.
    expect(api.documents.list).toHaveBeenLastCalledWith(expect.objectContaining({ q: 'reserve', sort: '' }))
    expect(queryParams().has('sort')).toBe(false)

    fireEvent.click(screen.getByRole('button', { name: 'Clear search' }))
    await waitFor(() => expect(order).toHaveTextContent('Newest published'))
    expect(api.documents.list).toHaveBeenLastCalledWith(expect.objectContaining({ q: '', sort: '-upload_year' }))
  })

  it('keeps an order that was picked for the search', async () => {
    await renderIndex('/documents?q=reserve&sort=title')
    expect(screen.getByRole('combobox', { name: 'Sort documents' })).toHaveTextContent('Title A–Z')
    expect(api.documents.list).toHaveBeenLastCalledWith(expect.objectContaining({ sort: 'title' }))
  })

  it('marks laws that were replaced', async () => {
    api.documents.list.mockResolvedValue(response({
      results: [{ ...documents[0], status: 'replaced' }, { ...documents[1], status: '' }],
    }))
    await renderIndex()
    expect(screen.getAllByText('Replaced')).toHaveLength(1)
  })

  it('says when a result matched in its text and not its title', async () => {
    api.documents.list.mockResolvedValue(response({
      results: [documents[0], { ...documents[1], found_in_text: true }],
    }))
    await renderIndex('/documents?q=exchange')
    const row = title => within(screen.getByRole('link', { name: title }).closest('article'))
    expect(row('Reporting template').getByText('Found in the text')).toBeInTheDocument()
    expect(row('Foreign exchange directive').queryByText('Found in the text')).not.toBeInTheDocument()
  })

  it('prevents empty, incomplete and reversed custom year ranges', async () => {
    await renderIndex()
    const { from, to, apply } = openYears()
    expect(apply).toBeDisabled()
    fireEvent.change(from, { target: { value: '20' } })
    expect(apply).toBeDisabled()
    fireEvent.change(from, { target: { value: '2026' } })
    fireEvent.change(to, { target: { value: '2025' } })
    expect(apply).toBeDisabled()
    expect(screen.getByRole('alert')).toHaveTextContent(/year|from|to/i)
    expect(queryParams().has('year_from')).toBe(false)
  })

  it('applies a valid range to the API and URL and clears the recent preset', async () => {
    await renderIndex('/documents?recent=month')
    const { from, to, apply } = openYears()
    fireEvent.change(from, { target: { value: '2020' } })
    fireEvent.change(to, { target: { value: '2025' } })
    expect(apply).toBeEnabled()
    fireEvent.click(apply)
    await waitFor(() => expect(api.documents.list).toHaveBeenLastCalledWith(expect.objectContaining({ year_from: '2020', year_to: '2025', recent: '' })))
    expect(queryParams().get('year_from')).toBe('2020')
    expect(queryParams().get('year_to')).toBe('2025')
    expect(queryParams().has('recent')).toBe(false)
  })

  it('allows a valid single-sided year boundary', async () => {
    await renderIndex()
    const { from, apply } = openYears()
    fireEvent.change(from, { target: { value: '2020' } })
    expect(apply).toBeEnabled()
    fireEvent.click(apply)
    await waitFor(() => expect(api.documents.list).toHaveBeenLastCalledWith(expect.objectContaining({ year_from: '2020', year_to: '' })))
  })

  it('exposes zero-count categories as unavailable and prevents applying them', async () => {
    await renderIndex()
    const reports = screen.getByRole('checkbox', { name: /Reports/ })
    expect(reports).toHaveAttribute('aria-disabled', 'true')
    fireEvent.click(reports)
    expect(reports).toHaveAttribute('aria-checked', 'false')
    expect(queryParams().has('category')).toBe(false)
    expect(api.documents.list).not.toHaveBeenCalledWith(expect.objectContaining({ category: 'Reports' }))
  })

  it('keeps source and category selections in API requests and removable URL filters', async () => {
    await renderIndex()
    fireEvent.click(screen.getByRole('checkbox', { name: /National Bank of Ethiopia/ }))
    fireEvent.click(screen.getByRole('checkbox', { name: /Directives/ }))
    await waitFor(() => expect(api.documents.list).toHaveBeenLastCalledWith(expect.objectContaining({ source: 'nbe', category: 'Directives' })))
    expect(queryParams().get('source')).toBe('nbe')
    expect(queryParams().get('category')).toBe('Directives')
    fireEvent.click(screen.getByRole('button', { name: 'Remove filter Directives' }))
    await waitFor(() => expect(api.documents.list).toHaveBeenLastCalledWith(expect.objectContaining({ source: 'nbe', category: '' })))
    expect(queryParams().has('category')).toBe(false)
    expect(queryParams().get('source')).toBe('nbe')
  })

  it('echoes an unsuccessful search and offers a way to clear it', async () => {
    api.documents.list.mockImplementation(params => Promise.resolve(response(params.q
      ? { results: [], count: 0, total_pages: 1 }
      : {})))
    await renderIndex()
    fireEvent.change(screen.getByRole('searchbox', { name: 'Search documents' }), { target: { value: 'unmatched-insurance-rule' } })
    await screen.findByRole('heading', { name: /No documents/i })
    const emptyHeading = screen.getByRole('heading', { name: /No documents/i })
    expect(emptyHeading.parentElement).toHaveTextContent('unmatched-insurance-rule')
    expect(screen.getByRole('status')).toHaveTextContent(/0\s+(documents|results)/i)
    fireEvent.click(screen.getByRole('button', { name: 'Clear search' }))
    await waitFor(() => expect(queryParams().has('q')).toBe(false))
    expect(await screen.findByRole('link', { name: 'Foreign exchange directive' })).toBeInTheDocument()
  })

  it('keeps save errors on the affected row, reverts the saved state and allows retry', async () => {
    authState.user = { id: 'reader' }
    api.documents.save
      .mockRejectedValueOnce(new Error('The document could not be saved. Please try again.'))
      .mockResolvedValueOnce({ ...documents[0], saved_by_current_user: true })
    await renderIndex()
    const row = screen.getByRole('link', { name: 'Foreign exchange directive' }).closest('article')
    const rowControls = within(row)
    fireEvent.click(rowControls.getByRole('button', { name: 'Save Foreign exchange directive' }))

    expect(await rowControls.findByRole('alert')).toHaveTextContent('The document could not be saved. Please try again.')
    expect(rowControls.getByRole('button', { name: 'Save Foreign exchange directive' })).toHaveAttribute('aria-pressed', 'false')
    const otherRow = screen.getByRole('link', { name: 'Reporting template' }).closest('article')
    expect(within(otherRow).queryByRole('alert')).not.toBeInTheDocument()

    fireEvent.click(rowControls.getByRole('button', { name: 'Save Foreign exchange directive' }))
    await waitFor(() => expect(rowControls.getByRole('button', { name: 'Remove Foreign exchange directive from saved documents' })).toHaveAttribute('aria-pressed', 'true'))
    expect(rowControls.queryByRole('alert')).not.toBeInTheDocument()
    expect(api.documents.save).toHaveBeenCalledTimes(2)
    expect(api.documents.save).toHaveBeenLastCalledWith(7)
  })

  it('takes a document off the list of saved ones', async () => {
    authState.user = { id: 'reader' }
    api.documents.unsave.mockResolvedValue({})
    api.documents.list.mockResolvedValue(response({ results: [{ ...documents[0], saved_by_current_user: true }], count: 1 }))
    await renderIndex('/documents?saved=true')
    api.documents.list.mockResolvedValue(response({ results: [], count: 0 }))
    fireEvent.click(screen.getByRole('button', { name: /^Remove Foreign exchange directive/ }))
    expect(await screen.findByRole('heading', { name: 'No documents matched' })).toBeInTheDocument()
  })

  it('returns to the same list after signing in', async () => {
    await renderIndex('/documents?q=exchange&page=2')
    fireEvent.click(screen.getByRole('button', { name: 'Save Foreign exchange directive' }))
    expect(await screen.findByText('Sign in')).toBeInTheDocument()
    expect(screen.getByTestId('state')).toHaveTextContent('{"from":"/documents?q=exchange&page=2"}')
  })
})

describe('the address holds the list', () => {
  const requested = () => api.documents.list.mock.calls.map(([{ q, category, page }]) => [q, category, page])
  const currentPage = () => screen.getByRole('navigation', { name: 'Document pages' }).querySelector('[aria-current=page]')
  const scroller = () => screen.getByRole('main').parentElement

  beforeEach(() => { api.documents.list.mockResolvedValue(response({ count: 100, total_pages: 5 })) })

  it('opens the page a link names, with one request', async () => {
    await renderIndex('/documents?page=3')
    expect(requested()).toEqual([['', '', 3]])
    expect(currentPage()).toHaveTextContent('3')
    expect(screen.getByText('Showing 49–50 of 100')).toBeInTheDocument()
  })

  it.each(['0', '-2', '1.5', 'x'])('reads page=%s as the first page', async value => {
    await renderIndex(`/documents?page=${value}`)
    expect(requested()).toEqual([['', '', 1]])
  })

  it('starts a new page at its top, and going back returns to the page and place', async () => {
    await renderIndex('/documents?q=back')
    scroller().scrollTop = 900
    fireEvent.click(screen.getByRole('button', { name: 'Page 2' }))
    await waitFor(() => expect(currentPage()).toHaveTextContent('2'))
    expect(scroller().scrollTop).toBe(0)

    scroller().scrollTop = 700
    fireEvent.click(screen.getByRole('link', { name: 'Foreign exchange directive' }))
    await screen.findByText('One document')
    await act(() => router.navigate(-1))
    expect(currentPage()).toHaveTextContent('2')
    expect(screen.getByRole('link', { name: 'Foreign exchange directive' })).toBeInTheDocument()
    expect(scroller().scrollTop).toBe(700)
  })

  it('starts at page 1 when a filter changes, with one request', async () => {
    await renderIndex('/documents?page=4')
    fireEvent.click(screen.getByRole('checkbox', { name: /Directives/ }))
    await waitFor(() => expect(queryParams().toString()).toBe('category=Directives'))
    expect(requested()).toEqual([['', '', 4], ['', 'Directives', 1]])
  })

  it('shows everything again after a click on "Documents"', async () => {
    await renderIndex('/documents?q=exchange&category=Directives')
    scroller().scrollTop = 500
    fireEvent.click(screen.getByRole('link', { name: 'Documents' }))
    await waitFor(() => expect(screen.getByRole('searchbox', { name: 'Search documents' })).toHaveValue(''))
    expect(queryParams().toString()).toBe('')
    expect(requested().at(-1)).toEqual(['', '', 1])
    expect(scroller().scrollTop).toBe(0)
    expect(screen.queryByRole('group', { name: 'Applied filters' })).not.toBeInTheDocument()
  })

  it('never shows the whole library as the answer to a search', async () => {
    api.documents.list.mockReturnValue(new Promise(() => {}))
    await renderIndex('/documents?q=unanswered')
    expect(screen.getByRole('status')).toHaveTextContent('Updating documents…')
    expect(screen.queryByRole('article')).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /No documents/ })).not.toBeInTheDocument()
  })
})
