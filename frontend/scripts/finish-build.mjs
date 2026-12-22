// The last step of `npm run build`.
import { copyFileSync, readdirSync, rmSync } from 'node:fs'

// Served for addresses without a page of their own.
copyFileSync('dist/index.html', 'dist/404.html')

// Copies of the data that is already in each page's HTML; no page asks for them (main.jsx).
for (const name of readdirSync('dist')) {
  if (name.startsWith('static-loader-data')) rmSync(`dist/${name}`, { recursive: true })
}
