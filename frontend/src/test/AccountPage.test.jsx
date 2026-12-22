import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AccountPage from '../pages/AccountPage'
import { api } from '../lib/api'
import { auth } from '../lib/auth'
import { toast } from '../lib/toast'

vi.mock('../components/AppTopbar', () => ({ default: () => null }))
vi.mock('../components/Seo', () => ({ default: () => null }))
vi.mock('../components/alerts/EmailAlertsCard', () => ({ default: () => null }))
vi.mock('../hooks/useAuth', () => ({ useAuth: () => ({ signOut: vi.fn() }) }))
vi.mock('../lib/toast', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))
vi.mock('../lib/api', () => ({
  api: { account: { get: vi.fn(), update: vi.fn() }, documents: { saved: vi.fn() } },
  getErrorMessage: (error, fallback) => fallback,
}))
vi.mock('../lib/auth', () => ({
  auth: { getSession: vi.fn(), requestEmailChange: vi.fn(), confirmEmailChange: vi.fn(), forgotPassword: vi.fn(), changePassword: vi.fn(), resetPassword: vi.fn() },
}))

const account = { email: 'reader@example.com', full_name: 'Abeba', organization: '', role: '', preferred_home: 'chat', has_password: false, created_at: '2026-03-04T10:00:00Z' }
const ok = data => ({ data, error: null })
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } })
const press = name => fireEvent.click(screen.getByRole('button', { name }))

async function open(changes = {}) {
  vi.mocked(api.account.get).mockResolvedValue({ ...account, ...changes })
  render(<MemoryRouter><AccountPage /></MemoryRouter>)
  await screen.findByLabelText('Full name')
}

describe('Account page', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    vi.mocked(api.documents.saved).mockResolvedValue({ count: 0, results: [] })
  })

  it('saves the profile and renews the session, which carries the name', async () => {
    await open()
    type('Full name', 'Abeba Kebede')
    fireEvent.click(screen.getByLabelText('Documents'))
    press('Save changes')
    await waitFor(() => expect(auth.getSession).toHaveBeenCalledWith({ forceRefresh: true }))
    expect(api.account.update).toHaveBeenCalledWith({ full_name: 'Abeba Kebede', organization: '', role: '', preferred_home: 'documents' })
    expect(toast.success).toHaveBeenCalledWith('Profile saved.')
  })

  it('changes the email only with the code sent to the new address', async () => {
    vi.mocked(auth.requestEmailChange).mockResolvedValue(ok(null))
    vi.mocked(auth.confirmEmailChange).mockResolvedValue(ok({ user: { email: 'new@example.com' } }))
    await open()
    expect(screen.getByRole('button', { name: 'Send code' })).toBeDisabled()
    type('Email address', 'New@example.com')
    press('Send code')
    await screen.findByLabelText('Code')
    type('Code', '123456')
    press('Confirm new email')
    await waitFor(() => expect(auth.confirmEmailChange).toHaveBeenCalledWith('new@example.com', '123456'))
    await waitFor(() => expect(screen.queryByLabelText('Code')).not.toBeInTheDocument())
    expect(screen.getByLabelText('Email address')).toHaveValue('new@example.com')
  })

  it('sets a first password with an emailed code, and then asks for the current one', async () => {
    vi.mocked(auth.forgotPassword).mockResolvedValue(ok(null))
    vi.mocked(auth.resetPassword).mockResolvedValue(ok({}))
    await open()
    press('Add a password')
    await screen.findByLabelText('Code sent to reader@example.com')
    type('Code sent to reader@example.com', '123456')
    type('New password', 'battery staple')
    type('Repeat new password', 'battery staple')
    press('Set password')
    expect(await screen.findByLabelText('Current password')).toHaveValue('')
    expect(auth.resetPassword).toHaveBeenCalledWith({ email: 'reader@example.com', code: '123456', password: 'battery staple' })
  })

  it('says when the account cannot load, and tries again', async () => {
    vi.mocked(api.account.get).mockRejectedValueOnce(new Error('down')).mockResolvedValue(account)
    render(<MemoryRouter><AccountPage /></MemoryRouter>)
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load your account.')
    press('Try again')
    expect(await screen.findByLabelText('Full name')).toHaveValue('Abeba')
  })

  it.each([[2, false], [9, true]])('with %i saved documents, a link to all of them: %s', async (count, linked) => {
    vi.mocked(api.documents.saved).mockResolvedValue({ count, results: Array.from({ length: Math.min(count, 3) }, (_, id) => ({ id, title: `Directive ${id}` })) })
    await open()
    expect(await screen.findByText('Directive 1')).toBeInTheDocument()
    expect(Boolean(screen.queryByRole('link', { name: `All ${count} saved documents` }))).toBe(linked)
  })
})
