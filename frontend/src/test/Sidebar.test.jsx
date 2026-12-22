import { fireEvent, render, screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Sidebar from '../components/Sidebar'

const daysAgo = days => new Date(Date.now() - days * 24 * 60 * 60 * 1000).toISOString()
const sessions = [
  { id: 'a', name: 'Bank capital', created_at: new Date().toISOString() },
  { id: 'b', name: '', created_at: daysAgo(3) },
  { id: 'c', name: 'VAT on exports', created_at: daysAgo(40) },
  { id: 'd', name: 'Reserve requirement', created_at: daysAgo(400) },
]
const on = { onSelect: vi.fn(), onNew: vi.fn(), onDelete: vi.fn(), onRename: vi.fn(), onClose: vi.fn() }

function choose(chat, action) {
  fireEvent.keyDown(screen.getByRole('button', { name: `Actions for ${chat}` }), { key: 'Enter' })
  fireEvent.click(screen.getByRole('menuitem', { name: action }))
}

describe('Your chats', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    render(<Sidebar sessions={sessions} activeId="c" loading={false} {...on} />)
  })

  it('groups them by age and marks the open one', () => {
    const groups = screen.getAllByRole('region').map(group => [
      group.getAttribute('aria-label'),
      within(group).getAllByRole('button').filter(button => !button.getAttribute('aria-label')).map(button => button.textContent),
    ])
    expect(groups).toEqual([
      ['Today', ['Bank capital']],
      ['Previous 7 days', ['New chat']],
      ['Older', ['VAT on exports', 'Reserve requirement']],
    ])
    expect(screen.getByRole('button', { current: 'page' })).toHaveTextContent('VAT on exports')
  })

  it('searches by name', () => {
    fireEvent.change(screen.getByLabelText('Search chats'), { target: { value: ' vat ' } })
    expect(screen.queryByText('Bank capital')).not.toBeInTheDocument()
    expect(screen.getByText('VAT on exports')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Search chats'), { target: { value: 'gold' } })
    expect(screen.getByText('No chats match “gold”.')).toBeInTheDocument()
  })

  it.each([
    ['Enter', 'Paid-up capital', [['a', 'Paid-up capital']]],
    ['Escape', 'Paid-up capital', []],
    ['Enter', '   ', []],
    ['Enter', 'Bank capital', []],
  ])('renaming, then %s with "%s"', (key, name, renamed) => {
    choose('Bank capital', 'Rename')
    const field = screen.getByLabelText('Chat name')
    fireEvent.change(field, { target: { value: name } })
    fireEvent.keyDown(field, { key })
    expect(on.onRename.mock.calls).toEqual(renamed)
    expect(screen.queryByLabelText('Chat name')).not.toBeInTheDocument()
  })

  it('deletes the chat whose menu was opened', () => {
    choose('Reserve requirement', 'Delete')
    expect(on.onDelete.mock.calls).toEqual([['d']])
  })
})
