# T12 — Vidéo avec squelette, poses du pied et points bas (sprint 2, S2)
- Mode : PRODUIRE (API hors pipeline, front). `src/hammer/pipeline/` ne change pas.
- Départ : `b27a8da` (T11c commité), worktree `hcroisic/t12` créé depuis `hcroisic/sprint2`.
- But (UC4, CA6) : l'entraîneuse revoit la vidéo avec le squelette, vérifie que la mesure suit
  l'athlète, et retrouve sur l'image la pose du pied droit et le point bas de chaque tour. La
  vidéo et les courbes partagent **un seul instant courant**.
- Budget : 1,5 h au cadrage (ligne 12 du §10). Estimation honnête avec l'outillage de test
  ci-dessous : **environ 3 h**. Coupes possibles en fin de fiche.

## 1. Conversion `currentTime` ↔ numéro d'image (R8)

Trois horloges, à ne jamais mélanger :

| Grandeur | Définition | Exemple : ralenti 240 i/s exporté à 30 i/s |
| --- | --- | --- |
| numéro d'image `i` | rang de l'image décodée (0, 1, 2…), le même pour OpenCV (API) et le navigateur | — |
| temps du fichier (`currentTime`, `mediaTime`) | `i / fileFps` : temps de lecture du fichier | image 240 → 8,0 s de lecture |
| temps d'analyse `t` | `i / captureFps` (R8) : temps réel du geste, celui de `series.t` | image 240 → 1,0 s réelle |

- **Lire** : le navigateur donne le temps du fichier de l'image affichée
  (`requestVideoFrameCallback`, `metadata.mediaTime`, qui vaut le début de l'image).
  - `i = round(mediaTime × fileFps)`, borné à `[0, frames − 1]` ;
  - puis `t = series.t[i]` (soit `i / captureFps`).
  - On ne passe **jamais** par `t = currentTime` : à 240/30, l'instant serait 8 fois trop grand.
- **Aller à l'image `i`** (depuis une courbe) : `currentTime = (i + 0,5) / fileFps`, le milieu de
  l'image, pour ne pas tomber sur la précédente à cause des arrondis du conteneur.
- **Exemple chiffré** (240/30) :
  - lecture à 1,000 s → image 30 → t = 30 / 240 = 0,125 s ;
  - tour 1 à t = 4,0917 s → image 982 → `currentTime` = 982,5 / 30 = 32,75 s.
- **Cadence du fichier** : `video.fileFps` de `GET /analyses/{id}` (OpenCV). `fileFps` absent
  (`null`) : pas de squelette, message.
- **Mesure sur les vraies vidéos locales** (OpenCV, horodatage de chaque image, 2026-12-16) :

  | Vidéo | `fileFps` | Écart max entre l'horodatage réel et `i / fileFps` |
  | --- | --- | --- |
  | `reference-01` | 29,947 (une image de 60 ms au lieu de 33) | 0,79 image |
  | Pixel 7 déc. | 29,960 | 0,11 image |
  | Hindelang | 29,970 | 0 |
  | Tokyo 2020 | 25 | 0 |

  - Le modèle « cadence constante » tient donc CA6 (au plus 1 image de décalage), mais
    `reference-01` en consomme l'essentiel.
  - Plus robuste, et non proposé dans T12 : écrire l'horodatage de chaque image dans
    `landmarks.json` et chercher l'image par dichotomie. Cela demande une passe de lecture de
    plus dans `hammer.analysis` et une nouvelle analyse des vidéos.
- **Le squelette dessine l'image réellement affichée** (celle de `requestVideoFrameCallback`),
  pas l'image demandée : il ne peut pas être en avance sur la vidéo pendant un saut.

## 2. Couleur des points interpolés (CA6 et R1)

- CA6 dit « en orange ». La skill dataviz réserve les couleurs de statut aux statuts, avec une
  icône et un libellé, jamais la couleur seule. Or « interpolé » est bien un **statut du point**
  (estimé, à prendre avec prudence), et non une série.
- **Proposition** :
  - mesuré : trait plein **blanc**, points pleins ;
  - interpolé : trait **en tirets orange**, point **creux** orange ;
  - les deux avec un liseré sombre, pour rester lisibles sur n'importe quel fond (filet, herbe,
    ciel) ;
  - non fiable (`null`, R2) : ni point ni segment ;
  - légende sous la vidéo : « ─ mesuré », « ╌ ○ interpolé (estimé) », « segment absent : point
    non fiable ».
