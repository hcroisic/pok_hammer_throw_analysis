# T06b — Un îlot court au milieu d'un trou long contourne R2
- Mode : APPRENDRE (correctif dans `apps/api/src/hammer/pipeline/interpolation.py`, écrit par
  l'étudiant ; l'agent explique, questionne et relit — skill `tuteur`)
- Origine : relecture de T07a (2026-12-08). Le correctif des îlots courts dans `events.py`
  (pente NaN sous la fenêtre Savitzky-Golay) pose la question en amont : que devient un îlot
  au milieu d'un trou dans T06 ?
- Départ : `interpolate_short_gaps` (T06) découpe la trajectoire de chaque articulation aux écarts
  de plus de 100 ms **entre deux images fiables consécutives** (`interpolation.py:50-51`), puis
  ajuste une spline par segment de `INTERP_MIN_SEGMENT_POINTS` = 4 points fiables au moins.
  Ce minimum porte sur le **segment entier**, pas sur l'îlot.
- Constat (script hors pipeline, 2026-12-08) : cercle de 0,6 m à 2,5 tr/s, 240 i/s, trou de
  40 images (80 à 119, (40 + 1)/240 = 171 ms > 100 ms) coupé par un îlot fiable de 4 images
  (98 à 101) → deux demi-trous de 79 ms chacun, aucune coupure, **0 NaN restant, 36 points
  comblés**. Le trou de 171 ms disparaît : R2 est contourné et CA5 ne voit plus d'interruption.
- Mesure sur Hindelang (2026-12-08, script hors pipeline, pose mise en cache, après
  `fix_left_right_swaps`) : îlots fiables d'au plus 24 images (100 ms) dont les deux trous voisins
  font chacun ≤ 100 ms mais dont l'enveloppe (dernière fiable avant → première fiable après)
  dépasse 100 ms.

  | Point | Visibilité seule | Visibilité + 20 m/s |
  | --- | --- | --- |
  | Poignet G | 1868-1873 (6 img) : 62 / 29 ms | 1868-1873 (6 img) : 83 / 29 ms ; 1880-1898 (19 img) : 29 / 8 ms |
  | Poignet D | 977-991 (15 img) : 17 / 88 ms | idem ; 1523-1542 (20 img) : 21 / 21 ms |
  | Pointe D | — | 1964-1973 (10 img) : 13 / 67 ms |
  | Talons, pointe G | — | — |

  Lecture : la règle des 20 m/s ne supprime aucun îlot, elle **ajoute** des trous (le trou avant
  1868 passe de 62 à 83 ms). Le critère « enveloppe > 100 ms » compte la durée de l'îlot lui-même :
  un îlot de 20 images entre deux trous de 21 ms (poignet D, 1523) est une donnée normale, pas un
  trou long coupé. Aucun cas sur les pieds pendant les tours (la pointe D, 1964, est après la
  dernière pose, 1877) ; les poignets concernent T07b (points bas des mains).
- Règles et critères : R1, R2, R3 ; CA5 (masquage de 40 images : courbe interrompue, rien
  d'inventé, tour à faible confiance).
- Résultat attendu : un trou long coupé par un îlot trop court reste NaN (ou la décision prise
  ci-dessous), `interpolated` à False sur ces images ; les trous courts ordinaires (CA4) restent
  comblés comme avant.
- Vérification :
  - Corriger un bug = d'abord un test qui échoue : `tests/pipeline/test_interpolation.py`, même
    scénario que le constat, rouge sur le code actuel, avec sa mutation ;
  - `make test-one F=apps/api/tests/pipeline/test_interpolation.py`, puis `make check` vert ;
  - Hindelang : nombre d'images comblées avant / après (prédire l'écart **avant** de mesurer,
    comme pour le contrôle de T07a), et effet sur les 6 instants de T07a.
- Ordre : **après le commit de T07a**. Un test rouge dans l'arbre de travail ferait échouer
  `make check` pour T07a.
- Hors périmètre : la pente des îlots courts dans `events.py` (traitée dans T07a) ; le statut
  « faible confiance » par tour (R3, T07c) ; le seuil de visibilité et de saut (T09).
- Questions à trancher pendant la tâche :
  - Quelle est la longueur minimale d'îlot qui suffit, aujourd'hui, à contourner R2 ?
    (relire `interpolation.py:51`)
  - Que fait déjà `mark_missing` (saut de 20 m/s) d'un îlot de réacquisition MediaPipe ? La
    protection existe-t-elle en partie, ou par chance seulement ? Le vérifier sur Hindelang
    (îlots courts dans les pieds, avant et après `mark_missing`).
  - Critère d'îlot « trop court » : en images ou en secondes (R8) ? Quelle valeur, et d'où
    vient-elle (fenêtre Savitzky-Golay de T07a, `INTERP_MIN_SEGMENT_POINTS`, autre) ? Comment
    rester cohérent entre 25 et 240 i/s ?
  - Un îlot jugé trop court : ses images deviennent-elles NaN (non fiables, R2), ou restent-elles
    fiables sans servir de nœud à la spline ? Qu'en voit le détecteur de T07a ?
  - Une spline peut-elle encore traverser un trou long si l'îlot est rejeté ? Que dit la décision
    de T06 « la spline ne traverse jamais un trou non comblé » ?
