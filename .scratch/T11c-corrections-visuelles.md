# T11c — Corrections visuelles de T11 (sprint 2)
- Mode : PRODUIRE (front, hors pipeline).
- Départ :
  - T11 (page de résultats) et T11b (Playwright, `ui-reviewer`) sont commités (`040bfc4`) ;
  - la première relecture `ui-reviewer` de T11 est consignée dans
    `.scratch/T11b-captures-playwright-ui-reviewer.md` : 3 constats hauts et 4 moyens sont marqués
    « tout de suite ».
- But : corriger ces 7 constats avant T12, pour que l'entraîneuse lise le tableau, les motifs de
  faible confiance et les courbes **sur son téléphone**, et sache quoi faire après un échec.
- Budget : 1 h (ligne « 11c » du §10 du cadrage, entre 11b et 12).

## Action, constat par constat

Chaque correction commence par un test rouge : Vitest avec `renderHtml` quand le HTML suffit,
Playwright quand le défaut ne se voit que dans un navigateur (mise en page, défilement, styles
calculés). Les tests Playwright sont regroupés dans `apps/front/e2e/lisibilite.e2e.ts`.

| Constat | Correctif | Test rouge d'abord |
| --- | --- | --- |
| **H1.** Motifs de faible confiance hors champ (« Confiance » en 9e colonne, pas de retour à la ligne). | « Confiance » en 2e colonne. `whiteSpace="normal"` sur les en-têtes et sur les motifs, largeur minimale de la cellule (`minW`), car `Table.ScrollArea` impose `nowrap`. | Vitest (`TurnTable.test.tsx`) : « Confiance » est le 2e en-tête. Playwright, à 1280 et 390 px : le texte des motifs du tour 1 tient dans la zone visible du tableau, sans défilement. |
| **H2.** Courbes illisibles à 390 px (viewBox fixe de 800 : texte à 4,9 px). | viewBox à la largeur réelle, mesurée par `ResizeObserver` (sans dépendance) : 1 unité = 1 px. Repli à 800 sans mesure (rendu serveur des tests). Texte des axes et des bandes à 12 px. Nombre de graduations du temps selon la largeur. | Vitest (`chart.test.ts`) : `xTickCount(largeur)`, environ une graduation pour 80 px, entre 2 et 8. Playwright, à 390 px : viewBox égale à la largeur affichée (± 1 px), libellés d'axe d'au moins 12 px de haut à l'écran, graduations du temps sans chevauchement. |
| **H3.** Tableau : 3 colonnes sur 9 visibles à 390 px. | 1re colonne (« Tour ») collante : `position="sticky"`, `left="0"`, fond opaque, filet à droite (`box-shadow`, car les bordures de `border-collapse` ne suivent pas une cellule collante). La ligne porte son fond (normal, survol, sélection) et la cellule collante en hérite. | Playwright, à 390 px : tableau défilé à fond vers la droite, le bouton « Tour 1 » reste dans la zone visible et n'est recouvert par rien (`elementFromPoint`). |
| **M1.** Une image interpolée isolée (1 unité de large) ressemble à un trait de point bas. | Zone hachurée d'au moins 6 px, centrée sur l'image. Case de légende « interpolé » remplie avec le même motif de hachures. Point bas plus marqué : trait de 1,5 px, tirets de 5 et 3. | Vitest (`MetricChart.test.tsx`) : une image interpolée isolée dans une série dense donne une zone d'au moins 6 de large ; la case de légende est remplie par un motif (`url(#…)`). Le trait du point bas (CSS) se vérifie sur les captures. |
| **M2.** `fg.error` à 3,76:1 (rouge 500 sur blanc). | `src/theme.ts` : `createSystem(defaultConfig, …)` avec `fg.error` = `red.700` en clair (8,37:1) et `red.400` en sombre (inchangé). Utilisé par `main.tsx` et par `renderHtml`. | Vitest (`theme.test.ts`) : contraste de `fg.error` sur `bg`, en clair, calculé depuis les jetons du système (au moins 4,5:1). |
| **M3.** « Échec » montre un message brut, sans suite à donner. | Consigne fixe dans le bandeau : « L'analyse n'a pas abouti. Déposez de nouveau la vidéo ; si l'échec se répète, vérifiez qu'elle s'ouvre (MP4 ou MOV) ou essayez-en une autre. » Puis, en petit et en gris : « Détail : » suivi du message de l'API. | Vitest (`StatusBanner.test.tsx`) : en `failed`, la consigne est là, et le message de l'API est précédé de « Détail : ». |
| **M4.** Le lien « Analyser un autre lancer » ne se distingue pas du texte. | `Button asChild` autour du `RouterLink` : il reste un lien (`<a href="/">`), avec l'allure d'un bouton. Il est `outline` sous les résultats et `solid` quand c'est la seule suite possible (échec, erreur, introuvable). Même correctif pour « Analyser un lancer » de `NotFoundPage`, qui a le même défaut. | Playwright, pages `done` et `failed` : le lien a un soulignement, une bordure ou un fond (style calculé). |

