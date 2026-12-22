import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import PageError from '../components/PageError'

const reload = vi.fn()

function openPageWithMissingFile() {
  const router = createMemoryRouter([{
    path: '/',
    errorElement: <PageError />,
    lazy: () => Promise.reject(new TypeError('Failed to fetch dynamically imported module')),
  }])
  return render(<RouterProvider router={router} />)
}

beforeEach(() => {
  vi.stubGlobal('location', { ...window.location, reload })
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  sessionStorage.clear()
  reload.mockClear()
})
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })

it('loads the page again once, then says that it failed', async () => {
  const { unmount } = openPageWithMissingFile()
  await vi.waitFor(() => expect(reload).toHaveBeenCalledTimes(1))
  expect(screen.queryByRole('heading')).not.toBeInTheDocument()
  unmount()

  openPageWithMissingFile()
  expect(await screen.findByRole('heading', { name: 'This page didn’t load' })).toBeInTheDocument()
  expect(reload).toHaveBeenCalledTimes(1)
  screen.getByRole('button', { name: 'Try again' }).click()
  expect(reload).toHaveBeenCalledTimes(2)
})

it('does not reload into the browser’s own error page when offline', async () => {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  openPageWithMissingFile()
  expect(await screen.findByRole('heading', { name: 'This page didn’t load' })).toBeInTheDocument()
  expect(reload).not.toHaveBeenCalled()
})
