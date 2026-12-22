import { topics } from './topics.js'

/*
  What each page shows of the library before the API answers. This runs while the
  site is built (see libraryParts in vite.library.js), and a page imports only its
  own part, as `library:<name>`. The whole list is larger than any page's code.
*/

/**
 * @typedef {object} LibraryDocument What generate-doc-snapshot.mjs keeps of a document.
 * @property {number} id
 * @property {string} title
 * @property {string} summary
 * @property {string} category
 * @property {string | null} publication_date
 * @property {number | null} upload_year
 * @property {string} file_type
 * @property {string} source_url
 * @property {string} source_page
 * @property {string} source_host
 * @property {string} source_name
 * @property {string} source_slug
 * @property {string} status "draft", or "replaced" or "amended" by a later law
 * @property {boolean} embedded the chat can search it
 * @property {string | null} created_at
 */

const LIBRARY_PAGE = 24
const NEWEST = 48
const NEWEST_ON_TOPIC = 5
const RELATED = 3

/** First pages of these files, for the drawing on the landing page. */
const COVERS = {
  'https://nbe.gov.et/wp-content/uploads/2026/04/Draft-Insurance-Proclamation-.pdf': '/images/publications/draft-insurance.webp',
  'https://nbe.gov.et/wp-content/uploads/2026/03/DIRECTIVE-NO.-SIB-62-2026-LICENSING-OF-INSURANCE-BROKER-.pdf': '/images/publications/insurance-broker.webp',
  'https://nbe.gov.et/wp-content/uploads/2026/03/DIRECTIVE-NO.-SIB-63-2026-REQUIREMENTS-FOR-PERSONS-WITH-SIGNIFICANT-INFLUENCE-IN-AN-INSURANCE-COMPANY-.pdf': '/images/publications/significant-influence.webp',
}

const later = field => (a, b) => String(b[field] || '').localeCompare(String(a[field] || ''))

/** Newest first, like the API: by publication date, then by when the library found them. */
const byNewest = (a, b) => later('publication_date')(a, b) || later('created_at')(a, b)

/** @returns {Record<string, number>} how often each value occurs, in alphabetical order */
function countBy(documents, field) {
  const counts = new Map()
  for (const { [field]: value } of documents) if (value) counts.set(value, (counts.get(value) || 0) + 1)
  return Object.fromEntries([...counts].sort(([a], [b]) => (a < b ? -1 : 1)))
}

const only = (...fields) => document => Object.fromEntries(fields.map(field => [field, document[field]]))

function landingPart(newest) {
  const years = newest.map(({ upload_year }) => upload_year).filter(Boolean)
  const covered = Object.keys(COVERS).flatMap(url => newest.filter(({ source_url }) => source_url === url))
  return {
    stats: {
      documents: newest.length,
      directives: newest.filter(({ category }) => category === 'Directives').length,
      categories: Object.keys(countBy(newest, 'category')).length,
      yearsCovered: years.length ? Math.max(...years) - Math.min(...years) + 1 : 0,
    },
    recent: newest.slice(0, 4).map(only('id', 'title', 'category', 'publication_date')),
    // The three with a cover, or else the newest.
    featured: [...new Set([...covered, ...newest])].slice(0, 3)
      .map(({ id, title, category, source_url }) => ({ id, title, category, cover: COVERS[source_url] })),
  }
}

/** The answer of /api/documents/ and /api/documents/categories/ without any filter. */
function libraryPart(newest) {
  const category_counts = countBy(newest, 'category')
  const sources = Object.entries(countBy(newest, 'source_slug')).map(([slug, count]) => ({
    slug, count, name: newest.find(({ source_slug }) => source_slug === slug).source_name,
  }))
  return {
    documents: {
      results: newest.slice(0, LIBRARY_PAGE).map(only(
        'id', 'title', 'category', 'publication_date', 'upload_year', 'file_type', 'status', 'source_url', 'source_name',
      )),
      count: newest.length,
      total_pages: Math.max(1, Math.ceil(newest.length / LIBRARY_PAGE)),
      categories: Object.keys(category_counts),
      category_counts,
      sources,
    },
    groups: sources.map(({ slug, name }) => ({
      slug,
      name,
      categories: Object.entries(countBy(newest.filter(({ source_slug }) => source_slug === slug), 'category'))
        .map(([category, count]) => ({ name: category, count })),
    })),
  }
}

/** Some files are published twice, once with the date added to the title. */
const isSameDocument = (a, b) => a.title.startsWith(b.title) || b.title.startsWith(a.title)

function topicPart(topic, newest) {
  const start = topic.documents.flatMap(entry => {
    const document = newest.find(({ id }) => id === entry.id)
    return document ? [{ ...entry, document }] : []
  })
  // "Newest" goes back to the year before the library's latest document.
  const since = String(Number(newest[0]?.publication_date?.slice(0, 4) || 0) - 1)
  const recent = []
  for (const document of newest) {
    if (document.publication_date < since || document.status === 'replaced' || !topic.includes(document)) continue
    const shown = [...start.map(entry => entry.document), ...recent]
    if (!shown.some(other => isSameDocument(document, other))) recent.push(document)
  }
  return {
    start: start.map(({ id, name, what, question, document }) => ({
      id, name, what,
      question: document.embedded ? question : undefined,
      source_name: document.source_name,
      replaced: document.status === 'replaced',
    })),
    newest: recent.slice(0, NEWEST_ON_TOPIC).map(only('id', 'title', 'source_name', 'publication_date')),
  }
}

/** The newest others of the same kind from the same institution. */
function relatedTo(document, newest) {
  return newest
    .filter(other => other !== document && other.category === document.category && other.source_slug === document.source_slug)
    .slice(0, RELATED)
    .map(only('id', 'title', 'publication_date', 'upload_year'))
}

/** @param {LibraryDocument[]} documents */
export function pageParts(documents) {
  const newest = [...documents].sort(byNewest)
  return {
    landing: landingPart(newest),
    library: libraryPart(newest),
    newest: newest.slice(0, NEWEST).map(only('id', 'title', 'category', 'publication_date', 'source_name', 'created_at')),
    topics: Object.fromEntries(topics.map(topic => [topic.slug, topicPart(topic, newest)])),
    // Every document page. Only the build reads it: the page's HTML carries its own entry.
    documents: Object.fromEntries(newest.map(document => [document.id, { document, related: relatedTo(document, newest) }])),
  }
}