## Fichiers touchés

- Front :
  - `src/components/TurnTable.tsx` et son test (H1, H3) ;
  - `src/lib/format.ts` et son test (H1 : motifs regroupés, ajouté après relecture) ;
  - `src/components/MetricChart.tsx` et son test (H2, M1) ;
  - `src/lib/chart.ts` et son test (H2 : `xTickCount`) ;
  - `src/index.css` (H2 : texte à 12 px ; M1 : point bas, case hachurée) ;
  - `src/theme.ts` et `src/theme.test.ts` (M2), nouveaux ;
  - `src/main.tsx` et `src/test/render.tsx` (M2 : même système partout) ;
  - `src/components/StatusBanner.tsx` et son test (M3) ;
  - `src/pages/AnalysisPage.tsx` et `src/pages/NotFoundPage.tsx` (M4) ;
  - `e2e/lisibilite.e2e.ts`, nouveau (H1, H2, H3, M4) ;
  - `apps/front/AGENTS.md` : une ligne sur `src/theme.ts`.
- Docs :
  - cette fiche ;
  - cadrage §10 : ligne 11c, et total de 21 à 22 h ;
  - fiche T11b : renvoi vers T11c sous les constats.

## Hors périmètre

- M5, M6 et B1 à B12 : T12 ou passe design, comme prévu dans la fiche T11b.
- Tableau transposé (une ligne par indicateur) sur téléphone : passe design.
- Survol de ligne trompeur (B11) : le survol est seulement conservé tel quel, y compris sur la
  colonne collante.
- Thème sombre : `fg.error` sombre reste celui de Chakra.
- Nouvelle capture : les 20 existantes suffisent. `ancienne-analyse-390` défile déjà le tableau
  vers la droite, et montre donc la colonne collante.

## Cas d'échec et risques

- **Pas de `ResizeObserver`** (rendu serveur des tests Vitest) : largeur de repli de 800, donc
  rendu identique à aujourd'hui dans les tests existants.
- **Premier rendu avant la mesure** : la mesure se fait dans `useLayoutEffect`, avant que le
  navigateur peigne, donc pas de saut visible.
- **Courbe sans données qui en reçoit ensuite** (bouton « Toute la vidéo ») : la mesure suit le
  nœud par une ref de rappel, pas par un effet lancé une seule fois.
- **Fond de la cellule collante** : un fond transparent laisserait voir les colonnes qui défilent
  dessous. La ligne a donc toujours un fond, et la cellule en hérite.

## Vérification

- `make check` : vert, et toujours sans navigateur.
- `make e2e` : les 4 tests existants et ceux de `lisibilite.e2e.ts`.
- `make screenshots` : je regarde au moins `done-1280`, `done-390` et `failed-390`.
- Relecture `code-reviewer` du diff, puis `ui-reviewer` sur les nouvelles captures.
- Un seul commit : `fix(front): corrections visuelles de la relecture ui-reviewer (T11c)`.

