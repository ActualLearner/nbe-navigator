import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import MessageList from '../components/MessageList'
import { visibleText } from '../components/chat/AnswerText'

function renderMessages(messages, props = {}) {
  return render(<MemoryRouter><MessageList messages={messages} loading={false} {...props} /></MemoryRouter>)
}

function documents(count) {
  return Array.from({ length: count }, (_, index) => ({
    id: index + 1, title: `Directive ${index + 1}`, category: 'Directives',
    publication_date: 'December 2026', source_url: `https://nbe.gov.et/${index + 1}.pdf`,
  }))
}

describe('answers in chat', () => {
  it('draws a table', () => {
    renderMessages([{ id: 1, role: 'ai', content: '| Who | Per day |\n|---|---|\n| Person | 200,000 |' }])
    expect(within(screen.getByRole('table')).getByRole('cell', { name: '200,000' })).toBeInTheDocument()
  })

  it('opens our document pages here and any other address in a new tab', () => {
    renderMessages([{ id: 1, role: 'ai', content: '[ours](/documents/12) [backslash](/\\\\evil.example) [slashes](//evil.example) [script](javascript:alert(1))' }])
    expect(screen.getByRole('link', { name: 'ours' })).not.toHaveAttribute('target')
    for (const name of ['backslash', 'slashes']) {
      expect(screen.getByRole('link', { name })).toHaveAttribute('target', '_blank')
      expect(screen.getByRole('link', { name })).toHaveAttribute('rel', 'noopener noreferrer')
    }
    expect(screen.getByText('script')).not.toHaveAttribute('href', expect.stringContaining('javascript'))
  })

  it('shows no sources under an answer that has none', () => {
    renderMessages([{ id: 1, role: 'ai', content: 'Hello!', source_urls: [], documents: [], citations: [] }])
    expect(screen.queryByRole('region')).not.toBeInTheDocument()
  })

  it('lists five documents, then all of them, each once', () => {
    const matched = documents(7)
    renderMessages([{ id: 1, role: 'ai', content: 'The library has 7:', documents: matched, source_urls: matched.map(doc => doc.source_url) }])
    const list = screen.getByRole('region', { name: 'Documents' })
    expect(within(list).getAllByRole('listitem')).toHaveLength(5)
    expect(within(list).getAllByText('Directives · December 2026')).toHaveLength(5)
    fireEvent.click(screen.getByRole('button', { name: 'Show all 7' }))
    expect(within(list).getAllByRole('listitem')).toHaveLength(7)
    expect(within(list).getByRole('link', { name: 'Directive 7' })).toHaveAttribute('href', '/documents/7')
    expect(screen.queryByRole('region', { name: 'Sources' })).not.toBeInTheDocument()
  })

  it('does not repeat documents an older answer already links in its text', () => {
    const [doc] = documents(1)
    renderMessages([{ id: 1, role: 'ai', content: `The most recent:\n\n- [Directive 1](${doc.source_url})`, documents: [doc] }])
    expect(screen.queryByRole('region', { name: 'Documents' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Directive 1' })).toHaveAttribute('href', doc.source_url)
  })

  it('never shows the model’s own markers while they stream in', () => {
    expect(visibleText('Two apply.\n\n<<documents:1,2>>')).toBe('Two apply.\n\n')
    for (const tail of ['<', '<<', '<<docu', '<<documents:1, 2', '<<documents:1, 2>', '<n', '<n>', '<n>Cash limits</n>']) {
      expect(visibleText(`Two apply. ${tail}`, true)).toBe('Two apply. ')
    }
    expect(visibleText('Ratio < 10% applies', true)).toBe('Ratio < 10% applies')
  })

  it('says what it is doing until the first words arrive', () => {
    renderMessages([{ id: 's', role: 'ai', content: '', streaming: true }])
    expect(screen.getByRole('status')).toHaveTextContent('Searching the documents')
  })

  it('does not redraw earlier messages while an answer streams in', () => {
    const titleReads = vi.fn(() => 'Directive 1')
    const doc = { id: 1, category: 'Directives', get title() { return titleReads() } }
    const earlier = { id: 1, role: 'ai', content: 'The newest:', documents: [doc] }
    const handlers = { onDelete: vi.fn(), onRate: vi.fn(), onRetry: vi.fn() }
    const list = content => <MemoryRouter><MessageList messages={[earlier, { id: 's', role: 'ai', content, streaming: true }]} loading={false} {...handlers} /></MemoryRouter>
    const { rerender } = render(list('One'))
    const reads = titleReads.mock.calls.length
    rerender(list('One two'))
    expect(screen.getByText('One two')).toBeInTheDocument()
    expect(titleReads).toHaveBeenCalledTimes(reads)
  })

  it('offers to delete a question once the server has it', () => {
    const onDelete = vi.fn()
    const saved = { id: 4, role: 'human', content: 'Saved?' }
    renderMessages([saved, { id: 'question-1', role: 'human', content: 'Just asked?' }], { onDelete })
    fireEvent.click(screen.getByRole('button', { name: 'Delete question' }))
    expect(onDelete).toHaveBeenCalledWith(saved)
  })

  it('offers to ask again when an answer fails', () => {
    const onRetry = vi.fn()
    const failed = { id: 'err', role: 'ai', content: 'The answer didn’t come through.', error: true }
    renderMessages([failed], { onRetry })
    fireEvent.click(within(screen.getByRole('alert')).getByRole('button', { name: 'Try again' }))
    expect(onRetry).toHaveBeenCalledWith(failed)
    expect(screen.queryByRole('button', { name: 'Good answer' })).not.toBeInTheDocument()
  })
})
