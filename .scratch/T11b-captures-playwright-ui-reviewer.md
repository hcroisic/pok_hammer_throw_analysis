# T11b — Captures d'écran avec Playwright et agent `ui-reviewer` (sprint 2, outillage)
- Mode : PRODUIRE (front et outillage des agents, hors pipeline).
- Départ :
  - en T11, l'agent n'avait pas de navigateur. Le rendu, le curseur et les libellés n'ont été
    vérifiés que par l'étudiant, à la main. L'étape 7 de la skill dataviz (« regarder le rendu »)
    a été sautée ;
  - T12 (vidéo et squelette) et la future passe design sont encore plus visuelles.
- But : que l'agent **voie** les pages (captures qu'il lit lui-même) et qu'un sous-agent dédié
  les relise après chaque ticket front, comme `code-reviewer` le fait pour le code.
- Budget : 1 h (ligne « 11b » du §10 du cadrage, entre 11 et 12).
- Prérequis : le commit T11 est passé.

## Dépendance (skill `add-dependency`) : accord demandé

| Paquet | Version | Publication | Licence | Téléchargements/semaine | Compatibilité |
| --- | --- | --- | --- | --- | --- |
| `@playwright/test` (dev) | 1.66.0 | 15/12/2026 | Apache-2.0 | 144 M | Node ≥ 20 (on a 22.23) ; indépendant de Vite et React |

- **Source** : dépôt officiel `microsoft/playwright`, publié par l'équipe Microsoft (comptes
  `microsoft-oss-releases`, `dgozman-ms`, `pavelfeldman`, `yurys`).
- **Nom exact vérifié** sur le registre. Rien de suspect : très téléchargé, ancien, nom officiel.
- **Pas de doublon** : rien dans le dépôt ne pilote un navigateur. Vitest et `renderHtml`
  produisent du HTML, pas des pixels.
- **Licence Apache-2.0**, et non MIT comme les autres : elle est permissive et compatible.
- **Commande** : `cd apps/front && npm install -D @playwright/test`.
- **Navigateur** : `npx playwright install chromium`, environ 150 Mo, dans `~/.cache/ms-playwright`,
  **hors du dépôt**.
- **Bibliothèques système à installer par l'étudiant**, puisque l'agent n'a pas le droit d'utiliser
  `sudo` : il manque `libnss3`, `libnspr4` et `libasound` sur le WSL (vérifié). Commande, une
  seule fois :
  `sudo npx --prefix apps/front playwright install-deps chromium`
  (ou `sudo apt install libnss3 libnspr4 libasound2t64`).

## Contraintes validées par l'étudiant (2026-12-15)

- **Chromium seul** (ni Firefox ni WebKit) : `devices['Desktop Chrome']` dans
  `playwright.config.ts`, et `npx playwright install --only-shell chromium`. Seule la version
  « headless shell » (environ 110 Mo) est installée : c'est la seule que Playwright utilise sans
  fenêtre. Le Chromium complet (environ 170 Mo de plus) se téléchargeait à 46 Ko/s, et j'ai
  arrêté ce téléchargement.
- **`@playwright/test` en `devDependency` d'`apps/front`**. Le message disait `apps/web`, mais
  c'est le même dossier : le front du dépôt s'appelle `apps/front`.
- **`make check` ne dépend d'aucun navigateur** : `e2e/` est exclu de Vitest, d'oxlint et de
  `tsc -b`, ou typé sans lancer Chromium ; la CI ne lance ni `make e2e` ni `make screenshots`.
- **Captures avec `animations: "disabled"`**, pour des PNG stables sur `queued` et `processing`
  (barre de progression, spinner).

## Action

