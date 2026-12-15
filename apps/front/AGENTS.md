# apps/front — interface

## Commandes (depuis la racine)

- Un test : `make test-one F=apps/front/src/lib/format.test.ts`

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
- Tests : Vitest, fichier `X.test.ts(x)` à côté du module. Composants rendus avec
  `renderHtml` (`src/test/render.tsx`, `react-dom/server`) : ni jsdom ni Testing Library.
- Lint : oxlint (pas ESLint) ; format : Prettier, sans point-virgule.
