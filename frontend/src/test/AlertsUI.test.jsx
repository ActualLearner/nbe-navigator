import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { BrowserRouter } from 'react-router-dom'
import { AlertBell } from '../components/alerts/AlertBell'
import { AlertDrawer } from '../components/alerts/AlertDrawer'
import { ToastProvider } from '../context/ToastContext'
import { api } from '../lib/api'

// Mock API
vi.mock('../lib/api', () => ({
  api: {
    alerts: {
      inbox: vi.fn(),
      markRead: vi.fn(),
      markAllRead: vi.fn(),
    },
  },
  getErrorMessage: (err, fallback) => fallback,
}))

describe('AlertBell component', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders nothing when user is not logged in', () => {
    const { container } = render(
      <BrowserRouter>
        <AlertBell user={null} />
      </BrowserRouter>
    )
    expect(container.firstChild).toBeNull()
  })

  it('renders bell button and badge when user has unread notifications', async () => {
    api.alerts.inbox.mockResolvedValueOnce({
      unread_count: 3,
      results: [],
    })

    render(
      <BrowserRouter>
        <ToastProvider>
          <AlertBell user={{ id: 'user-1' }} />
        </ToastProvider>
      </BrowserRouter>
    )

    await waitFor(() => {
      expect(screen.getByLabelText('3 unread notifications')).toBeInTheDocument()
      expect(screen.getByText('3')).toBeInTheDocument()
    })
  })

  it('opens alert drawer when bell is clicked', async () => {
    api.alerts.inbox.mockResolvedValue({
      unread_count: 1,
      results: [
        {
          id: 101,
          is_read: false,
          created_at: new Date().toISOString(),
          document_id: 50,
          document_title: 'New Banking Directive SBB/80/2026',
          document_filename: 'sbb80.pdf',
          source_name: 'National Bank of Ethiopia',
          source_slug: 'nbe',
          event_type: 'new_in_source',
          category: 'Directives',
        },
      ],
    })

    render(
      <BrowserRouter>
        <ToastProvider>
          <AlertBell user={{ id: 'user-1' }} />
        </ToastProvider>
      </BrowserRouter>
    )

    const bellBtn = await screen.findByTitle('Notifications')
    fireEvent.click(bellBtn)

    await waitFor(() => {
      expect(screen.getByText('New Banking Directive SBB/80/2026')).toBeInTheDocument()
    })
  })

  it('renders the lazy alert drawer after the bell is clicked', async () => {
    api.alerts.inbox.mockResolvedValue({
      unread_count: 0,
      results: [],
    })

    render(
      <BrowserRouter>
        <ToastProvider>
          <AlertBell user={{ id: 'user-1' }} />
        </ToastProvider>
      </BrowserRouter>
    )

    const bellBtn = await screen.findByTitle('Notifications')
    fireEvent.click(bellBtn)

    expect(await screen.findByRole('dialog')).toBeInTheDocument()
    expect(await screen.findByText('No notifications yet')).toBeInTheDocument()
  })
})

