import { readFileSync } from 'node:fs'
import { pageParts } from './src/data/pageParts.js'

const SNAPSHOT = new URL('./src/data/documents.generated.json', import.meta.url)

/** `import landing from 'library:landing'` ships only what that page shows of the library. */
export function libraryParts() {
  let parts
  return {
    name: 'library-parts',
    resolveId: id => (id.startsWith('library:') ? `\0${id}` : undefined),
    load(id) {
      if (!id.startsWith('\0library:')) return undefined
      parts ??= pageParts(JSON.parse(readFileSync(SNAPSHOT, 'utf8')))
      return `export default ${JSON.stringify(parts[id.slice('\0library:'.length)])}`
    },
  }
}
