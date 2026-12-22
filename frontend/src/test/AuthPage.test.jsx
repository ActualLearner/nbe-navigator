import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AuthPage from '../pages/AuthPage'
import { auth } from '../lib/auth'
import { shownError } from '../lib/errors'

const session = vi.hoisted(() => ({ value: /** @type {any} */ ({}) }))
vi.mock('../hooks/useAuth', () => ({ useAuth: () => session.value }))
vi.mock('../components/Seo', () => ({ default: () => null }))
vi.mock('../lib/auth', () => ({
  auth: { requestCode: vi.fn(), verifyCode: vi.fn(), signInWithPassword: vi.fn(), forgotPassword: vi.fn(), resetPassword: vi.fn() },
}))

function Address() {
  const { pathname, search } = useLocation()
  return <p>{pathname + search}</p>
}

function open(state = null) {
  render(
    <MemoryRouter initialEntries={[{ pathname: '/auth', state }]}>
      <Routes>
        <Route path="/auth" element={<AuthPage />} />
        <Route path="*" element={<Address />} />
      </Routes>
    </MemoryRouter>,
  )
}

const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } })
const press = name => fireEvent.click(screen.getByRole('button', { name }))

beforeEach(() => {
  vi.clearAllMocks()
  session.value = { user: null, isGuest: false }
  Object.values(auth).forEach(request => vi.mocked(request).mockResolvedValue({ data: {}, error: null }))
})

describe('Someone who has signed in', () => {
  it.each([
    [{ from: '/documents?q=exchange&page=2' }, 'chat', '/documents?q=exchange&page=2'],
    [null, 'chat', '/chat'],
    [null, 'documents', '/documents'],
  ])('with %j and "%s" as start goes to %s', (state, preferred_home, address) => {
    session.value = { user: { id: 'reader', preferred_home }, isGuest: false }
    open(state)
    expect(screen.getByText(address)).toBeInTheDocument()
  })

  it('stays when they are only a guest', () => {
    session.value = { user: { id: 'guest' }, isGuest: true }
    open()
    expect(screen.getByRole('heading', { name: 'Welcome to Birr AI.' })).toBeInTheDocument()
  })
})

describe('Signing in', () => {
  it('sends a code and checks it against the same address', async () => {
    open()
    type('Email', ' reader@example.com ')
    press('Email me a code')
    expect(await screen.findByText(/sent a 6-digit code to reader@example.com/)).toBeInTheDocument()
    type('Code', '12 34-56')
    press('Continue')
    await waitFor(() => expect(auth.verifyCode).toHaveBeenCalledWith('reader@example.com', '123456'))
  })

  it('stays on the code after a wrong one, and can send another', async () => {
    vi.mocked(auth.verifyCode).mockResolvedValue({ data: null, error: shownError('That code is wrong.') })
    open()
    type('Email', 'reader@example.com')
    press('Email me a code')
    await screen.findByLabelText('Code')
    type('Code', '000000')
    press('Continue')
    expect(await screen.findByText('That code is wrong.')).toBeInTheDocument()

    press('Send a new code')
    expect(await screen.findByText(/sent a new code/)).toBeInTheDocument()
    expect(screen.queryByText('That code is wrong.')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Code')).toHaveValue('')
    expect(auth.requestCode).toHaveBeenCalledTimes(2)
  })

  it('does not move on when the code could not be sent', async () => {
    vi.mocked(auth.requestCode).mockResolvedValue({ data: null, error: shownError('Too many codes. Try again later.') })
    open()
    type('Email', 'reader@example.com')
    press('Email me a code')
    expect(await screen.findByText('Too many codes. Try again later.')).toBeInTheDocument()
    expect(screen.queryByLabelText('Code')).not.toBeInTheDocument()
  })

  it('takes a password, and keeps the address when it was forgotten', async () => {
    open()
    type('Email', 'reader@example.com')
    press('Sign in with password')
    type('Password', 'correct horse')
    press('Sign in')
    await waitFor(() => expect(auth.signInWithPassword).toHaveBeenCalledWith({ email: 'reader@example.com', password: 'correct horse' }))

    press('Reset your password')
    press('Email me a code')
    await screen.findByLabelText('Code')
    type('Code', '123456')
    type('New password', 'battery staple')
    type('Repeat new password', 'battery stable')
    press('Set new password')
    expect(await screen.findByText('Passwords do not match.')).toBeInTheDocument()
    expect(auth.resetPassword).not.toHaveBeenCalled()

    type('Repeat new password', 'battery staple')
    press('Set new password')
    await waitFor(() => expect(auth.resetPassword).toHaveBeenCalledWith({ email: 'reader@example.com', code: '123456', password: 'battery staple' }))
  })
})
