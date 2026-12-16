/**
 * Playwright (T11b) : Chromium seul, hors de `make check` (aucun navigateur en CI).
 * - projet `e2e` (`make e2e`) : parcours dans un vrai navigateur, API simulée ;
 * - projet `captures` (`make screenshots`) : PNG des pages dans `screenshots/`, que l'agent lit.
 * L'API n'est jamais lancée : `e2e/mockApi.ts` répond à sa place (`page.route`).
 */
import { defineConfig, devices } from '@playwright/test'
import { E2E_PORT as port, MOCK_API_URL } from './e2e/env'

export default defineConfig({
  testDir: './e2e',
  // Vidéo synthétique fabriquée avant les tests, jamais commitée (T12).
  globalSetup: './e2e/globalSetup.ts',
  outputDir: './test-results',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: true,
  reporter: 'list',
  use: {
    ...devices['Desktop Chrome'],
    baseURL: `http://localhost:${port}`,
    locale: 'fr-FR',
    timezoneId: 'Europe/Paris',
    contextOptions: { reducedMotion: 'reduce' },
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'e2e', testMatch: /.*\.e2e\.ts$/ },
    { name: 'captures', testMatch: /.*\.capture\.ts$/ },
  ],
  webServer: {
    command: `npx vite --port ${port} --strictPort`,
    url: `http://localhost:${port}`,
    reuseExistingServer: false,
    timeout: 60_000,
    env: { VITE_API_URL: MOCK_API_URL },
  },
})
