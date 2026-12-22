import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import EmailAlertsCard from '../components/alerts/EmailAlertsCard'
import FollowButton from '../components/documents/FollowButton'
import { api } from '../lib/api'

vi.mock('../lib/api', () => ({
  api: {
    alerts: {
      subscriptions: vi.fn(), subscribe: vi.fn(), unsubscribe: vi.fn(),
      watchlist: vi.fn(), watch: vi.fn(), unwatch: vi.fn(),
    },
    sources: { list: vi.fn() },
  },
  getErrorMessage: (error, fallback) => fallback,
}))
vi.mock('../hooks/useToast', () => ({ toast: { error: vi.fn(), success: vi.fn() } }))

const SOURCES = [{ slug: 'nbe', name: 'National Bank of Ethiopia' }, { slug: 'mor', name: 'Ministry of Revenue' }]

function SignIn() {
  return <p>sign in, then {useLocation().state.from}</p>
}

beforeEach(() => {
  vi.clearAllMocks()
  api.alerts.subscriptions.mockResolvedValue([])
  api.alerts.watchlist.mockResolvedValue([])
  api.sources.list.mockResolvedValue(SOURCES)
  api.alerts.unsubscribe.mockResolvedValue(null)
  api.alerts.unwatch.mockResolvedValue(null)
})

describe('Follow button', () => {
  function renderButton(props) {
    const onChange = vi.fn()
    render(
      <MemoryRouter initialEntries={['/documents/42']}>
        <Routes>
          <Route path="/documents/:id" element={<FollowButton documentId={42} followId={null} user={{ id: 1 }} onChange={onChange} {...props} />} />
          <Route path="/auth" element={<SignIn />} />
        </Routes>
      </MemoryRouter>
    )
    return onChange
  }

  it('follows and stops following', async () => {
    api.alerts.watch.mockResolvedValue({ id: 7 })
    const onFollow = renderButton()
    fireEvent.click(screen.getByRole('button', { name: 'Follow changes' }))
    await waitFor(() => expect(onFollow).toHaveBeenCalledWith(7))
    expect(api.alerts.watch).toHaveBeenCalledWith(42)

    const onStop = renderButton({ followId: 7 })
    const following = screen.getByRole('button', { name: 'Following' })
    expect(following).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(following)
    await waitFor(() => expect(onStop).toHaveBeenCalledWith(null))
    expect(api.alerts.unwatch).toHaveBeenCalledWith(7)
  })

  it('asks a guest to sign in and brings them back', () => {
    renderButton({ user: null })
    fireEvent.click(screen.getByRole('button', { name: 'Follow changes' }))
    expect(screen.getByText('sign in, then /documents/42')).toBeInTheDocument()
    expect(api.alerts.watch).not.toHaveBeenCalled()
  })

  it('stays as it was when the request fails', async () => {
    api.alerts.watch.mockRejectedValue(new Error('offline'))
    const onChange = renderButton()
    const button = screen.getByRole('button', { name: 'Follow changes' })
    fireEvent.click(button)
    await waitFor(() => expect(button).not.toBeDisabled())
    expect(onChange).not.toHaveBeenCalled()
  })
})

describe('Email alerts card', () => {
  const renderCard = () => render(<MemoryRouter><EmailAlertsCard /></MemoryRouter>)

  it('turns on emails for one source, then for all of them', async () => {
    api.alerts.subscribe
      .mockResolvedValueOnce({ id: 1, source: 'nbe', source_name: 'National Bank of Ethiopia' })
      .mockResolvedValueOnce({ id: 2, source: null })
    renderCard()
    fireEvent.change(await screen.findByLabelText('Choose a source for email alerts'), { target: { value: 'nbe' } })
    fireEvent.click(screen.getByRole('button', { name: 'Email me' }))
    await screen.findByRole('button', { name: 'Stop emails from National Bank of Ethiopia' })
    expect(api.alerts.subscribe).toHaveBeenLastCalledWith('nbe')
    expect(screen.queryByRole('option', { name: 'National Bank of Ethiopia' })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Email me' }))
    await screen.findByRole('button', { name: 'Stop emails from All sources' })
    expect(api.alerts.subscribe).toHaveBeenLastCalledWith(null)
    // Nothing is left to add.
    expect(screen.queryByRole('button', { name: 'Email me' })).toBeNull()
  })

  it('lists followed laws and stops following one', async () => {
    api.alerts.watchlist.mockResolvedValue([{ id: 9, document: { id: 42, title: 'SBB/97/2025 Reserve requirement' } }])
    renderCard()
    expect(await screen.findByRole('link', { name: 'SBB/97/2025 Reserve requirement' })).toHaveAttribute('href', '/documents/42')
    fireEvent.click(screen.getByRole('button', { name: 'Stop following SBB/97/2025 Reserve requirement' }))
    await waitFor(() => expect(screen.queryByText('SBB/97/2025 Reserve requirement')).toBeNull())
    expect(api.alerts.unwatch).toHaveBeenCalledWith(9)
  })
})
