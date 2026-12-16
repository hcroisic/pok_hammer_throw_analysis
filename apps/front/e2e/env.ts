/** Réglages communs à `playwright.config.ts` et aux tests (T11b). */

/** API fictive sur un port fermé : une requête non simulée échoue vite et se voit. */
export const MOCK_API_URL = 'http://127.0.0.1:59999'

/** Port du serveur Vite des tests : jamais 5173 ni 8000, que `make dev` peut occuper. */
export const E2E_PORT = Number(process.env.E2E_PORT ?? 5188)
