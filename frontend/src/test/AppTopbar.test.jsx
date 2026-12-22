import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AppTopbar from '../components/AppTopbar'

const auth = vi.hoisted(() => ({ value: /** @type {any} */ ({}) }))
vi.mock('../hooks/useAuth', () => ({ useAuth: () => auth.value }))
vi.mock('../components/alerts/AlertBell', () => ({ default: () => <button>Notifications</button> }))

function SignInPage() {
  return <p>Return to {useLocation().state?.from ?? 'the chat'}</p>
}

function open(address = '/documents?q=exchange', menu = 'Account menu') {
  render(
    <MemoryRouter initialEntries={[address]}>
      <Routes>
        <Route path="/auth" element={<SignInPage />} />
        <Route path="*" element={<AppTopbar />} />
      </Routes>
    </MemoryRouter>,
  )
  fireEvent.keyDown(screen.getByRole('button', { name: menu }), { key: 'Enter' })
  return within(screen.getByRole('menu')).getAllByRole('menuitem').map(item => item.textContent)
}

const account = { id: 1, email: 'reader@example.com', full_name: 'Abeba Kebede' }

describe('Top bar', () => {
  beforeEach(() => { auth.value = { user: null, isGuest: false, loading: false, signOut: vi.fn() } })

  it('offers a visitor to sign in, and no notifications', () => {
    expect(open()).toEqual(['Dark mode', 'Sign in'])
    expect(screen.queryByText('Notifications')).not.toBeInTheDocument()
  })

  it('shows a guest the chat, but not an account they do not have', () => {
    auth.value = { ...auth.value, user: { id: 2, email: '' }, isGuest: true }
    expect(open('/chat/7', 'Open navigation')).toEqual(['Chat', 'Documents', 'Dark mode', 'Sign in'])
    expect(screen.queryByText('Notifications')).not.toBeInTheDocument()
  })

  it.each(['Account menu', 'Open navigation'])('has the account in "%s", and one bell for both', menu => {
    auth.value = { ...auth.value, user: account }
    expect(open('/documents', menu)).toEqual(expect.arrayContaining(['Dark mode', 'Account settings', 'Sign out']))
    expect(screen.getAllByText('Notifications')).toHaveLength(1)
  })

  it('shows whose account it is', () => {
    auth.value = { ...auth.value, user: account }
    open()
    expect(screen.getByText('Abeba Kebede')).toBeInTheDocument()
    expect(screen.getByText('reader@example.com')).toBeInTheDocument()
  })

  it.each([['/documents?q=exchange', '/documents?q=exchange'], ['/', 'the chat']])('signing in from %s returns to %s', (address, next) => {
    open(address)
    fireEvent.click(screen.getByRole('menuitem', { name: 'Sign in' }))
    expect(screen.getByText(`Return to ${next}`)).toBeInTheDocument()
  })
})
