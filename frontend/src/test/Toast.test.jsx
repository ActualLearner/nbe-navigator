import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, act, fireEvent, cleanup } from '@testing-library/react'
import { toast as sonner } from 'sonner'
import { toast } from '../lib/toast'
import ToastContainer from '../components/ToastContainer'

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
      sonner.dismiss()
      await vi.runAllTimersAsync()
    })
    cleanup()
    vi.useRealTimers()
  })

  it('keeps a polite notification region without visible messages while idle', () => {
    render(<ToastContainer />)
    expect(screen.getByRole('region', { name: /Notifications/ })).toHaveAttribute('aria-live', 'polite')
    expect(screen.queryByRole('listitem')).not.toBeInTheDocument()
  })

  it('shows a success at the top center, and takes it away again', async () => {
    render(<ToastContainer />)
    await notify(() => toast.success('Document saved.'))
    const list = screen.getByText('Document saved.').closest('ol')
    expect(list).toHaveAttribute('data-x-position', 'center')
    expect(list).toHaveAttribute('data-y-position', 'top')
    await advance(5000)
    expect(screen.queryByText('Document saved.')).not.toBeInTheDocument()
  })

  it('keeps an asynchronously reported error visible until the user dismisses it', async () => {
    render(<ToastContainer />)
    await notify(() => Promise.resolve().then(() => toast.error('Could not save your preferences.')))
    await advance(15000)
    expect(screen.getByText('Could not save your preferences.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss notification' }))
    await advance(1000)
    expect(screen.queryByText('Could not save your preferences.')).not.toBeInTheDocument()
  })
})