- Statut : plan validé par l'étudiant (2026-12-16), avec les 4 décisions : budget de 1 h (total
  de 22 h), `NotFoundPage` comprise dans M4, texte de la consigne M3, travail dans un worktree
  puis avance rapide de `hcroisic/sprint2`. Fait le 2026-12-16.

## Réalisation

- **H1, H3** (`TurnTable.tsx`, `format.ts`) :
  - ordre des colonnes : Tour, Confiance, **Avance du pied droit**, Durée… L'avance passe devant
    la durée, comme dans l'ordre de l'entraîneuse (cadrage §6), pour rester visible sur
    téléphone ;
  - en-têtes et cellule « Confiance » en `whiteSpace="normal"`, cellule à `minW="36"` (144 px) ;
  - en-têtes hors champ (4e colonne et suivantes) à `minW="28"` : ils passent sur 2 lignes au
    lieu de 5 ;
  - « (imprécis) » (R9) sur une 2e ligne de la cellule de l'avance ;
  - motifs identiques regroupés par `lowConfidenceText` : « vitesse et rayon : moins de 80 %
    d'images fiables », au lieu du même motif écrit deux fois ; un motif inconnu donne « <motif> :
    peu fiable » au lieu de faire tomber la page ;
  - 1re colonne collante (`STICKY`, filet `inset -1px 0 0 {colors.border}`). Les lignes portent
    toujours leur fond : `bg`, `bg.emphasized` si sélectionnée, survol recopié de la recette
    Chakra, que les propriétés de style écrasent. La cellule collante le reprend avec
    `bg="inherit"`.
- **H2** (`MetricChart.tsx`, `chart.ts`, `index.css`) :
  - hook local `useWidth` : ref de rappel, `ResizeObserver` et `useLayoutEffect`, avec un repli
    à 800 ;
  - viewBox `0 0 <largeur> <hauteur>`, 1 unité = 1 px ;
  - hauteur = max(150, largeur × 150 / 800), donc 150 px sur téléphone et 204 px à 1280,
    comme en T11 ;
  - `xTickCount(plotW)` pour l'axe des temps : 3 intervalles à 390 px, 8 à 1280 px ;
  - texte des axes et des bandes à 12 px. À 1280 px, il passe d'environ 15 px (11 × 1,36) à
    12 px.
- **M1** :
  - zone hachurée d'au moins 6 px, centrée sur l'image (`HATCH_MIN_WIDTH`) ;
  - motif `HatchPattern` commun à la courbe et à la case de légende, qui a son propre motif.
    L'ancienne case, en tirets, est supprimée avec sa classe `.viz-hatch-swatch` ;
  - hachures à 2 px, en `#707070` ;
  - point bas à 1,5 px, tirets de 5 et 3, `shape-rendering: crispEdges` ;
  - libellés de tour dessinés juste après les hachures, avec un liseré de la couleur des
    bandes : ils ne sont pas barrés par les hachures et ne coupent pas la courbe.
- **M2** : `src/theme.ts`. `main.tsx` et `renderHtml` utilisent `system` au lieu de
  `defaultSystem`.
- **M3** (`StatusBanner.tsx`) : la consigne est dans `HINTS.failed`, et « Détail : … » en
  `textStyle="xs"` et `fg.muted`, seulement si l'API donne un message. « Erreur inconnue »
  disparaît : la consigne suffit.
- **M4** : `NewAnalysisLink` (`Button asChild`, `RouterLink`) dans `AnalysisPage` :
  - en `outline` sous les résultats, avec une bordure `fg.muted` (7,7:1) ;
  - en `solid` pour l'erreur et l'introuvable ;
  - « Déposer de nouveau la vidéo » en `solid` après un échec, dans les mots de la consigne ;
  - dans `NotFoundPage` : `Button asChild` plein.
- **Hors plan, mais nécessaire** : dans `e2e/screens.capture.ts`, `getByText('Échec')` devient
  exact. Playwright ignore la casse, et la consigne contient « l'échec se répète » : sans cela,
  la capture `failed` échouait (deux éléments trouvés).

## Relectures (2026-12-16)

