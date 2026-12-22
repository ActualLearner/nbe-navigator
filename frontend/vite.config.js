import path from 'node:path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { libraryParts } from './vite.library.js'


if (process.env.NODE_ENV === 'production') {
  // An unset or relative API URL makes every request hit the site's own
  // domain and 404, which no test notices. `vercel pull` returns secrets as
  // "[SENSITIVE]", so check the shape, not just presence.
  const apiUrl = process.env.VITE_API_URL || ''
  if (!/^https?:\/\/[^/]/.test(apiUrl)) {
    console.error(`VITE_API_URL must be an absolute http(s) URL for production builds; got ${apiUrl ? `"${apiUrl.slice(0, 12)}…"` : 'nothing'}.`)
    process.exit(1)
  }
}

export default defineConfig({
  plugins: [react(), libraryParts()],
  ssgOptions: {
    // index.html compares this with the address before the page is hydrated.
    onPageRendered: (route, html) => html.replace('<div id="root"', `<div id="root" data-path="${route}"`),
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          const normalizedId = id.replace(/\\/g, '/')
          if (
            normalizedId.includes('/node_modules/react/') ||
            normalizedId.includes('/node_modules/react-dom/') ||
            normalizedId.includes('/node_modules/react-router/') ||
            normalizedId.includes('/node_modules/react-router-dom/') ||
            normalizedId.includes('/node_modules/@remix-run/router/') ||
            normalizedId.includes('/node_modules/scheduler/')
          ) {
            return 'react-vendor'
          }
        },
      },
    },
  },
})
