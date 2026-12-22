import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import DocumentDetailPage from '../pages/DocumentDetailPage'
import { api } from '../lib/api'

const authState = vi.hoisted(() => ({ user: null }))

vi.mock('../lib/api', () => ({
  api: { documents: { get: vi.fn(), save: vi.fn(), unsave: vi.fn() } },
  getErrorMessage: (error, fallback) => fallback,
}))
vi.mock('../hooks/useAuth', () => ({ useAuth: () => authState }))
vi.mock('../hooks/useToast', () => ({ toast: { error: vi.fn(), success: vi.fn() } }))
vi.mock('../lib/posthog', () => ({ trackDocumentOpened: vi.fn() }))
vi.mock('../data/documents', () => ({
  allDocuments: [],
  getDocumentById: () => null,
  documentDescription: () => '',
}))
vi.mock('../components/AppTopbar', () => ({ default: () => null }))
vi.mock('../components/Seo', () => ({
  default: ({ jsonLd }) => <span data-testid="publisher">{jsonLd?.publisher.name}</span>,
}))

const document = {
  id: 42,
  title: 'Public issuance and disclosure requirements',
  source_name: 'Ethiopian Capital Market Authority',
  source_url: 'https://ecma.gov.et/publications/issuance.pdf',
  source_page: 'https://ecma.gov.et/publications/',
  category: 'Directives',
  publication_date: '2026-03',
  created_at: '2026-04-02T12:00:00Z',
  file_type: 'pdf',
  summary: 'Requirements for issuers and their disclosures.',
  saved_by_current_user: false,
}

function Destination() {
  const location = useLocation()
  return <>
    <span data-testid="destination">{location.pathname}{location.search}</span>
    <span data-testid="navigation-state">{JSON.stringify(location.state)}</span>
  </>
}

