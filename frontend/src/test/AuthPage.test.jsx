import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import AuthPage from '../pages/AuthPage'

vi.mock('../hooks/useAuth', () => ({ useAuth: () => ({ user: { id: 'reader' }, isGuest: false }) }))
vi.mock('../components/Seo', () => ({ default: () => null }))

function Address() {
  const { pathname, search } = useLocation()
  return <p>{pathname + search}</p>
}

it.each([
  [{ from: '/documents?q=exchange&page=2' }, '/documents?q=exchange&page=2'],
  [null, '/chat'],
])('someone with an account leaves the sign-in page (%j) for %s', (state, address) => {
  render(
    <MemoryRouter initialEntries={[{ pathname: '/auth', state }]}>
      <Routes>
        <Route path="/auth" element={<AuthPage />} />
        <Route path="*" element={<Address />} />
      </Routes>
    </MemoryRouter>,
  )
  expect(screen.getByText(address)).toBeInTheDocument()
})
