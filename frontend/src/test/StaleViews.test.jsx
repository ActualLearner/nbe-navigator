import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryRouter, Link, Outlet, RouterProvider, useLocation } from 'react-router-dom'
import DocumentDetailPage from '../pages/DocumentDetailPage'
import ChatPage from '../pages/ChatPage'
import { api } from '../lib/api'

vi.mock('../lib/api', () => ({
  api: {
    documents: { get: vi.fn(), list: vi.fn(async () => ({ results: [] })) },
    sessions: { list: vi.fn(), get: vi.fn() },
    account: { get: vi.fn() },
  },
  getErrorMessage: (error, fallback) => fallback,
}))
vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({ user: { id: 'reader' }, loading: false }),
}))
vi.mock('../lib/toast', () => ({ toast: { error: vi.fn(), success: vi.fn() } }))
vi.mock('../lib/posthog', () => ({ trackDocumentOpened: vi.fn(), trackQuestionSent: vi.fn() }))
vi.mock('../components/AppTopbar', () => ({ default: () => null }))
vi.mock('../components/Seo', () => ({ default: () => null }))
vi.mock('../components/Sidebar', () => ({ default: () => null }))
vi.mock('../components/Composer', () => ({ default: () => null }))
vi.mock('../components/WelcomeScreen', () => ({ default: () => <p>New conversation</p> }))
vi.mock('../components/GuestQuotaModal', () => ({ default: () => null }))
vi.mock('../components/MessageList', () => ({
  default: ({ messages, loading }) => <div>{loading && <p>Loading conversation</p>}{messages.map(message => <p key={message.id}>{message.content}</p>)}</div>,
}))

const documents = [1, 2].map(id => ({ id, title: `Document ${id}`, source_url: `https://nbe.gov.et/${id}.pdf` }))

function deferred() {
  let resolve, reject
  const promise = new Promise((resolvePromise, rejectPromise) => {
    resolve = resolvePromise
    reject = rejectPromise
  })
  return { promise, resolve, reject }
}

function Navigation() {
  const location = useLocation()
  return <nav>
    <Link to="/documents/1" state={{ document: documents[0] }}>First document</Link>
    <Link to="/documents/2" state={{ document: documents[1] }}>Second document</Link>
    <Link to="/chat/first">First chat</Link>
    <Link to="/chat/second">Second chat</Link>
    <Link to="/chat">New chat</Link>
    <span data-testid="location">{location.pathname}</span>
  </nav>
}

function renderRoute(path) {
  const router = createMemoryRouter([{
    element: <><Navigation /><Outlet /></>,
    children: [
      { path: '/documents/:documentId', element: <DocumentDetailPage /> },
      { path: '/chat/:sessionId?', element: <ChatPage /> },
    ],
  }], { initialEntries: [{ pathname: path, state: { document: documents.find(({ id }) => path === `/documents/${id}`) } }] })
  render(<RouterProvider router={router} />)
}

function openExtractedText() {
  fireEvent.mouseDown(screen.getByRole('tab', { name: 'Extracted text' }), { button: 0, ctrlKey: false })
}

beforeEach(() => {
  vi.clearAllMocks()
  api.sessions.list.mockResolvedValue([])
  api.account.get.mockResolvedValue({})
  Element.prototype.scrollIntoView = vi.fn()
})