- **Cohérence à l'écran (R1)** : partout, « interpolé » se dit par un **motif** (hachures sur les
  courbes, tirets sur le squelette) et par le **mot** « interpolé ». L'orange s'y ajoute sur la
  vidéo comme couleur de statut « prudence », celle du badge « ⚠ Faible confiance ». Il ne sert
  jamais à une série.
- Les courbes gardent leurs hachures grises (T11c) : une grande zone orange écraserait la série
  et se confondrait avec le badge. Les passer en orange est une question pour la passe design.
- **Pied droit** (celui des mesures) : points en **carrés** au lieu de ronds (cheville, talon,
  pointe), et « ■ pied droit » dans la légende. C'est une forme, pas une couleur. L'entraîneuse
  voit ainsi tout de suite une inversion gauche/droite.

## 3. Tester et capturer sans vidéo réelle (à valider)

- **Principe** : une **vidéo synthétique fabriquée au lancement des tests**, jamais commitée,
  et des points synthétiques (aucun athlète, même en nombres).
- **Points** (`e2e/fixtures/syntheticLandmarks.ts`, typés par `Landmarks`) :
  - un bonhomme qui tourne, image par image, sur les 1661 images de `reference-01` (240 i/s), si
    bien que les séries et les tours existants restent valables ;
  - des points interpolés (poignet et coude gauches quand le bras passe derrière le corps) ;
  - un trou de plus de 100 ms (poignet gauche à `null`), pour R2.
- **Vidéo** (`apps/api/tests/synthetic_video.py`, à côté de `synthetic_mp4.py`, donc relu par
  ruff et mypy) :
  - lit ces points et écrit une WebM VP8 de 480 × 270 à 29,947 i/s (la `fileFps` de la fixture),
    avec OpenCV, déjà installé (aucune dépendance nouvelle) ;
  - sur chaque image : le bonhomme en gris épais (« l'athlète ») et le **numéro d'image**, en
    chiffres et en code-barres de 11 cases noires ou blanches en haut de l'image.
- **Branchement** :
  - `globalSetup` de Playwright écrit les points en JSON, puis lance
    `uv run --project ../api python …` pour fabriquer la vidéo ;
  - les deux fichiers vont dans `apps/front/e2e/.cache/`, ignoré par git, Docker et Prettier ;
  - la vidéo n'est refaite que si les points changent.
- **API simulée** : `mockApi` sert `/landmarks` et `/video`, avec `Range` (206). L'essai du
  2026-12-16 le confirme : Chromium demande `bytes=0-`, lit la WebM et fournit
  `requestVideoFrameCallback` après chaque saut en pause.
- **Ce que les tests prouvent** :
  - l'image affichée par le navigateur porte bien le numéro attendu : code-barres lu sur une
    capture du lecteur ;
  - le squelette suit la lecture : pendant 2 s de lecture, à chaque image présentée, l'image
    dessinée ne diffère pas de plus de 1 de l'image affichée (CA6).
- **Captures** : le bonhomme gris et le squelette par-dessus. Le calage se voit à l'œil, sans
  personne filmée.
- **Contrôle local, non commité**, pour l'hypothèse « image `i` d'OpenCV = image `i` du
  navigateur » sur une vraie vidéo :
  - script jetable hors du dépôt, sur `data/videos/reference-01.mp4` (H.264, que le Chromium de
    Playwright lit) ;
  - pour 20 images tirées au hasard, l'image affichée après saut est comparée à l'image `i`
    d'OpenCV, par différence de pixels ;
  - aucune image n'est gardée : seul le résultat chiffré va dans cette fiche.
- **Prérequis nouveau pour `make e2e`** : l'environnement Python de l'API (`make setup`), pour
  OpenCV. `make check` reste sans navigateur ni vidéo.

## 4. Comportement : instant courant partagé (et M6)

L'instant (`frame`, un numéro d'image) remonte de `Charts` à `AnalysisPage`, comme prévu au
§7.4.