- **Première passe**, sur le diff des 7 correctifs :
  - `code-reviewer` : rien de haut ;
  - `ui-reviewer` : 6 constats sur 7 corrigés, M4 partiel.
- **Deuxième passe** :
  - `code-reviewer` : rien de haut ni de moyen, le diff peut être commité ;
  - `ui-reviewer` : les 7 constats sont **corrigés**, sans rien de haut ni de moyen.
  - Les constats bas des deux passes ont été traités, sauf ceux reportés ci-dessous.

Ce qui a été traité dans T11c, chaque fois avec un test rouge d'abord ou une preuve par mutation :

| Relecteur | Constat | Traitement |
| --- | --- | --- |
| `ui-reviewer`, moyenne | À 390 px, l'avance du pied droit (indicateur n° 1) sortait de l'écran, et les lignes faisaient 122 px. | Avance en 3e colonne, motifs regroupés, `minW="36"`. e2e : « 221 ms ± 4 ms » visible sans défiler (rouge avant). |
| `code-reviewer`, moyenne | Le test H1 ne vérifiait que les en-têtes. | Le test Vitest vérifie aussi les 4 premières cellules du tour 1. Mutation (cellule « Confiance » en dernier) : rouge. |
| `code-reviewer`, moyenne | Fond opaque de la colonne collante non testé. | e2e H3 : fond opaque de la cellule après défilement et au survol, et de l'en-tête. Mutation (sans `bg="inherit"`) : rouge. |
| `code-reviewer`, basse | Courbes de 204 à 150 px de haut sur bureau. | Hauteur max(150, largeur × 150 / 800). e2e : au moins 200 px à 1280 (rouge avant : 150). |
| `ui-reviewer`, basse | Bordure du bouton `outline` à 1,27:1 (M4 partiel). | `borderColor="fg.muted"`. e2e M4 : bordure ou fond à 3:1 au moins (rouge avant). |
| `ui-reviewer`, basse | Bouton « Analyser un autre lancer » contraire à la consigne d'échec. | « Déposer de nouveau la vidéo » en échec (e2e rouge avant). |
| `ui-reviewer`, basse | Libellés T1 à T3 barrés par les hachures à 390 px. | Libellés en dernier, avec un liseré (Vitest rouge avant). |
| `ui-reviewer`, basse | Hachures (2,47:1) et point bas (2,98:1) affaiblis par le lissage. | Hachures à 2 px, point bas net (`crispEdges`). Vérifié sur les captures. |
| `ui-reviewer`, basse | `var(--chakra-colors-border)` écrit en dur. | Référence de jeton `{colors.border}`. |
| `code-reviewer`, basse | M4 non testé sur la page introuvable ni sur l'analyse introuvable. | e2e M4 sur 4 pages au lieu de 2. |
| `code-reviewer`, basse | Sélecteurs fragiles. | `exact: true` sur « Tour 1 », tableau trouvé par `getByRole('table')`. |
| `code-reviewer`, basse | Centrage de la zone hachurée non testé. | Vitest : centre à 420 (x(0,5 s)). |
| `code-reviewer`, basse | M2 vérifié seulement sur le jeton. | e2e : erreur de champ en `rgb(153, 25, 25)`. Mutation (`defaultSystem` dans `main.tsx`) : rouge, `rgb(239, 68, 68)`. |
| `code-reviewer`, 2e passe, basse | Un motif inconnu ferait tomber la page (régression du regroupement). | Repli « <motif> : peu fiable ». Vitest rouge avant (`TypeError`). |
| `code-reviewer`, 2e passe, basse | Le liseré des libellés pouvait couper la courbe (faux trou, R2). | Libellés juste après les hachures, sous la courbe. Vitest rouge avant. |
| `code-reviewer`, 2e passe, basse | « (imprécis) » (R9) coupé à 390 px sous 120 i/s. | Sur une 2e ligne. e2e à 60 i/s, rouge avant. |
| `ui-reviewer`, 2e passe, basse | En-tête du tableau de 117 px à 390 px. | `minW="28"` sur les en-têtes hors champ. e2e : en-tête de 90 px au plus (rouge avant : 116,5). |
| `ui-reviewer`, 2e passe, basse | Hachures à 2,91:1 sur la bande sélectionnée, une fois lissées. | `--viz-hatch` en `#707070` (4,06:1 déclaré sur la bande sélectionnée). |