1. **Captures** (`apps/front/e2e/screens.capture.ts`, cible `make screenshots`) :
   - Playwright démarre lui-même `vite` sur le port 5188 (option `webServer`).
   - **L'API est simulée** (`page.route`) avec des réponses JSON de `apps/front/e2e/fixtures/`,
     tirées de la sortie réelle de `reference-01`. Elles ne contiennent que des nombres : ni
     vidéo, ni image, ni nom.
     - Pourquoi : les captures sont rapides (quelques secondes au lieu de 2 min d'analyse),
       identiques d'une fois sur l'autre, et ne dépendent pas de MediaPipe.
     - Elles permettent aussi de montrer chaque état sur commande.
   - **États capturés** :
     - formulaire vide ;
     - formulaire en erreur (cadence invalide, réponse 415) ;
     - analyse `queued`, `processing` à 40 % et `failed` ;
     - analyse `done` ;
     - `done` avec le curseur posé sur T2 et le tour 2 sélectionné ;
     - `done` en mode « toute la vidéo » ;
     - analyse ancienne, sans `handsSpeedMaxMps` ;
     - 404.
   - **Largeurs** : 1280 px (bureau) et 390 px (téléphone, au bord du plateau). Thème clair
     seulement, tant que le sombre n'est pas branché (passe design).
   - **Sortie** : PNG dans `apps/front/screenshots/<état>-<largeur>.png`, **ignorés par git**.
     Ce n'est pas une vie privée en jeu, mais ce sont des fichiers jetables.
2. **Tests de bout en bout** (`apps/front/e2e/*.e2e.ts`, cible `make e2e`), sur la même API
   simulée :
   - dépôt, redirection, suivi `queued` → `processing` → `done`, tableau affiché ;
   - 404 ;
   - erreur passagère pendant le suivi : la page ne bascule pas sur « Erreur » (H1 de T11) ;
   - curseur au clavier : les trois courbes et le lecteur suivent.
   - **Hors de `make check`**, car il faut un navigateur et la CI n'en a pas. À lancer avant de
     clore un ticket front.
   - Suffixe `.e2e.ts` et dossier `e2e/` exclu de Vitest : sinon Vitest ramasserait les
     `*.spec.ts`.
3. **Agent** `.claude/agents/ui-reviewer.md`, sur le modèle de `code-reviewer` :
   - outils `Read, Grep, Glob, Bash`. Il lance `make screenshots`, lit les PNG et le code des
     composants. **Il ne modifie aucun fichier.**
   - **Grille** (OK ou PROBLÈME, avec la capture et `fichier:ligne`) :
     - **lisibilité** : libellés qui se chevauchent ou sont tronqués, débordements à 390 px,
       hiérarchie (ce que l'entraîneuse voit d'abord) ;
     - **courbes** (skill dataviz, recopiée dans l'agent car un sous-agent n'a pas les skills
       intégrées) :
       - un seul axe y par courbe, une série par courbe ;
       - grille discrète ;
       - le texte en encre de texte, jamais en couleur de série ;
       - les couleurs de statut réservées aux statuts ;
     - **règles d'affichage** :
       - R1 : hachures visibles ;
       - R2 : trous visibles, jamais 0 ;
       - R5 : unité partout ;
       - R9 : « ± » et « imprécis » ;
       - « — » pour une valeur absente ;
       - virgule décimale ;
     - **accessibilité** :
       - statut jamais par la couleur seule ;
       - contraste (calculé, pas estimé) ;
       - focus visible ;
       - parcours au clavier ;
     - **cohérence Chakra** : espacements, tailles de texte, composants plutôt que du style à la
       main.
   - **Sortie** : un rapport en français, constats classés haute / moyenne / basse avec un
     correctif précis, comme `code-reviewer`.
4. **Documentation** :
   - **CLAUDE.md** (« Spécifique à Claude Code ») : après un ticket front, lancer `ui-reviewer`
     en plus de `code-reviewer`.
   - **`apps/front/AGENTS.md`** : les cibles `make screenshots` et `make e2e`, et la règle
     « fixtures sans vidéo ni image ».
   - **Cadrage** : ligne 11b au §10.

## Hors périmètre

- Corriger ce que `ui-reviewer` trouvera sur T11 : ce sera noté ici puis traité en T12 ou dans
  la passe design, sauf défaut grave.
- Tests de régression visuelle (comparaison de pixels) : trop fragiles pour le gain, à ce stade.
- Playwright dans la CI.
- Le thème sombre.

## Cas d'échec

- **Chromium ne démarre pas** (bibliothèques manquantes) : `make screenshots` s'arrête avec
  le message de Playwright et la commande `install-deps` à lancer.
- **Port occupé** : le port est fixe (5188, `--strictPort`, `reuseExistingServer: false`) ;
  s'il est pris, le lancement échoue clairement, et on en change avec `E2E_PORT`. Jamais 5173 ni
  8000, que `make dev` peut occuper.
- **Fixture en retard sur le contrat** : `tsc -b` (donc `make check`) refuse une fixture qui ne
  respecte pas les types de `src/api/types.ts`, puisque ce sont des modules `.ts` typés.

## Vérification

- `make e2e` : les 4 scénarios passent.
- `make screenshots` : 20 PNG produits (10 états × 2 largeurs). L'agent en lit quelques-uns et
  décrit ce qu'il voit, pour preuve.
- `make check` passe toujours, sans Playwright.
- **Première vraie relecture de T11 par `ui-reviewer`** : les constats sont consignés dans
  cette fiche.
- Relecture `code-reviewer` du diff.

- Statut : fait (2026-12-16), relu par `code-reviewer` ; première relecture `ui-reviewer` de T11
  consignée ci-dessous.

## Réalisation

- **Dépendance** : `@playwright/test` 1.66.0 en devDependency d'`apps/front` (`npm install`
  signale 0 vulnérabilité). Aucun navigateur n'est téléchargé à l'installation : `npm ci` (CI,
  Dockerfile) n'en télécharge pas non plus.