| Action | Effet |
| --- | --- |
| Lecture de la vidéo | à chaque image présentée, l'instant suit : curseur des 3 courbes et lecture des valeurs |
| Saut avec les contrôles natifs | l'instant suit l'image affichée |
| Courbe : souris (vidéo en pause), doigt posé ou glissé (M6), flèches | l'instant change, la vidéo se met en pause et saute à cette image |
| Courbe survolée **pendant la lecture** | ignoré : la vidéo mène (sinon le curseur clignote) |
| Doigt levé, souris sortie (M6) | l'instant **reste** : c'est l'image affichée par la vidéo |
| Échap sur une courbe | efface le curseur, comme en T11 ; la vidéo ne bouge pas |
| Ouverture de la page | vidéo placée au début de la fenêtre des tours (`focusDomain`), sans fixer d'instant |

- **M6 (consigne)** : « Lisez la vidéo, touchez ou survolez une courbe pour choisir un instant ;
  flèches du clavier : image par image. »
- **Sous la vidéo**, une rangée de 4 boutons : « ◀ Image », « Image ▶ », « ◀ Événement »,
  « Événement ▶ ». Les événements sont les points bas et les poses et levers du pied droit.
  - Sans ces boutons, aucun pas image par image au doigt : les contrôles natifs ne le font pas.
- **Étiquette d'événement** sur la vidéo, à moins de 50 ms réelles d'un événement : « Pose du
  pied droit (T2) · dans 3 images », « … · à cette image », « Point bas · il y a 2 images ».
  - À 240/30, 50 ms réelles font 12 images, soit 0,4 s de lecture : l'étiquette ne clignote pas.
  - Le décompte en images donne la précision de R9.
