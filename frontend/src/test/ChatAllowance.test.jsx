import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import ChatPage from '../pages/ChatPage'
import { api } from '../lib/api'
import { apiError } from '../lib/errors'
import { toast } from '../hooks/useToast'

const authState = { user: { id: 'guest' }, isGuest: true }

vi.mock('../lib/api', () => ({
  api: {
    sessions: { list: vi.fn(), get: vi.fn(), create: vi.fn() },
    messages: { ask: vi.fn() },
    account: { get: vi.fn() },
  },
  getErrorMessage: (error, fallback) => fallback,
}))
vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({ ...authState, loading: false, ensureSession: vi.fn() }),
}))
vi.mock('../hooks/useToast', () => ({ toast: { error: vi.fn(), success: vi.fn() } }))
vi.mock('../lib/posthog', () => ({ trackQuestionSent: vi.fn() }))
vi.mock('../components/AppTopbar', () => ({ default: () => null }))
vi.mock('../components/Seo', () => ({ default: () => null }))
vi.mock('../components/Sidebar', () => ({ default: () => null }))
vi.mock('../components/WelcomeScreen', () => ({ default: () => null }))
vi.mock('../components/MessageList', () => ({
  default: ({ messages }) => <div>{messages.map(m => <p key={m.id}>{m.role}: {m.content}</p>)}</div>,
}))
vi.mock('../components/Composer', () => ({
  default: ({ onSend, initialValue }) => (
    <div>
      <output aria-label="composer">{initialValue}</output>
      <button onClick={() => onSend('What is the reserve requirement?')}>Send</button>
    </div>
  ),
}))
vi.mock('../components/GuestQuotaModal', () => ({
  default: ({ open, message }) => (open ? <div role="dialog">{message}</div> : null),
}))

// What the API client throws for a 429 (lib/errors.js apiError).
function blocked(code, message) {
  return apiError(429, { code, user_message: message })
}

function renderChat() {
  render(
    <MemoryRouter initialEntries={['/chat']}>
      <Routes>
        <Route path="/chat/:sessionId?" element={<ChatPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  Object.assign(authState, { user: { id: 'guest' }, isGuest: true })
  Element.prototype.scrollIntoView = vi.fn()
  api.sessions.list.mockResolvedValue([])
  api.sessions.get.mockResolvedValue({ id: 's1', messages: [] })
  api.sessions.create.mockResolvedValue({ id: 's1', name: 'New chat' })
  api.account.get.mockResolvedValue({ answers: { limit: 10, remaining: 7, resets_at: '2026-12-22T00:00:00Z' } })
})

describe('answer allowance in chat', () => {
  it("shows a guest's answers left before the first question and after each reply", async () => {
    renderChat()
    expect(await screen.findByText('7 of 10 free answers left today')).toBeInTheDocument()
    api.messages.ask.mockResolvedValue({ id: 'a1', role: 'ai', content: 'Answer', answers: { limit: 10, remaining: 6 } })
    fireEvent.click(screen.getByText('Send'))
    expect(await screen.findByText('6 of 10 free answers left today')).toBeInTheDocument()
  })

  it('clears the first words of an answer that starts over', async () => {
    let finish
    api.messages.ask.mockImplementation((id, question, onToken, { onRestart }) => {
      onToken('Capital is 9')
      onRestart()
      onToken('It is 10%')
      return new Promise(resolve => { finish = resolve })
    })
    renderChat()
    fireEvent.click(screen.getByText('Send'))
    expect(await screen.findByText('ai: It is 10%')).toBeInTheDocument()
    finish({ id: 'a1', role: 'ai', content: 'It is 10%.' })
    expect(await screen.findByText('ai: It is 10%.')).toBeInTheDocument()
  })

  it('hides the count from accounts until it runs low', async () => {
    Object.assign(authState, { user: { id: 'acct' }, isGuest: false })
    api.account.get.mockResolvedValue({ answers: { limit: 50, remaining: 30 } })
    renderChat()
    await waitFor(() => expect(api.account.get).toHaveBeenCalled())
    expect(screen.queryByText(/answers left today/)).not.toBeInTheDocument()
  })

  it('offers sign-in when a guest is out, and gives the question back', async () => {
    const message = "You've used today's 10 free answers. Sign in for 50 a day; your chats come with you."
    api.messages.ask.mockRejectedValue(blocked('guest_quota_exhausted', message))
    renderChat()
    fireEvent.click(await screen.findByText('Send'))
    expect(await screen.findByRole('dialog')).toHaveTextContent(message)
    expect(screen.getByLabelText('composer')).toHaveTextContent('What is the reserve requirement?')
    expect(screen.queryByText(/human:/)).not.toBeInTheDocument()
    expect(screen.getByText('0 of 10 free answers left today')).toBeInTheDocument()
  })

  it('explains a daily limit to an account without a dialog', async () => {
    Object.assign(authState, { user: { id: 'acct' }, isGuest: false })
    api.messages.ask.mockRejectedValue(blocked('rate_limited_daily', "You've used today's 50 answers. More in about 5 hours."))
    renderChat()
    fireEvent.click(await screen.findByText('Send'))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("You've used today's 50 answers. More in about 5 hours."))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByLabelText('composer')).toHaveTextContent('What is the reserve requirement?')
  })
})
