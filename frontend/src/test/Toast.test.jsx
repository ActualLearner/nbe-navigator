import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, act, fireEvent } from '@testing-library/react'
import { ToastProvider, toast } from '../context/ToastContext'
import ToastContainer from '../components/ToastContainer'

describe('Toast notification system', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.runOnlyPendingTimers()
    vi.useRealTimers()
  })

  it('renders nothing when there are no toasts', () => {
    const { container } = render(
      <ToastProvider>
        <ToastContainer />
      </ToastProvider>
    )
    expect(container.firstChild).toBeNull()
  })

  it('displays a success toast when triggered', () => {
    render(
      <ToastProvider>
        <ToastContainer />
      </ToastProvider>
    )

    act(() => {
      toast.success('Document added to watchlist')
    })

    expect(screen.getByRole('status')).toBeInTheDocument()
    expect(screen.getByText('Document added to watchlist')).toBeInTheDocument()
  })

  it('displays error and info toasts', () => {
    render(
      <ToastProvider>
        <ToastContainer />
      </ToastProvider>
    )

    act(() => {
      toast.error('Network failure occurred')
      toast.info('New updates available')
    })

    expect(screen.getByText('Network failure occurred')).toBeInTheDocument()
    expect(screen.getByText('New updates available')).toBeInTheDocument()
  })

  it('manually dismisses a toast when close button is clicked', () => {
    render(
      <ToastProvider>
        <ToastContainer />
      </ToastProvider>
    )

    act(() => {
      toast.info('Dismissible message')
    })

    const closeBtn = screen.getByLabelText('Close notification')
    fireEvent.click(closeBtn)

    expect(screen.queryByText('Dismissible message')).not.toBeInTheDocument()
  })

  it('auto-dismisses after duration', () => {
    render(
      <ToastProvider>
        <ToastContainer />
      </ToastProvider>
    )

    act(() => {
      toast('Expiring toast', { duration: 2000 })
    })

    expect(screen.getByText('Expiring toast')).toBeInTheDocument()

    act(() => {
      vi.advanceTimersByTime(2500)
    })

    expect(screen.queryByText('Expiring toast')).not.toBeInTheDocument()
  })
})