- **Cibles `make`** : `e2e-setup`, `e2e` et `screenshots`, hors de `check`. `make help` les
  liste : son motif accepte maintenant les chiffres.
- **Isolation de `make check`** :
  - `vite.config.ts` : Vitest ne lit que `src/**/*.test.ts(x)` ;
  - `tsconfig.e2e.json` (référencé par `tsconfig.json`) : `tsc -b` type `e2e/` et
    `playwright.config.ts`, sans navigateur.
  - Preuve 1 : une fixture avec `status: 'finished'` est refusée (TS2322).
  - Preuve 2 : `make check` passe avec `PLAYWRIGHT_BROWSERS_PATH` sur un dossier vide.
- **`e2e/`** :
  - `env.ts` : port 5188, API fictive `http://127.0.0.1:59999` ;
  - `fixtures/reference-01.ts` : sorties réelles typées, id `demo`, sans `flags` ni
    `handsSpeedSource` ; environ 98 ko ;
  - `mockApi.ts` : états, séquences, coupure réseau, ancienne clé, faux MP4 de quelques octets ;
  - 4 tests `*.e2e.ts` ;
  - `screens.capture.ts` : 10 états × 2 largeurs, avec `animations: 'disabled'`.
- **Agent** : `.claude/agents/ui-reviewer.md`.
- **Documentation** :
  - `CLAUDE.md` : `make e2e`, puis `ui-reviewer` pour un ticket front ;
  - `apps/front/AGENTS.md` ;
  - cadrage §8 (tests) et ligne 11b du §10, avec le total passé de 20 à 21 h ;
  - `.gitignore` (captures et rapports).

## Vérifications (2026-12-16)

- **`make e2e`** : 4 tests verts, et 12 sur 12 avec `--repeat-each=3`.
  - Chacun a été vu **rouge sur une vraie régression du code**, sans toucher à ses attentes, puis
    `src/` a été restauré par `git checkout` :

    | Test | Régression introduite |
    | --- | --- |
    | `parcours` | vitesse affichée avec 1 décimale |
    | `introuvable` | 404 traité comme passager |
    | `curseur` | curseur non partagé par la page |
    | `suivi-robuste` | « Erreur » affiché dès l'état d'erreur, même avec des données |
    | `suivi-robuste` | suivi arrêté à la première erreur, relances gardées |

  - Les deux protections de H1 sont donc couvertes, chacune séparément.
- **`make screenshots`** : 20 PNG. Je les ai regardés moi-même, en particulier `done-1280`,
  `done-curseur-1280`, `done-390`, `done-curseur-390`, `upload-erreur-390` et
  `ancienne-analyse-390`.
- **Contrôle de `make check`** : vert, et de nouveau vert avec `PLAYWRIGHT_BROWSERS_PATH` sur un
  dossier vide.
- **Défauts de l'outillage vus sur les captures, corrigés** :
  - **Sélecteur du lecteur ambigu** : il attrapait aussi les durées du tableau. Le temps attendu
    est maintenant lu dans l'`aria-valuetext` de la courbe.
  - **Curseur de `done-curseur` jamais posé** : le survol visait une courbe sous la ligne de
    flottaison, puis la capture pleine page à 390 px l'effaçait. Le curseur est maintenant posé
    **au clavier**, souris garée dans la marge.
  - **Appuis de touche perdus** : Playwright tape plus vite que React ne redessine. Chaque appui
    attend désormais que le curseur ait avancé, dans la capture comme dans `curseur.e2e.ts`.

## Relecture `code-reviewer` (2026-12-16)

- **Haute** : rien d'ouvert. Le défaut `done-curseur` était déjà corrigé.
- **Moyenne** :
  - **`suivi-robuste` ne testait pas H1** : une coupure et une 503 étaient absorbées par les
    3 relances. Il y a maintenant 4 échecs de suite, ce qui donne l'état « erreur avec données ».
    Chaque protection a été vue rouge séparément (tableau ci-dessus).
  - **Total du cadrage** : 21 h, avec 11b compté dans l'application (8,5 h).
  - **`ancienne-analyse-390`** était identique à `done-390`. La colonne de la vitesse est
    maintenant amenée à l'écran avant la capture.
- **Basse** :
  - `curseur` vérifie `before + 3` au lieu de `> 0` ;
  - `parcours` vérifie « En file » ;
  - `mockApi` n'accepte que `/analyses/{id}` et `/analyses/{id}/series`, et fait échouer tout le
    reste ;
  - sorties de Playwright ajoutées à `apps/front/.dockerignore` et `.prettierignore` ;
  - fiche remise d'accord avec le code (nom du fichier de captures, port fixe, `tsc` et non
    Vitest, cadrage §8).