function renderDetail() {
  return render(
    <MemoryRouter initialEntries={['/documents/42']}>
      <Routes>
        <Route path="/documents/:documentId" element={<DocumentDetailPage />} />
        <Route path="/chat" element={<Destination />} />
        <Route path="/auth" element={<Destination />} />
      </Routes>
    </MemoryRouter>
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  authState.user = null
  api.documents.get.mockResolvedValue(document)
  api.documents.save.mockResolvedValue({ saved_by_current_user: true })
  api.documents.unsave.mockResolvedValue({ saved_by_current_user: false })
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('Publication layout actions', () => {
  it('shows the official title when the English one is a translation', async () => {
    const official = 'የተጨማሪ እሴት ታክስ አዋጅ (No. 1341)'
    api.documents.get.mockResolvedValue({
      ...document, title: 'Value Added Tax Proclamation (No. 1341)', original_title: official,
    })
    renderDetail()

    expect(await screen.findByRole('heading', { level: 1 }))
      .toHaveTextContent('Value Added Tax Proclamation (No. 1341)')
    expect(screen.getByText(official)).toHaveAttribute('lang', 'am')
    expect(screen.getByText(/automatic translation/)).toBeInTheDocument()
  })

  it('says nothing about a translation when the title is the official one', async () => {
    renderDetail()
    await screen.findByRole('heading', { level: 1 })
    expect(screen.queryByText(/automatic translation/)).not.toBeInTheDocument()
  })

  it('uses the publication institution and host for source actions and metadata', async () => {
    renderDetail()

    const source = await screen.findByRole('link', { name: 'Open on ecma.gov.et' })
    expect(source).toHaveAttribute('href', document.source_url)
    expect(source).toHaveAttribute('rel', 'noopener noreferrer')
    expect(screen.getByTestId('publisher')).toHaveTextContent(document.source_name)
    expect(screen.getByRole('link', { name: 'View source page' })).toHaveAttribute('href', document.source_page)
    expect(screen.queryByText(/Open on nbe\.gov\.et|Download from nbe\.gov\.et/)).not.toBeInTheDocument()
    expect(screen.getByText('March 2026')).toBeInTheDocument()
  })

  it('cleans a filename fallback while retaining the original file name as metadata', async () => {
    api.documents.get.mockResolvedValue({
      ...document,
      title: 'Draft-Insurance_Proclamation-.pdf',
    })
    renderDetail()

    expect(await screen.findByRole('heading', { level: 1, name: 'Draft Insurance Proclamation' })).toBeInTheDocument()
    expect(screen.getByText('Draft-Insurance_Proclamation-.pdf')).toBeInTheDocument()
  })

  it('preserves an explicit display title verbatim', async () => {
    api.documents.get.mockResolvedValue({ ...document, display_title: 'FXD/01-2026 — Draft.pdf' })
    renderDetail()

    expect(await screen.findByRole('heading', { level: 1, name: 'FXD/01-2026 — Draft.pdf' })).toBeInTheDocument()
  })

  it.each([
    [2024, 'Uploaded 2024'],
    [null, 'Publication date unavailable'],
  ])('distinguishes the upload year %s from a publication date', async (uploadYear, expected) => {
    api.documents.get.mockResolvedValue({ ...document, publication_date: null, upload_year: uploadYear })
    renderDetail()

    expect(await screen.findByText(expected)).toBeInTheDocument()
  })

  it('pins the current document when submitting a question', async () => {
    renderDetail()
    const input = await screen.findByRole('textbox', { name: 'Ask about this document' })
    fireEvent.change(input, { target: { value: '  What must issuers disclose?  ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ask', exact: true }))

    const target = new URL(`https://birr.test${screen.getByTestId('destination').textContent}`)
    expect(target.pathname).toBe('/chat')
    expect(target.searchParams.get('doc')).toBe('42')
    expect(target.searchParams.get('docTitle')).toBe(document.title)
    expect(target.searchParams.get('q')).toBe('What must issuers disclose?')
    expect(JSON.parse(screen.getByTestId('navigation-state').textContent)).toEqual({
      prompt: 'What must issuers disclose?', documentIds: [42],
    })
  })

  it('returns an anonymous reader to the current document after signing in to save', async () => {
    renderDetail()
    fireEvent.click(await screen.findByRole('button', { name: 'Save', exact: true }))

    expect(screen.getByTestId('destination')).toHaveTextContent('/auth')
    expect(JSON.parse(screen.getByTestId('navigation-state').textContent)).toEqual({ from: '/documents/42' })
    expect(api.documents.save).not.toHaveBeenCalled()
  })

  it('preserves save and unsave actions for signed-in readers', async () => {
    authState.user = { id: 'reader' }
    renderDetail()
    fireEvent.click(await screen.findByRole('button', { name: 'Save', exact: true }))

    await waitFor(() => expect(api.documents.save).toHaveBeenCalledWith(42))
    const saved = screen.getByRole('button', { name: 'Saved', exact: true })
    expect(saved).toHaveAttribute('aria-pressed', 'true')
    await waitFor(() => expect(saved).not.toBeDisabled())
    fireEvent.click(saved)

    await waitFor(() => expect(api.documents.unsave).toHaveBeenCalledWith(42))
    expect(screen.getByRole('button', { name: 'Save', exact: true })).toHaveAttribute('aria-pressed', 'false')
  })

  it('keeps a failed save beside its action and retries after rolling back', async () => {
    authState.user = { id: 'reader' }
    api.documents.save.mockRejectedValueOnce(new Error('Save failed'))
    renderDetail()
    fireEvent.click(await screen.findByRole('button', { name: 'Save', exact: true }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not update saved document.')
    expect(screen.getByRole('button', { name: 'Save', exact: true })).toHaveAttribute('aria-pressed', 'false')
    fireEvent.click(screen.getByRole('button', { name: 'Try again', exact: true }))

    await waitFor(() => expect(api.documents.save).toHaveBeenCalledTimes(2))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Saved', exact: true })).toHaveAttribute('aria-pressed', 'true')
  })

  it('keeps extracted-text failures in their tab with a working retry', async () => {
    api.documents.get.mockImplementation((id, options) => options?.includeMarkdown
      ? Promise.reject(new Error('Extraction request failed'))
      : Promise.resolve(document))
    renderDetail()
    await screen.findByRole('heading', { level: 1, name: document.title })
    fireEvent.mouseDown(screen.getByRole('tab', { name: 'Extracted text' }), { button: 0, ctrlKey: false })

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the extracted text.')
    expect(screen.queryByText('Extracted text is not available for this document yet.')).not.toBeInTheDocument()
    api.documents.get.mockResolvedValue({ ...document, extracted_markdown: 'The requested document text.' })
    fireEvent.click(screen.getByRole('button', { name: 'Try again', exact: true }))

    expect(await screen.findByText('The requested document text.')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('confirms copying directly on the Copy link action', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } })
    renderDetail()
    fireEvent.click(await screen.findByRole('button', { name: 'Copy link', exact: true }))

    expect(await screen.findByRole('button', { name: 'Copied', exact: true })).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/documents/42`)
  })

  describe('law status', () => {
    const law = (id, title) => ({ id, title, reference: title })
    const none = { replaced_by: [], amended_by: [], replaces: [], amends: [] }

    it('says which law replaced this one and links to it', async () => {
      api.documents.get.mockResolvedValue({
        ...document, law: { ...none, replaced_by: [law(87, 'SBB/97/2025 Reserve Requirements')] },
      })
      renderDetail()
      expect(await screen.findByText(/No longer in force/)).toBeInTheDocument()
      expect(screen.getByRole('link', { name: 'SBB/97/2025 Reserve Requirements' })).toHaveAttribute('href', '/documents/87')
    })

    it('lists amendments, and what this law itself replaced', async () => {
      api.documents.get.mockResolvedValue({
        ...document,
        law: {
          ...none,
          amended_by: [law(23, 'FXD/04/2026'), law(95, 'FXD/3/2025')],
          replaces: [1, 2, 3, 4, 5, 6].map(n => law(n, `FXD/0${n}/2020`)),
        },
      })
      renderDetail()
      expect(await screen.findByText(/^Amended by/)).toHaveTextContent('Amended by FXD/04/2026 and FXD/3/2025.')
      expect(screen.queryByText(/No longer in force/)).not.toBeInTheDocument()
      expect(screen.getByText('Replaces').nextSibling).toHaveTextContent('FXD/01/2020, FXD/02/2020, FXD/03/2020, FXD/04/2020 and 2 more')
    })

    it('says that a draft is not in force', async () => {
      api.documents.get.mockResolvedValue({ ...document, law: { ...none, draft: true } })
      renderDetail()
      expect(await screen.findByText('Draft, not in force.')).toBeInTheDocument()
    })

    it('says nothing when no later law mentions this one', async () => {
      api.documents.get.mockResolvedValue({ ...document, law: none })
      renderDetail()
      await screen.findByRole('heading', { level: 1 })
      expect(screen.queryByText(/in force|Amended by|Replaces/)).not.toBeInTheDocument()
    })
  })
})
