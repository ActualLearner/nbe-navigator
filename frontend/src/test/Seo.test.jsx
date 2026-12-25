import { render } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import Seo from '../components/Seo'

vi.mock('vite-react-ssg', () => ({ Head: ({ children }) => <div>{children}</div> }))

// Titles come from the institutions' sites, and the page's HTML holds them inside a script.
it('keeps a title from ending the script it stands in', () => {
  const name = '</script><script>alert(1)</script>'
  const { container } = render(<Seo title="A" path="/documents/1" jsonLd={{ name }} />)
  const script = container.querySelector('script').textContent
  expect(script).not.toContain('<')
  expect(JSON.parse(script)).toEqual({ name })
})