## Première relecture `ui-reviewer` de T11 (2026-12-16) : constats à traiter

Le relecteur a lu les 20 PNG et calculé contrastes et tailles par script. Suivant cette fiche, rien
n'est corrigé dans T11b. Je propose un ticket **T11c, « Corrections visuelles de T11 »**, avant
T12, pour ceux marqués « tout de suite ».
→ Fait en T11c (2026-12-16) : `.scratch/T11c-corrections-visuelles.md`.

**Haute, tout de suite (T11c)** :

| Constat | Correctif proposé |
| --- | --- |
| **H1.** Motifs de faible confiance (R3) hors champ, même à 1280 : la colonne « Confiance » est la 9e et le texte ne passe pas à la ligne (`TurnTable.tsx`). | « Confiance » en 2e colonne, `whiteSpace="normal"` sur les motifs et les en-têtes. |
| **H2.** Courbes illisibles à 390 px : la viewBox fixe de 800 réduit le texte des axes à 4,9 px, le trait à 0,9 px et la zone de tracé à 53 px. | viewBox à la largeur réelle (`ResizeObserver`, sans dépendance), texte à 12 px, nombre de graduations selon la largeur. |
| **H3.** Tableau : 3 colonnes sur 9 visibles en 390 px. | Tout de suite : 1re colonne collante. La version transposée (une ligne par indicateur) va à la passe design. |

**Moyenne, tout de suite (T11c)** :

| Constat | Correctif proposé |
| --- | --- |
| **M1.** Une image interpolée isolée, dessinée sur 1 unité, ressemble à un trait de point bas, par exemple à 4,90 s, entre la pose du pied et le point bas. | Largeur minimale de 6 unités, case de légende hachurée, point bas plus marqué. |
| **M2.** Erreur de champ `fg.error` à 3,76:1, sous le seuil de 4,5:1. | `createSystem` avec `red.700` (8,37:1). |
| **M3.** « Échec » montre un message brut, avec un chemin serveur, et sans suite à donner. | Consigne fixe ; détail de l'API en petit. |
| **M4.** Le lien « Analyser un autre lancer » ne se distingue pas du texte. | `variant="underline"` ou un bouton. |

**À reporter en T12 ou dans la passe design** :
- M5 : le formulaire bloque sans dire pourquoi.
- M6 : consigne et comportement du curseur au doigt (`onPointerDown`, `pointerleave` au doigt).
  → Fait en T12 (`.scratch/T12-video-squelette.md`).
- B1 : anneau de focus à 2,56:1.
- B2 : tour sélectionné peu visible sur les courbes.
- B3 : légende « interpolé » sans zone hachurée dans la fenêtre.
- B4 : liste qualité avant le tableau.
- B5 : signe de l'avance non expliqué.
- B6 : « — » d'une ancienne analyse non expliqué. On peut relire `handsSpeedMaxMs` en repli.
- B7 : espaces insécables entre nombre et unité.
- B8 : erreur de l'API gardée après modification d'un champ.
- B10 : pas de `h1`, titre d'onglet fixe.
- B11 : survol de ligne trompeur.
- B12 : hachures sans courbe, déjà prévu en tâche 14 (CA4).

**Tranché par l'étudiant (2026-12-16)** :
- **B9** : « La vidéo reste sur cet ordinateur » était faux si l'entraîneuse dépose depuis son
  téléphone vers l'API d'un ordinateur. La phrase est gardée, avec un astérisque, et une note
  sous le texte : « * L'ordinateur où tourne l'analyse (l'API) : depuis un téléphone, la vidéo
  lui est envoyée. » Fait dans un commit à part, juste après celui de T11b, avec un test rouge
  d'abord (`src/pages/UploadPage.test.tsx`).

**Vérifié OK** :
- contrastes des textes, des badges, des alertes, de la série (au moins 3,38:1) et des hachures
  (au moins 3,52:1) ;
- un seul axe y, unités partout (R5), « ± 4 ms » (R9), trous jamais ramenés à 0 (R2), « — » ;
- pas de défilement horizontal de la page à 390 px ; cibles tactiles de 32 à 40 px ;
- statut jamais par la couleur seule.

**Non vérifié** :
- thème sombre ;
- comportement au doigt ;
- lecteur d'écran ;
- barre de défilement du tableau dans un vrai navigateur ;
- « (imprécis) » et « (interpolé) » à l'écran : aucun état capturé. On pourra ajouter une capture
  à 60 i/s et une avec le curseur sur une image interpolée.
