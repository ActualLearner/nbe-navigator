import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useParams } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import LandingHero from '../components/landing/LandingHero'
import { allDocuments, recentDocuments } from '../data/documents'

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
  it('keeps the covered publications when newer records enter the snapshot', () => {
    const savedRecent = [...recentDocuments]
    const savedDocuments = [...allDocuments]
    const publication = {
      id: 99999,
      title: 'New publication without a cached cover',
      source_url: 'https://nbe.gov.et/new-publication.pdf',
      publication_date: '2099-01',
    }
    recentDocuments.unshift(publication)
    allDocuments.unshift(publication)
    try {
      renderHero()
      const papers = screen.getAllByRole('link', { name: /^Open / })
      expect(papers).toHaveLength(3)
      papers.forEach(paper => expect(paper.querySelector('img')).not.toBeNull())
      expect(papers[0]).not.toHaveAttribute('href', '/documents/99999')
    } finally {
      recentDocuments.splice(0, recentDocuments.length, ...savedRecent)
      allDocuments.splice(0, allDocuments.length, ...savedDocuments)
    }
  })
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
      expect(paper).toHaveAttribute('href', `/documents/${recentDocuments[index].id}`)
    })
    fireEvent.click(papers[1])
    expect(screen.getByText(`Document ${recentDocuments[1].id}`)).toBeInTheDocument()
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
    expect(first).toHaveAttribute('href', `/documents/${recentDocuments[0].id}`)
  })

  it('keeps document browsing available when the saved index is empty', () => {
    const savedDocuments = allDocuments.splice(0)
    try {
      renderHero()
      const atlas = screen.getByRole('figure')
      expect(within(atlas).getByRole('link', { name: 'Browse documents' })).toHaveAttribute('href', '/documents')
      expect(screen.queryByRole('link', { name: /^Open / })).not.toBeInTheDocument()
    } finally {
      allDocuments.push(...savedDocuments)
    }
  })

  it('uses a recent document record if covered publications leave the snapshot', () => {
    const savedDocuments = allDocuments.splice(0)
    allDocuments.push({
      id: 99999,
      title: 'New publication without a cached cover',
      source_url: 'https://nbe.gov.et/new-publication.pdf',
      publication_date: '2099-01',
    })
    try {
      renderHero()
      const paper = screen.getByRole('link', { name: 'Open New publication without a cached cover' })
      expect(paper).toHaveAttribute('href', '/documents/99999')
      expect(paper).toHaveTextContent('Document record')
    } finally {
      allDocuments.splice(0, allDocuments.length, ...savedDocuments)
    }
  })
})
