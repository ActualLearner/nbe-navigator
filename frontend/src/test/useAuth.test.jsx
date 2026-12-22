import { act, renderHook, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { useAuth } from '../hooks/useAuth'
import { auth } from '../lib/auth'

vi.mock('../lib/auth', () => ({
  auth: {
    getSession: vi.fn().mockResolvedValue({ data: { session: null } }),
    onAuthStateChange: vi.fn(),
    signInAsGuest: vi.fn(),
  },
}))

it('makes one guest of a visitor who asks while the sign-in is still running', async () => {
  let finish
  auth.signInAsGuest.mockReturnValue(new Promise(resolve => { finish = resolve }))
  const { result } = renderHook(() => useAuth())
  await waitFor(() => expect(result.current.loading).toBe(false))

  const onOpening = result.current.ensureSession()
  const onAsking = result.current.ensureSession()
  await act(async () => finish({ data: { user: { id: 'g', is_guest: true } }, error: null }))

  expect(await onOpening).toBe(true)
  expect(await onAsking).toBe(true)
  expect(auth.signInAsGuest).toHaveBeenCalledTimes(1)
  expect(result.current.isGuest).toBe(true)
})
