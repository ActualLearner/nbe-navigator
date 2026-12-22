import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useParams } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import LandingHero from '../components/landing/LandingHero'
import library from 'library:landing'

function DocumentDestination() {
  const { id } = useParams()
  return <p>Document {id}</p>
}

function renderHero() {
  return render(
    <MemoryRouter initialEntries={['/']}>
      <Routes>
        <Route path="/" element={<LandingHero />} />
        <Route path="/chat" element={<p>Birr AI chat</p>} />
        <Route path="/documents/:id" element={<DocumentDestination />} />
      </Routes>
    </MemoryRouter>
  )
}

describe('landing research entry', () => {
  it('provides direct chat and browsing links beneath the introduction', () => {
    renderHero()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Find the rule.')
    expect(screen.getByRole('link', { name: 'Ask Birr AI' })).toHaveAttribute('href', '/chat')
    expect(screen.getByRole('link', { name: 'Browse documents' })).toHaveAttribute('href', '/documents')
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  })

  it('opens the real chat route from the primary link', () => {
    renderHero()
    fireEvent.click(screen.getByRole('link', { name: 'Ask Birr AI' }))
    expect(screen.getByText('Birr AI chat')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 1 })).not.toBeInTheDocument()
  })

  it('links each paper directly to its own document', () => {
    renderHero()
    const papers = screen.getAllByRole('link', { name: /^Open / })
    expect(papers).toHaveLength(3)
    papers.forEach((paper, index) => {
      expect(paper).toHaveAttribute('href', `/documents/${library.featured[index].id}`)
    })
    fireEvent.click(papers[1])
    expect(screen.getByText(`Document ${library.featured[1].id}`)).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 1 })).not.toBeInTheDocument()
  })

  it('follows keyboard focus when highlighting a publication', () => {
    renderHero()
    const papers = screen.getAllByRole('link', { name: /^Open / })
    fireEvent.focus(papers[1])
    expect(papers[1]).toHaveAttribute('data-active', 'true')
    expect(papers[0]).toHaveAttribute('data-active', 'false')
  })

  it('follows the pointer when highlighting a publication', () => {
    renderHero()
    const papers = screen.getAllByRole('link', { name: /^Open / })
    fireEvent.pointerEnter(papers[2])
    expect(papers[2]).toHaveAttribute('data-active', 'true')
    expect(papers[0]).toHaveAttribute('data-active', 'false')
  })

  it('shows a document record when a page preview fails to load', () => {
    renderHero()
    const first = screen.getAllByRole('link', { name: /^Open / })[0]
    fireEvent.error(first.querySelector('img'))
    expect(first).toHaveTextContent('Document record')
    expect(first).toHaveAttribute('href', `/documents/${library.featured[0].id}`)
  })
})
