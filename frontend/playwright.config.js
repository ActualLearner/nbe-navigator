import { createHash } from 'node:crypto'
import { defineConfig } from '@playwright/test'

// Smoke test of the production build; run it with `scripts/check smoke`.
// The port follows the directory, so several worktrees can run at once.
const hash = createHash('sha256').update(import.meta.dirname).digest()
const PORT = 20_000 + (hash.readUInt16BE() % 10_000)

export default defineConfig({
  testDir: 'smoke',
  fullyParallel: true,
  workers: 4,
  timeout: 20_000,
  forbidOnly: Boolean(process.env.CI),
  reporter: 'list',
  outputDir: 'node_modules/.cache/playwright',
  use: {
    baseURL: `http://localhost:${PORT}`,
    channel: 'chrome', // the installed browser, on laptops and CI runners alike
    trace: 'off',
  },
  projects: [
    { name: 'desktop', use: { viewport: { width: 1280, height: 800 } } },
    { name: 'phone', use: { viewport: { width: 390, height: 844 } } },
  ],
  webServer: {
    command: 'node smoke/serve.mjs',
    env: { PORT: String(PORT) },
    port: PORT,
    reuseExistingServer: false,
  },
})
