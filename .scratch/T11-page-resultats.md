# T11 — Page de résultats : tableau par tour et courbes synchronisées (sprint 2, M5)
- Mode : PRODUIRE (front, plus le renommage d'une clé côté API, hors pipeline).
- Départ :
  - l'API T10 est en place (`POST /analyses`, `GET /analyses/{id}`, `/series`) ;
  - le front est encore le gabarit Vite ;
  - `handsSpeedMaxMs` désigne des m/s (cadrage §7.2).
- Action :
  1. Renommer `handsSpeedMaxMs` en `handsSpeedMaxMps` dans `summary.json` (`kpis` et `turns[]`),
     dans la CLI, les tests et le contrat.
  2. Ajouter Chakra UI v3, React Router et TanStack Query (prévus par `apps/front/AGENTS.md`).
     Les courbes sont en SVG écrit à la main, sans bibliothèque de graphiques.
  3. Route `/` : `UploadForm` (fichier, cadence de capture, latéralité), qui couvre M1 côté
     front.
  4. Route `/analyses/:id` :
     - `StatusBanner`, interrogé chaque seconde jusqu'à `done` ou `failed` (CA3) ;
     - `QualitySummary` ;
     - `TurnTable` ;
     - trois `MetricChart` (vitesse des mains, rayon, hauteur du pied droit) sur le même axe
       des temps, avec un curseur partagé, des bandes de tour, les points bas, les levers et
       poses du pied, des trous sur les valeurs manquantes (R2) et des hachures sur les images
       interpolées (R1).
- Hors périmètre : vidéo avec squelette (tâche 12), suppression (tâche 13), historique (C5).
- Cas d'échec :
  - 400, 413 et 415 affichés avec le message de l'API (CA2) ;
  - 404 : page « analyse introuvable » ;
  - `failed` : bandeau avec le message d'erreur ;
  - valeur `null` : « — », jamais 0.
- Vérification :
  - `make test-one F=apps/front/src/lib/chart.test.ts` (et les autres tests) ;
  - `make test-one F=apps/api/tests/test_analyze.py` ;
  - `make check` et `npm run build` ;
  - essai de bout en bout avec l'API et `npm run dev`. Le rendu visuel est à vérifier par
    l'étudiant dans son navigateur (pas de navigateur dans la session de l'agent).
- Statut : fait (2026-12-15), relu ; constats corrigés

## Réalisation

- **Renommage** : la clé `handsSpeedMaxMs` devient `handsSpeedMaxMps` dans `analysis.py`
  (`kpis` et `turns[]`), dans `__main__.py`, dans les tests et dans le cadrage §7.2. Les analyses
  antérieures gardent l'ancienne clé, et le front affiche alors « — ».
- **Dépendances** (skill `add-dependency`, accord donné par l'approbation du plan) :
  `@chakra-ui/react` 3.38, `@emotion/react` 11.14, `react-router` 8.5 et
  `@tanstack/react-query` 5.108. Toutes en licence MIT, issues des dépôts officiels ;
  `npm install` signale 0 vulnérabilité.
- **Front** :
  - `api/` : types, client, hooks ;
  - `lib/chart.ts` et `lib/format.ts` ;
  - `components/` : `StatusBanner`, `QualitySummary`, `TurnTable`, `CursorReadout`,
    `MetricChart`, `UploadForm` ;
  - `pages/` : dépôt, analyse, introuvable ;
  - les fichiers du gabarit Vite sont retirés.
- **Tests** :
  - 67 tests Vitest : format, géométrie, client, suivi, envoi, et composants rendus en HTML ;
  - pytest : 407 passed.
- **Palette** : bleu `#257de0` (clair) et `#338ced` (sombre), qui passent le validateur de la
  skill dataviz.

**Essai de bout en bout (2026-12-15)** :
- API sur le port 8765, Vite sur le port 5174 avec `VITE_API_URL`.
- Les pages et les modules sont servis (200), et le CORS laisse passer l'origine du front.
- Analyse de `reference-01` : `done`, avec `handsSpeedMaxMps` = 6,21 / 5,25 / 6,08.
- Rendu des composants sur ces vraies données :
  - vitesse : 6 segments et 4 zones hachurées ;
  - rayon : 12 segments ;
  - hauteur du pied : 3 levers et 3 poses ;
  - 4 points bas et 3 bandes de tour ;
  - aucun NaN.
- Ce rendu a fait apparaître deux défauts, corrigés avec un test rouge d'abord :
  - les tours n'occupaient que le dernier tiers de la largeur : la fenêtre est maintenant centrée
    sur les tours, avec découpage à la zone de tracé ;
  - les motifs de faible confiance étaient trop affirmatifs : ils disent maintenant « moins de
    80 % d'images fiables » (R3).

**Non vérifié par l'agent** (pas de navigateur dans sa session) : rendu visuel, chevauchement des
libellés, curseur à la souris et au clavier, enchaînement complet dans le navigateur (dépôt, suivi,
résultats). À faire par l'étudiant avec `make dev`.

**Points ouverts** :
- Le bundle pèse 597 ko (172 ko compressé), surtout à cause de Chakra : acceptable en local.
- CA4 (« hachurées sur la courbe ») reste à réécrire en tâche 14 : sur les images interpolées,
  la vitesse et le rayon sont coupés **et** la zone est hachurée.

## Relecture `code-reviewer` (2026-12-15)

Chaque correctif a d'abord eu son test rouge.

- **H1**, suivi arrêté pour de bon après une seule erreur passagère (CA3) :
  - corrigé avec `analysisRefetchInterval` et `shouldRetry` (`api/hooks.ts`) ;
  - seul un 4xx arrête le suivi ; le réseau et les 5xx sont réessayés ;
  - la page garde les dernières données au lieu d'afficher « Erreur ».
- **M1**, erreur réseau brute en anglais (gros fichier, API arrêtée) :
  - `lib/upload.ts` refuse avant l'envoi un fichier de plus de 300 Mo ou d'un autre format ;
  - `fetch` en échec devient « API injoignable ».
- **M2**, faible confiance globale sans explication :
  - `quality.anchoring` est typé ;
  - le badge dit « aucun tour détecté » ou « pied levé inversé sur toute la vidéo ».
- **M3**, curseur hors de la fenêtre affichée : souris et clavier sont bornés à la fenêtre
  (`windowRange`).
- **B1**, accessibilité du curseur :
  - le SVG passe en `role="slider"` avec `aria-valuetext` (« 4,546 s : 6,21 m/s ») ;
  - la région `aria-live` du lecteur, qui annonçait chaque mouvement de souris, est retirée.
- **B2**, cadence de capture : n'accepte que des chiffres, avec point ou virgule (`0x10` et `1e3`
  sont refusés).
- **B3**, échelle y : calculée sur la seule fenêtre affichée (`extentWithin`).
- **B5**, contraste des hachures : `#7a7a7a` en clair, `#888888` en sombre, au moins 3,5:1 sur
  tous les fonds, y compris le tour sélectionné.
- **B7**, affichage : cadence avec une virgule ; précision absente affichée « — ».
- **B8**, dates et configuration :
  - dates corrigées au 2026-12-15, y compris dans la fiche T10 et le cadrage ;
  - `VITE_API_URL` est typée (`src/vite-env.d.ts`) et documentée dans `.env.example`.
- **Non retenus** :
  - B4 : performances jugées acceptables ;
  - B6 : sans effet ;
  - B9 : `UploadForm` et `AnalysisPage` n'ont pas de test de rendu interactif sans jsdom ; leur
    logique est testée dans `lib/upload.ts` et `api/hooks.ts`.
