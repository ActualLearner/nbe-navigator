import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Link, MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import ChatPage from '../pages/ChatPage'
import { toast } from '../hooks/useToast'
import { api } from '../lib/api'
import { apiError } from '../lib/errors'

const auth = { user: { id: 'guest' }, isGuest: true, loading: false, ensureSession: vi.fn() }

vi.mock('../lib/api', () => ({
  api: {
    sessions: { list: vi.fn(), get: vi.fn(), create: vi.fn(), delete: vi.fn(), update: vi.fn() },
    messages: { ask: vi.fn(), delete: vi.fn(), feedback: vi.fn() },
    account: { get: vi.fn() },
    documents: { status: vi.fn() },
  },
}))
vi.mock('../hooks/useAuth', () => ({ useAuth: () => auth }))
vi.mock('../hooks/useToast', () => ({ toast: { error: vi.fn(), success: vi.fn() } }))
vi.mock('../lib/posthog', () => ({ trackQuestionSent: vi.fn() }))
vi.mock('../components/AppTopbar', () => ({ default: () => null }))
vi.mock('../components/Seo', () => ({ default: () => null }))

function deferred() {
  let resolve, reject
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}

function Address() {
  const { pathname, search } = useLocation()
  return <output aria-label="address">{pathname}{search}</output>
}

function renderChat(entry = '/chat') {
  render(
    <MemoryRouter initialEntries={[entry]}>
      <Address />
      <Link to="/chat/other">Other chat</Link>
      <Routes><Route path="/chat/:sessionId?" element={<ChatPage />} /></Routes>
    </MemoryRouter>,
  )
}

function ask(question) {
  fireEvent.change(screen.getByLabelText('Your question'), { target: { value: question } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
}

const address = () => screen.getByLabelText('address').textContent
const chatList = () => within(screen.getByRole('complementary'))

beforeEach(() => {
  vi.clearAllMocks()
  auth.ensureSession.mockResolvedValue(true)
  api.sessions.list.mockResolvedValue([{ id: 'other', name: 'Other', created_at: new Date().toISOString() }])
  api.sessions.get.mockResolvedValue({ messages: [{ id: 1, role: 'human', content: 'Earlier question' }, { id: 2, role: 'ai', content: 'Earlier answer' }] })
  api.sessions.create.mockResolvedValue({ id: 'new', name: '', created_at: new Date().toISOString() })
  api.account.get.mockResolvedValue({})
  api.documents.status.mockResolvedValue({})
})

describe('asking in the chat', () => {
  it('shows the question at once, before the chat exists on the server', async () => {
    const created = deferred()
    api.sessions.create.mockReturnValue(created.promise)
    api.messages.ask.mockResolvedValue({ id: 11, role: 'ai', content: 'It is 10%.', question_id: 10, session_name: 'Capital' })
    renderChat()
    ask('What is the capital ratio?')
    expect(screen.getByText('What is the capital ratio?')).toBeInTheDocument()
    expect(screen.getByText('Searching the documents')).toBeInTheDocument()

    await act(async () => created.resolve({ id: 'new', name: '', created_at: new Date().toISOString() }))
    expect(await screen.findByText('It is 10%.')).toBeInTheDocument()
    expect(address()).toBe('/chat/new')
    expect(api.sessions.get).not.toHaveBeenCalled()
    expect(await chatList().findByText('Capital')).toBeInTheDocument()
    expect(chatList().getByText('Other')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Delete question' }))
    await waitFor(() => expect(screen.queryByText('What is the capital ratio?')).not.toBeInTheDocument())
    expect(api.messages.delete).toHaveBeenCalledWith('new', 10)
  })

  it('leaves the reader where they went when a chat starts late', async () => {
    const created = deferred()
    api.sessions.create.mockReturnValue(created.promise)
    api.messages.ask.mockResolvedValue({ id: 11, role: 'ai', content: 'Late answer' })
    renderChat()
    ask('What is the capital ratio?')
    fireEvent.click(screen.getByRole('link', { name: 'Other chat' }))
    expect(await screen.findByText('Earlier answer')).toBeInTheDocument()
    await act(async () => created.resolve({ id: 'new', name: '', created_at: new Date().toISOString() }))
    expect(address()).toBe('/chat/other')
    expect(screen.getByText('Earlier answer')).toBeInTheDocument()
    expect(screen.queryByText('Late answer')).not.toBeInTheDocument()
  })

  it('does not put a failed answer into another chat', async () => {
    const answer = deferred()
    api.messages.ask.mockReturnValue(answer.promise)
    renderChat('/chat/first')
    await screen.findByText('Earlier answer')
    ask('What is the capital ratio?')
    fireEvent.click(screen.getByRole('link', { name: 'Other chat' }))
    await waitFor(() => expect(api.sessions.get).toHaveBeenCalledWith('other'))
    await screen.findByText('Earlier answer')
    await act(async () => answer.reject(new Error('down')))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('asks a failed question again without repeating it', async () => {
    api.messages.ask.mockRejectedValueOnce(new Error('down')).mockResolvedValueOnce({ id: 11, role: 'ai', content: 'It is 10%.' })
    renderChat('/chat/first')
    await screen.findByText('Earlier answer')
    ask('What is the capital ratio?')
    expect(await screen.findByRole('alert')).toHaveTextContent('The answer didn’t come through.')
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('It is 10%.')).toBeInTheDocument()
    expect(screen.getAllByText('What is the capital ratio?')).toHaveLength(1)
    expect(api.messages.ask).toHaveBeenCalledTimes(2)
  })

  it('takes a question and its document from the address, once', async () => {
    api.messages.ask.mockResolvedValue({ id: 11, role: 'ai', content: 'It is 10%.' })
    renderChat('/chat?doc=7&docTitle=Capital%20Directive&q=What%20does%20it%20require%3F')
    expect(screen.getByLabelText('Your question')).toHaveValue('What does it require?')
    expect(screen.getByText('Asking about Capital Directive')).toBeInTheDocument()
    await waitFor(() => expect(address()).toBe('/chat'))
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(api.messages.ask).toHaveBeenCalled())
    expect(api.messages.ask.mock.calls[0][3].documentIds).toEqual([7])
  })
})

describe('changes the server refuses', () => {
  it('takes a rating back', async () => {
    api.messages.feedback.mockRejectedValue(apiError(500, null))
    renderChat('/chat/first')
    const good = await screen.findByRole('button', { name: 'Good answer' })
    fireEvent.click(good)
    expect(good).toHaveAttribute('aria-pressed', 'true')
    await waitFor(() => expect(good).toHaveAttribute('aria-pressed', 'false'))
    expect(toast.error).toHaveBeenCalled()
  })

  it('keeps a message that could not be deleted', async () => {
    api.messages.delete.mockRejectedValue(apiError(500, null))
    renderChat('/chat/first')
    fireEvent.click(await screen.findByRole('button', { name: 'Delete answer' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalled())
    expect(screen.getByText('Earlier answer')).toBeInTheDocument()
  })
})
