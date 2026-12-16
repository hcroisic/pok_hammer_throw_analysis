# apps/front — interface

## Commandes (depuis la racine)

- Un test : `make test-one F=apps/front/src/lib/format.test.ts`
- Navigateur (T11b), hors de `make check` et de la CI :
  - `make e2e-setup` : une fois, installe Chromium (seul navigateur utilisé) ;
  - `make e2e` : tests de bout en bout ;
  - `make screenshots` : captures PNG dans `screenshots/` (ignoré par git).
- Un seul test Playwright : `cd apps/front && npx playwright test e2e/curseur.e2e.ts`.

## Conventions

- Stack du cours Web : React + TypeScript + Vite ; Chakra UI v3, React Router et TanStack Query
  s'ajoutent au sprint 2 avec la skill `add-dependency`.
- Les types (`Analysis`, `Kpis`, `Series`) suivent le contrat JSON de `docs/cadrage.md` (§ 7.2) ;
  ne pas en inventer les champs.
- Données descendues par props depuis la page ; seul état local : l'instant de lecture vidéo.
- Statut d'analyse interrogé avec `refetchInterval`, arrêté à `done` ou `failed`.
- Organisation (T11) : `src/api/` (types du contrat, client `fetch`, hooks TanStack Query),
  `src/lib/` (format des valeurs avec unités, géométrie pure des courbes), `src/components/`,
  `src/pages/` (une page par route), `src/test/` (rendu HTML et données d'exemple).
- Courbes en SVG écrit à la main (pas de bibliothèque de graphiques) ; couleurs dans
  `src/index.css` (variables `--series-1`, `--viz-*`), statut jamais par la couleur seule.
  La viewBox suit la largeur affichée (`ResizeObserver`) : 1 unité = 1 px, texte à 12 px (T11c).
- Thème Chakra : `src/theme.ts` (`createSystem`), partagé par `main.tsx` et `renderHtml` ;
  seul écart avec `defaultSystem` : `fg.error` en `red.700` (contraste, T11c).
- Tests : Vitest, fichier `X.test.ts(x)` à côté du module. Composants rendus avec
  `renderHtml` (`src/test/render.tsx`, `react-dom/server`) : ni jsdom ni Testing Library.
- Playwright (`e2e/`, `playwright.config.ts`) :
  - Chromium seul, API simulée par `page.route` (`e2e/mockApi.ts`) : aucun test ne lance l'API ;
  - fichiers `*.e2e.ts` (projet `e2e`) et `*.capture.ts` (projet `captures`) ;
  - Vitest ne lit que `src/**/*.test.ts(x)` ; `tsc -b` type `e2e/` (`tsconfig.e2e.json`) sans
    navigateur, si bien que `make check` n'en demande jamais ;
  - fixtures (`e2e/fixtures/`) : des nombres seulement, jamais de vidéo ni d'image, et typées
    par `src/api/types.ts` ;
  - captures toujours avec `animations: 'disabled'` (PNG stables) ;
  - vidéo (T12) : `globalSetup` fabrique une WebM **synthétique** dans `e2e/.cache/` (ignoré par
    git), avec OpenCV de l'API (`apps/api/tests/synthetic_video.py`) : `make e2e` demande donc
    aussi `make setup`. Points synthétiques (`e2e/fixtures/syntheticLandmarks.ts`), chaque image
    porte son numéro en code-barres (relu par `video.e2e.ts`). Jamais de vraie vidéo.
- Vidéo et squelette (T12) : `src/lib/videoTime.ts` (temps du fichier ↔ image, par `fileFps`,
  jamais `captureFps`), `src/lib/skeleton.ts`, `src/components/VideoOverlay.tsx`.
- Lint : oxlint (pas ESLint) ; format : Prettier, sans point-virgule.
