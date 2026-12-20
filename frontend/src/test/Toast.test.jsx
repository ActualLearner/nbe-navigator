import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, act, fireEvent, cleanup } from '@testing-library/react'
import { ToastProvider, toast, useToastContext } from '../context/ToastContext'
import ToastContainer from '../components/ToastContainer'

function renderNotifications(children) {
  return render(
    <ToastProvider>
      {children}
      <ToastContainer />
    </ToastProvider>
  )
}

async function notify(callback) {
  let id
  await act(async () => {
    id = await callback()
    await vi.advanceTimersByTimeAsync(0)
  })
  return id
}

// Step the clock in small act() slices so React re-renders (and schedules
// Sonner's follow-up timers) between steps, as it would in a browser.
async function advance(milliseconds, step = 50) {
  for (let elapsed = 0; elapsed < milliseconds; elapsed += step) {
    await act(async () => vi.advanceTimersByTimeAsync(Math.min(step, milliseconds - elapsed)))
  }
}

describe('Toast notification system', () => {
  // Sonner defers programmatic dismissal to requestAnimationFrame, which
  // vitest does not fake by default.
  beforeEach(() =>
    vi.useFakeTimers({
      toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date', 'requestAnimationFrame', 'cancelAnimationFrame'],
    })
  )

  afterEach(async () => {
    await act(async () => {
      toast.dismiss()
      await vi.runAllTimersAsync()
    })
    cleanup()
    vi.useRealTimers()
  })

  it('keeps a polite notification region without visible messages while idle', () => {
    renderNotifications()
    expect(screen.getByRole('region', { name: /Notifications/ })).toHaveAttribute('aria-live', 'polite')
    expect(screen.queryByRole('listitem')).not.toBeInTheDocument()
  })

  it('renders success and info messages through the native top-center component', async () => {
    renderNotifications()
    await notify(() => toast.success('Document saved.'))
    await notify(() => toast.info('New updates available.'))
    expect(screen.getByText('Document saved.')).toBeInTheDocument()
    const list = screen.getByText('New updates available.').closest('ol')
    expect(list).toHaveAttribute('data-sonner-toaster', 'true')
    expect(list).toHaveAttribute('data-x-position', 'center')
    expect(list).toHaveAttribute('data-y-position', 'top')
  })

  it('lets the user dismiss a notification with the native close control', async () => {
    renderNotifications()
    await notify(() => toast.info('Dismissible message.'))
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss notification' }))
    await advance(1000)
    expect(screen.queryByText('Dismissible message.')).not.toBeInTheDocument()
  })

  it('automatically dismisses a non-error message after its requested duration', async () => {
    renderNotifications()
    await notify(() => toast('Expiring message.', { duration: 2000 }))
    expect(screen.getByText('Expiring message.')).toBeInTheDocument()
    await advance(2500)
    expect(screen.queryByText('Expiring message.')).not.toBeInTheDocument()
  })

  it('keeps an asynchronously reported error visible until the user dismisses it', async () => {
    renderNotifications()
    await notify(() => Promise.resolve().then(() => toast.error('Could not save your preferences.')))
    await advance(15000)
    expect(screen.getByText('Could not save your preferences.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss notification' }))
    await advance(1000)
    expect(screen.queryByText('Could not save your preferences.')).not.toBeInTheDocument()
  })

  it('preserves a zero duration and supports dismissal by returned ID', async () => {
    renderNotifications()
    const id = await notify(() => toast('Keep this message.', { duration: 0 }))
    await advance(15000)
    expect(screen.getByText('Keep this message.')).toBeInTheDocument()
    await notify(() => toast.dismiss(id))
    await advance(1000)
    expect(screen.queryByText('Keep this message.')).not.toBeInTheDocument()
  })

  it('updates a notification with the same supplied ID instead of duplicating it', async () => {
    renderNotifications()
    await notify(() => toast.info('First message.', { id: 'same-notification' }))
    await notify(() => toast.success('Updated message.', { id: 'same-notification' }))
    expect(screen.queryByText('First message.')).not.toBeInTheDocument()
    expect(screen.getByText('Updated message.')).toBeInTheDocument()
    expect(screen.getAllByRole('listitem')).toHaveLength(1)
  })

  it('preserves the provider context add/remove and message properties', async () => {
    let context
    function Consumer() {
      context = useToastContext()
      return null
    }
    renderNotifications(<Consumer />)
    await notify(() => context.addToast({ id: 'context-message', message: 'From the context.', duration: 0 }))
    expect(context.toasts).toEqual(expect.arrayContaining([expect.objectContaining({ id: 'context-message', message: 'From the context.' })]))
    expect(screen.getByText('From the context.')).toBeInTheDocument()
    await notify(() => context.removeToast('context-message'))
    await advance(1000)
    expect(context.toasts).toHaveLength(0)
    expect(screen.queryByText('From the context.')).not.toBeInTheDocument()
  })
})