**Reporté à la passe design** :
- **Surface des hachures sur téléphone** : dans la fenêtre du pied droit, 5,6 % des images sont
  interpolées, mais les hachures couvrent 14,6 % de la largeur à 390 px. Une image y fait
  0,37 px, et les 6 px minimum en représentent donc 16. C'est le prix de M1.
- **Lignes de 102 px** quand le tableau est défilé à 390 px : à traiter avec la version
  transposée.
- **Anneau de focus des courbes qui mord sur le texte au-dessus** (`outline-offset`) : défaut
  présent depuis T11, à traiter avec B1 (contraste de l'anneau).

## Vérifications (2026-12-16)

- **Tests rouges d'abord**, vus échouer avant chaque correctif, pour la raison attendue :

  | Test | Échec avant correctif |
  | --- | --- |
  | `TurnTable` : ordre des colonnes | `['Tour', 'Durée (s)']`, puis `['Tour', 'Confiance', 'Durée (s)', …]` |
  | `format` : motifs regroupés | « vitesse : … ; rayon : … » |
  | `chart` : `xTickCount` | fonction absente |
  | `MetricChart` : zone de 6 px | largeur 3,07 |
  | `MetricChart` : case hachurée | aucune case remplie par un motif |
  | `MetricChart` : libellés au-dessus | libellés avant les hachures, puis après la courbe |
  | `format` : motif inconnu | `TypeError: undefined is not iterable` |
  | `theme` : contraste | module absent ; puis, par mutation (`red.500` remis), 3,76:1 < 4,5 |
  | `StatusBanner` (2 tests) | « Échec aucune image lisible… », sans consigne ; « Erreur inconnue » |
  | e2e H1, motifs à 1280 px | motifs jusqu'à x = 1764 px, zone visible jusqu'à 1184 px |
  | e2e H1, motifs à 390 px | x = 1684 px pour 374 px |
  | e2e H1, avance à 390 px | cellule coupée au bord |
  | e2e H1, « (imprécis) » à 390 px, 60 i/s | cellule coupée au bord |
  | e2e H3, en-tête à 390 px | 116,5 px de haut, puis 96,5 px avec `minW="24"` |
  | e2e H2, téléphone | viewBox de 800 pour 358 px affichés (écart de 442) |
  | e2e H2, bureau | 150 px de haut au lieu de 200 au moins |
  | e2e H3 | « Tour 1 » à x = −1294 px après défilement |
  | e2e M4 (`done`, `failed`) | ni soulignement, ni bordure, ni fond ; puis bordure à 1,27:1 ; libellé absent |

- **`make check`** : vert (ruff, oxlint, mypy, tsc, 407 tests pytest, 78 Vitest), lancé avec
  `PLAYWRIGHT_BROWSERS_PATH` sur un dossier vide, donc sans navigateur.
- **`make e2e`** : 17 tests verts (4 anciens et 13 dans `lisibilite.e2e.ts`).
  `lisibilite.e2e.ts` a aussi été vu vert avec `--repeat-each=3`.
- **`make screenshots`** : 20 PNG. J'ai regardé moi-même `done-1280`, `done-390`, `failed-390` et
  `ancienne-analyse-390` :
  - 9 colonnes visibles à 1280 ;
  - à 390 : Tour, Confiance (motifs sur 3 lignes) et avance « 221 ms ± 4 ms » visibles sans
    défiler ; en-tête sur 2 lignes ;
  - colonne « Tour » fixe quand le tableau défile ;
  - courbes à 12 px, avec 3 graduations du temps à 390, et 204 px de haut à 1280 ;
  - libellés T1 à T3 lisibles au-dessus des hachures ;
  - consigne d'échec, « Détail » en petit, bouton plein « Déposer de nouveau la vidéo » ;
  - bouton bordé sous les résultats.