describe('AlertDrawer component', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('displays empty state when there are no alerts', async () => {
    api.alerts.inbox.mockResolvedValueOnce({
      unread_count: 0,
      results: [],
    })

    render(
      <BrowserRouter>
        <ToastProvider>
          <AlertDrawer open={true} onOpenChange={() => {}} onUnreadCountChange={() => {}} />
        </ToastProvider>
      </BrowserRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('No notifications yet')).toBeInTheDocument()
    })
  })

  it('marks a single notification as read when button is clicked', async () => {
    api.alerts.inbox.mockResolvedValueOnce({
      unread_count: 1,
      results: [
        {
          id: 201,
          is_read: false,
          created_at: new Date().toISOString(),
          document_id: 60,
          document_title: 'Payment Instrument Directive',
          document_filename: 'pay.pdf',
          source_name: 'NBE',
          source_slug: 'nbe',
          event_type: 'new_in_source',
          category: 'Directives',
        },
      ],
    })
    api.alerts.markRead.mockResolvedValueOnce({ id: 201, is_read: true })

    const onUnreadCountChange = vi.fn()

    render(
      <BrowserRouter>
        <ToastProvider>
          <AlertDrawer open={true} onOpenChange={() => {}} onUnreadCountChange={onUnreadCountChange} />
        </ToastProvider>
      </BrowserRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('Payment Instrument Directive')).toBeInTheDocument()
    })

    const markReadBtn = screen.getByTitle('Mark as read')
    fireEvent.click(markReadBtn)

    await waitFor(() => {
      expect(api.alerts.markRead).toHaveBeenCalledWith(201, false)
      expect(onUnreadCountChange).toHaveBeenCalledWith(0)
    })
  })

  it('marks all notifications as read when "Mark all read" is clicked', async () => {
    api.alerts.inbox.mockResolvedValueOnce({
      unread_count: 2,
      results: [
        {
          id: 301,
          is_read: false,
          created_at: new Date().toISOString(),
          document_id: 70,
          document_title: 'Directive 1',
          document_filename: 'dir1.pdf',
          source_name: 'NBE',
          source_slug: 'nbe',
          event_type: 'new_in_source',
          category: 'Directives',
        },
      ],
    })
    api.alerts.markAllRead.mockResolvedValueOnce({ count: 2 })

    const onUnreadCountChange = vi.fn()

    render(
      <BrowserRouter>
        <ToastProvider>
          <AlertDrawer open={true} onOpenChange={() => {}} onUnreadCountChange={onUnreadCountChange} />
        </ToastProvider>
      </BrowserRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('Directive 1')).toBeInTheDocument()
    })

    const markAllBtn = screen.getByRole('button', { name: /Mark all read/i })
    fireEvent.click(markAllBtn)

    await waitFor(() => {
      expect(api.alerts.markAllRead).toHaveBeenCalled()
      expect(onUnreadCountChange).toHaveBeenCalledWith(0)
    })
  })

  it('loads more notifications using cursor pagination (before id)', async () => {
    api.alerts.inbox.mockResolvedValueOnce({
      unread_count: 5,
      has_more: true,
      results: [
        {
          id: 401,
          is_read: false,
          created_at: new Date().toISOString(),
          document_id: 81,
          document_title: 'Directive Page 1',
          document_filename: 'dir_p1.pdf',
          source_name: 'NBE',
          source_slug: 'nbe',
          event_type: 'new_in_source',
          category: 'Directives',
        },
      ],
    })
    api.alerts.inbox.mockResolvedValueOnce({
      unread_count: 5,
      has_more: false,
      results: [
        {
          id: 402,
          is_read: true,
          created_at: new Date().toISOString(),
          document_id: 82,
          document_title: 'Directive Page 2',
          document_filename: 'dir_p2.pdf',
          source_name: 'NBE',
          source_slug: 'nbe',
          event_type: 'new_in_source',
          category: 'Directives',
        },
      ],
    })

    render(
      <BrowserRouter>
        <ToastProvider>
          <AlertDrawer open={true} onOpenChange={() => {}} onUnreadCountChange={() => {}} />
        </ToastProvider>
      </BrowserRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('Directive Page 1')).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /Load older notifications/i })).toBeInTheDocument()
    })

    const loadMoreBtn = screen.getByRole('button', { name: /Load older notifications/i })
    fireEvent.click(loadMoreBtn)

    await waitFor(() => {
      // Cursor pagination: second call uses before=401 (last seen id)
      expect(api.alerts.inbox).toHaveBeenCalledWith({ unread: '', before: 401 })
      expect(screen.getByText('Directive Page 2')).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: /Load older notifications/i })).not.toBeInTheDocument()
    })
  })

  it('removes item from list when marked read in unread-only mode', async () => {
    // When unread-only is active, marking an item read should remove it immediately.
    api.alerts.inbox.mockResolvedValue({
      unread_count: 1,
      has_more: false,
      results: [
        {
          id: 501,
          is_read: false,
          created_at: new Date().toISOString(),
          document_id: 90,
          document_title: 'Unread Directive',
          document_filename: 'unread.pdf',
          source_name: 'NBE',
          source_slug: 'nbe',
          event_type: 'new_in_source',
          category: 'Directives',
        },
      ],
    })
    api.alerts.markRead.mockResolvedValueOnce({ id: 501, is_read: true })

    render(
      <BrowserRouter>
        <ToastProvider>
          <AlertDrawer open={true} onOpenChange={() => {}} onUnreadCountChange={() => {}} />
        </ToastProvider>
      </BrowserRouter>
    )

    // Switch to unread-only mode
    await waitFor(() => {
      expect(screen.getByText('Unread Directive')).toBeInTheDocument()
    })
    const unreadOnlyBtn = screen.getByRole('button', { name: /Unread only/i })
    fireEvent.click(unreadOnlyBtn)

    await waitFor(() => {
      expect(screen.getByText('Unread Directive')).toBeInTheDocument()
    })

    // Mark the item as read
    const markReadBtn = screen.getByTitle('Mark as read')
    fireEvent.click(markReadBtn)

    await waitFor(() => {
      // Item must be removed from the unread-only list
      expect(screen.queryByText('Unread Directive')).not.toBeInTheDocument()
    })
  })
})
