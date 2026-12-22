// Serves dist/ the way Vercel does: clean URLs, then the rewrites in
// vercel.json. `vite preview` ignores both.
import { createReadStream, existsSync, readFileSync, statSync } from 'node:fs'
import { createServer } from 'node:http'
import { extname, join, normalize } from 'node:path'

const dist = join(import.meta.dirname, '../dist')
const { rewrites } = JSON.parse(readFileSync(join(import.meta.dirname, '../vercel.json'), 'utf8'))
const rules = rewrites.map(({ source, destination }) => [
  new RegExp(`^${source.replace(/:\w+/g, '[^/]+')}$`),
  destination,
])
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' }

function find(path) {
  const file = join(dist, normalize(path))
  return [file, `${file}.html`, join(file, 'index.html')].find(f => existsSync(f) && statSync(f).isFile())
}

createServer((req, res) => {
  const path = decodeURIComponent(new URL(req.url, 'http://localhost').pathname)
  const file = find(path) ?? find(rules.find(([pattern]) => pattern.test(path))?.[1] ?? '/404')
  res.writeHead(200, { 'Content-Type': TYPES[extname(file)] ?? 'application/octet-stream' })
  createReadStream(file).pipe(res)
}).listen(Number(process.env.PORT))
