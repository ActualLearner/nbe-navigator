import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'

const snapshot = JSON.parse(
  readFileSync(new URL('../src/data/documents.generated.json', import.meta.url), 'utf8'),
)
const known = snapshot[0]
// Registered after the last deploy, so no HTML was prerendered for it.
const unseen = { ...known, id: 999999, title: 'Directive registered after the build' }
const guest = { id: 1, email: '', is_guest: true }
const session = { id: 7, name: 'Reserve requirement', messages: [
  { id: 1, role: 'human', content: 'What is the reserve requirement?', created_at: '2026-12-01T08:00:00Z' },
  { id: 2, role: 'ai', content: 'Banks hold a share of deposits [1].\n\n| Deposit | Share | Held at | Counted |\n|---|---|---|---|\n| Birr | 7% | National Bank of Ethiopia | Monthly |', created_at: '2026-12-01T08:00:01Z',
    citations: [{ n: 1, document_id: known.id, title: 'Reserve Requirement Directive', source_url: 'https://nbe.gov.et/reserve.pdf', page: 4, page_end: null }] },
  { id: 3, role: 'ai', content: 'The newest: https://nbe.gov.et/wp-content/uploads/2026/12/a-file-name-that-is-much-longer-than-a-phone-is-wide-and-has-no-spaces.pdf', created_at: '2026-12-01T08:00:02Z',
    documents: [{ ...known, title: `${known.title} `.repeat(6) }] },
] }

function respond(path) {
  if (path.startsWith('/api/auth/')) {
    return { access_token: 'x', refresh_token: 'x', expires_in: 3600, user: guest }
  }
  if (path === '/api/sessions/') return [session]
  if (path === '/api/sessions/7/') return session
  if (path === `/api/documents/${unseen.id}/`) return unseen
  if (path === `/api/documents/${known.id}/`) return known
  if (path === '/api/documents/status/') return { last_checked_at: new Date().toISOString(), documents: 985, searchable: 164, sources: [] }
  if (path === '/api/documents/') return { count: 1, total_pages: 1, results: [known], categories: [], sources: [] }
  return []
}

const PAGES = [
  ['/', /official|documents/i],
  ['/documents', /official publications|documents/i],
  ['/topics/forex-and-trade', 'Paying for imports, keeping export earnings'],
  ['/new', 'Sources checked just now · 985 documents · 164 ready for questions'],
  [`/documents/${known.id}`, known.title],
  [`/documents/${unseen.id}`, unseen.title],
  ['/chat', 'What would you like to know?'],
  ['/chat?doc=1&docTitle=Banking%20Directive&q=Summarise%20this', 'Banking Directive'],
  ['/chat/7', 'Reserve Requirement Directive', { returning: true }],
  ['/auth', /sign in|email/i],
  ['/account', /sign in|email/i],
  ['/privacy', /privacy/i],
  ['/terms', /terms/i],
]

for (const [path, text, { returning = false } = {}] of PAGES) {
  test(`${path} renders with a clean console`, async ({ page, baseURL }) => {
    const problems = []
    page.on('pageerror', error => problems.push(error.message))
    page.on('console', message => { if (message.type() === 'error') problems.push(message.text()) })
    // Nothing leaves the machine: the API is faked, and web fonts come back empty.
    await page.route(url => url.origin !== baseURL, route => {
      const url = new URL(route.request().url())
      return url.port === '8000'
        ? route.fulfill({ json: respond(url.pathname) })
        : route.fulfill({ body: '', contentType: 'text/css' })
    })
    if (returning) {
      await page.addInitScript(user => localStorage.setItem('birr.session', JSON.stringify({
        access_token: 'x', refresh_token: 'x', expires_at: Date.now() + 3_600_000, user,
      })), guest)
    }
    await page.goto(path, { waitUntil: 'networkidle' })
    await expect(page.locator('#root').getByText(text).filter({ visible: true }).first()).toBeVisible()
    if (returning) await expect(page.locator('[data-question]').last()).toBeInViewport() // not scrolled past its answer
    expect(problems).toEqual([])
    // Long titles, links and tables wrap or scroll inside the page.
    const right = await page.evaluate(() => Math.max(document.documentElement.scrollWidth, ...[...document.querySelectorAll('main')].map(main => main.getBoundingClientRect().right)))
    expect(right).toBeLessThanOrEqual(page.viewportSize().width)
  })
}