- Décisions (2026-12-08) :
  - Longueur minimale qui contourne R2 aujourd'hui : **1 image**. 23 NaN + 1 + 23 NaN à 240 i/s
    → deux demi-trous de 24/240 = 100 ms, comblés ; la spline couvre 200 ms. Des flashs d'une
    image espacés de moins de 100 ms comblent une occultation de longueur quelconque.
  - Critère : **durée absolue de l'îlot**, pas un ratio îlot / trous (80 ms de suivi entre deux
    trous de 95 ms = vraies données malgré un ratio de 0,42). Contrôle « paire par paire »
    (trou + îlot + trou > 100 ms) écarté : une chaîne 40-10-40-10-40 ms passe chaque paire.
    → Les îlots courts sont rejetés **avant** le découpage aux trous de plus de 100 ms.
  - Durée d'un îlot = `timestamps[end] - timestamps[start]` (même principe que la durée d'un trou
    en T06, sans dt constant). Une image isolée vaut 0 s à toute cadence, donc toujours rejetée ;
    avec L · dt, elle vaudrait 40 ms à 25 i/s et resterait une ancre.
  - Seuil `INTERP_MIN_ISLAND_S = 0.03` dans `config.py`, **découplé** de
    `SUPPORT_SAVGOL_WINDOW_S` (un réglage de T07 ne doit pas changer R2). Justification propre :
    ~1/10 de tour, ~1/3 du plafond R2 ; sur Hindelang, rejette le poignet G en 1868 (20,8 ms) et
    garde les segments suivis (37,5 à 79,2 ms). À 240 i/s : rejet jusqu'à 8 images, gardé dès 9.
  - Rejet si `durée < min_island_s - INTERP_GAP_TOL_S` (symétrique des 100 ms) ;
    `min_island_s = 0.0` désactive le filtre.
  - [Révisé, voir « Bord de vidéo »] Portée : toute plage fiable plus courte que le seuil **et touchant un NaN**, au bord de la
    vidéo compris (3 images au début suivies d'un trou servent d'ancre comme un îlot intérieur) ;
    une articulation sans aucun NaN n'est jamais effacée.
  - Îlot rejeté → **NaN, `interpolated` à False** (option A) : R2 garanti en un seul point de la
    chaîne ; T07a voit une seule zone illisible ; T07b (poignets) protégé sans filtrage propre.
    Écartée : îlot gardé mais exclu des nœuds (dès L ≥ fenêtre de T07a, la pente redevient finie
    et recoupe la zone illisible).
  - Tests prévus (rouges sur le code actuel sauf mention) : îlot de 4 images dans un trou de
    40 images ; image isolée 23-1-23 ; chaîne 40-10-40-10-40 ms ; îlot court au bord ; îlot réel
    de 20 images entre deux trous de 21 ms (vert aujourd'hui, garde-fou contre un seuil trop
    grand) ; frontière 30 ms avec la tolérance.
  - Bord de vidéo (révisé) : seuls les îlots **strictement intérieurs** sont rejetés. Un début
    ou une fin de vidéo n'est pas une réacquisition et ne peut pas couper un trou en deux ; le
    test « Spline exacte » (2 points avant le trou, section 9) garde ainsi tout son pouvoir de
    discrimination (ajouter 3 nœuds l'atténuerait d'un facteur 0,27³ ≈ 0,02).
  - Contrôle Hindelang (2026-12-08, HEAD contre T06b, même pose en cache) : pieds toujours
    fiables à 100 % (part interpolée 0,8-3,7 % → 1,6-4,9 % : des îlots bruités dans des trous
    courts sont réinterpolés depuis les berges) ; T07a inchangé (6 instants identiques, aucune
    zone illisible). Poignets : G 37,8 → 34,1 %, D 71,1 → 68,9 % d'images fiables ; du 1er lever
    à la dernière pose (1479-1880), au moins un poignet 84,8 → **81,8 %**, les deux 34,8 →
    **21,1 %**. Exemple : poignet G 1849-1879 perdu (îlot de 6 images en 1868 rejeté, le trou
    fusionné dépasse 100 ms). → Condition du go conditionnel (≥ 80 %) à remesurer sur
    `reference-01` (79,7 % avant T06b).