- **Mise en page** : un bloc collant en haut de la section « Vidéo et courbes » : la vidéo
  (hauteur au plus 40 % de l'écran), avec à côté (bureau) ou dessous (téléphone) la lecture des
  valeurs, les boutons et la légende. Les courbes défilent dessous et gardent toute la largeur
  (T11c : 204 px de haut à 1280).
- **Vidéo illisible** (HEVC d'iPhone sous Chrome ou Firefox, fichier abîmé) : message « Ce
  navigateur ne lit pas cette vidéo (format HEVC d'iPhone, par exemple). Les mesures restent
  valables ; essayez Safari, ou exportez la vidéo en H.264. » Les courbes marchent comme
  avant.
- **Sans `requestVideoFrameCallback`** (navigateurs d'avant 2024) : vidéo sans squelette, avec
  un message. Pas de repli approximatif sur `timeupdate` (4 fois par seconde, soit 7 images de
  retard à 30 i/s).

## 5. Action

- **API** (`hammer/api/main.py`) : `GET /analyses/{id}/video`.
  - `FileResponse` de Starlette, qui gère déjà `Range` : 206, `Content-Range`, et 416 si la
    plage est hors du fichier. Aucune dépendance.
  - Type MIME : `video/mp4` ou `video/quicktime` selon l'extension stockée.
  - Servie quel que soit le statut (la vidéo existe dès l'envoi, et elle est gardée après un
    échec). 404 si l'id est inconnu ou malformé, ou si le fichier manque.
  - Aucune logique de calcul.
- **Front** :
  - `src/api/types.ts` : `Landmarks` ;
  - `src/api/client.ts` : `getLandmarks`, `videoUrl` ;
  - `src/api/hooks.ts` : `useLandmarks` (une fois `done`, `staleTime: Infinity`) ;
  - `src/lib/videoTime.ts`, nouveau : `frameAtMediaTime`, `seekTime` (§1) ;
  - `src/lib/skeleton.ts`, nouveau : segments et points d'une image (indices MediaPipe), statut
    mesuré, interpolé ou absent, pied droit ; événements proches et leur décompte ;
  - `src/components/VideoOverlay.tsx`, nouveau : `<video>` et SVG superposé.
    - viewBox = `imageSize`, `preserveAspectRatio="xMidYMid meet"`, comme le `object-fit:
      contain` de la vidéo ;
    - `data-frame` porte l'image dessinée ;
    - légende, étiquette, boutons, messages d'erreur ;
  - `src/components/MetricChart.tsx` (M6) : `onPointerDown`, plus d'effacement à la sortie du
    pointeur, origine de l'action transmise (`hover`, `press`, `key`) ;
  - `src/components/CursorReadout.tsx` : consigne M6 ;
  - `src/pages/AnalysisPage.tsx` : instant partagé, section « Vidéo et courbes », bloc collant ;
  - `src/index.css` : couleurs du squelette (`--overlay-*`, valeurs claires et sombres).
- **Tests et outillage** :
  - `apps/api/tests/synthetic_video.py` ;
  - `apps/front/e2e/fixtures/syntheticLandmarks.ts` ;
  - `apps/front/e2e/globalSetup.ts` ;
  - `mockApi.ts` (`/landmarks`, `/video` avec `Range`) ;
  - `e2e/video.e2e.ts`, nouveau ;
  - `screens.capture.ts` ;
  - `playwright.config.ts` ;
  - `.gitignore`, `.dockerignore`, `.prettierignore` (`e2e/.cache/`).
- **Docs** :
  - cette fiche ;
  - cadrage : §10 ligne 12, précisions T12 sous §7.2 (route `/video`, 416) et §7.4 (instant
    partagé), CA6 précisé (« orange, en tirets, légendé ») si tu l'acceptes ;
  - `apps/front/AGENTS.md` : vidéo synthétique et prérequis Python de `make e2e` ;
  - fiche T11b : M6 renvoyé vers T12.

## 6. Tests rouges d'abord

| # | Comportement | Test (rouge avant le code) |
| --- | --- | --- |
| A1 | `/video` : 404 pour un id inconnu ou malformé, avec « Analyse introuvable » | pytest, ajouté à la boucle existante. Aujourd'hui, 404 « Not Found » de route absente : rouge sur le message |
| A2 | 200 : tous les octets, `video/mp4`, `accept-ranges: bytes` | pytest |
| A3 | 206 : `bytes=0-99` (100 octets, `Content-Range`) et `bytes=100-` | pytest |
| A4 | `.mov` servie en `video/quicktime` ; vidéo d'une analyse `failed` servie | pytest |
| A5 | 416 pour une plage hors du fichier (comportement de Starlette, à documenter) | pytest |
| A6 | Générateur synthétique : nombre d'images, cadence, code-barres relu par OpenCV | pytest |
| V1 | Conversion (§1) : 240/30, lecture à 1,0 s → image 30 → t = 0,125 s ; saut à l'image 30 → 1,0167 s ; bornes | Vitest `videoTime.test.ts` |
| V2 | Squelette : segment interpolé si l'un des bouts l'est, absent si l'un manque, pied droit en carrés | Vitest `skeleton.test.ts` |
| V3 | Étiquettes : « Pose du pied droit (T2) · dans 3 images », rien au-delà de 50 ms | Vitest `skeleton.test.ts` |
| V4 | `VideoOverlay` : viewBox, tirets et creux pour l'interpolé, légende, `data-frame` | Vitest `renderHtml` |
| V5 | Consigne M6 | Vitest `CursorReadout.test.tsx` |
| E1 | R8 : flèche sur une courbe → vidéo en pause à `(i + 0,5) / 29,947` (et non `i / 240`), code-barres = `i`, `data-frame` = `i` | Playwright |
| E2 | CA6 : en lecture, écart entre image dessinée et image affichée ≤ 1, sur au moins 30 images | Playwright |
| E3 | Saut avec les contrôles natifs → le curseur des courbes suit | Playwright |
| E4 | M6 : doigt posé sur une courbe → instant fixé, vidéo calée ; doigt levé → instant gardé | Playwright, écran tactile |
| E5 | « Événement ▶ » → image exacte de l'événement suivant, étiquette « à cette image » | Playwright |
| E6 | Vidéo illisible → message, courbes intactes | Playwright |
| C | Captures `video-1280`, `video-390` (pause sur une pose du pied, points interpolés visibles), `video-illisible-390` | `make screenshots` |

## Hors périmètre

- Constats de T11b autres que M6 : M5, B1 à B12, passe design.
- Horodatage par image dans `landmarks.json` (§1).
- Transcodage HEVC vers H.264 : il faudrait ffmpeg, donc une dépendance.
- Vitesse de lecture réglable, plein écran avec le squelette, thème sombre.
- Suppression (T13).

## Cas d'échec et risques

- **`landmarks.json` lourd** : environ 1,3 Mo pour 1661 images, et jusqu'à 6 Mo pour 30 s à
  240 i/s. Il est lu une seule fois, en local : accepté.
- **Rendu à chaque image** : à 30 i/s, la page redessine l'instant 30 fois par seconde. Les
  tracés des courbes sont mémorisés (`useMemo`) ; seul le curseur bouge.
- **Arrondis du conteneur** : saut au milieu de l'image (§1) ; écart mesuré par E1 et E2.
- **Première image non nulle** (listes d'édition MP4) : vérifiée par le contrôle local sur
  `reference-01`.
- **Survol et lecture** : survol ignoré pendant la lecture (§4).

## Coupes possibles (si le budget doit tenir)

1. Étiquette d'événement et boutons « Événement » (E5, V3) : environ 30 min.
2. Contrôle local sur `reference-01` : environ 15 min.
3. Vidéo synthétique : la remplacer par une simple vidéo d'erreur (E1, E2 et les captures
   disparaissent) : je le déconseille, puisque CA6 ne serait plus testé.

## Vérification

- `make check` sans navigateur (`PLAYWRIGHT_BROWSERS_PATH` sur un dossier vide), puis `make e2e`.
- `make screenshots` : je regarde moi-même `video-1280`, `video-390`, `video-illisible-390`,
  `done-1280` et `done-390`.
- `code-reviewer` sur le diff, puis `ui-reviewer` sur les nouvelles captures.
- Un seul commit : `feat(front): vidéo avec squelette, poses du pied et points bas (T12)`, sans
  co-auteur, sans push ; puis avance rapide de `hcroisic/sprint2`.

- Statut : plan validé par l'étudiant (2026-12-16), **périmètre complet** (environ 3 h), avec les
  décisions (a) à (e) : vidéo synthétique (Python requis par `make e2e`), orange en tirets et
  point creux (CA6 précisé au cadrage), comportement du curseur du §4, contrôle local sur
  `reference-01`.

## Réalisation (2026-12-16)

- **API** : `GET /analyses/{id}/video` (`main.py`, `VIDEO_MEDIA_TYPES`). Chemin rebâti depuis l'id
  stocké et le seul nom de fichier.
- **Front** :
  - `lib/videoTime.ts`, `lib/skeleton.ts`, `components/VideoOverlay.tsx` (`SkeletonSvg`, légende,
    étiquette, commandes, messages) ;
  - `components/useWidth.ts`, sorti de `MetricChart` pour servir aussi au squelette : les points
    gardent 4 px de rayon à l'écran ;
  - `AnalysisPage` : section « Vidéo et courbes » (`VideoAndCharts`). L'instant y vit, et non dans
    la page, pour que le tableau ne se redessine pas à chaque image.
- **Écarts au plan, après lecture des captures** :
  - **Bloc collant trop haut** (plus de 500 px sur 844 à 390, 440 sur 800 à 1280) :
    - vidéo à 30 % de l'écran au plus ;
    - commandes : « Image ◀ ▶ · Événement ◀ ▶ » sur une ligne, avec les noms accessibles
      « Image précédente », « Événement suivant », etc. ;
    - « Toute la vidéo » sort du bloc ;
    - sur bureau, tout le bloc colle (environ 256 px sur 800) ;
    - sur téléphone (`display: contents` des conteneurs), seuls la vidéo, l'étiquette et les
      valeurs collent (environ 310 px sur 844) : commandes et légende défilent.
  - **Arc noir au centre de la vidéo sur les captures** : indicateur de chargement des contrôles
    natifs de Chromium, qui reste affiché en mode sans fenêtre. Il n'est ni dans l'image (vérifié
    en retirant `controls`) ni dans le SVG. Ce n'est pas un défaut de l'application.
- **Hors plan** : les points de l'ancienne analyse sont servis dans sa capture, car elle les avait
  déjà (T07g).

## Vérifications (2026-12-16)

- **Tests rouges d'abord** :

  | Test | Échec avant le code |
  | --- | --- |
  | pytest `/video` (8 tests) | route absente : « Not Found » au lieu de « Analyse introuvable », 404 au lieu de 200, 206 et 416 |
  | pytest `test_synthetic_video.py` | module absent |
  | Vitest `videoTime`, `skeleton` (17) | modules absents |
  | Vitest `client` (`getLandmarks`, `videoUrl`) | fonctions absentes |
  | Vitest `VideoOverlay` (8) | composant absent |
  | Vitest `CursorReadout` (consigne M6) | ancienne consigne « Survolez une courbe… » |

- **Playwright, écrit après le code** (le comportement n'existe que dans un navigateur) : chaque
  test a été vu rouge **par mutation du code**, puis le code a été restauré :

  | Mutation | Tests rouges |
  | --- | --- |
  | `captureFps` au lieu de `fileFps` (R8) | 6 sur 7 |
  | squelette en retard de 2 images (CA6) | 6 sur 7, dont CA6 |
  | saut demandé par la page remonté à la page | ouverture (instant imposé) |
  | saut des contrôles natifs non remonté | contrôles natifs |
  | sans `onPointerDown` (M6) | au doigt |
  | doigt levé qui efface l'instant (M6) | au doigt, CA6 |
  | pas de message pour une vidéo illisible | vidéo illisible |

- **Contrôle local sur les vraies vidéos** (jetable, hors du dépôt, aucune image gardée) :
  - méthode : 20 images tirées au hasard par vidéo ; saut à `(i + 0,5) / fileFps` dans le
    Chromium de Playwright, puis comparaison de vignettes 160 × 90 avec les images d'OpenCV par
    corrélation ;
  - Hindelang et la vidéo du club (Pixel, 7 déc.) : image `i` exacte sur 20 sur 20 ;
  - `reference-01` (une image de 60 ms) : image `i − 1` sur les 6 tirages d'avant l'image 600,
    `i` exacte ensuite ;
  - CA6 tient (au plus 1 image), mais **sans marge** sur `reference-01`. L'horodatage par image
    dans `landmarks.json` reste la piste si l'entraîneuse filme en cadence variable.
- **Relectures** (`code-reviewer` sur le diff, `ui-reviewer` sur les captures). Corrigé :

  | Constat | Correctif | Preuve |
  | --- | --- | --- |
  | Test CA6 instable (4 échecs sur 8) : le squelette était peint une image après la vidéo | `flushSync` dans le rappel d'image ; ce rappel est réinscrit en premier | CA6 vert 10 fois sur 10 ; `make e2e` répété 3 fois : 72 sur 72 |
  | Au-delà des points mesurés, squelette figé sur la dernière image | `frameAtMediaTime` rend `null` hors de [0, images − 1] | Vitest rouge, puis vert |
  | Demande faite avant le chargement des métadonnées, écrasée par le début des tours | dernière demande mémorisée (`requested`) | revue du code |
  | Navigateur sans `requestVideoFrameCallback` : le pas à pas repartait toujours de l'image de départ | l'image demandée est affichée telle quelle | revue du code |
  | Stylet qui survole compté comme un appui | survol = aucun bouton, quel que soit le pointeur | revue du code |
  | R9 : instant d'événement sans mention « imprécis » | « · imprécis (moins de 120 images/s) » | Vitest rouge, puis vert |
  | Vidéo illisible : cadre noir et message collés en haut, consigne « Lisez la vidéo » | cadre masqué, plus de collage, consigne sans la vidéo | capture `video-illisible` |
  | Bureau : bloc collant d'environ 350 px, colonne de droite vide | grille : étiquette et valeurs à droite de la vidéo | capture `video-defilee-1280`, environ 255 px |
  | Téléphone : commandes hors écran en descendant | commandes dans la pile collante | capture `video-defilee-390`, environ 350 px |
  | Focus clavier d'une courbe caché sous le bloc | `scroll-margin-top: 24rem` sur `.viz-chart` | revue du code |
  | Pas de séparation sous le bloc collant | liseré `border` | captures |
  | Capture `done-curseur` en pleine page (vide au-dessus de la vidéo) | vue d'écran | capture |

  Reporté, avec la raison :
  - **contrôles natifs sur les pieds en pause** : à trancher en passe design (retirer `controls`
    au profit d'un bouton lecture, ou une bande sous l'image). Il faut voir une vraie vidéo, et
    le test des contrôles natifs serait à réécrire ;
  - **« -0,08 tibia »** dans les valeurs (unité courte, trait d'union) : déjà là en T11, passe
    design ;
  - **doigt qui glisse pendant la lecture** : course rare entre une image et la demande de
    saut ; le premier appui met déjà en pause.
- `make check` : vert, sans navigateur (`PLAYWRIGHT_BROWSERS_PATH` vide) : 418 tests pytest et
  Vitest (107 après les relectures), ruff, mypy, oxlint, tsc.
- `make e2e` : 24 tests verts (17 anciens, 7 dans `video.e2e.ts`).
- `make screenshots` : 26 PNG. J'ai regardé moi-même `video-1280`, `video-390`,
  `video-defilee-1280`, `video-defilee-390` et `video-illisible-390` :
  - squelette blanc exactement sur le bonhomme gris ;
  - bras gauche interpolé en tirets orange ;
  - étiquette « Lever du pied droit (T1) · à cette image » ;
  - deux courbes visibles sous le bloc collant à 1280, une et demie à 390.