describe('Document detail route changes', () => {
  it('resets extracted text and the selected tab when the document ID changes', async () => {
    api.documents.get.mockImplementation((id, options) => Promise.resolve({
      id: Number(id), title: `Document ${id}`,
      ...(options?.includeMarkdown ? { extracted_markdown: `Text for document ${id}` } : {}),
    }))
    renderRoute('/documents/1')
    openExtractedText()
    expect(await screen.findByText('Text for document 1')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('link', { name: 'Second document' }))
    expect(await screen.findByRole('heading', { name: 'Document 2', level: 1 })).toBeInTheDocument()
    expect(screen.queryByText('Text for document 1')).not.toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'AI summary' })).toHaveAttribute('aria-selected', 'true')
    openExtractedText()
    await waitFor(() => expect(api.documents.get).toHaveBeenCalledWith('2', { includeMarkdown: true }))
    expect(await screen.findByText('Text for document 2')).toBeInTheDocument()
  })

  it('ignores lazy text for a previous ID when requests finish out of order', async () => {
    const first = deferred()
    const second = deferred()
    api.documents.get.mockImplementation((id, options) => options?.includeMarkdown
      ? (id === '1' ? first.promise : second.promise)
      : Promise.resolve({ id: Number(id), title: `Document ${id}` }))
    renderRoute('/documents/1')
    openExtractedText()
    fireEvent.click(screen.getByRole('link', { name: 'Second document' }))
    openExtractedText()
    await act(async () => second.resolve({ id: 2, title: 'Document 2', extracted_markdown: 'Current document text' }))
    expect(screen.getByText('Current document text')).toBeInTheDocument()

    await act(async () => first.resolve({ id: 1, title: 'Document 1', extracted_markdown: 'Stale document text' }))
    expect(screen.getByRole('heading', { name: 'Document 2', level: 1 })).toBeInTheDocument()
    expect(screen.getByText('Current document text')).toBeInTheDocument()
    expect(screen.queryByText('Stale document text')).not.toBeInTheDocument()
  })
})

describe('Chat session route changes', () => {
  it('keeps the active transcript when the previous session finishes last', async () => {
    const first = deferred()
    const second = deferred()
    api.sessions.get.mockImplementation(id => id === 'first' ? first.promise : second.promise)
    renderRoute('/chat/first')
    fireEvent.click(screen.getByRole('link', { name: 'Second chat' }))
    await act(async () => second.resolve({ messages: [{ id: 2, content: 'Current transcript' }] }))
    expect(screen.getByText('Current transcript')).toBeInTheDocument()

    await act(async () => first.resolve({ messages: [{ id: 1, content: 'Stale transcript' }] }))
    expect(screen.getByText('Current transcript')).toBeInTheDocument()
    expect(screen.queryByText('Stale transcript')).not.toBeInTheDocument()
  })

  it('clears the old transcript while loading a different session', async () => {
    const second = deferred()
    api.sessions.get.mockImplementation(id => id === 'first'
      ? Promise.resolve({ messages: [{ id: 1, content: 'Previous transcript' }] })
      : second.promise)
    renderRoute('/chat/first')
    expect(await screen.findByText('Previous transcript')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('link', { name: 'Second chat' }))
    expect(screen.queryByText('Previous transcript')).not.toBeInTheDocument()
    expect(screen.getByText('Loading conversation')).toBeInTheDocument()
  })

  it('keeps a new conversation empty when an older session resolves', async () => {
    const first = deferred()
    api.sessions.get.mockReturnValue(first.promise)
    renderRoute('/chat/first')
    fireEvent.click(screen.getByRole('link', { name: 'New chat' }))
    await act(async () => first.resolve({ messages: [{ id: 1, content: 'Stale transcript' }] }))
    expect(screen.getByText('New conversation')).toBeInTheDocument()
    expect(screen.queryByText('Stale transcript')).not.toBeInTheDocument()
  })

  it('ignores a previous session failure instead of redirecting the active route', async () => {
    const first = deferred()
    api.sessions.get.mockImplementation(id => id === 'first'
      ? first.promise
      : Promise.resolve({ messages: [{ id: 2, content: 'Current transcript' }] }))
    renderRoute('/chat/first')
    fireEvent.click(screen.getByRole('link', { name: 'Second chat' }))
    expect(await screen.findByText('Current transcript')).toBeInTheDocument()
    await act(async () => first.reject(new Error('Previous request failed')))
    expect(screen.getByTestId('location')).toHaveTextContent('/chat/second')
    expect(screen.getByText('Current transcript')).toBeInTheDocument()
  })
})
